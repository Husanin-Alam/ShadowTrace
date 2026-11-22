"""Centralized, policy-enforcing HTTP client — the security heart of ShadowTrace.

Every network request in the tool goes through :class:`SafeHttpClient`.
It enforces, in one place:

1. **Method allow-list** — only GET, HEAD and OPTIONS can ever be sent.
2. **Same-origin scope** — requests may only go to the target's origin
   (scheme + host + effective port).
3. **Timeouts, rate limits and a scan-wide request budget.**
4. **Redirect destination validation** — each redirect hop is re-checked
   against the same rules before it is followed; disallowed redirects are
   not followed and are recorded.
5. **Address policy (SSRF guard)** — external targets must resolve to public
   IP addresses; private/loopback/link-local/reserved addresses are refused.
   Local testing mode (``--local``) restricts targets to localhost only.

Design note: policy checks happen *before* any network activity, so a
refusal costs zero requests.
"""

from __future__ import annotations

import ipaddress
import logging
import socket
import time
from urllib.parse import urljoin, urlparse

import requests

from .config import ScanConfig

log = logging.getLogger("shadowtrace.http")

ALLOWED_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

_LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1"}


class PolicyError(Exception):
    """Raised when a request would violate the safety policy."""


class BudgetExceeded(Exception):
    """Raised when the scan-wide request budget is exhausted."""


def _effective_port(parsed: object) -> int:
    """Return the explicit or default port for an http(s) URL."""
    if parsed.port:
        return parsed.port
    return 443 if parsed.scheme.lower() == "https" else 80


def is_local_hostname(hostname: str) -> bool:
    """True for localhost / 127.0.0.1 / ::1 (the allowed --local targets)."""
    host = (hostname or "").strip().lower()
    if host in _LOCAL_HOSTNAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def resolve_public_addresses(hostname: str, port: int) -> list[str]:
    """Resolve a hostname and return its IP addresses as strings.

    Raises PolicyError if resolution fails or any address is not a public,
    globally routable IP (private/loopback/link-local/reserved are refused).
    """
    try:
        infos = socket.getaddrinfo(hostname, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise PolicyError(f"cannot resolve host {hostname!r}: {exc}") from exc

    addresses: list[str] = []
    for info in infos:
        ip_text = info[4][0]
        if ip_text not in addresses:
            addresses.append(ip_text)

    if not addresses:
        raise PolicyError(f"host {hostname!r} resolved to no addresses")

    for ip_text in addresses:
        ip = ipaddress.ip_address(ip_text)
        if not ip.is_global:
            raise PolicyError(
                f"refusing external scan of {hostname!r}: address {ip} is not a "
                f"public IP (private/reserved ranges are never scanned)"
            )
    return addresses


class SafeHttpClient:
    """Single gateway for all HTTP traffic of a scan."""

    def __init__(self, config: ScanConfig) -> None:
        self.config = config
        self.origin = urlparse(config.target)
        self.origin_root = (
            f"{self.origin.scheme}://{self.origin.netloc}"
        )
        self.requests_sent = 0
        self.blocked_redirects: list[str] = []
        self.policy_notes: list[str] = []

        # ---- Mode & address policy (before any request is sent) ----
        if config.local_mode:
            if not is_local_hostname(self.origin.hostname or ""):
                raise PolicyError(
                    "--local mode only permits localhost targets "
                    f"(got {self.origin.hostname!r}); use --i-am-authorized for external targets"
                )
            self.mode = "local"
            self.policy_notes.append("local testing mode: localhost target permitted without authorization flag")
        else:
            if not config.i_am_authorized:
                raise PolicyError(
                    "external targets require --i-am-authorized. "
                    "ShadowTrace may only be used on systems you own or have "
                    "explicit written permission to test. For the team's own "
                    "Flask test app, use --local instead."
                )
            port = _effective_port(self.origin)
            self.resolved_addresses = resolve_public_addresses(self.origin.hostname or "", port)
            self.mode = "external"
            self.policy_notes.append(
                f"external mode: {self.origin.hostname} resolved to public "
                f"address(es): {', '.join(self.resolved_addresses)}"
            )

        self._session = requests.Session()
        self._session.headers.update({"User-Agent": config.user_agent})
        self._last_request_time = 0.0

    # ------------------------------------------------------------------
    # Policy checks (pure, unit-testable)
    # ------------------------------------------------------------------
    def same_origin(self, url: str) -> bool:
        """True if `url` shares the target's scheme, host and effective port."""
        try:
            parsed = urlparse(url)
        except ValueError:
            return False
        if parsed.scheme.lower() not in ("http", "https"):
            return False
        if parsed.scheme.lower() != self.origin.scheme.lower():
            return False
        if (parsed.hostname or "").lower() != (self.origin.hostname or "").lower():
            return False
        return _effective_port(parsed) == _effective_port(self.origin)

    def _check_url(self, url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme.lower() not in ("http", "https"):
            raise PolicyError(f"refusing non-HTTP(S) URL: {url!r}")
        if not self.same_origin(url):
            raise PolicyError(
                f"refusing out-of-scope URL {url!r} (scope: {self.origin_root})"
            )
        if self.mode == "external" and not is_local_hostname(parsed.hostname or ""):
            # Re-validate when a redirect crosses to a different host.
            if (parsed.hostname or "").lower() != (self.origin.hostname or "").lower():
                resolve_public_addresses(parsed.hostname or "", _effective_port(parsed))

    # ------------------------------------------------------------------
    # Request handling
    # ------------------------------------------------------------------
    def _perform(self, method: str, url: str) -> requests.Response:
        """Low-level send (allow_redirects=False); kept separate for tests."""
        return self._session.request(
            method, url, timeout=self.config.timeout, allow_redirects=False
        )

    def request(self, method: str, url: str) -> requests.Response:
        """Send one policy-checked request, following validated redirects.

        Raises PolicyError on policy violations and BudgetExceeded when the
        scan budget is spent.
        """
        method = method.upper()
        if method not in ALLOWED_METHODS:
            raise PolicyError(
                f"method {method!r} is not allowed — only GET, HEAD and OPTIONS"
            )
        self._check_url(url)
        if self.requests_sent >= self.config.max_requests:
            raise BudgetExceeded(
                f"request budget ({self.config.max_requests}) exhausted"
            )

        # Politeness delay between requests.
        elapsed = time.monotonic() - self._last_request_time
        if self._last_request_time and elapsed < self.config.delay:
            time.sleep(self.config.delay - elapsed)

        current = url
        for _ in range(self.config.max_redirects + 1):
            response = self._perform(method, current)
            self._last_request_time = time.monotonic()
            self.requests_sent += 1

            if not response.is_redirect:
                return response

            location = response.headers.get("Location", "")
            nxt = urljoin(current, location)
            try:
                self._check_url(nxt)
            except PolicyError as exc:
                log.warning("blocked redirect to %s (%s)", nxt, exc)
                self.blocked_redirects.append(nxt)
                return response  # return the 3xx; caller sees no body
            current = nxt
            if self.requests_sent >= self.config.max_requests:
                raise BudgetExceeded("request budget exhausted while following redirects")

        raise PolicyError(f"too many redirects (>{self.config.max_redirects}) for {url!r}")

    def get(self, url: str) -> requests.Response | None:
        """GET a URL, returning None (with a log entry) on network errors.

        Policy errors and budget exhaustion are also converted to None so
        discovery stages can simply skip bad artefacts; the verifier uses
        :meth:`request` directly and handles BudgetExceeded explicitly.
        """
        try:
            return self.request("GET", url)
        except (requests.RequestException, BudgetExceeded) as exc:
            log.warning("GET %s failed: %s", url, exc)
            return None
