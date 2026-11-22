"""Explainable, rule-based confidence scoring (FR11 / NFR3).

Every point a finding earns (or loses) is recorded as a human-readable reason,
so any score in the report can be recomputed by hand. A confidence score is a
*review priority* — never a vulnerability rating.
"""

from __future__ import annotations

import logging

from .models import Finding

log = logging.getLogger("shadowtrace.scorer")

BANDS = ((70, "High"), (40, "Medium"), (0, "Low"))


def score(finding: Finding) -> Finding:
    """Score a single finding in place and return it."""
    points = 0
    reasons: list[str] = []

    def add(value: int, why: str) -> None:
        nonlocal points
        points += value
        reasons.append(f"{'+' if value >= 0 else ''}{value}: {why}")

    if finding.verdict == "exists":
        add(40, f"verified to exist (HTTP {finding.http_status})")
    if set(finding.sources) & {"js", "html"}:
        add(20, "found in public client-side code (JavaScript or HTML)")
    if finding.documented == "yes":
        add(10, "documented in the OpenAPI/Swagger specification")
    elif finding.documented == "no":
        add(15, "NOT present in the specification (shadow API candidate)")
    if len(set(finding.sources)) > 1:
        add(10, "multiple independent discovery sources")
    if finding.verdict == "uncertain":
        add(-20, "verification was uncertain")
    if finding.similarity >= 0.75:
        add(-30, f"response resembles the not-found baseline ({finding.similarity:.2f})")

    finding.confidence = max(0, min(100, points))
    for threshold, band in BANDS:
        if finding.confidence >= threshold:
            finding.confidence_band = band
            break
    finding.reasons = reasons
    log.debug("scored %s -> %d (%s)", finding.path, finding.confidence,
              finding.confidence_band)
    return finding
