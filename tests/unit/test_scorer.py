"""Unit tests for confidence scoring (scorer.py)."""

from __future__ import annotations

from shadowtrace.models import Finding
from shadowtrace.scorer import score


def test_shadow_endpoint_scores_high() -> None:
    finding = score(Finding(
        path="/api/v1/admin/backup",
        sources=["js"], variations=["original"],
        verdict="exists", http_status=200, documented="no",
    ))
    assert finding.confidence == 75            # 40 + 20 + 15
    assert finding.confidence_band == "High"
    assert len(finding.reasons) == 3           # every point explained


def test_documented_v2_endpoint_scores_high() -> None:
    finding = score(Finding(
        path="/api/v2/users", sources=["js"],
        verdict="exists", http_status=200, documented="yes",
    ))
    assert finding.confidence == 70            # 40 + 20 + 10
    assert finding.confidence_band == "High"


def test_uncertain_baseline_like_finding_is_clamped_low() -> None:
    finding = score(Finding(
        path="/api/v3/secret", sources=["js"],
        verdict="uncertain", similarity=0.8, documented="unknown",
    ))
    assert finding.confidence == 0             # 20 - 20 - 30 -> clamped
    assert finding.confidence_band == "Low"
    reasons_text = " ".join(finding.reasons)
    assert "uncertain" in reasons_text
    assert "baseline" in reasons_text


def test_multiple_sources_get_bonus() -> None:
    finding = score(Finding(
        path="/api/v1/users", sources=["js", "guess"],
        verdict="exists", http_status=200, documented="no",
    ))
    assert finding.confidence == 85            # 40 + 20 + 15 + 10


def test_score_never_negative_or_over_100() -> None:
    finding = score(Finding(path="/x", sources=[], verdict="uncertain",
                            similarity=1.0))
    assert 0 <= finding.confidence <= 100
