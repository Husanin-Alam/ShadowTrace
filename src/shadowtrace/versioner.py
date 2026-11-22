"""Generate a limited, configurable set of version-based candidate paths.

Decision D3: only version-segment swaps (e.g. ``/v1/users`` -> ``/v2/users``)
using the user's configured list (default ``v1, v2``). No wordlists, no prefix
fuzzing, no brute force — the candidate space stays tiny and predictable.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from .config import ScanConfig
from .models import Candidate, Endpoint

log = logging.getLogger("shadowtrace.versioner")

_VERSION_SEGMENT_RE = re.compile(r"^v[0-9]+$", re.IGNORECASE)


def _swap_version(path: str, new_version: str) -> str | None:
    """Return ``path`` with its version segment replaced, or None if the path
    has no version segment."""
    segments = path.split("/")
    for index, segment in enumerate(segments):
        if _VERSION_SEGMENT_RE.match(segment):
            if segment.lower() == new_version.lower():
                return None  # already this version
            segments[index] = new_version
            return "/".join(segments)
    return None


def generate(endpoints: list[Endpoint], config: ScanConfig) -> tuple[list[Candidate], int]:
    """Build the deduplicated candidate list (originals + version swaps).

    Candidates that resolve to the same (method, path) are merged into one —
    their variation labels and origins are unioned. Returns the candidate
    list plus the number of duplicate candidates that were merged away (this
    feeds the ``duplicates_removed`` evaluation metric, FR10/FR13).
    """
    candidates: list[Candidate] = []
    index: dict[tuple[str, str], Candidate] = {}
    collapsed = 0

    def add(path: str, variation: str, origins: tuple[str, ...],
            sources: tuple[str, ...]) -> None:
        nonlocal collapsed
        key = ("GET", path)
        existing = index.get(key)
        if existing is not None:
            collapsed += 1
            if variation not in existing.variations:
                existing.variations.append(variation)
            existing.origin_urls = tuple(sorted(set(existing.origin_urls) | set(origins)))
            existing.sources = tuple(sorted(set(existing.sources) | set(sources)))
            return
        candidate = Candidate(
            path=path,
            url=urljoin(config.target + "/", path.lstrip("/")),
            method="GET",
            variations=[variation],
            origin_urls=origins,
            sources=sources,
        )
        index[key] = candidate
        candidates.append(candidate)

    for endpoint in endpoints:
        origins = tuple(endpoint.origin_url.split())
        sources = tuple(endpoint.source.split("+"))
        add(endpoint.path, "original", origins, sources)
        for version in config.versions:
            swapped = _swap_version(endpoint.path, version)
            if swapped:
                add(swapped, f"{version}-variation", origins, sources)

    log.info("generated %d candidates (versions: %s, %d duplicates merged)",
             len(candidates), ",".join(config.versions), collapsed)
    return candidates, collapsed
