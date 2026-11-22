"""Scan configuration: defaults, validation, and CLI parsing helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

MAX_VERSION_TAGS = 5  # hard cap on the configurable version list
_VERSION_RE = re.compile(r"^v[0-9]+$")


class ConfigError(ValueError):
    """Raised when the user supplies an invalid target or option."""


@dataclass
class ScanConfig:
    """Everything a scan needs, in one place.

    Defaults match docs/requirements.md §7.
    """

    target: str
    depth: int = 2
    delay: float = 0.5
    timeout: float = 10.0
    max_requests: int = 500
    output_dir: str = "reports"
    versions: list[str] = field(default_factory=lambda: ["v1", "v2"])
    baseline_probes: int = 5
    reject_threshold: float = 0.90
    uncertain_threshold: float = 0.75
    local_mode: bool = False          # --local: our own test app (localhost)
    i_am_authorized: bool = False     # --i-am-authorized: external targets
    max_redirects: int = 5
    ground_truth_path: str = ""
    user_agent: str = "ShadowTrace/1.0 (authorized security research)"


def normalize_target(raw: str) -> str:
    """Validate a target URL and return it in canonical form (no trailing slash).

    Raises ConfigError for missing scheme or unsupported schemes.
    """
    raw = (raw or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ConfigError(f"target must start with http:// or https:// (got {raw!r})")
    if not parsed.hostname:
        raise ConfigError(f"target has no host: {raw!r}")
    return raw.rstrip("/")


def parse_versions(raw: str) -> list[str]:
    """Parse a comma-separated version list like 'v1,v2' with validation.

    Keeps order, removes duplicates, rejects anything that is not vN,
    and enforces the hard cap (MAX_VERSION_TAGS).
    """
    result: list[str] = []
    for part in raw.split(","):
        tag = part.strip().lower()
        if not tag:
            continue
        if not _VERSION_RE.match(tag):
            raise ConfigError(f"invalid version tag {tag!r} — expected e.g. v1,v2")
        if tag not in result:
            result.append(tag)
    if not result:
        raise ConfigError("at least one version tag is required (e.g. --versions v1,v2)")
    if len(result) > MAX_VERSION_TAGS:
        raise ConfigError(f"too many version tags (max {MAX_VERSION_TAGS})")
    return result


def build_config(args: object) -> ScanConfig:
    """Build a ScanConfig from parsed argparse-style attributes.

    `args` must provide: target, depth, delay, timeout, max_requests,
    output_dir, versions, local, i_am_authorized, ground_truth.
    """
    target = normalize_target(getattr(args, "target", ""))
    versions = parse_versions(getattr(args, "versions", "v1,v2"))
    return ScanConfig(
        target=target,
        depth=int(getattr(args, "depth", 2)),
        delay=float(getattr(args, "delay", 0.5)),
        timeout=float(getattr(args, "timeout", 10.0)),
        max_requests=int(getattr(args, "max_requests", 500)),
        output_dir=getattr(args, "output_dir", "reports"),
        versions=versions,
        local_mode=bool(getattr(args, "local", False)),
        i_am_authorized=bool(getattr(args, "i_am_authorized", False)),
        ground_truth_path=getattr(args, "ground_truth", "") or "",
    )
