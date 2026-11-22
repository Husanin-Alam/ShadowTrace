# ShadowTrace

**An external tool for discovering hidden and undocumented API endpoints in
web applications** — Final Year Project, BS Computer Science (Cyber Security),
Abdul Wali Khan University Mardan.

> ⚠️ **Authorized testing only.** ShadowTrace is a defensive security research
> tool. Use it **only** on systems you own or have explicit written permission
> to test. ShadowTrace finds *candidates* for human review — its findings are
> **not** proof of vulnerabilities, and its confidence scores are **not**
> vulnerability ratings.

---

## What ShadowTrace does

Websites often keep old or forgotten API endpoints (`/v1/...`) alive after
moving to newer versions (`/v2/...`). These "shadow" endpoints are frequently
missing from official API documentation and from security reviews
([OWASP API9:2023 — Improper Inventory Management](https://owasp.org/API-Security/editions/2023/en/0xa9-improper-inventory-management/)).

ShadowTrace works in nine steps, using only what an authorized outside tester
can see:

1. **Policy check** — verifies the target is allowed (local mode or authorized external mode; external hosts must resolve to *public* IPs).
2. **Crawls** the allowed same-origin pages (configurable depth).
3. **Collects public JavaScript files** and **extracts API-like paths** — quoted strings, template literals, `BASE_URL + "..."` concatenations (with `const BASE_URL = "/api"` constant resolution), absolute same-origin URLs, **inline scripts**, and **HTML attributes** (form actions, `data-url` links).
4. **Generates a small, configurable set of version variations** (default `v1 ↔ v2`) — never wordlists, never brute force.
5. **Discovers and parses** the public OpenAPI/Swagger spec (JSON and YAML, via pinned prance; remote `$ref`s are never fetched).
6. **Learns the "not found" baseline** by requesting random non-existent paths — including under `/api/`, so catch-all decoy routes are fingerprinted too.
7. **Verifies candidates** with read-only GET requests and classifies each response against the baseline (exists / uncertain / not-found).
8. **Compares with documentation**, **removes duplicates**, and assigns an **explainable confidence score** (every point has a stated reason).
9. **Reports** JSON + Markdown with metrics: detection rate, false positives, duplicates removed, request count, scan time.

## Safety design (mandatory)

All HTTP traffic passes through one centralized client (`src/shadowtrace/http_client.py`) that enforces:

- **Same-origin scope** (scheme + host + port) for every request.
- **GET, HEAD, OPTIONS only** — the allow-list is hard-coded.
- **Timeouts, politeness delay, and a scan-wide request budget.**
- **Redirect validation** — each redirect hop is re-checked; off-scope or disallowed redirects are never followed.
- **SSRF protection** — external targets that resolve to private, loopback, link-local, or reserved addresses are refused *before any request is sent*.
- **Explicit gates:** `--local` (only localhost — the team's own test app) or `--i-am-authorized` (external targets).

## Project status

✅ **Version 1.1.0 — complete and tested.** 72 automated tests pass, including
a full end-to-end scan against the controlled Flask test application
(100% detection rate, 0 false positives on the 6-endpoint ground-truth set).

## Project structure

```
ShadowTrace/
├── README.md / CHANGELOG.md / LICENSE
├── requirements.txt / requirements-dev.txt   # pinned dependencies
├── pyproject.toml                            # packaging + `shadowtrace` command
├── pytest.ini
├── docs/                  # requirements, architecture, milestones, testing strategy
├── src/shadowtrace/       # the tool — one module per pipeline stage
│   ├── cli.py             # command-line interface & safety gates
│   ├── config.py          # ScanConfig + validation
│   ├── models.py          # shared dataclasses
│   ├── http_client.py     # THE centralized safe HTTP client
│   ├── crawler.py         # same-origin page crawling
│   ├── js_collector.py    # public JavaScript collection
│   ├── extractor.py       # regex endpoint extraction
│   ├── versioner.py       # limited version variations (v1↔v2, configurable)
│   ├── swagger_discovery.py / openapi_parser.py   # spec discovery + parsing (prance)
│   ├── baseline.py        # not-found fingerprinting & classification
│   ├── verifier.py        # safe read-only verification
│   ├── doc_comparator.py  # documented vs undocumented
│   ├── deduplicator.py    # duplicate merging
│   ├── scorer.py          # explainable confidence scores
│   ├── reporter.py        # JSON + Markdown + console reports
│   ├── metrics.py         # detection rate, FP, duplicates, requests, time
│   └── pipeline.py        # orchestrates all stages
├── test_app/              # controlled Flask target (hidden v1 + decoys)
└── tests/                 # pytest unit + integration tests
```

## Installation (Ubuntu, beginner-friendly)

```bash
# 1. make sure Python 3.10+ and venv support are installed
sudo apt update && sudo apt install -y python3 python3-venv

# 2. enter the project folder and create an isolated environment
cd ShadowTrace
python3 -m venv .venv

# 3. activate it (your prompt will show (.venv))
source .venv/bin/activate

# 4. install ShadowTrace plus its pinned dependencies
pip install -e .

# 5. (developers) install the test tools too
pip install -r requirements-dev.txt
```

> A virtual environment keeps this project's libraries in a private folder so
> they never clash with Ubuntu's own Python packages.

## Quick start — full demo in three terminals

**Terminal 1 — start the practice target** (our own vulnerable-by-design app):

```bash
source .venv/bin/activate
python test_app/app.py        # serves http://127.0.0.1:5001
```

**Terminal 2 — run ShadowTrace against it:**

```bash
source .venv/bin/activate
shadowtrace http://127.0.0.1:5001 --local \
    --ground-truth test_app/ground_truth.json
```

> 🎬 **Recording a demo for your supervisor?** Just run `./present.sh` — it
> starts the target, walks through the story step by step (documentation vs.
> reality, the HTTP-200 decoy trap, the v1 data-leak spotlight), runs the
> scan, shows the report, and finishes with the test suite. All you do is
> press Enter between steps and narrate.

Expected result: the tool finds the **hidden v1 endpoints** (`/api/v1/users`,
`/api/v1/admin/backup`) that are absent from the official spec, rejects the
catch-all decoy pages (e.g. `/api/v3/secret`) using the learned baseline,
and reports **100% detection with 0 false positives**. Two files appear in
`reports/`: `report.json` (machine-readable) and `report.md` (human-readable).

**Terminal 3 — run the automated test suite:**

```bash
source .venv/bin/activate
pytest          # 61 tests: unit tests per module + end-to-end integration
```

## CLI reference

```
shadowtrace TARGET [options]        (alias: shadowtracer)
```

Scan types — nmap-style: one switch picks a whole strategy
(explicit `--depth` / `--versions` / `--baseline-probes` flags override it):

| Type | What it does | Profile |
|---|---|---|
| `full` *(default)* | crawl + JS extraction + version variations + spec comparison + baseline + verification | depth 2, v1–v2, 5 probes |
| `quick` `-s quick` | fast look around | depth 1, v1 only, 3 probes |
| `deep` `-s deep` | thorough | depth 3, v1–v3, 8 probes |
| `passive` `-s passive` | discovery only: extract & compare with the spec, **zero** baseline/verification requests | findings stay unverified |

```
shadowtrace http://127.0.0.1:5001 --local              # full scan (default)
shadowtrace http://127.0.0.1:5001 --local -s quick     # quick scan
shadowtrace http://127.0.0.1:5001 --local -s passive   # passive discovery only

safety gates:
  --local                 scan only a localhost target (our own test app)
  --i-am-authorized       confirm written authorization for external targets

scan tuning:
  --depth N               crawl depth (scan types set their own default)
  --delay SECONDS         politeness delay between requests (default 0.5)
  --timeout SECONDS       per-request timeout (default 10)
  --max-requests N        scan-wide request budget (default 500)
  --versions v1,v2        version tags for variations (limited, capped)
  --baseline-probes N     random not-found probes
  --output-dir DIR        where reports are written (default: reports/)
  --ground-truth FILE     JSON list of known endpoints -> detection metrics
  -v, --verbose           verbose logging
```

Exit codes: `0` scan completed · `2` refused by safety policy or bad usage ·
`1` unexpected error · `130` interrupted.

## Reading the output

Every finding shows: **path**, **verdict** (exists/uncertain), **documented**
(yes/no/unknown against the spec), **evidence** (HTTP status, content type,
size, baseline similarity, body excerpt), and **score reasons** — e.g.
`+40: verified to exist (HTTP 200)`, `+20: found in public client-side code
(JavaScript or HTML)`, `+15: NOT present in the specification (shadow API
candidate)`. Rejected candidates are listed with the exact reason they were
rejected, so the report explains itself.

## Limitations (honest list)

- **Static extraction only** — JavaScript is never executed; endpoints built
  at runtime by complex logic won't be seen (by design, decision D2).
  Coverage includes external JS files, inline scripts, HTML attributes, and
  absolute same-origin URLs.
- **Version swaps only** — paths without a `vN` segment (e.g. `/api/users`)
  get no variations beyond themselves; no wordlists are used (by design).
- **Single target per scan**, site-root targets assumed; no authentication or
  multi-role testing (excluded by the proposal).
- **Baseline similarity is heuristic** — unusual custom error pages can shift
  thresholds; tune via `--baseline-probes` and config thresholds if needed.
- **Specs are parsed, not validated** — prance loads JSON/YAML, but its
  validation backends are intentionally not bundled (keeps dependencies
  minimal and guarantees no remote `$ref` is ever fetched).

## Documentation

- [Requirements](docs/requirements.md) — FR/NFR + approved design decisions
- [Architecture](docs/architecture.md) — modules, data models, algorithms, safety design
- [Milestones](docs/milestones.md) — M0–M8 roadmap
- [Testing strategy](docs/testing_strategy.md) — unit/integration approach and evaluation metrics

## Team

| Name | Registration No |
|---|---|
| Asim Rashid | 231016535 |
| Husnain Alam | 231016905 |
| M. Wasim | 231009442 |

**Supervisor:** Sir Aftab

## License

MIT (see [LICENSE](LICENSE)) — with the explicit condition that the software
is used only for authorized security research.
