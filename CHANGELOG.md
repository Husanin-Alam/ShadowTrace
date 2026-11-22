# Changelog

All notable changes to ShadowTrace are recorded here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- `present.sh` — a screen-recording-optimized presentation script with
  narrated steps (spec vs. reality, the 200-decoy trap, the v1 data-leak
  spotlight, live scan, report walk-through, test suite).
- Test app: a v0 endpoint, a leftover `/api/v1/debug/config` endpoint, and a
  realistic data-leak story (hidden v1 user objects expose `role`, which the
  documented v2 API strips); ground truth extended to 8 endpoints.

### Verified
- 72/72 tests pass; presentation rehearsal: 8/8 endpoints (100% detection,
  0 false positives), app starts/stops automatically.

## [1.1.0] - 2026-11-22

### Added — real-world coverage improvements
- **Extractor v2**: endpoints are now collected from three more places that
  real websites use, all still fully static and read-only:
  - **inline `<script>` blocks** inside HTML pages,
  - **HTML attributes** (form `action`, `href`, `data-url`, ...),
  - **absolute URLs** in JS strings — same-origin ones are kept
    (off-site API hosts stay out of scope).
- **Multi-source evidence**: endpoints carry combined sources (e.g.
  `html+js`), propagated through candidates into findings and reports.
- Test app: two new shadow endpoints referenced only via an inline script
  (`/api/v1/feedback`) and a form action (`/api/v1/contact`); ground truth
  extended to 6 endpoints.

### Changed
- Scorer: the "+20 primary evidence" rule now covers JavaScript *and* HTML
  sources ("found in public client-side code").
- `extractor.extract_all(js_sources, pages)` is the pipeline entry point;
  `Candidate` carries a `sources` tuple.

### Verified
- 72/72 tests pass; live full scan: 6/6 ground-truth endpoints found
  (100% detection, 0 false positives), including both HTML-sourced endpoints.

## [1.0.0] - 2026-11-22

### Added — complete implementation (all 14 proposal features)

- **CLI** (`shadowtrace`): target + full scan configuration, safety gates
  (`--local`, `--i-am-authorized`), exit codes, ethics notice (`cli.py`).
- **Centralized safe HTTP client** (`http_client.py`): same-origin scope,
  GET/HEAD/OPTIONS allow-list, timeouts, politeness delay, scan-wide request
  budget, redirect destination validation, and SSRF protection (external
  targets must resolve to public IPs — private/loopback/reserved refused
  before any request).
- **Discovery**: same-origin crawler (`crawler.py`), JS collector
  (`js_collector.py`), regex endpoint extractor with `const BASE_URL`
  constant resolution (`extractor.py`), limited configurable version
  generator (`versioner.py`), Swagger spec discovery (`swagger_discovery.py`),
  prance-based OpenAPI/Swagger parser for JSON + YAML with zero remote `$ref`
  fetching (`openapi_parser.py`).
- **Analysis**: not-found baseline learning with catch-all decoy detection
  (`baseline.py`), safe read-only verifier (`verifier.py`), documentation
  comparator with template-path matching (`doc_comparator.py`), deduplicator
  (`deduplicator.py`), explainable confidence scorer (`scorer.py`).
- **Output**: JSON + Markdown + console reports (`reporter.py`) and full
  evaluation metrics (`metrics.py`): detection rate, false positives,
  duplicates removed, request count, scan duration.
- **Controlled Flask test application** (`test_app/`): documented v2 API with
  public `/openapi.json`, hidden v1 shadow endpoints, catch-all 200 decoy,
  custom 404 page, realistic JS bundle, ground-truth file.
- **Test suite**: 61 passing tests — unit tests per module plus end-to-end
  integration scans against the live test app (100% detection, 0 false
  positives, reproducible results, safety-gate checks).
- Packaging (`pyproject.toml`, `pytest.ini`), pinned `requirements*.txt`,
  full beginner-friendly README.

### Notes
- prance pinned at `26.7.19.0`; its validation backends are intentionally not
  bundled — specs are parsed (JSON/YAML) without ever resolving `$ref`s.

## [0.1.0] - 2026-11-22

### Added
- Project planning documents:
  - `docs/requirements.md` — 18 functional requirements, 10 non-functional
    requirements, approved design decisions (pinned prance with no remote
    `$ref` fetching; static crawling only; limited configurable version
    variations; `--i-am-authorized` / `--local` safety gates; redirect
    validation; private/reserved address protection).
  - `docs/architecture.md` — modular pipeline architecture, centralized safe
    HTTP client design, shared data models, key algorithms, team
    parallelization plan.
  - `docs/milestones.md` — M0–M8 milestone roadmap mapped to the proposal's
    6-month timeline.
  - `docs/testing_strategy.md` — unit/integration testing approach and
    evaluation metrics (detection rate, false positives, duplicates, request
    count, scan time).
- `README.md` — project introduction, safety notice, and documentation index.
- `.gitignore` — Python, virtualenv, IDE, and generated-report exclusions.

