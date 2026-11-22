# ShadowTrace — Testing Strategy

**Version:** 1.1 (Finalized — supervisor review incorporated)
**Date:** 2026-11-22

**Changes in v1.1:** HTTP-client tests extended for redirect validation,
private/reserved address blocking, and `--local` mode; OpenAPI parser tests
cover pinned prance, JSON + YAML, and assert no remote `$ref` fetching;
versioner tests cover the configurable limited set.

---

## 1. Goals

1. Prove every module works on its own (**unit tests**).
2. Prove the whole pipeline works end to end (**integration tests**).
3. Prove the tool is *accurate* — the core FYP claim (**evaluation runs**
   against the controlled test app with known ground truth).

## 2. Test Pyramid

```
           ┌─────────────┐
           │ Evaluation  │  few runs, measures accuracy (M6–M7)
           ├─────────────┤
           │ Integration │  full pipeline vs. live test_app (M6)
           ├─────────────┤
           │   Unit      │  many small tests, one per module (M1–M5)
           └─────────────┘
```

Tool: **pytest** (single command runs everything: `pytest`).
Layout: `tests/unit/`, `tests/integration/`, `tests/fixtures/`.

Rule from AGENTS.md §6: **a module is not "done" until its tests pass and are
merged with it.**

## 3. Unit Testing Approach

Each pure-logic module is tested with small input → expected-output cases:

| Module | Example test cases |
|---|---|
| `config.py` | defaults applied; CLI overrides win; invalid target rejected |
| `http_client.py` | blocks cross-origin URL; enforces delay/budget; only GET/HEAD/OPTIONS pass; **refuses to follow off-scope/disallowed redirects**; **refuses external targets resolving to private/loopback/reserved IPs** (mocked DNS); `--local` mode permits localhost without `--i-am-authorized` |
| `crawler.py` | depth limit respected; same-origin filter; relative link resolution |
| `js_collector.py` | finds `<script src>`; skips external hosts; handles missing JS gracefully |
| `extractor.py` | fixtures: plain string, fetch(), axios, template literal, BASE_URL+x, noise (`.png`, `javascript:void`) — each pattern family fires correctly |
| `versioner.py` | default v1↔v2 swaps; configured list respected; cap enforced; no version → unchanged; no duplicates; **no wordlist behavior** |
| `swagger_discovery.py` | finds spec at `/openapi.json` but not `/nope.json`; tolerates 404s |
| `openapi_parser.py` | parses **JSON and YAML** fixtures with pinned prance; extracts paths+methods; ignores malformed spec; **spec with external `$ref` triggers no network fetch (asserted)** |
| `baseline.py` | builds profile from canned 404s; variance test flags catch-all decoys |
| `verifier.py` | canned responses classified exists/not_found/uncertain at threshold boundaries |
| `doc_comparator.py` | documented vs undocumented labeling; normalized matches (`/users/` == `/users`) |
| `deduplicator.py` | trailing slash, query order, duplicate variants merge; best evidence kept |
| `scorer.py` | every rule from architecture §5.3 adds its points; reasons list complete |
| `reporter.py` | JSON valid & schema-stable; Markdown contains all findings |
| `metrics.py` | formulas in §5 below verified on hand-computed examples |

**Fixtures** (`tests/fixtures/`): small real-looking JS snippets and two
sample OpenAPI files (JSON + YAML) committed once, reused by many tests.

## 4. Integration Testing

- pytest fixture starts the **M3 Flask test app** on a random localhost port,
  runs a full ShadowTrace scan against it, then shuts it down.
- Assert end-to-end expectations:
  - every ground-truth endpoint appears in the findings;
  - no ground-truth endpoint is marked `not_found`;
  - known decoys are rejected or marked uncertain **with reasons**;
  - reports are written and well-formed;
  - request count stays within the configured budget.
- One test runs the scan twice and confirms stable (reproducible) results.

## 5. Evaluation Metrics (the FYP measurements)

Computed by `metrics.py`; ground truth comes from
`test_app/README.md` (the agreed real-endpoint list).

Let **G** = ground-truth endpoints, **R** = reported findings (exists/uncertain).

| Metric | Formula / meaning |
|---|---|
| Detection rate | `\|R ∩ G\| / \|G\|` — how many real endpoints we found |
| False positives | `\|R − G\|` (count) and `\|R − G\| / \|R\|` (rate) |
| Duplicates remaining | identical paths reported more than once after dedup |
| Requests sent | total HTTP requests ( politeness + efficiency evidence ) |
| Scan time | wall-clock seconds for a full scan |

**Target on the controlled app:** detection rate = 100%, FP = 0 (decoys must
not appear as `exists`), duplicates remaining = 0. These targets are
realistic *because the app is controlled* — state them honestly in the final
report, and present any miss as a found bug to fix (that is the point of M7).

### Measurement procedure (M6)

1. Freeze code; run the full scan **3 times** on a fresh test app.
2. Record the table below (mean ± range).
3. Repeat with stages disabled one at a time (no baseline / no dedup /
   no spec comparison) to show each stage's contribution — strong evidence
   for the final report.

| Run | Detection rate | FP (count/rate) | Dupes left | Requests | Time (s) |
|---|---|---|---|---|---|
| full pipeline | | | | | |
| − baseline | | | | | |
| − dedup | | | | | |
| − spec compare | | | | | |

## 6. Extended / Optional Testing (M7)

- **VAmPI / OWASP crAPI** (local Docker): run ShadowTrace, manually verify a
  sample of findings with Burp Suite Community Edition, record in the table.
- **Adversarial fixtures**: JS with deliberately tricky content (minified
  one-liner, unicode paths, very long lines) to harden the extractor.
- **Fault injection**: scan while the target is down / mid-restart — tool must
  exit gracefully with a clear message, not a traceback (NFR4).

## 7. Quality Gates (definition of "done" per milestone)

- [ ] Module has type hints + docstrings.
- [ ] Unit tests exist and pass (`pytest` green).
- [ ] No new warnings from `python -m py_compile` / basic lint pass.
- [ ] CHANGELOG entry added.
- [ ] Milestone exit criteria (milestones.md) met.

## 8. What We Do **Not** Test (and why)

- **Real third-party websites** — out of scope legally/ethically; all dynamic
  testing happens against the team's own test app or locally hosted vulnerable
  apps (VAmPI/crAPI).
- **Authenticated scanning** — excluded by the proposal.
- **Load/performance benchmarking** — the tool is deliberately slow (rate
  limited); throughput is not a project goal.
