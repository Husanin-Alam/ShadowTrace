# ShadowTrace — Work Log

Day-by-day development journal. Update this at the end of every working
session so any teammate (or future session) can continue exactly where work
stopped.

**Current version:** 1.1.0 · **Branch:** `main` · **Remote:** github.com/Husanin-Alam/ShadowTrace (private)
**Latest commit:** see `git log -1`

---

## Day 1 — 2026-11-22 (project foundation → v1.1.0)

### Done
- **Planning approved & documented**: `docs/requirements.md`, `docs/architecture.md`, `docs/milestones.md`, `docs/testing_strategy.md` (v1.1, supervisor review incorporated: pinned prance, no remote `$ref` fetching, static crawling only, limited configurable versions, redirect validation, private/reserved IP protection, `--local` mode).
- **Full implementation (v1.0.0)**: all 16 modules in `src/shadowtrace/` — CLI, safe HTTP client, crawler, JS collector, extractor, versioner, Swagger discovery, OpenAPI parser (prance), baseline learner, verifier, doc comparator, deduplicator, scorer, reporter, metrics, pipeline.
- **Controlled Flask test app** (`test_app/`): documented v2 API + public spec, hidden v1/v0 shadow endpoints, debug endpoint, catch-all 200 decoy, custom 404, v1 data-leak story (role field), realistic JS bundle; ground truth = 8 endpoints.
- **Tests**: 72 passing (unit per module + end-to-end integration; 100% detection, 0 FP).
- **GitHub**: repo created (private), identity `husnain alam <husnainalam261@gmail.com>`, 5 commits pushed, `AGENTS.md` removed for a clean academic repo.
- **v1.1.0 features**: nmap-style scan profiles (`-s full/quick/deep/passive`), `shadowtracer` alias, extractor v2 (inline scripts, HTML attributes, absolute same-origin URLs).
- **Demo tooling**: `demo.sh` (one-command demo), `present.sh` (screen-recording presentation, rehearsed — 8/8 endpoints, 72/72 tests).

### Verified numbers (full scan on test app)
8/8 endpoints · detection 100% · FP 0 · ~32 requests · ~6s (delay 0.2)

### Commands that always work
```bash
cd /home/rouster/FYP/ShadowTrace
source .venv/bin/activate
pytest                  # 72 tests
./demo.sh               # quick demo
./present.sh            # recorded supervisor demo
shadowtrace http://127.0.0.1:5001 --local --ground-truth test_app/ground_truth.json
```

---

## Next up (pick one per day)

- [ ] **University authorized scan** — written permission confirmed; run
      `shadowtrace <url> --i-am-authorized -s quick --delay 1.0 -v` first,
      then full scan into `reports/university/`; archive the authorization
      email.
- [ ] **Team collaboration** — invite Asim & Wasim as collaborators on the
      private repo; agree on the `git pull → work → pytest → commit → push`
      workflow (docs/milestones.md §Team Workflow Notes).
- [ ] **M7 extended evaluation** — run ShadowTrace against local VAmPI
      (`docker run -p 5000:5000 erev0s/vampi`) and/or OWASP crAPI; fill the
      measurement table in docs/testing_strategy.md §5.
- [ ] **"Disable one stage" experiment** — re-run scans with baseline/dedup/
      spec-compare disabled to quantify each stage's contribution (final
      report material).
- [ ] **Supervisor demo recording** — record `./present.sh`; capture the
      v1-vs-v2 role-leak moment and the rejected-decoys table.
- [ ] **Report writing (M8 prep)** — README screenshots, evaluation chapter
      drafts, architecture figure from docs/architecture.md §1.

### Known limitations (keep honest in the report)
Static extraction only (no JS execution); version swaps only (no wordlists);
no authenticated scanning; single-target, site-root assumption; heuristic
baseline similarity; specs parsed but not schema-validated (by design).
