"""Unit tests for the version variation generator (versioner.py)."""

from __future__ import annotations

from shadowtrace.config import ScanConfig
from shadowtrace.models import Endpoint
from shadowtrace.versioner import generate


def make_config(versions: list[str]) -> ScanConfig:
    return ScanConfig(target="http://127.0.0.1:5001", versions=versions,
                      local_mode=True)


def test_default_v1_v2_swaps() -> None:
    endpoints = [Endpoint(path="/api/v1/users"), Endpoint(path="/api/v2/status")]
    candidates, collapsed = generate(endpoints, make_config(["v1", "v2"]))
    paths = {c.path for c in candidates}
    assert "/api/v1/users" in paths           # original kept
    assert "/api/v2/users" in paths           # v1 -> v2
    assert "/api/v1/status" in paths          # v2 -> v1
    assert collapsed == 0


def test_unversioned_path_passes_through_unchanged() -> None:
    candidates, collapsed = generate([Endpoint(path="/api/users")],
                                     make_config(["v1", "v2"]))
    assert [c.path for c in candidates] == ["/api/users"]
    assert candidates[0].variations == ["original"]
    assert collapsed == 0


def test_configured_version_list_respected() -> None:
    candidates, _ = generate([Endpoint(path="/api/v2/users")],
                             make_config(["v1", "v2", "v3"]))
    paths = {c.path for c in candidates}
    assert paths == {"/api/v2/users", "/api/v1/users", "/api/v3/users"}


def test_duplicate_paths_merge_and_are_counted() -> None:
    endpoints = [Endpoint(path="/api/v1/users"), Endpoint(path="/api/v2/users")]
    candidates, collapsed = generate(endpoints, make_config(["v1", "v2"]))
    urls = [c.url for c in candidates]
    assert len(urls) == len(set(urls))
    assert collapsed == 2                     # each variation duplicated a path
    v1 = next(c for c in candidates if c.path == "/api/v1/users")
    assert sorted(v1.variations) == ["original", "v1-variation"]


def test_candidate_urls_are_absolute() -> None:
    candidates, _ = generate([Endpoint(path="/api/v1/users")],
                             make_config(["v1", "v2"]))
    assert all(c.url.startswith("http://127.0.0.1:5001/") for c in candidates)
