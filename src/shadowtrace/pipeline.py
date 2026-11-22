"""Orchestrate the full ShadowTrace scan pipeline.

Stages (see docs/architecture.md):
policy check -> crawl -> collect JS -> extract -> version variations ->
spec discovery/parse -> baseline learning -> verification ->
documentation comparison -> deduplication -> scoring -> metrics -> reports.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from . import baseline as baseline_mod
from . import crawler, doc_comparator, deduplicator, extractor, js_collector
from . import metrics as metrics_mod
from . import reporter, scorer, swagger_discovery, verifier, versioner
from .config import ScanConfig
from .http_client import SafeHttpClient
from .models import Finding, ScanMetrics, VerifiedResult
from .openapi_parser import parse_spec_text

log = logging.getLogger("shadowtrace.pipeline")


def _to_finding(result: VerifiedResult) -> Finding:
    """Convert a verification result into a reportable Finding."""
    candidate = result.candidate
    return Finding(
        path=candidate.path,
        sources=["js"] if candidate.origin_urls else ["guess"],
        variations=list(candidate.variations),
        method=candidate.method,
        http_status=result.http_status,
        verdict=result.verdict,
        reason=result.reason,
        similarity=result.similarity,
        evidence={
            "url": candidate.url,
            "http_status": result.http_status,
            "content_type": result.content_type,
            "bytes_count": result.bytes_count,
            "similarity": result.similarity,
            "excerpt": result.body_excerpt,
        },
    )


def run_scan(
    config: ScanConfig,
    progress=print,
) -> tuple[ScanMetrics, list[Finding], list[Finding]]:
    """Run a complete scan. Returns (metrics, findings, rejected)."""
    started = datetime.now(timezone.utc)
    t0 = time.monotonic()

    progress("[1/9] policy check ...")
    client = SafeHttpClient(config)  # PolicyError raised before any request
    for note in client.policy_notes:
        progress(f"      -> {note}")

    progress("[2/9] crawling pages ...")
    pages = crawler.crawl(client, config)
    progress(f"      {len(pages)} page(s) crawled")

    progress("[3/9] collecting JavaScript ...")
    js_sources = js_collector.collect_js(client, pages, config)
    progress(f"      {len(js_sources)} JS file(s) collected")

    progress("[4/9] extracting API-like paths ...")
    endpoints = extractor.extract_from_sources(js_sources)
    progress(f"      {len(endpoints)} unique path(s) extracted")

    progress("[5/9] generating version variations ...")
    candidates, collapsed = versioner.generate(endpoints, config)
    progress(f"      {len(candidates)} candidate(s) (versions: "
             f"{', '.join(config.versions)}, {collapsed} duplicates merged)")

    progress("[6/9] discovering OpenAPI/Swagger spec ...")
    spec = None
    discovered = swagger_discovery.discover(client, config)
    if discovered is not None:
        spec_url, spec_text = discovered
        spec = parse_spec_text(spec_text, spec_url)
    progress(f"      {spec.source_url if spec else 'no public spec found'}")

    if config.verify:
        progress("[7/9] learning not-found baseline ...")
        base_profile = baseline_mod.learn_baseline(client, config)
        suffix = " (catch-all decoy detected!)" if base_profile.catch_all_suspect else ""
        progress(f"      {len(base_profile.groups)} baseline response group(s){suffix}")

        progress("[8/9] verifying candidates (read-only GET) ...")
        results = verifier.verify(client, candidates, base_profile, config)
        progress(f"      verification done ({client.requests_sent} requests sent)")
    else:
        progress("[7/9] passive profile: skipping baseline probes and "
                 "candidate verification ...")
        base_profile = baseline_mod.BaselineProfile()
        results = [
            VerifiedResult(
                candidate=candidate, verdict="uncertain",
                reason="passive scan type: candidate not verified "
                       "(no verification requests were sent)",
            )
            for candidate in candidates
        ]
        progress(f"      {len(results)} unverified candidate(s) "
                 f"({client.requests_sent} requests sent so far)")

    findings_all = [_to_finding(r) for r in results]
    findings_all = doc_comparator.label_findings(findings_all, spec)
    unique, removed = deduplicator.dedup(findings_all)
    unique = [scorer.score(f) for f in unique]
    total_duplicates_removed = collapsed + removed

    kept = [f for f in unique if f.verdict in ("exists", "uncertain")]
    rejected = [f for f in unique if f.verdict not in ("exists", "uncertain")]

    ground_truth = None
    if config.ground_truth_path:
        ground_truth = metrics_mod.load_ground_truth(config.ground_truth_path)
        progress("[9/9] scoring, metrics & reports (with ground truth) ...")
    else:
        progress("[9/9] scoring, metrics & reports ...")

    metrics = metrics_mod.compute(
        kept,
        requests_sent=client.requests_sent,
        duration_s=time.monotonic() - t0,
        pages_crawled=len(pages),
        js_files_collected=len(js_sources),
        duplicates_removed=total_duplicates_removed,
        spec_url=spec.source_url if spec else "",
        ground_truth=ground_truth,
    )
    metrics.candidates_tested = len(results)
    metrics.endpoints_found = sum(1 for f in kept if f.verdict == "exists")
    metrics.not_found_count = sum(1 for f in rejected if f.verdict == "not_found")

    json_path, md_path = reporter.write_reports(
        config, metrics, kept, rejected, base_profile, started,
        policy_notes=client.policy_notes,
    )
    reporter.print_console_summary(metrics, kept, rejected, json_path, md_path)
    return metrics, kept, rejected
