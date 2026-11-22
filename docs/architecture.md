# ShadowTrace — Software Architecture

**Version:** 1.1 (Finalized — supervisor review incorporated)
**Date:** 2026-11-22

**Changes in v1.1:** prance pinned with remote `$ref` fetching disabled;
configurable limited version set (default v1↔v2); centralized HTTP client
extended with redirect validation, private/reserved address protection, and an
explicit local testing mode.

---

## 1. Overview

ShadowTrace is designed as a **pipeline** (an assembly line). Each module does
exactly one job, receives plain Python data objects from the previous stage,
and passes its results to the next. There is no database and no background
service — a scan is a single linear run from target URL to report.

```
Target URL
   │
   ▼
┌─────────────────────────────────────────────┐
│ 1. CLI + Config + Policy Check              │  reads arguments, builds ScanConfig,
└─────────────────────┬───────────────────────┘  --i-am-authorized / --local gate
                      ▼
┌─────────────────────────────────────────────┐
│ 2. Crawler                                  │  same-origin pages up to depth N
└─────────────────────┬───────────────────────┘
                      ▼
        ┌─────────────────────────┐
        │ 3. JS Collector         │  fetches <script src> files within scope
        └───────────┬─────────────┘
                    ▼
        ┌─────────────────────────┐
        │ 4. Endpoint Extractor   │  regex patterns → raw endpoints
        └───────────┬─────────────┘
                    ▼
        ┌─────────────────────────┐     ┌──────────────────────────────┐
        │ 5. Version Generator    │     │ 6. Swagger Discovery         │
        │  (configurable, limited)│     │    (common spec URLs)        │
        └───────────┬─────────────┘     └──────────────┬───────────────┘
                    ▼                                  ▼
                    │                    ┌──────────────────────────────┐
                    │                    │ 7. OpenAPI Parser (prance,   │
                    │                    │    pinned, no remote $ref)   │
                    │                    └──────────────┬───────────────┘
                    │                                   │
                    └──────────────► CANDIDATE POOL ◄───┘
                                      │
                                      ▼
                    ┌─────────────────────────────────────┐
                    │ 8. Baseline Learner                 │  random 404 paths
                    │    (not-found fingerprint)          │  → BaselineProfile
                    └─────────────────┬───────────────────┘
                                      ▼
                    ┌─────────────────────────────────────┐
                    │ 9. Verifier (GET/HEAD/OPTIONS only) │
                    └─────────────────┬───────────────────┘
                                      ▼
                    ┌─────────────────────────────────────┐
                    │ 10. Documentation Comparator        │
                    └─────────────────┬───────────────────┘
                                      ▼
                    ┌─────────────────────────────────────┐
                    │ 11. Deduplicator                    │
                    └─────────────────┬───────────────────┘
                                      ▼
                    ┌─────────────────────────────────────┐
                    │ 12. Confidence Scorer               │
                    └─────────────────┬───────────────────┘
                                      ▼
                    ┌─────────────────────────────────────┐
                    │ 13. Reporter (JSON + Markdown)      │
                    │ 14. Metrics                         │
                    └─────────────────────────────────────┘
```

## 2. Design Principles

1. **One module, one job.** Every pipeline stage is an independent file that
   can be developed, tested, and replaced on its own — and assigned to a
   different team member (three members, separate modules, minimal overlap).
2. **Plain data between stages.** Modules communicate through small shared
   dataclasses (see §4), not through hidden global state. This makes each
   stage easy to unit-test: build input objects, call the function, check the
   output objects.
3. **All HTTP goes through one door.** Every network request is made by
   `http_client.py`. It alone enforces scope (same origin), the method
   allow-list (GET/HEAD/OPTIONS), request delay, timeouts, **redirect
   destination validation**, and the **address policy** (SSRF guard / local
   mode). No other module can send a request, so no module can bypass safety.
4. **Safe by default, explicit to override.** Localhost targets require the
   explicit `--local` flag; any external target additionally requires
   `--i-am-authorized`. Both are printed in the scan header.
5. **Every decision has a reason.** Rejected and uncertain candidates stay in
   the report with an explanation (NFR3), so the report itself is evidence.

## 3. Module Responsibilities

| Module | Responsibility | Input → Output |
|---|---|---|
| `cli.py` | Parse arguments, run the policy check, print banner/scope, run the pipeline, exit codes. | argv → ScanConfig |
| `config.py` | `ScanConfig` defaults and CLI overrides (incl. `--versions`, `--local`). | — |
| `models.py` | Shared dataclasses (§4). No logic. | — |
| `http_client.py` | The single gateway for all HTTP (§5.0). | URL → Response |
| `crawler.py` | BFS crawl of same-origin pages up to configured depth; extracts page HTML and links. | start URL → pages |
| `js_collector.py` | Find `<script src=…>` tags, resolve relative URLs, fetch JS within scope. | pages → JS sources |
| `extractor.py` | Regex-based extraction of API-like paths from JS text (§5.1). | JS text → Endpoints |
| `versioner.py` | Produce the **configured, limited** version swaps (default v1↔v2, §5.4). Duplicate (method, path) candidates are merged here and counted for the duplicates metric. | Endpoints → (Candidates, merged_count) |
| `swagger_discovery.py` | Probe a fixed list of common spec locations; download the first hit. | base URL → spec file |
| `openapi_parser.py` | Wrap **pinned prance**; parse JSON/YAML specs with **remote `$ref` fetching disabled**; return documented paths. | spec file → spec paths |
| `baseline.py` | Request K random non-existent paths; build BaselineProfile (§5.2). | target → BaselineProfile |
| `verifier.py` | Send safe requests for each candidate; classify vs baseline (§5.2). | candidates + baseline → verified results |
| `doc_comparator.py` | Match findings to spec paths (exact + normalized); label documented/undocumented. | findings + spec paths → labeled findings |
| `deduplicator.py` | Normalize and merge equivalents; keep best evidence. | findings → unique findings |
| `scorer.py` | Weighted rule-based score + reasons list (§5.3). | findings → scored findings |
| `reporter.py` | Write `report.json` + `report.md`; console summary table. | findings, metrics → files |
| `metrics.py` | Compute detection rate, FP count/rate, duplicates, request count, scan time. | findings + counters → metrics dict |

### 5.0 The Centralized HTTP Client (`http_client.py`)

This module is the security heart of the tool. Every rule below is enforced
**in one place**, before any request leaves the machine:

1. **Method allow-list.** Only GET, HEAD, OPTIONS can be sent. Hard-coded.
2. **Same-origin scope.** Request URLs must match the target's scheme + host
   + port. Anything else is refused and logged.
3. **Timeout & rate limit.** Per-request timeout (default 10 s) and a fixed
   delay between requests (default 0.5 s); plus a scan-wide request budget.
4. **Redirect destination validation.** Redirects are resolved step by step;
   each new location is re-checked against rules 2 and 5 **before** it is
   followed. An off-scope or disallowed redirect is not followed; the event is
   recorded in the scan log with the reason.
5. **Address policy (SSRF guard).** Before the first request to any host, the
   hostname is resolved and every resulting IP is checked with Python's
   standard `ipaddress` module:
   - **External scan** (`--i-am-authorized`): refuse private, loopback,
     link-local, multicast, and reserved ranges (e.g. `10.0.0.0/8`,
     `172.16.0.0/12`, `192.168.0.0/16`, `127.0.0.0/8`, `169.254.0.0/16`,
     `0.0.0.0/8`, `::1`, `fc00::/7`, …). This stops the tool being tricked
     into touching internal infrastructure.
   - **Local mode** (`--local`, no authorization flag needed): only
     localhost / `127.0.0.1` / `::1` targets are permitted — for our own
     Flask test app.

## 4. Data Models (shared dataclasses)

```python
ScanConfig        # target, depth, delay, timeout, max_requests, output_dir,
                  # versions (e.g. ["v1", "v2"]), local_mode, i_am_authorized,
                  # similarity thresholds …

Endpoint          # path, source ("js" | "html" | "guess"), origin_url
Candidate         # endpoint, method, variation ("original" | "v2" …), url
BaselineProfile   # status_codes, content_types, sample_bodies,
                  # body_length_range, similarity_threshold

VerifiedResult    # candidate, http_status, content_type, body_excerpt,
                  # bytes, baseline_similarity, verdict
                  # ("exists" | "not_found" | "uncertain"), reason

Finding           # path, sources[], variation, verification verdict + reason,
                  # documented ("yes" | "no" | "unknown"), evidence{},
                  # confidence (0–100), reasons[]

ScanMetrics       # requests_sent, duration_s, candidates_tested,
                  # endpoints_found, duplicates_removed, uncertain_count
```

## 5. Key Algorithms

### 5.1 Extraction patterns (`extractor.py`)

Regex families applied to JS text (each match records which pattern fired, as
evidence):

- Absolute paths: `"/api/…"`, `'/v1/…'`
- fetch/axios/ajax calls: `fetch("…")`, `axios.get('…')`, `$.ajax({url: …})`
- Template literals: `` `/api/users/${id}` `` → base path `/api/users`
- Base-URL concatenation: `BASE_URL + "/users"` → joined path

Noise filtering: skip static assets (`.css`, `.png`, `.jpg`, `.svg`, `.woff…`),
skip `javascript:void`, skip pure hostnames.

### 5.2 Baseline learning and verification

Similarity between a response and the baseline:

```
score = 0.4 · status_match
      + 0.2 · content_type_match
      + 0.3 · body_similarity        (token overlap, e.g. difflib ratio)
      + 0.1 · length_ratio_closeness
```

Verdicts (thresholds configurable, defaults from requirements §7):

- similarity ≥ 0.90 → `not_found` (reject; still listed in report with reason)
- 0.75 – 0.90 → `uncertain`
- below 0.75 → `exists` (with status-code sanity check: 2xx/3xx/401/403 count
  as interesting; 404 with low similarity → `uncertain`, because custom 404s
  vary)

Decoys in the test app (catch-all 200 pages) are caught because their bodies
are length-stable across random paths — the *random-path variance test* is
part of baseline learning.

### 5.3 Confidence scoring (`scorer.py`)

Transparent weighted sum; every fired rule is appended to `reasons`:

| Signal | Points |
|---|---|
| Verified `exists` | +40 |
| Found in JS (primary evidence) | +20 |
| Found in spec (documented) | +10 |
| Undocumented (shadow candidate) | +15 |
| Multiple independent sources | +10 |
| Verdict `uncertain` | −20 |
| High similarity to baseline | −30 |

Bands: ≥70 High, 40–69 Medium, <40 Low. The formula and table ship in the
report so a reviewer can recompute any score by hand (NFR3).

### 5.4 Version generation (`versioner.py`)

- Input: extracted path + configured version list (default `["v1", "v2"]`).
- If the path contains a version segment (`/vN/`), produce one candidate per
  **other** configured version, both directions; always keep the original.
- Hard cap on the configured list (small range only); empty/non-versioned
  paths pass through unchanged.
- **No** wordlists, **no** prefix fuzzing, **no** brute force — by design and
  by requirement (D3).

### 5.5 OpenAPI parsing (`openapi_parser.py`)

- Uses **prance, pinned** (`prance==26.7.19.0`, decision D1) — specifically
  prance's own `prance.util.formats.parse_spec` loader, which transparently
  handles **JSON and YAML** and raises a clean `ParseError` on malformed
  documents.
- prance's *validation* backends are intentionally **not** installed:
  validation is not required to read the `paths` section, and skipping it
  guarantees that **no `$ref` — local or remote — is ever resolved or
  fetched** (supervisor requirement).
- We do light structural checks ourselves (is it a mapping? does it have
  `paths`?) and extract `(method, path)` pairs. Both OpenAPI 3.x
  (`openapi:`) and Swagger 2.0 (`swagger:`) use the same top-level `paths`
  structure, so both are supported.

## 6. Project Folder Structure

```
ShadowTrace/
├── README.md                  # intro, ethics notice, install, usage
├── CHANGELOG.md
├── LICENSE
├── requirements.txt           # pinned: requests, beautifulsoup4, prance==26.7.19.0, flask
├── requirements-dev.txt       # pinned: pytest
├── .gitignore                 # venv, __pycache__, reports/, *.log
├── docs/                      # planning & design documents
│   ├── requirements.md
│   ├── architecture.md
│   ├── milestones.md
│   └── testing_strategy.md
├── src/shadowtrace/           # the tool (one module per stage, §3)
│   ├── __init__.py
│   ├── __main__.py            # python -m shadowtrace
│   ├── cli.py  config.py  models.py  http_client.py
│   ├── crawler.py  js_collector.py  extractor.py  versioner.py
│   ├── swagger_discovery.py  openapi_parser.py
│   ├── baseline.py  verifier.py  doc_comparator.py
│   ├── deduplicator.py  scorer.py  reporter.py  metrics.py
├── test_app/                  # controlled Flask target (FR14)
│   ├── app.py                 # documented v2 + hidden v1 + decoys
│   ├── static/js/             # JS files embedding API paths
│   └── README.md              # ground-truth endpoint list
├── tests/
│   ├── unit/                  # one test file per module
│   ├── integration/           # full pipeline vs. test_app
│   └── fixtures/              # sample JS snippets, OpenAPI JSON/YAML
└── reports/                   # generated output (gitignored)
```

## 7. Technology Choices (beginner-friendly)

| Choice | Why | Plain explanation |
|---|---|---|
| Python 3.10+ | Project language | Readable, industry standard for security tools. |
| `requests` | HTTP client | The tool's "web browser"; far simpler than built-in urllib. Wrapped exclusively by `http_client.py`. |
| `beautifulsoup4` | HTML parsing | Hands us clean lists of `<script>`/`<a>` tags instead of fragile string searching. |
| `re` (stdlib) | Pattern matching | Finds strings that *look like* API paths inside JS text. |
| `ipaddress`, `socket` (stdlib) | SSRF guard | Lets us check "is this IP private/internal?" before connecting — no extra dependency. |
| `prance` (pinned) | OpenAPI/Swagger parsing (D1) | prance's own parser reads JSON and YAML specs; validation backends intentionally skipped so no `$ref` is ever resolved or fetched. |
| `Flask` | Test application | Lets us build our own practice website with hidden endpoints and decoys. |
| `pytest` | Testing | Runs all our automatic checks with one command. |
| Git + GitHub | Version control | Time machine + collaboration for a 3-person team. |
| **No database** | Proposal requirement | Results are JSON files; nothing to install or configure. |

Deliberately **excluded**: headless browsers (Playwright/Selenium) — static
crawling only (D2); no ORM, no task queues, no async framework — a single
sequential scan keeps the design understandable and the request count
predictable.

## 8. Security & Safety Design

- All safety rules live in `http_client.py` (see §5.0): method allow-list,
  same-origin scope, timeouts/rate limits, redirect validation, address
  policy.
- Mode gates: `--local` (our Flask app only) and `--i-am-authorized`
  (external targets); both shown in the scan header.
- Baseline probes use obviously random paths (`/__shadowtrace_<random>__`).
- Reports state: "candidates for manual review — not proof of vulnerability."

## 9. Error Handling Strategy

- Every HTTP call is wrapped: timeouts and connection errors are logged,
  counted, and the scan continues.
- Malformed HTML/JS/spec → that artefact is skipped with a warning; pipeline
  continues.
- Policy refusal (scope/address/mode) → clear message **before** any network
  activity (fail fast).
- CLI exit codes: `0` scan completed; `2` usage/policy error; `1` unexpected
  failure with traceback logged to the report directory.

## 10. Team Parallelization

Modules are sized so three members can each own work streams with almost no
file overlap:

- **Stream A (collection):** crawler.py, js_collector.py, extractor.py
- **Stream B (verification & intelligence):** baseline.py, verifier.py,
  doc_comparator.py, deduplicator.py, scorer.py
- **Stream C (spec, reports, test app):** swagger_discovery.py,
  openapi_parser.py, reporter.py, metrics.py, test_app/
- **Shared, built first (M1):** models.py, config.py, http_client.py, cli.py —
  agreed interfaces frozen early so streams don't block each other.

## 11. Development Rules (binding for all contributors)

- Build one module at a time; never the whole app in one step.
- Type hints and docstrings on all public functions.
- Automated tests for every module before its milestone is closed.
- Never silently overwrite existing files; keep secrets out of Git.
- Maintain README and CHANGELOG as the project grows.
