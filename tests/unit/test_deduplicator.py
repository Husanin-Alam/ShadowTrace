"""Unit tests for deduplication (deduplicator.py)."""

from __future__ import annotations

from shadowtrace.deduplicator import dedup
from shadowtrace.models import Finding


def test_merges_equivalent_paths_and_keeps_best_verdict() -> None:
    weak = Finding(path="/api/v1/users/", sources=["js"],
                   variations=["original"], verdict="uncertain", reason="weak")
    strong = Finding(path="/api/v1/users", sources=["js", "guess"],
                     variations=["v1-variation"], verdict="exists",
                     http_status=200, reason="verified")
    unique, removed = dedup([weak, strong])
    assert removed == 1
    assert len(unique) == 1
    winner = unique[0]
    assert winner.verdict == "exists"                    # stronger verdict kept
    assert winner.sources == ["guess", "js"]             # sources unioned
    assert winner.variations == ["original", "v1-variation"]


def test_query_strings_and_case_are_normalised() -> None:
    a = Finding(path="/API/v1/users?a=1&b=2", verdict="exists")
    b = Finding(path="/api/v1/users?b=2&a=1", verdict="exists")
    unique, removed = dedup([a, b])
    assert removed == 1 and len(unique) == 1


def test_distinct_paths_survive() -> None:
    findings = [Finding(path="/api/v1/users", verdict="exists"),
                Finding(path="/api/v2/users", verdict="exists")]
    unique, removed = dedup(findings)
    assert removed == 0 and len(unique) == 2
