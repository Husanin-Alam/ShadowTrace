"""Collect public JavaScript files referenced by the crawled pages."""

from __future__ import annotations

import logging
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .config import ScanConfig
from .http_client import SafeHttpClient

log = logging.getLogger("shadowtrace.js")

MAX_JS_FILES = 50  # safety cap on JS files fetched per scan


def collect_js(
    client: SafeHttpClient,
    pages: dict[str, str],
    config: ScanConfig,
) -> dict[str, str]:
    """Find ``<script src=...>`` tags in crawled pages and fetch each unique,
    in-scope, JavaScript URL once.

    Returns a dict mapping JS URL to source text. Missing or broken files are
    skipped with a log entry (the proposal requires graceful handling).
    """
    script_urls: list[str] = []
    for page_url, html in pages.items():
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup.select("script[src]"):
            src = (tag.get("src") or "").strip()
            if not src:
                continue
            absolute = urljoin(page_url, src).split("#")[0]
            if not client.same_origin(absolute):
                log.info("skipping off-origin script %s", absolute)
                continue
            if absolute not in script_urls:
                script_urls.append(absolute)

    collected: dict[str, str] = {}
    for url in script_urls[:MAX_JS_FILES]:
        response = client.get(url)
        if response is None or response.status_code != 200:
            log.warning("skipping JS file %s (unavailable)", url)
            continue
        content_type = response.headers.get("Content-Type", "").lower()
        if "javascript" not in content_type and not url.lower().split("?")[0].endswith(".js"):
            log.info("skipping %s (content-type %s, not a .js file)", url, content_type)
            continue
        collected[url] = response.text
        log.info("collected JS file %s (%d chars)", url, len(response.text))

    return collected
