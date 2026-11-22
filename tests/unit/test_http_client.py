"""Unit tests for the centralized safe HTTP client (http_client.py)."""

from __future__ import annotations

import socket

import pytest
import requests
from requests.structures import CaseInsensitiveDict

from shadowtrace.config import ScanConfig
from shadowtrace.http_client import (
    BudgetExceeded,
    PolicyError,
    SafeHttpClient,
    resolve_public_addresses,
)


def make_config(**overrides) -> ScanConfig:
    base = dict(target="http://127.0.0.1:5001", delay=0.0, timeout=1.0,
                local_mode=True)
    base.update(overrides)
    return ScanConfig(**base)


def make_response(status: int, headers: dict | None = None,
                  text: str = "") -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.headers = CaseInsensitiveDict(headers or {})
    response._content = text.encode()
    return response


def make_client(**overrides) -> SafeHttpClient:
    return SafeHttpClient(make_config(**overrides))


# ---- same-origin scope ----------------------------------------------------

def test_same_origin_accepts_same_host_port() -> None:
    client = make_client()
    assert client.same_origin("http://127.0.0.1:5001/about") is True
    assert client.same_origin("http://127.0.0.1:5001") is True


def test_same_origin_rejects_other_port_and_host() -> None:
    client = make_client()
    assert client.same_origin("http://127.0.0.1:5002/about") is False
    assert client.same_origin("http://evil.example/about") is False
    assert client.same_origin("https://127.0.0.1:5001/about") is False


def test_same_origin_rejects_non_http_schemes() -> None:
    client = make_client()
    assert client.same_origin("file:///etc/passwd") is False
    assert client.same_origin("ftp://127.0.0.1:5001/x") is False


# ---- method allow-list ----------------------------------------------------

def test_only_safe_methods_allowed() -> None:
    client = make_client()
    with pytest.raises(PolicyError, match="not allowed"):
        client.request("POST", "http://127.0.0.1:5001/api/v2/users")
    with pytest.raises(PolicyError):
        client.request("DELETE", "http://127.0.0.1:5001/api/v2/users")
    with pytest.raises(PolicyError):
        client.request("PUT", "http://127.0.0.1:5001/api/v2/users")


# ---- mode gates -----------------------------------------------------------

def test_local_mode_rejects_non_localhost_target() -> None:
    with pytest.raises(PolicyError, match="localhost"):
        make_client(target="http://example.com", local_mode=True)


def test_external_target_requires_authorization_flag() -> None:
    with pytest.raises(PolicyError, match="--i-am-authorized"):
        make_client(target="http://example.com", local_mode=False,
                    i_am_authorized=False)


# ---- SSRF guard -----------------------------------------------------------

def _fake_getaddrinfo(ip: str):
    def fake(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]
    return fake


def test_external_target_refuses_private_address(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("10.0.0.7"))
    with pytest.raises(PolicyError, match="not a public IP"):
        make_client(target="http://internal.example", local_mode=False,
                    i_am_authorized=True)


def test_external_target_refuses_loopback_address(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("127.0.0.1"))
    with pytest.raises(PolicyError, match="not a public IP"):
        make_client(target="http://localhost.example", local_mode=False,
                    i_am_authorized=True)


def test_external_target_accepts_public_address(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo",
                        _fake_getaddrinfo("93.184.216.34"))
    client = make_client(target="http://example.com", local_mode=False,
                         i_am_authorized=True)
    assert client.resolved_addresses == ["93.184.216.34"]


def test_resolve_failure_raises_policy_error(
        monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(host, port, *args, **kwargs):
        raise socket.gaierror("no such host")
    monkeypatch.setattr(socket, "getaddrinfo", boom)
    with pytest.raises(PolicyError, match="cannot resolve"):
        resolve_public_addresses("nonexistent.invalid", 80)


# ---- budget ---------------------------------------------------------------

def test_request_budget_is_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client(max_requests=1)
    monkeypatch.setattr(client, "_perform",
                        lambda m, u: make_response(200, text="ok"))
    client.request("GET", "http://127.0.0.1:5001/")
    with pytest.raises(BudgetExceeded):
        client.request("GET", "http://127.0.0.1:5001/about")


# ---- redirect validation --------------------------------------------------

def test_redirect_to_offsite_is_not_followed(
        monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client()
    calls: list[str] = []

    def fake_perform(method, url):
        calls.append(url)
        if len(calls) == 1:
            return make_response(302, {"Location": "http://evil.example.com/x"})
        return make_response(200, text="should never be fetched")

    monkeypatch.setattr(client, "_perform", fake_perform)
    response = client.request("GET", "http://127.0.0.1:5001/start")
    assert response.status_code == 302          # original 3xx returned
    assert calls == ["http://127.0.0.1:5001/start"]
    assert client.blocked_redirects == ["http://evil.example.com/x"]


def test_same_origin_redirect_is_followed(
        monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client()
    calls: list[str] = []

    def fake_perform(method, url):
        calls.append(url)
        if len(calls) == 1:
            return make_response(302, {"Location": "/about"})
        return make_response(200, text="about page")

    monkeypatch.setattr(client, "_perform", fake_perform)
    response = client.request("GET", "http://127.0.0.1:5001/start")
    assert response.status_code == 200
    assert calls == ["http://127.0.0.1:5001/start", "http://127.0.0.1:5001/about"]
    assert client.requests_sent == 2
