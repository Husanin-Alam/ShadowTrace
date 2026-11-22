"""Controlled Flask test application for ShadowTrace (FR14).

This is NOT part of the scanner — it is the practice target. It simulates a
real website that upgraded its API from v1 to v2:

* **Documented v2 endpoints** — served, listed in the public /openapi.json.
* **Hidden v1 endpoints** — still served, referenced only inside the public
  JavaScript, absent from the spec (the "shadow API" the tool must find).
* **Decoys** — a catch-all route returns a stable HTTP 200 page for ANY
  unmatched /api/... path (fools naive scanners into false positives), and a
  custom 404 page handles everything else.

Run it with:  python test_app/app.py   (listens on http://127.0.0.1:5001)
"""

from __future__ import annotations

from flask import Flask, jsonify, render_template_string

app = Flask(__name__)

USERS = [
    {"id": 1, "name": "Ali", "role": "admin"},
    {"id": 2, "name": "Sara", "role": "analyst"},
]

# ---------------------------------------------------------------------------
# Public pages (crawlable, link to each other, dashboard loads the JS bundle)
# ---------------------------------------------------------------------------

_PAGE = """<!doctype html>
<html><head><title>{{ title }}</title></head>
<body>
  <h1>{{ title }}</h1>
  <p>{{ body }}</p>
  <nav><a href="/">Home</a> <a href="/about">About</a> <a href="/dashboard">Dashboard</a></nav>
</body></html>
"""


@app.route("/")
def index() -> str:
    return render_template_string(
        _PAGE + """
  <form action="/api/v1/contact" method="get">
    <button type="submit">Contact the portal office</button>
  </form>""",
        title="Acme Portal",
        body="Welcome to the Acme customer portal.")


@app.route("/about")
def about() -> str:
    return render_template_string(_PAGE, title="About Acme",
                                  body="We build widgets. This is a demo page.")


@app.route("/dashboard")
def dashboard() -> str:
    # Loads the "legacy frontend bundle" that still calls the old v1 API.
    # The inline script is the kind of thing real sites leave behind: a small
    # page-specific snippet that references an endpoint the bundle doesn't.
    return render_template_string(
        """<!doctype html>
        <html><head><title>Dashboard</title></head>
        <body>
          <h1>Dashboard</h1>
          <p>Loading your widgets...</p>
          <script src="{{ url_for('static', filename='js/app.js') }}"></script>
          <script>
            // quick inline config left by the mobile team
            const FEEDBACK_API = "/api/v1/feedback";
            fetch(FEEDBACK_API).then(function (r) { return r.json(); });
          </script>
        </body></html>""")


# ---------------------------------------------------------------------------
# Documented v2 API (also described in /openapi.json below)
# ---------------------------------------------------------------------------

def _public_user(user: dict) -> dict:
    return {"id": user["id"], "name": user["name"]}


@app.route("/api/v2/users")
def v2_users():
    return jsonify([_public_user(u) for u in USERS])


@app.route("/api/v2/users/<int:user_id>")
def v2_user(user_id: int):
    for user in USERS:
        if user["id"] == user_id:
            return jsonify(_public_user(user))
    return jsonify({"error": "user not found"}), 404


@app.route("/api/v2/status")
def v2_status():
    return jsonify({"status": "ok", "version": "v2"})


_OPENAPI_SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Acme Portal API", "version": "2.0.0",
             "description": "Official public API documentation (v2 only)."},
    "paths": {
        "/api/v2/users": {
            "get": {"summary": "List users",
                    "responses": {"200": {"description": "OK"}}}},
        "/api/v2/users/{user_id}": {
            "get": {"summary": "Get one user",
                    "responses": {"200": {"description": "OK"}}}},
        "/api/v2/status": {
            "get": {"summary": "Service status",
                    "responses": {"200": {"description": "OK"}}}},
    },
}


@app.route("/openapi.json")
def openapi():
    return jsonify(_OPENAPI_SPEC)


# ---------------------------------------------------------------------------
# Hidden v1 API — still served, only referenced from static/js/app.js,
# deliberately absent from the official spec. (This is the shadow API.)
# ---------------------------------------------------------------------------

def _legacy_user(user: dict) -> dict:
    out = _public_user(user)
    out["legacy"] = True
    out["role"] = user["role"]   # <-- the documented v2 API hides this field
    return out


@app.route("/api/v1/users")
def v1_users():
    return jsonify([_legacy_user(u) for u in USERS])


@app.route("/api/v1/users/<int:user_id>")
def v1_user(user_id: int):
    for user in USERS:
        if user["id"] == user_id:
            return jsonify(_legacy_user(user))
    return jsonify({"error": "user not found"}), 404


@app.route("/api/v1/admin/backup")
def v1_admin_backup():
    # Harmless fake data — the endpoint exists but returns nothing sensitive.
    return jsonify({"backup": "demo-only", "created": "2026-01-01T00:00:00Z"})


@app.route("/api/v1/feedback")
def v1_feedback():
    # Referenced only by an INLINE script on the dashboard page.
    return jsonify({"feedback": [], "legacy": True})


@app.route("/api/v1/debug/config")
def v1_debug_config():
    # Referenced only from the JS bundle via a template literal. A leftover
    # debug endpoint like this is exactly what shadow-API findings look like.
    return jsonify({"debug": True, "tracing": "verbose",
                    "maintenance_key": "demo-not-real"})


@app.route("/api/v0/status")
def v0_status():
    # Ancient version, referenced only from the JS bundle. Still online.
    return jsonify({"status": "ok", "version": "v0", "deprecated": True})


@app.route("/api/v1/contact")
def v1_contact():
    # Referenced only by a form ACTION attribute on the home page.
    return jsonify({"office": "portal-office@acme.example", "legacy": True})


# ---------------------------------------------------------------------------
# Decoys
# ---------------------------------------------------------------------------

_DECOY_PAGE = """<!doctype html>
<html><head><title>Acme Portal</title></head>
<body>
  <h1>Feature Preview</h1>
  <p>This endpoint is coming soon. Reference code: ACME-PREVIEW-7841.
     Everything on this page is a placeholder served by the portal router.</p>
</body></html>
"""


@app.route("/api/<path:subpath>")
def api_catch_all(subpath: str):
    """Catch-all decoy: ANY unmatched /api/... path returns this stable 200
    page. Naive scanners report such paths as 'existing endpoints'; the
    baseline comparison in ShadowTrace is built to reject them."""
    return render_template_string(_DECOY_PAGE), 200


@app.errorhandler(404)
def not_found(error):
    """Custom 404 page — the baseline must learn this fingerprint."""
    return render_template_string(
        """<!doctype html>
        <html><head><title>Not Found</title></head>
        <body><h1>404 — Page Not Found</h1>
        <p>The page you requested does not exist on the Acme portal.</p>
        </body></html>"""), 404


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
