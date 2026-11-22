"""Unit tests for OpenAPI parsing (openapi_parser.py)."""

from __future__ import annotations

from pathlib import Path

from shadowtrace.openapi_parser import parse_spec_text

FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_parse_json_spec() -> None:
    text = (FIXTURES / "sample_openapi.json").read_text(encoding="utf-8")
    spec = parse_spec_text(text, "http://t/openapi.json")
    assert spec is not None
    pairs = set(spec.paths)
    assert ("GET", "/api/v2/users") in pairs
    assert ("GET", "/api/v2/users/{user_id}") in pairs
    assert ("GET", "/api/v2/status") in pairs


def test_parse_yaml_spec() -> None:
    text = (FIXTURES / "sample_openapi.yaml").read_text(encoding="utf-8")
    spec = parse_spec_text(text, "http://t/openapi.yaml")
    assert spec is not None
    pairs = set(spec.paths)
    assert ("GET", "/api/v1/things") in pairs
    assert ("GET", "/api/v1/things/{thing_id}") in pairs


def test_remote_ref_is_never_fetched(monkeypatch) -> None:
    """A spec with a remote $ref must parse without any network access."""
    import requests

    def forbidden_request(*args, **kwargs):
        raise AssertionError("network access attempted during parsing!")

    monkeypatch.setattr(requests.Session, "request", forbidden_request)
    text = (FIXTURES / "sample_openapi_remote_ref.yaml").read_text(encoding="utf-8")
    spec = parse_spec_text(text, "http://t/openapi.yaml")
    assert spec is not None
    assert ("GET", "/api/v9/widgets") in set(spec.paths)


def test_malformed_spec_returns_none() -> None:
    assert parse_spec_text("not: [valid yaml", "http://t/bad.yaml") is None


def test_non_mapping_spec_returns_none() -> None:
    assert parse_spec_text("- just\n- a\n- list\n", "http://t/list.yaml") is None


def test_spec_without_paths_yields_empty_not_none() -> None:
    spec = parse_spec_text('{"openapi": "3.0.3", "info": {"title": "t", '
                           '"version": "1"}, "paths": {}}',
                           "http://t/openapi.json")
    assert spec is not None
    assert spec.paths == []
