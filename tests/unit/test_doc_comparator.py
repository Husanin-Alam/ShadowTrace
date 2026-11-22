"""Unit tests for documentation comparison (doc_comparator.py)."""

from __future__ import annotations

from shadowtrace.doc_comparator import label_findings, normalize_path
from shadowtrace.models import Finding, SpecData


def test_normalize_path_variants() -> None:
    assert normalize_path("/API/V2/Users/") == "/api/v2/users"
    assert normalize_path("/api/v2/users?id=3") == "/api/v2/users"
    assert normalize_path("/api/v2/users/42") == "/api/v2/users/42"
    assert normalize_path("/api/v2/users/{user_id}") == "/api/v2/users/{}"


def test_label_documented_and_undocumented() -> None:
    spec = SpecData(source_url="http://t/openapi.json", paths=[
        ("GET", "/api/v2/users"),
        ("GET", "/api/v2/users/{user_id}"),
    ])
    findings = [
        Finding(path="/api/v2/users"),          # exact hit
        Finding(path="/api/v2/users/42"),       # template hit
        Finding(path="/api/v1/admin/backup"),   # shadow endpoint
    ]
    labeled = label_findings(findings, spec)
    assert labeled[0].documented == "yes"
    assert labeled[1].documented == "yes"       # {user_id} == 42 after normalising
    assert labeled[2].documented == "no"


def test_label_unknown_when_no_spec() -> None:
    findings = [Finding(path="/api/v1/users")]
    labeled = label_findings(findings, None)
    assert labeled[0].documented == "unknown"
