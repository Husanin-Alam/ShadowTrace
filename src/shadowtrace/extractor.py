"""Extract API-like endpoint paths from JavaScript source text.

Strategy (proposal §objective 1): apply a small set of regular-expression
"families" that model how API paths appear in real front-end code, then filter
out noise (static assets, javascript: URLs, non-API strings). Every match
records which pattern fired, so the report can show the evidence.

This is intentionally *static* extraction: no headless browser, no execution
of the target's code (decision D2).
"""

from __future__ import annotations

import logging
import re
from dataclasses import replace

from .models import Endpoint

log = logging.getLogger("shadowtrace.extractor")

# --- Pattern families -------------------------------------------------------
# Each regex captures a path-like string. ``clean_path`` then normalises it.
PATTERN_QUOTED = re.compile(r"""["'](/[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-\.]+)+)["']""")
PATTERN_TEMPLATE = re.compile(r"""`(/[^`\s]+)`""")
# Variable + string concat, e.g. BASE_URL + "/v1/users". When the variable is
# a simple constant declared in the same file (const BASE_URL = "/api"), the
# extractor joins the two parts — the same way a browser would execute it.
PATTERN_CONCAT = re.compile(
    r"""([A-Za-z_$][\w$]*)\s*\+\s*["'](/[^\s"'`]{2,200})["']"""
)
PATTERN_CONST_DECL = re.compile(
    r"""(?:var|let|const)\s+([A-Za-z_$][\w$]*)\s*=\s*["'](/[^\s"'`]{0,100})["']"""
)

PATTERNS: tuple[tuple[str, "re.Pattern[str]"], ...] = (
    ("quoted_path", PATTERN_QUOTED),
    ("template_literal", PATTERN_TEMPLATE),
    ("base_url_concat", PATTERN_CONCAT),
)

# Noise: file extensions that are never API endpoints.
_STATIC_EXTENSIONS = (
    ".css", ".js", ".mjs", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
    ".woff", ".woff2", ".ttf", ".eot", ".map", ".html", ".htm", ".pdf",
    ".zip", ".txt", ".xml", ".mp4", ".webm", ".webp",
)

_TEMPLATE_PARAM_RE = re.compile(r"\$\{[^}]*\}|<[^>]*>|\{[^}]*\}")


def clean_path(raw: str) -> str:
    """Normalise a raw matched string into a plain path.

    Strips query/fragment, removes template placeholders like ``${id}``
    or ``{user_id}``, and collapses duplicate slashes.
    """
    path = raw.split("#")[0].split("?")[0]
    path = _TEMPLATE_PARAM_RE.sub("", path)
    while "//" in path:
        path = path.replace("//", "/")
    return path.rstrip("/") or "/"


def is_api_like(path: str) -> bool:
    """Decide whether a cleaned path looks like an API endpoint.

    Rules: absolute path, no "..", no spaces, at least two segments
    (e.g. ``/api/users``, ``/v1/users``), not a static asset.
    """
    if not path.startswith("/") or path.startswith("//"):
        return False
    if ".." in path or " " in path or len(path) > 200:
        return False
    lowered = path.lower()
    if lowered.endswith(_STATIC_EXTENSIONS):
        return False
    segments = [s for s in path.split("/") if s]
    return len(segments) >= 2


def extract_from_text(text: str, origin_url: str = "") -> list[Endpoint]:
    """Extract endpoints from one JS source text."""
    # First pass: remember simple path constants like `const BASE_URL = "/api"`.
    constants: dict[str, str] = {}
    for match in PATTERN_CONST_DECL.finditer(text):
        constants[match.group(1)] = match.group(2)

    found: list[Endpoint] = []
    for name, pattern in PATTERNS:
        for match in pattern.finditer(text):
            raw_candidates = [match.group(2 if name == "base_url_concat" else 1)]
            # For `BASE_URL + "/v1/users"`: also try the joined form.
            if name == "base_url_concat":
                base = constants.get(match.group(1))
                if base:
                    raw_candidates.insert(0, base.rstrip("/") + match.group(2))
            for raw in raw_candidates:
                path = clean_path(raw)
                if is_api_like(path):
                    found.append(Endpoint(path=path, source="js",
                                          origin_url=origin_url, pattern=name))
    return found


def extract_from_sources(js_sources: dict[str, str]) -> list[Endpoint]:
    """Extract from all JS files, merging duplicates by path (keeping every
    origin as evidence)."""
    merged: dict[str, Endpoint] = {}
    for url, text in js_sources.items():
        for endpoint in extract_from_text(text, origin_url=url):
            existing = merged.get(endpoint.path)
            if existing is None:
                merged[endpoint.path] = endpoint
            else:
                origins = sorted({*existing.origin_url.split(), url} - {""})
                patterns = sorted({existing.pattern, endpoint.pattern} - {""})
                merged[endpoint.path] = replace(
                    existing,
                    origin_url=" ".join(origins),
                    pattern=" ".join(patterns),
                )
    log.info("extracted %d unique endpoints from %d JS files",
             len(merged), len(js_sources))
    return sorted(merged.values(), key=lambda e: e.path)
