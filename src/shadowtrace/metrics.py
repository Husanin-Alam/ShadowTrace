"""Evaluation metrics required by the FYP proposal (FR13).

When a ground-truth endpoint list is supplied (the controlled test app's
known endpoints), the tool also computes detection rate and false positives.
Matching uses the same path normalisation as the documentation comparator, so
``/api/v2/users/`` equals ``/api/v2/users``.
"""

from __future__ import annotations

import json
import logging

from .doc_comparator import normalize_path
from .models import Finding, ScanMetrics

log = logging.getLogger("shadowtrace.metrics")


def load_ground_truth(path: str) -> list[str]:
    """Load the ground-truth endpoint list (JSON list, or object with an
    ``"endpoints"`` list). Raises ValueError/ OSError on problems."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict):
        data = data.get("endpoints", [])
    if not isinstance(data, list) or not all(isinstance(p, str) for p in data):
        raise ValueError("ground truth file must be a JSON list of paths")
    return data


def compute(
    findings: list[Finding],
    *,
    requests_sent: int,
    duration_s: float,
    pages_crawled: int,
    js_files_collected: int,
    duplicates_removed: int,
    spec_url: str,
    ground_truth: list[str] | None = None,
) -> ScanMetrics:
    """Compute the metrics dictionary for one scan."""
    metrics = ScanMetrics(
        requests_sent=requests_sent,
        duration_s=round(duration_s, 3),
        pages_crawled=pages_crawled,
        js_files_collected=js_files_collected,
        duplicates_removed=duplicates_removed,
        spec_url=spec_url,
    )
    reported = [f for f in findings if f.verdict == "exists"]
    metrics.endpoints_found = len(reported)
    metrics.uncertain_count = sum(1 for f in findings if f.verdict == "uncertain")
    metrics.not_found_count = 0  # filled by the pipeline (rejected candidates)

    if ground_truth is not None:
        truth = {normalize_path(p) for p in ground_truth}
        reported_paths = {normalize_path(f.path) for f in reported}
        hits = truth & reported_paths
        false_positives = sorted(reported_paths - truth)
        metrics.detection_rate = round(len(hits) / len(truth), 4) if truth else None
        metrics.false_positives = len(false_positives)
        metrics.false_positive_rate = (
            round(len(false_positives) / len(reported), 4) if reported else 0.0
        )
        metrics.missed_endpoints = sorted(truth - reported_paths)
        log.info(
            "ground truth: %d/%d detected (%.0f%%), %d false positives",
            len(hits), len(truth),
            (metrics.detection_rate or 0) * 100, len(false_positives),
        )
    return metrics
