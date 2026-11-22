"""Crawl the target website within scope (same-origin, bounded depth).

Uses a breadth-first search over the HTML pages, collecting page bodies for
the JavaScript collector. Only ``text/html`` pages are stored; static assets
and off-site links are skipped before they would ever become requests.
"""

from __future__ import annotations

import logging
from collections import deque
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .config import ScanConfig
from .http_client import SafeHttpClient

log = logging.getLogger("shadowtrace.crawler")

# Extensions we never want to crawl as pages.
_STATIC_EXTENSIONS = (
    ".css", ".js", ".mjs", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
    ".woff", ".woff2", ".ttf", ".eot", ".pdf", ".zip", ".xml", ".txt",
    ".mp4", ".webm", ".webp", ".map", ".json", ".yaml", ".yml",
)

MAX_PAGES = 100  # safety cap on crawled pages per scan


def _looks_like_page(url: str) -> bool:
    path = urlparse(url).path.lower()
    return not path.endswith(_STATIC_EXTENSIONS)


def crawl(client: SafeHttpClient, config: ScanConfig) -> dict[str, str]:
    """Crawl pages from the target URL up to ``config.depth``.

    Returns a dict mapping page URL to HTML text. Never raises on network
    errors — bad pages are skipped with a log entry.
    """
    pages: dict[str, str] = {}
    seen: set[str] = set()
    queue: deque[tuple[str, int]] = deque([(config.target, 0)])

    while queue and len(pages) < MAX_PAGES:
        url, depth = queue.popleft()
        if url in seen:
            continue
        seen.add(url)

        response = client.get(url)
        if response is None or response.status_code >= 400:
            log.info("skipping page %s (status %s)", url,
                     response.status_code if response is not None else "error")
            continue
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip()
        if content_type and "text/html" not in content_type:
            log.info("skipping non-HTML page %s (%s)", url, content_type)
            continue

        html = response.text
        pages[url] = html
        log.info("crawled page %s (depth %d)", url, depth)

        if depth >= config.depth:
            continue

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup.select("a[href]"):
            href = (tag.get("href") or "").strip()
            if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            nxt = urljoin(url, href).split("#")[0]
            if not client.same_origin(nxt) or not _looks_like_page(nxt):
                continue
            if nxt not in seen:
                queue.append((nxt, depth + 1))

    return pages
