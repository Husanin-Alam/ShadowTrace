"""Shared data models for the ShadowTrace pipeline.

Every pipeline stage communicates through the small dataclasses defined here,
so each module can be tested independently with plain Python objects.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Endpoint:
    """An API-like path discovered in a JavaScript file."""

    path: str
    source: str = "js"            # "js" | "html" | "guess"
    origin_url: str = ""          # URL of the JS file it was found in
    pattern: str = ""             # name of the extractor pattern that fired


@dataclass
class Candidate:
    """An endpoint (original or version variation) that will be verified."""

    path: str
    url: str
    method: str = "GET"
    variations: list[str] = field(default_factory=lambda: ["original"])
    origin_urls: tuple[str, ...] = ()
    sources: tuple[str, ...] = ("js",)   # e.g. ("js",) or ("html",) or ("html", "js")


@dataclass
class BaselineGroup:
    """A cluster of baseline responses that look alike (e.g. all 404 pages)."""

    status: int
    content_type: str
    bodies: list[str] = field(default_factory=list)
    avg_len: float = 0.0


@dataclass
class BaselineProfile:
    """The learned 'not found' fingerprint of the target."""

    probe_paths: list[str] = field(default_factory=list)
    groups: list[BaselineGroup] = field(default_factory=list)
    catch_all_suspect: bool = False   # True if random paths return stable 200s


@dataclass
class SpecData:
    """Parsed OpenAPI/Swagger specification."""

    source_url: str
    paths: list[tuple[str, str]] = field(default_factory=list)  # (method, path)
    parse_error: str = ""         # non-empty when prance failed but we recovered


@dataclass
class VerifiedResult:
    """The outcome of verifying one candidate over HTTP."""

    candidate: Candidate
    http_status: int = 0
    content_type: str = ""
    body_excerpt: str = ""
    bytes_count: int = 0
    similarity: float = 0.0
    verdict: str = "error"        # exists | not_found | uncertain | error | skipped_budget
    reason: str = ""


@dataclass
class Finding:
    """A unique, verified, scored endpoint — one row of the final report."""

    path: str
    sources: list[str] = field(default_factory=list)
    variations: list[str] = field(default_factory=list)
    method: str = "GET"
    http_status: int = 0
    verdict: str = "uncertain"    # exists | uncertain (not_found live in rejected list)
    reason: str = ""
    documented: str = "unknown"   # yes | no | unknown
    similarity: float = 0.0
    evidence: dict = field(default_factory=dict)
    confidence: int = 0
    confidence_band: str = "Low"  # High | Medium | Low
    reasons: list[str] = field(default_factory=list)


@dataclass
class ScanMetrics:
    """Evaluation metrics required by the FYP proposal."""

    requests_sent: int = 0
    duration_s: float = 0.0
    pages_crawled: int = 0
    js_files_collected: int = 0
    candidates_tested: int = 0
    endpoints_found: int = 0
    not_found_count: int = 0
    uncertain_count: int = 0
    duplicates_removed: int = 0
    spec_url: str = ""
    detection_rate: float | None = None
    false_positives: int | None = None
    false_positive_rate: float | None = None
    missed_endpoints: list[str] = field(default_factory=list)
