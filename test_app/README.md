# Controlled Test Application (ShadowTrace practice target)

This is **our own** vulnerable-by-design Flask application — the measurement
target for ShadowTrace evaluation. Run it with:

```bash
source .venv/bin/activate
python test_app/app.py        # http://127.0.0.1:5001
```

## What it simulates

A portal that upgraded its API from v1 to v2 but left the old endpoints
online (the classic "shadow API" situation from the proposal):

| Layer | Endpoints | In spec? | In JS? | Served? |
|---|---|---|---|---|
| Documented v2 | `/api/v2/users`, `/api/v2/users/<id>`, `/api/v2/status` | ✅ `/openapi.json` | ✅ | ✅ 200 JSON |
| Hidden v1 (shadow) | `/api/v1/users`, `/api/v1/users/<id>` | ❌ | ✅ | ✅ 200 JSON (leaks extra `legacy` field) |
| Hidden v1 (shadow) | `/api/v1/admin/backup` | ❌ | ✅ | ✅ 200 JSON (harmless fake data) |
| Catch-all decoy | **any** unmatched `/api/...` path | ❌ | ❌ | ✅ 200 HTML "Feature Preview" page |
| Custom 404 | everything else | — | — | 404 HTML page |

The decoy catch-all exists to fool naive scanners: requesting
`/api/v3/secret` (referenced in the JS as a *planned* endpoint) returns HTTP
200, but it is not a real endpoint. ShadowTrace's baseline comparison is
expected to reject it.

## Ground truth

`ground_truth.json` lists the real endpoints a discovery tool can find from
public JS/spec content — the reference for detection-rate and false-positive
metrics. Run an evaluated scan with:

```bash
shadowtrace http://127.0.0.1:5001 --local \
    --ground-truth test_app/ground_truth.json
```

**Only ever run this app on localhost. It intentionally contains loose
endpoints for measurement purposes.**
