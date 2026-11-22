"""Unit tests for evaluation metrics (metrics.py)."""

from __future__ import annotations

from shadowtrace.metrics import compute
from shadowtrace.models import Finding


def _kwargs(findings, ground_truth):
    return dict(
        requests_sent=42, duration_s=3.5, pages_crawled=3,
        js_files_collected=1, duplicates_removed=2,
        spec_url="http://t/openapi.json", ground_truth=ground_truth,
    )


def test_perfect_detection_no_false_positives() -> None:
    findings = [Finding(path=p, verdict="exists") for p in (
        "/api/v2/users", "/api/v2/status", "/api/v1/users",
        "/api/v1/admin/backup",
    )]
    metrics = compute(findings, **_kwargs(findings, [
        "/api/v2/users", "/api/v2/status",
        "/api/v1/users", "/api/v1/admin/backup",
    ]))
    assert metrics.detection_rate == 1.0
    assert metrics.false_positives == 0
    assert metrics.false_positive_rate == 0.0
    assert metrics.missed_endpoints == []


def test_false_positives_and_misses_are_counted() -> None:
    findings = [Finding(path="/api/v2/users", verdict="exists"),
                Finding(path="/api/v9/fake", verdict="exists"),
                Finding(path="/api/v1/users", verdict="uncertain")]
    metrics = compute(findings, **_kwargs(findings, [
        "/api/v2/users", "/api/v1/users",
    ]))
    assert metrics.detection_rate == 0.5       # only v2/users confirmed
    assert metrics.false_positives == 1        # /api/v9/fake
    assert metrics.false_positive_rate == 0.5
    assert metrics.missed_endpoints == ["/api/v1/users"]
    assert metrics.endpoints_found == 2
    assert metrics.uncertain_count == 1


def test_normalisation_used_in_matching() -> None:
    findings = [Finding(path="/API/V2/Users/", verdict="exists")]
    metrics = compute(findings, **_kwargs(findings, ["/api/v2/users"]))
    assert metrics.detection_rate == 1.0
    assert metrics.false_positives == 0


def test_no_ground_truth_leaves_evaluation_fields_empty() -> None:
    findings = [Finding(path="/api/v1/users", verdict="exists")]
    metrics = compute(findings, **_kwargs(findings, None))
    assert metrics.detection_rate is None
    assert metrics.false_positives is None
