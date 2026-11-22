"""Write JSON and human-readable (Markdown + console) scan reports (FR12)."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import ScanConfig
from .models import BaselineProfile, Finding, ScanMetrics

log = logging.getLogger("shadowtrace.reporter")

DISCLAIMER = (
    "ShadowTrace findings are CANDIDATES for manual review. Confidence scores "
    "indicate review priority only and are NOT vulnerability ratings. Verify "
    "every finding manually before acting on it."
)


def _finding_dict(finding: Finding) -> dict:
    data = asdict(finding)
    return data


def write_reports(
    config: ScanConfig,
    metrics: ScanMetrics,
    findings: list[Finding],
    rejected: list[Finding],
    profile: BaselineProfile,
    started_at: datetime,
    policy_notes: list[str] | None = None,
) -> tuple[Path, Path]:
    """Write ``report.json`` and ``report.md`` into ``config.output_dir``."""
    out_dir = Path(config.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    report = {
        "tool": {"name": "ShadowTrace", "version": __version__},
        "scan": {
            "target": config.target,
            "started_at": started_at.astimezone(timezone.utc).isoformat(),
            "mode": "local" if config.local_mode else "external",
            "authorized": config.i_am_authorized,
            "config": {
                "depth": config.depth,
                "delay": config.delay,
                "timeout": config.timeout,
                "max_requests": config.max_requests,
                "versions": config.versions,
                "baseline_probes": config.baseline_probes,
            },
        },
        "policy_notes": policy_notes or [],
        "spec": {"found": bool(metrics.spec_url), "url": metrics.spec_url},
        "baseline": {
            "probes": profile.probe_paths,
            "groups": [
                {"status": g.status, "content_type": g.content_type,
                 "sample_count": len(g.bodies), "avg_length": round(g.avg_len, 1)}
                for g in profile.groups
            ],
            "catch_all_suspect": profile.catch_all_suspect,
        },
        "metrics": asdict(metrics),
        "findings": [_finding_dict(f) for f in findings],
        "rejected_candidates": [_finding_dict(f) for f in rejected],
        "disclaimer": DISCLAIMER,
    }

    json_path = out_dir / "report.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_path = out_dir / "report.md"
    md_path.write_text(_render_markdown(config, metrics, findings, rejected,
                                        profile, started_at),
                       encoding="utf-8")
    log.info("reports written: %s, %s", json_path, md_path)
    return json_path, md_path


def _render_markdown(
    config: ScanConfig,
    metrics: ScanMetrics,
    findings: list[Finding],
    rejected: list[Finding],
    profile: BaselineProfile,
    started_at: datetime,
) -> str:
    lines: list[str] = []
    lines.append("# ShadowTrace Scan Report")
    lines.append("")
    lines.append(f"- **Target:** {config.target}")
    lines.append(f"- **Started (UTC):** {started_at.astimezone(timezone.utc).isoformat()}")
    lines.append(f"- **Mode:** {'local testing' if config.local_mode else 'external (authorized)'}")
    lines.append(f"- **Spec found:** {metrics.spec_url or 'no'}")
    lines.append(f"- **Catch-all decoy suspected:** "
                 f"{'yes' if profile.catch_all_suspect else 'no'}")
    lines.append("")
    lines.append(f"> ⚠️ {DISCLAIMER}")
    lines.append("")

    lines.append("## Metrics")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|---|---|")
    lines.append(f"| Requests sent | {metrics.requests_sent} |")
    lines.append(f"| Scan duration (s) | {metrics.duration_s} |")
    lines.append(f"| Pages crawled | {metrics.pages_crawled} |")
    lines.append(f"| JS files collected | {metrics.js_files_collected} |")
    lines.append(f"| Candidates tested | {metrics.candidates_tested} |")
    lines.append(f"| Endpoints found | {metrics.endpoints_found} |")
    lines.append(f"| Uncertain | {metrics.uncertain_count} |")
    lines.append(f"| Rejected (not found) | {metrics.not_found_count} |")
    lines.append(f"| Duplicates removed | {metrics.duplicates_removed} |")
    if metrics.detection_rate is not None:
        lines.append(f"| Detection rate (ground truth) | "
                     f"{metrics.detection_rate * 100:.1f}% |")
        lines.append(f"| False positives | {metrics.false_positives} "
                     f"(rate {metrics.false_positive_rate * 100:.1f}%) |")
        if metrics.missed_endpoints:
            lines.append(f"| Missed endpoints | "
                         f"{', '.join(metrics.missed_endpoints)} |")
    lines.append("")

    lines.append("## Findings (candidates for manual review)")
    lines.append("")
    if not findings:
        lines.append("_No findings._")
        lines.append("")
    for index, finding in enumerate(
            sorted(findings, key=lambda f: f.confidence, reverse=True), 1):
        lines.append(
            f"### {index}. `{finding.path}` — confidence "
            f"**{finding.confidence}/100 ({finding.confidence_band})**"
        )
        lines.append("")
        lines.append(f"- **Verdict:** {finding.verdict} — {finding.reason}")
        lines.append(f"- **Documented:** {finding.documented}")
        lines.append(f"- **Sources:** {', '.join(finding.sources) or 'n/a'}")
        lines.append(f"- **Variations:** {', '.join(finding.variations) or 'n/a'}")
        if finding.evidence:
            ev = finding.evidence
            lines.append(f"- **Evidence:** HTTP {ev.get('http_status')}, "
                         f"{ev.get('content_type') or 'unknown content type'}, "
                         f"{ev.get('bytes_count', 0)} bytes, "
                         f"baseline similarity {ev.get('similarity')}")
        lines.append("- **Score reasons:**")
        for reason in finding.reasons:
            lines.append(f"  - {reason}")
        lines.append("")

    lines.append("## Rejected candidates (with reasons)")
    lines.append("")
    if not rejected:
        lines.append("_None._")
    else:
        lines.append("| Candidate | Verdict | Reason |")
        lines.append("|---|---|---|")
        for finding in rejected:
            reason = finding.reason.replace("|", "\\|")
            lines.append(f"| `{finding.path}` | {finding.verdict} | {reason} |")
    lines.append("")
    return "\n".join(lines)


def print_console_summary(metrics: ScanMetrics, findings: list[Finding],
                          rejected: list[Finding], json_path: Path,
                          md_path: Path) -> None:
    """Print a compact human-readable summary to the terminal."""
    print("\n=== ShadowTrace summary ===")
    print(f"  endpoints found : {metrics.endpoints_found}")
    print(f"  uncertain       : {metrics.uncertain_count}")
    print(f"  rejected        : {metrics.not_found_count}")
    print(f"  duplicates cut  : {metrics.duplicates_removed}")
    print(f"  requests sent   : {metrics.requests_sent}")
    print(f"  scan duration   : {metrics.duration_s}s")
    if metrics.detection_rate is not None:
        print(f"  detection rate  : {metrics.detection_rate * 100:.1f}%"
              f" (FP: {metrics.false_positives})")

    confirmed = sorted(
        (f for f in findings if f.verdict == "exists"),
        key=lambda f: f.confidence, reverse=True,
    )
    if confirmed:
        print("\n  confirmed findings (path — confidence — documented):")
        for finding in confirmed:
            print(f"    {finding.path:<44} {finding.confidence:>3}/100 "
                  f"{finding.confidence_band:<6} doc:{finding.documented}")
    else:
        print("\n  no confirmed findings.")
    print(f"\n  reports: {json_path} , {md_path}")
    print(f"\n  note: {DISCLAIMER}")
