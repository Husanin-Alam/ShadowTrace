"""Deduplicate findings: merge equivalent paths, keep the best evidence (FR10)."""

from __future__ import annotations

import logging

from .doc_comparator import normalize_path
from .models import Finding

log = logging.getLogger("shadowtrace.dedup")

# Best verdict wins when merging duplicates.
_VERDICT_RANK = {"exists": 3, "uncertain": 2, "error": 1}


def dedup(findings: list[Finding]) -> tuple[list[Finding], int]:
    """Merge findings whose normalised paths are equal.

    Returns ``(unique_findings, duplicates_removed)``. The surviving finding
    keeps the strongest verdict/evidence and unions the sources, variations
    and reasons of everything merged into it.
    """
    merged: dict[str, Finding] = {}
    for finding in findings:
        key = normalize_path(finding.path)
        existing = merged.get(key)
        if existing is None:
            merged[key] = finding
            continue

        # Keep whichever side has the stronger verdict as the "carrier".
        carrier, other = existing, finding
        if _VERDICT_RANK.get(finding.verdict, 0) > _VERDICT_RANK.get(existing.verdict, 0):
            carrier, other = finding, existing

        carrier.sources = sorted(set(carrier.sources) | set(other.sources))
        carrier.variations = sorted(set(carrier.variations) | set(other.variations))
        carrier.reasons = sorted(set(carrier.reasons) | set(other.reasons))
        if other.evidence and not carrier.evidence:
            carrier.evidence = other.evidence
        merged[key] = carrier

    removed = len(findings) - len(merged)
    log.info("deduplication: %d findings -> %d unique (%d duplicates removed)",
             len(findings), len(merged), removed)
    return list(merged.values()), removed
