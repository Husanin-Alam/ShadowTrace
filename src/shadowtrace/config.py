"""Scan configuration: defaults, validation, and CLI parsing helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

MAX_VERSION_TAGS = 5  # hard cap on the configurable version list
_VERSION_RE = re.compile(r"^v[0-9]+$")

# CLI defaults (must stay in sync with the argparse defaults in cli.py) —
# used to tell "user gave this flag" apart from "flag at its default".
_ARG_DEFAULTS = {"depth": 2, "versions": "v1,v2", "baseline_probes": 5}

# Scan profiles, nmap-style: one switch chooses a whole scan strategy.
#   full    - the default pipeline: crawl, JS, versions, spec, baseline, verify
#   quick   - fast look around: shallower crawl, v1 only, fewer baseline probes
#   deep    - thorough: deeper crawl, v1-v3 variations, more baseline probes
#   passive - discovery only: extract & compare with the spec, send NO
#             verification or baseline probe requests (all findings unverified)
SCAN_PROFILES: dict[str, dict[str, object]] = {
    "full":    {"depth": 2, "versions": ["v1", "v2"],
                "baseline_probes": 5, "verify": True},
    "quick":   {"depth": 1, "versions": ["v1"],
                "baseline_probes": 3, "verify": True},
    "deep":    {"depth": 3, "versions": ["v1", "v2", "v3"],
                "baseline_probes": 8, "verify": True},
    "passive": {"depth": 2, "versions": ["v1", "v2"],
                "baseline_probes": 0, "verify": False},
}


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
    scan_profile: str = "full"        # full | quick | deep | passive
    verify: bool = True               # False in the passive profile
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
    output_dir, versions, scan, local, i_am_authorized, ground_truth.

    The scan profile (nmap-style, ``-s``/``--scan``) supplies depth, versions
    and probe count; an explicit flag on the command line always overrides
    the profile's value for that setting.
    """
    target = normalize_target(getattr(args, "target", ""))

    profile_name = (getattr(args, "scan", None) or "full").strip().lower()
    if profile_name not in SCAN_PROFILES:
        raise ConfigError(
            f"unknown scan type {profile_name!r} — choose from: "
            + ", ".join(sorted(SCAN_PROFILES))
        )
    preset = SCAN_PROFILES[profile_name]

    versions_raw = getattr(args, "versions", _ARG_DEFAULTS["versions"])
    if versions_raw != _ARG_DEFAULTS["versions"]:
        versions = parse_versions(versions_raw)          # explicit --versions wins
    else:
        versions = list(preset["versions"])              # type: ignore[list-item]

    depth = int(getattr(args, "depth", _ARG_DEFAULTS["depth"]))
    if depth == _ARG_DEFAULTS["depth"]:
        depth = int(preset["depth"])                     # type: ignore[arg-type]

    probes = int(getattr(args, "baseline_probes", _ARG_DEFAULTS["baseline_probes"]))
    if probes == _ARG_DEFAULTS["baseline_probes"]:
        probes = int(preset["baseline_probes"])          # type: ignore[arg-type]

    return ScanConfig(
        target=target,
        depth=depth,
        delay=float(getattr(args, "delay", 0.5)),
        timeout=float(getattr(args, "timeout", 10.0)),
        max_requests=int(getattr(args, "max_requests", 500)),
        output_dir=getattr(args, "output_dir", "reports"),
        versions=versions,
        scan_profile=profile_name,
        verify=bool(preset["verify"]),
        baseline_probes=probes,
        local_mode=bool(getattr(args, "local", False)),
        i_am_authorized=bool(getattr(args, "i_am_authorized", False)),
        ground_truth_path=getattr(args, "ground_truth", "") or "",
    )
