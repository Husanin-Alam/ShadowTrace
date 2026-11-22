"""End-to-end integration test: full CLI scan against the live Flask test app."""

from __future__ import annotations

import json
from pathlib import Path

from shadowtrace import cli

GT = str(Path(__file__).parent.parent.parent / "test_app" / "ground_truth.json")

EXPECTED_ENDPOINTS = {
    "/api/v2/users",
    "/api/v2/status",
    "/api/v1/users",
    "/api/v1/admin/backup",
    "/api/v1/feedback",
    "/api/v1/contact",
    "/api/v1/debug/config",
    "/api/v0/status",
}


def run_scan(live_app: str, tmp_path: Path) -> int:
    return cli.main([
        live_app, "--local", "--delay", "0", "--timeout", "5",
        "--versions", "v1,v2",
        "--output-dir", str(tmp_path),
        "--ground-truth", GT,
    ])


def test_full_scan_finds_hidden_endpoints(live_app: str, tmp_path: Path) -> None:
    assert run_scan(live_app, tmp_path) == 0

    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))

    # --- evaluation metrics against ground truth (FR13) ---
    metrics = report["metrics"]
    assert metrics["detection_rate"] == 1.0
    assert metrics["false_positives"] == 0
    assert metrics["missed_endpoints"] == []
    assert metrics["requests_sent"] <= 500
    assert metrics["duration_s"] > 0

    # --- every ground-truth endpoint confirmed to exist (FR7/FR8) ---
    confirmed = {f["path"] for f in report["findings"] if f["verdict"] == "exists"}
    assert EXPECTED_ENDPOINTS <= confirmed

    # --- the catch-all decoy must be rejected with a reason (FR8) ---
    assert "/api/v3/secret" not in confirmed
    rejected = {f["path"]: f for f in report["rejected_candidates"]}
    assert "/api/v3/secret" in rejected
    assert "baseline" in rejected["/api/v3/secret"]["reason"]
    assert "/api/v1/status" in rejected          # decoy 200 for unknown v1 path

    # --- the relative concat path /v1/users 404s and is rejected ---
    assert "/v1/users" in rejected

    # --- documentation comparison (FR9) ---
    by_path = {f["path"]: f for f in report["findings"]}
    assert by_path["/api/v2/users"]["documented"] == "yes"
    assert by_path["/api/v1/admin/backup"]["documented"] == "no"
    assert report["spec"]["found"] is True

    # --- shadow endpoints score High with explainable reasons (FR11) ---
    backup = by_path["/api/v1/admin/backup"]
    assert backup["confidence"] >= 70
    assert backup["confidence_band"] == "High"
    assert any("NOT present in the specification" in r
               for r in backup["reasons"])
    assert any("verified to exist" in r for r in backup["reasons"])

    # --- endpoints referenced by inline scripts / form actions are found
    #     too, and carry "html" among their evidence sources ---
    assert "html" in by_path["/api/v1/feedback"]["sources"]
    assert "html" in by_path["/api/v1/contact"]["sources"]
    assert by_path["/api/v1/feedback"]["documented"] == "no"

    # --- deduplication did real work (FR10): /api/v1/users and
    #     /api/v2/users each arrived via original + variation ---
    assert metrics["duplicates_removed"] >= 1
    v1_users = by_path["/api/v1/users"]
    assert len(v1_users["variations"]) >= 2
    assert len(v1_users["sources"]) >= 1

    # --- human-readable report exists and carries the disclaimer (FR12) ---
    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "ShadowTrace Scan Report" in markdown
    assert "CANDIDATES for manual review" in markdown
    assert "/api/v1/admin/backup" in markdown
    assert "Rejected candidates" in markdown


def test_scan_is_reproducible(live_app: str, tmp_path: Path) -> None:
    first, second = tmp_path / "one", tmp_path / "two"
    assert run_scan(live_app, first) == 0
    assert run_scan(live_app, second) == 0
    r1 = json.loads((first / "report.json").read_text(encoding="utf-8"))
    r2 = json.loads((second / "report.json").read_text(encoding="utf-8"))
    confirmed1 = {f["path"] for f in r1["findings"] if f["verdict"] == "exists"}
    confirmed2 = {f["path"] for f in r2["findings"] if f["verdict"] == "exists"}
    assert confirmed1 == confirmed2 == EXPECTED_ENDPOINTS


def test_cli_requires_local_flag_for_localhost(tmp_path: Path,
                                               capsys) -> None:
    rc = cli.main(["http://127.0.0.1:9", "--output-dir", str(tmp_path)])
    assert rc == 2
    assert "--i-am-authorized" in capsys.readouterr().err


def test_passive_scan_sends_no_verification_requests(
        live_app: str, tmp_path: Path) -> None:
    """The passive profile extracts and compares, but never probes candidates."""
    rc = cli.main([
        live_app, "--local", "--delay", "0", "-s", "passive",
        "--output-dir", str(tmp_path),
    ])
    assert rc == 0
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))

    # only crawl + JS + spec requests happen — no baseline probes, no
    # candidate verification (far fewer than the ~25 of a full scan)
    assert report["metrics"]["requests_sent"] < 12
    assert report["metrics"]["uncertain_count"] == \
        report["metrics"]["candidates_tested"]
    assert all(f["verdict"] == "uncertain" for f in report["findings"])
    assert any("not verified" in f["reason"] for f in report["findings"])
    # discovery still worked: hidden v1 paths were extracted and compared
    paths = {f["path"] for f in report["findings"]}
    assert "/api/v1/admin/backup" in paths
    by_path = {f["path"]: f for f in report["findings"]}
    assert by_path["/api/v1/admin/backup"]["documented"] == "no"
    assert by_path["/api/v2/users"]["documented"] == "yes"


def test_quick_scan_profile(live_app: str, tmp_path: Path) -> None:
    rc = cli.main([
        live_app, "--local", "--delay", "0", "-s", "quick",
        "--output-dir", str(tmp_path),
    ])
    assert rc == 0
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["scan"]["config"]["versions"] == ["v1"]
    # quick scan still verifies: hidden v1 endpoint confirmed
    confirmed = {f["path"] for f in report["findings"] if f["verdict"] == "exists"}
    assert "/api/v1/users" in confirmed
