"""Safe, read-only verification of candidate endpoints.

Each candidate receives exactly one GET request (read-only; the centralized
client would refuse anything else). Results are classified against the learned
baseline. When the scan budget is exhausted, remaining candidates are marked
``skipped_budget`` instead of being dropped silently — the report stays
complete and honest.
"""

from __future__ import annotations

import logging

from . import baseline
from .config import ScanConfig
from .http_client import SafeHttpClient
from .models import Candidate, VerifiedResult

log = logging.getLogger("shadowtrace.verifier")

BODY_SAMPLE_LIMIT = 65536   # analyse at most 64 KiB of body
EXCERPT_LIMIT = 200         # store at most 200 chars as report evidence


def verify(
    client: SafeHttpClient,
    candidates: list[Candidate],
    profile: baseline.BaselineProfile,
    config: ScanConfig,
) -> list[VerifiedResult]:
    """Verify all candidates, returning one VerifiedResult per candidate."""
    results: list[VerifiedResult] = []
    for candidate in candidates:
        if client.requests_sent >= config.max_requests:
            results.append(VerifiedResult(
                candidate=candidate, verdict="skipped_budget",
                reason=f"request budget ({config.max_requests}) exhausted",
            ))
            continue

        response = client.get(candidate.url)
        if response is None:
            results.append(VerifiedResult(
                candidate=candidate, verdict="error",
                reason="network error, timeout, or budget exhaustion",
            ))
            continue

        content_type = response.headers.get("Content-Type", "").split(";")[0].strip()
        body = response.text[:BODY_SAMPLE_LIMIT]
        sim, verdict, reason = baseline.classify(
            body, response.status_code, content_type, profile, config
        )
        log.info("%-40s -> %s (%s)", candidate.path, verdict, reason)
        results.append(VerifiedResult(
            candidate=candidate,
            http_status=response.status_code,
            content_type=content_type,
            body_excerpt=" ".join(body.split())[:EXCERPT_LIMIT],
            bytes_count=len(response.content),
            similarity=sim,
            verdict=verdict,
            reason=reason,
        ))
    return results
