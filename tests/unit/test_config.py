"""Unit tests for configuration validation (config.py)."""

from __future__ import annotations

import argparse

import pytest

from shadowtrace.config import (
    ConfigError,
    ScanConfig,
    build_config,
    normalize_target,
    parse_versions,
)


def test_normalize_target_strips_trailing_slash() -> None:
    assert normalize_target("http://127.0.0.1:5001/") == "http://127.0.0.1:5001"


def test_normalize_target_rejects_missing_scheme() -> None:
    with pytest.raises(ConfigError):
        normalize_target("127.0.0.1:5001")


def test_normalize_target_rejects_ftp() -> None:
    with pytest.raises(ConfigError):
        normalize_target("ftp://example.com")


def test_parse_versions_default() -> None:
    assert parse_versions("v1,v2") == ["v1", "v2"]


def test_parse_versions_dedupes_and_lowercases() -> None:
    assert parse_versions("v1, V1, v2") == ["v1", "v2"]


def test_parse_versions_rejects_garbage() -> None:
    with pytest.raises(ConfigError):
        parse_versions("v1,admin")


def test_parse_versions_rejects_empty() -> None:
    with pytest.raises(ConfigError):
        parse_versions(",")


def test_parse_versions_enforces_cap() -> None:
    with pytest.raises(ConfigError):
        parse_versions("v1,v2,v3,v4,v5,v6")


def test_build_config_from_args() -> None:
    args = argparse.Namespace(
        target="http://127.0.0.1:5001/",
        depth=3, delay=0.1, timeout=5.0, max_requests=100,
        output_dir="out", versions="v2,v3", scan=None,
        local=True, i_am_authorized=False, ground_truth="gt.json",
    )
    config = build_config(args)
    assert isinstance(config, ScanConfig)
    assert config.target == "http://127.0.0.1:5001"
    assert config.versions == ["v2", "v3"]
    assert config.local_mode is True
    assert config.ground_truth_path == "gt.json"


# ---- scan profiles (nmap-style) -------------------------------------------

def _args(**overrides) -> argparse.Namespace:
    base = dict(
        target="http://127.0.0.1:5001", depth=2, delay=0.5, timeout=10.0,
        max_requests=500, output_dir="reports", versions="v1,v2",
        baseline_probes=5, scan=None, local=True, i_am_authorized=False,
        ground_truth="",
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def test_default_profile_is_full_and_verifies() -> None:
    config = build_config(_args())
    assert config.scan_profile == "full"
    assert config.verify is True
    assert config.depth == 2
    assert config.versions == ["v1", "v2"]
    assert config.baseline_probes == 5


def test_quick_profile_settings() -> None:
    config = build_config(_args(scan="quick"))
    assert config.scan_profile == "quick"
    assert config.depth == 1
    assert config.versions == ["v1"]
    assert config.baseline_probes == 3
    assert config.verify is True


def test_deep_profile_settings() -> None:
    config = build_config(_args(scan="deep"))
    assert config.depth == 3
    assert config.versions == ["v1", "v2", "v3"]
    assert config.baseline_probes == 8
    assert config.verify is True


def test_passive_profile_disables_verification() -> None:
    config = build_config(_args(scan="passive"))
    assert config.verify is False
    assert config.baseline_probes == 0


def test_explicit_flags_override_profile() -> None:
    config = build_config(_args(scan="quick", depth=3, versions="v2,v3"))
    assert config.depth == 3                # user flag wins over profile
    assert config.versions == ["v2", "v3"]


def test_unknown_profile_rejected() -> None:
    with pytest.raises(ConfigError, match="unknown scan type"):
        build_config(_args(scan="aggressive"))
