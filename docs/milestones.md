# ShadowTrace — Milestone-Based Development Roadmap

**Version:** 1.1 (Finalized — supervisor review incorporated)
**Date:** 2026-11-22
**Total duration:** ~18 working weeks + buffer = 6 months (matches proposal timeline)

**Changes in v1.1:** M0 pins prance exactly; M1 adds redirect validation,
private/reserved address protection, and `--local` mode to the HTTP client
with tests; M2 versioner is configurable (default v1↔v2).

Proposal timeline mapping:

| Proposal phase | Weeks | Covered by |
|---|---|---|
| Requirement Analysis (2 wks) | 1–2 | M0 |
| Literature Review (3 wks, overlaps) | 1–3 | M0–M1 (ongoing reading) |
| Design & Development (10 wks) | 2–11 | M1–M6 |
| Testing & Evaluation (4 wks) | 12–15 | M7 |
| Documentation & Final Report (4 wks) | 15–18 | M8 |

---

## Milestone Overview

| Milestone | Name | Weeks | Main output |
|---|---|---|---|
| M0 | Project setup & planning | 1–2 | Repo, venv, docs, git workflow |
| M1 | Core skeleton | 2–3 | Config, models, HTTP client, CLI skeleton |
| M2 | Discovery modules | 3–5 | Crawler, JS collector, extractor, versioner, Swagger discovery |
| M3 | Flask test application | 4–6 | Controlled target with hidden endpoints + decoys |
| M4 | Verification & analysis | 6–8 | Baseline, verifier, comparator, deduplicator, scorer |
| M5 | Reporting & metrics | 8–9 | JSON/Markdown reports, metrics |
| M6 | Integration & first evaluation | 9–10 | End-to-end runs, first measurement table |
| M7 | Hardening & extended evaluation | 11–14 | Edge cases, VAmPI/crAPI (optional), fixes |
| M8 | Documentation & final report | 15–18 | README, user guide, evaluation chapter |

> M2 and M3 run **in parallel** — the test app (M3) is needed by M4/M6 but is
> independent of the discovery modules, so one teammate can build it while
> the others build M2.

---

## M0 — Project Setup & Planning (Weeks 1–2)

**Goal:** a clean, professional repository ready for development.

- Create folder structure (§6 of architecture.md), empty `__init__.py` files only.
- `requirements.txt` with **pinned versions** (`requests`, `beautifulsoup4`,
  `prance==26.7.19.0`, `flask`) and `requirements-dev.txt` (`pytest`).
- `.gitignore` (venv, `__pycache__`, `reports/`, `*.log`, `.pytest_cache`).
- README skeleton with project intro, ethics notice, and roadmap note.
- CHANGELOG.md started.
- venv created and verified: `python -m venv .venv && pip install -r requirements-dev.txt`.
- Planning docs reviewed and committed (`docs/requirements.md`,
  `docs/architecture.md`, `docs/milestones.md`, `docs/testing_strategy.md`).
- Decide Git workflow: `main` protected, work on `feature/<module>` branches,
  merge via pull requests (even with teammates — keeps history clean and
  gives the FYP report something to show).

**Exit criteria:** fresh clone + venv + `pytest` (0 tests collected) works on
all team members' machines.

## M1 — Core Skeleton (Weeks 2–3)

**Goal:** the safe foundation every later module stands on.

- `models.py` — all dataclasses from architecture §4.
- `config.py` — defaults table from requirements §7 + CLI override logic.
- `http_client.py` — Session wrapper: same-origin guard, delay, timeout,
  method allow-list, request budget counter, **redirect destination
  validation**, **private/reserved address protection (SSRF guard)**, and the
  **`--local` mode** policy.
- `cli.py` — argument parsing, banner, scope print, `--i-am-authorized` /
  `--local` gates, pipeline placeholder that logs "pipeline not implemented
  yet".
- Logging setup (console + `reports/scan.log`).
- Unit tests for config parsing, scope guard, budget counter, redirect
  validation, address policy (mocked DNS), and both mode gates.

**Exit criteria:** `shadowtrace --target http://localhost:5000 --local` runs
and prints scope; external targets refuse without `--i-am-authorized`;
external targets that resolve to private/reserved addresses are refused; all
unit tests pass.

## M2 — Discovery Modules (Weeks 3–5)

**Goal:** turn a target URL into a candidate list.

- `crawler.py` — BFS crawl, depth limit, same-origin, collects page HTML + links.
- `js_collector.py` — script-tag discovery, URL resolution, in-scope fetch.
- `extractor.py` — regex families from architecture §5.1 + noise filter.
- `versioner.py` — configurable limited version swaps, default v1↔v2
  (decision D3).
- `swagger_discovery.py` + `openapi_parser.py` — fixed probe list, prance parsing.
- Fixture files: sample JS snippets, sample OpenAPI JSON/YAML.
- Unit tests per module (crawler mocked via a local `httpretty`-style stub or
  the M3 app once ready).

**Exit criteria:** given the M3 test app URL, the discovery stage outputs a
candidate list that includes the hidden v1 endpoints.

## M3 — Flask Test Application (Weeks 4–6, parallel with M2)

**Goal:** the measurement target (FR14).

- Documented endpoints: `/api/v2/users`, `/api/v2/login` … served + listed in
  a public `/openapi.json`.
- Hidden endpoints: `/api/v1/users`, `/api/v1/admin/backup` … served, present
  only inside JS files, **absent** from the spec.
- Decoys: catch-all route returning HTTP 200 with endpoint-looking pages;
  a custom 404 page (to test baseline learning); a route returning random
  body lengths.
- `static/js/app.js` embedding the hidden paths (realistic obfuscation mix:
  plain strings, template literals, base-URL concatenation).
- `test_app/README.md` listing the **ground truth** (all real endpoints,
  hidden or not) — the list used to compute detection rate and FP rate.
- App is started/stopped by tests automatically.

**Exit criteria:** app runs standalone; ground-truth README reviewed by whole
team; discovery output from M2 reproduces the expected candidate set.

## M4 — Verification & Analysis (Weeks 6–8)

**Goal:** separate real endpoints from noise, safely.

- `baseline.py` — random-path probes, BaselineProfile, random-path variance test.
- `verifier.py` — GET/HEAD/OPTIONS checks, similarity scoring (§5.2), verdicts
  with reasons.
- `doc_comparator.py` — normalized matching against spec paths.
- `deduplicator.py` — normalization + merge (§3).
- `scorer.py` — rule table from §5.3 with reasons list.
- Unit tests: baseline vs. canned responses, scorer table tests, dedup cases.

**Exit criteria:** on the test app, all ground-truth endpoints get verdict
`exists`; decoys get `not_found` or `uncertain` (documented in report).

## M5 — Reporting & Metrics (Weeks 8–9)

**Goal:** output a reviewer can trust and a supervisor can read.

- `reporter.py` — `report.json` (full machine-readable detail) +
  `report.md` (human-readable: summary, findings table, evidence, reasons,
  metric definitions).
- Console summary table at end of scan.
- `metrics.py` — counters + formulas (testing strategy §5).
- Report footer: "candidates for manual review — not vulnerability ratings."

**Exit criteria:** one scan produces both reports; every finding shows source,
evidence, documentation status, score, and reasons.

## M6 — Integration & First Evaluation (Weeks 9–10)

**Goal:** prove the whole pipeline works and measure it.

- Wire all modules through `cli.py` (real pipeline, no placeholders).
- End-to-end integration tests: run a scan against a freshly started test app
  inside pytest.
- Evaluation runs (≥3 scans): fill the measurement table — detection rate,
  FP count/rate, duplicates removed/remaining, request count, scan time.
- Compare against the naive approach (no baseline / no dedup) to show each
  stage's contribution (good material for the final report).

**Exit criteria:** detection rate 100% on test app ground truth; FP rate ≤
agreed threshold; measurement table reproducible on a teammate's machine.

## M7 — Hardening & Extended Evaluation (Weeks 11–14)

**Goal:** robustness + wider evidence.

- Edge-case hardening: unreachable target, empty JS, huge JS file, spec in
  YAML only, redirects, unusual ports, IDN/IPv6 localhost forms.
- Re-run full test suite; fix bugs; re-measure (regression check).
- **Optional (if time allows):** run ShadowTrace against local VAmPI and/or
  OWASP crAPI and document results in the same measurement table.
- Burp Suite Community cross-check: manually verify a sample of findings.

**Exit criteria:** test suite green; measurement table finalised; optional
targets documented or explicitly deferred.

## M8 — Documentation & Final Report (Weeks 15–18)

**Goal:** a submittable FYP package.

- README complete: ethics, install, usage, options, output format, limitations.
- Usage examples with screenshots of real runs.
- Final report chapters: introduction, literature review (LinkFinder, katana,
  ffuf, Kiterunner, ZAP, Wallarm, Umbra from the proposal), methodology,
  architecture, evaluation results, limitations, future work.
- CHANGELOG finalized; repository tagged `v1.0`.
- Package: source zip + README + reports + final report PDF.

**Exit criteria:** supervisor-ready submission package.

---

## Team Workflow Notes (3 members)

- Each milestone lists its modules; split modules so **no file is edited by
  two people at once** (git conflicts on a first project are painful).
- Suggested split for M2/M3: Member A = crawler + JS collector; Member B =
  extractor + versioner + Swagger discovery; Member C = test app + fixtures.
- M4–M5: rotate pairs so everyone touches verification and reporting.
- Every module merges only with: docstrings, type hints, and passing tests
  (AGENTS.md §6).
- Weekly 30-minute sync: demo what runs, agree next week's modules.
