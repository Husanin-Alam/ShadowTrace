"""Unit tests for baseline learning and classification (baseline.py)."""

from __future__ import annotations

import pytest

from shadowtrace import baseline
from shadowtrace.config import ScanConfig
from shadowtrace.models import BaselineGroup, BaselineProfile


def make_config(**overrides) -> ScanConfig:
    base = dict(target="http://127.0.0.1:5001", delay=0.0,
                baseline_probes=4, local_mode=True)
    base.update(overrides)
    return ScanConfig(**base)


def test_similarity_identical_to_baseline_is_high() -> None:
    profile = BaselineProfile(groups=[
        BaselineGroup(status=404, content_type="text/html",
                      bodies=["<h1>404 Not Found</h1>"], avg_len=21),
    ])
    sim = baseline.similarity("<h1>404 Not Found</h1>", 404, "text/html", profile)
    assert sim >= 0.99


def test_similarity_of_real_endpoint_is_low() -> None:
    profile = BaselineProfile(groups=[
        BaselineGroup(status=404, content_type="text/html",
                      bodies=["<h1>404 Not Found</h1>"], avg_len=21),
    ])
    body = '{"id": 1, "name": "Ali", "legacy": true}'
    sim = baseline.similarity(body, 200, "application/json", profile)
    assert sim < 0.5


def test_classify_thresholds(monkeypatch: pytest.MonkeyPatch) -> None:
    config = make_config()
    profile = BaselineProfile(groups=[
        BaselineGroup(status=404, content_type="text/html", bodies=["x"], avg_len=1),
    ])

    monkeypatch.setattr(baseline, "similarity", lambda *a, **k: 0.95)
    _, verdict, reason = baseline.classify("b", 200, "text/html", profile, config)
    assert verdict == "not_found" and "baseline" in reason

    monkeypatch.setattr(baseline, "similarity", lambda *a, **k: 0.8)
    _, verdict, _ = baseline.classify("b", 200, "text/html", profile, config)
    assert verdict == "uncertain"

    monkeypatch.setattr(baseline, "similarity", lambda *a, **k: 0.2)
    _, verdict, _ = baseline.classify("b", 404, "text/html", profile, config)
    assert verdict == "uncertain"       # 404 but body unlike baseline

    _, verdict, _ = baseline.classify("b", 200, "application/json", profile, config)
    assert verdict == "exists"

    _, verdict, _ = baseline.classify("b", 401, "text/html", profile, config)
    assert verdict == "exists"          # 401/403 mean the endpoint is there


def test_learn_baseline_groups_and_detects_catch_all() -> None:
    decoy_page = ("<html><body><h1>Feature Preview</h1>"
                  "<p>Coming soon. Reference code: ACME-PREVIEW-7841.</p>"
                  "</body></html>")
    not_found_page = "<html><body><h1>404 Not Found</h1></body></html>"

    class FakeClient:
        origin_root = "http://127.0.0.1:5001"
        requests_sent = 0

        def get(self, url: str):
            self.requests_sent += 1
            if url.startswith("http://127.0.0.1:5001/api/"):
                return _response(200, "text/html", decoy_page)
            return _response(404, "text/html", not_found_page)

    profile = baseline.learn_baseline(FakeClient(), make_config())
    assert len(profile.groups) == 2
    assert {g.status for g in profile.groups} == {200, 404}
    assert profile.catch_all_suspect is True   # stable 200s on random paths


def test_learn_baseline_tolerates_all_failed_probes() -> None:
    class FailingClient:
        origin_root = "http://127.0.0.1:5001"
        requests_sent = 0

        def get(self, url: str):
            return None

    profile = baseline.learn_baseline(FailingClient(), make_config())
    assert profile.groups == []


def _response(status: int, content_type: str, text: str):
    import requests
    from requests.structures import CaseInsensitiveDict

    response = requests.Response()
    response.status_code = status
    response.headers = CaseInsensitiveDict({"Content-Type": content_type})
    response._content = text.encode()
    return response
