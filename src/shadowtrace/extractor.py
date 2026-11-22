"""Extract API-like endpoint paths from JavaScript source text and HTML pages.

Strategy (proposal §objective 1): apply a small set of regular-expression
"families" that model how API paths appear in real front-end code, then filter
out noise (static assets, javascript: URLs, non-API strings). Every match
records which pattern fired, so the report can show the evidence.

Sources covered (all static — no headless browser, decision D2):
  * external JavaScript files (quoted paths, template literals,
    ``BASE_URL + "..."`` concatenations, simple ``const BASE_URL = "/api"``
    constant declarations, absolute same-origin URLs)
  * inline ``<script>`` blocks inside HTML pages
  * HTML attributes (form ``action``, ``href``, ``data-url``, ...)

This is intentionally *static* extraction: the target's code is never executed.
"""

from __future__ import annotations

import logging
import re
from dataclasses import replace
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .models import Endpoint

log = logging.getLogger("shadowtrace.extractor")

# --- Pattern families -------------------------------------------------------
# Each regex captures a path-like string. ``clean_path`` then normalises it.
PATTERN_QUOTED = re.compile(r"""["'](/[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-\.]+)+)["']""")
PATTERN_TEMPLATE = re.compile(r"""`(/[^`\s]+)`""")
# Absolute URLs — only same-origin ones are kept (off-site APIs are out of scope).
PATTERN_ABS_URL = re.compile(
    r"""["'`](https?://([A-Za-z0-9.\-]+(?::[0-9]+)?)(/[A-Za-z0-9_\-./{}$]+))["'`]"""
)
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
    ("absolute_url", PATTERN_ABS_URL),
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
    """Extract endpoints from one JS source text (external file or inline)."""
    # First pass: remember simple path constants like `const BASE_URL = "/api"`.
    constants: dict[str, str] = {}
    for match in PATTERN_CONST_DECL.finditer(text):
        constants[match.group(1)] = match.group(2)

    origin_host = (urlparse(origin_url).hostname or "").lower() if origin_url else ""

    found: list[Endpoint] = []
    for name, pattern in PATTERNS:
        for match in pattern.finditer(text):
            if name == "absolute_url":
                # Keep only URLs on the same host as the file they came from;
                # third-party API hosts are outside this tool's scope.
                if match.group(2).lower() != origin_host:
                    continue
                raw_candidates = [match.group(3)]
            elif name == "base_url_concat":
                raw_candidates = [match.group(2)]
                # For `BASE_URL + "/v1/users"`: also try the joined form.
                base = constants.get(match.group(1))
                if base:
                    raw_candidates.insert(0, base.rstrip("/") + match.group(2))
            else:
                raw_candidates = [match.group(1)]
            for raw in raw_candidates:
                path = clean_path(raw)
                if is_api_like(path):
                    found.append(Endpoint(path=path, source="js",
                                          origin_url=origin_url, pattern=name))
    return found


# HTML attributes worth checking for API paths.
_HTML_API_ATTRS = ("action", "href", "data-url", "data-api", "data-endpoint",
                   "data-href", "src")


def extract_from_html(html: str, page_url: str) -> list[Endpoint]:
    """Extract endpoints from an HTML page: inline <script> blocks and
    API-like attribute values (form actions, data-url links, ...)."""
    soup = BeautifulSoup(html, "html.parser")
    page_host = (urlparse(page_url).hostname or "").lower()

    found: list[Endpoint] = []
    for tag in soup.select("script"):
        if tag.get("src"):            # external files are handled separately
            continue
        body = tag.get_text()
        if body.strip():
            for endpoint in extract_from_text(body, origin_url=page_url):
                found.append(replace(endpoint, source="html",
                                     pattern="inline_script"))
    for tag in soup.find_all(True):
        for attr in _HTML_API_ATTRS:
            value = (tag.get(attr) or "").strip()
            if not value:
                continue
            if value.startswith(("http://", "https://")):
                parsed = urlparse(value)
                if (parsed.hostname or "").lower() != page_host:
                    continue          # off-site — out of scope
                value = parsed.path
            path = clean_path(value)
            if is_api_like(path):
                found.append(Endpoint(path=path, source="html",
                                      origin_url=page_url,
                                      pattern=f"html_{attr}"))
    return found


def _merge_endpoints(endpoints: list[Endpoint]) -> list[Endpoint]:
    """Merge endpoints with the same path, unioning sources/origins/patterns."""
    merged: dict[str, Endpoint] = {}
    for endpoint in endpoints:
        existing = merged.get(endpoint.path)
        if existing is None:
            merged[endpoint.path] = endpoint
            continue
        origins = sorted({*existing.origin_url.split(), *endpoint.origin_url.split()} - {""})
        sources = sorted({*existing.source.split("+"), *endpoint.source.split("+")})
        patterns = sorted({*existing.pattern.split(), *endpoint.pattern.split()} - {""})
        merged[endpoint.path] = replace(
            existing,
            origin_url=" ".join(origins),
            source="+".join(sources),
            pattern=" ".join(patterns),
        )
    return list(merged.values())


def extract_from_sources(js_sources: dict[str, str]) -> list[Endpoint]:
    """Extract from all JS files, merging duplicates by path (keeping every
    origin as evidence)."""
    all_found: list[Endpoint] = []
    for url, text in js_sources.items():
        all_found.extend(extract_from_text(text, origin_url=url))
    merged = _merge_endpoints(all_found)
    log.info("extracted %d unique endpoints from %d JS files",
             len(merged), len(js_sources))
    return sorted(merged, key=lambda e: e.path)


def extract_all(js_sources: dict[str, str],
                pages: dict[str, str]) -> list[Endpoint]:
    """Extract from JS files AND crawled HTML pages, merged by path."""
    all_found = extract_from_sources(js_sources)
    for url, html in pages.items():
        all_found.extend(extract_from_html(html, url))
    merged = _merge_endpoints(all_found)
    log.info("total: %d unique endpoints from JS files and HTML pages",
             len(merged))
    return sorted(merged, key=lambda e: e.path)
