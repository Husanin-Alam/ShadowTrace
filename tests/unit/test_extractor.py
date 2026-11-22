"""Unit tests for JavaScript endpoint extraction (extractor.py)."""

from __future__ import annotations

from shadowtrace.extractor import (
    clean_path,
    extract_all,
    extract_from_html,
    extract_from_text,
    is_api_like,
)


def test_extracts_all_realistic_patterns(sample_js_text: str) -> None:
    endpoints = extract_from_text(sample_js_text, origin_url="http://t/app.js")
    paths = {e.path for e in endpoints}
    assert "/api/v2/users" in paths          # quoted path
    assert "/api/v2/status" in paths         # quoted path
    assert "/v1/users" in paths              # BASE_URL + "/v1/users" concat
    assert "/api/v1/users" in paths          # template literal ${userId}
    assert "/api/v1/admin/backup" in paths   # concat
    assert "/api/v3/secret" in paths         # template literal (decoy)


def test_filters_static_assets_and_javascript_urls(sample_js_text: str) -> None:
    paths = {e.path for e in extract_from_text(sample_js_text)}
    assert not any(p.endswith(".png") for p in paths)
    assert not any(p.startswith("javascript:") for p in paths)


def test_every_match_records_pattern_and_origin() -> None:
    endpoints = extract_from_text('fetch("/api/v2/users");',
                                  origin_url="http://t/app.js")
    assert endpoints[0].pattern == "quoted_path"
    assert endpoints[0].origin_url == "http://t/app.js"


def test_clean_path_strips_templates_and_query() -> None:
    assert clean_path("/api/v1/users/${userId}") == "/api/v1/users"
    assert clean_path("/api/v1/users/{id}/posts?page=2") == "/api/v1/users/posts"
    assert clean_path("/api//v1//x") == "/api/v1/x"


def test_is_api_like_rules() -> None:
    assert is_api_like("/api/v1/users") is True
    assert is_api_like("/v1/users") is True
    assert is_api_like("/") is False
    assert is_api_like("") is False
    assert is_api_like("relative/path") is False
    assert is_api_like("/logo.png") is False
    assert is_api_like("/a/../etc") is False
    assert is_api_like("/has space/x") is False
    assert is_api_like("/single") is False


def test_absolute_same_origin_urls_kept_offsite_skipped() -> None:
    text = ('fetch("https://app.example.com/api/v1/live"); '
            'fetch("https://other.example.com/api/v1/x");')
    endpoints = extract_from_text(text, origin_url="https://app.example.com/app.js")
    paths = {e.path for e in endpoints}
    assert "/api/v1/live" in paths
    assert all("other.example" not in e.path for e in endpoints)
    assert all(e.pattern == "absolute_url" for e in endpoints)


def test_extract_from_html_inline_script_and_form_action() -> None:
    html = """
    <html><body>
      <form action="/api/v1/contact" method="get"></form>
      <a href="/help">help</a>
      <script>const X = "/api/v1/feedback"; fetch(X);</script>
      <script src="/static/js/app.js"></script>
    </body></html>
    """
    endpoints = extract_from_html(html, page_url="http://t/")
    by_path = {e.path: e for e in endpoints}
    assert "/api/v1/contact" in by_path
    assert by_path["/api/v1/contact"].source == "html"
    assert by_path["/api/v1/contact"].pattern == "html_action"
    assert "/api/v1/feedback" in by_path
    assert by_path["/api/v1/feedback"].pattern == "inline_script"
    assert "/help" not in by_path               # single segment: not API-like


def test_extract_all_merges_sources_by_path() -> None:
    js = {"http://t/app.js": 'fetch("/api/v1/users");'}
    pages = {"http://t/": '<form action="/api/v1/users"></form>'}
    endpoints = extract_all(js, pages)
    assert len(endpoints) == 1
    assert endpoints[0].source == "html+js"
    assert endpoints[0].pattern == "html_action quoted_path"
