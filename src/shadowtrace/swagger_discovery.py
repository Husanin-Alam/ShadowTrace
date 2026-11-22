"""Discover public OpenAPI/Swagger specifications at common locations."""

from __future__ import annotations

import logging

from .config import ScanConfig
from .http_client import SafeHttpClient

log = logging.getLogger("shadowtrace.swagger")

# A small fixed list — deliberately not a wordlist (decision D3 philosophy).
COMMON_SPEC_PATHS = (
    "/openapi.json",
    "/swagger.json",
    "/api-docs",
    "/api-docs.json",
    "/api-docs/swagger.json",
    "/api/swagger.json",
    "/api/openapi.json",
    "/swagger/v1/swagger.json",
    "/v2/api-docs",
    "/v3/api-docs",
    "/openapi.yaml",
    "/swagger.yaml",
)

MIN_SPEC_SIZE = 20  # anything smaller is not a real spec


def discover(client: SafeHttpClient, config: ScanConfig) -> tuple[str, str] | None:
    """Probe common spec locations and return ``(url, text)`` of the first
    plausible specification found, or None."""
    base = client.origin_root
    for path in COMMON_SPEC_PATHS:
        url = base + path
        response = client.get(url)
        if response is None or response.status_code != 200:
            continue
        text = response.text.strip()
        if len(text) < MIN_SPEC_SIZE:
            continue
        looks_structured = text.startswith("{") or "openapi:" in text[:200] \
            or "swagger:" in text[:200]
        if not looks_structured:
            continue
        log.info("found API specification at %s", url)
        return url, text
    log.info("no public API specification found")
    return None
