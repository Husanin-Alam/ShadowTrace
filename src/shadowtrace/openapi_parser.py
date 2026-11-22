"""Parse OpenAPI/Swagger specifications with prance (pinned dependency).

Design (decision D1, refined after checking prance 26.x):

* prance's own format parser (``prance.util.formats.parse_spec``) loads the
  specification — it transparently handles **both JSON and YAML** and raises
  a clean ``ParseError`` for malformed documents.
* prance's *validation* backends are deliberately **not** installed: validation
  is not needed to read the ``paths`` section, and skipping it guarantees that
  **no ``$ref`` (local or remote) is ever resolved or fetched** — the tool can
  therefore never be tricked into retrieving remote content through a spec.
* We do light structural checks ourselves (mapping? has ``paths``?) and extract
  ``(method, path)`` pairs. Both OpenAPI 3.x (``openapi:``) and Swagger 2.0
  (``swagger:``) documents use the same top-level ``paths`` structure.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

from prance.util.formats import ParseError, parse_spec

from .models import SpecData

log = logging.getLogger("shadowtrace.openapi")

HTTP_METHODS = frozenset(
    {"get", "put", "post", "delete", "patch", "options", "head", "trace"}
)


def _extract_paths(spec: Mapping) -> list[tuple[str, str]]:
    """Pull (method, path) pairs out of a parsed specification mapping."""
    raw_paths = spec.get("paths")
    if not isinstance(raw_paths, Mapping):
        return []
    pairs: list[tuple[str, str]] = []
    for path, operations in raw_paths.items():
        if not isinstance(path, str) or not path.startswith("/"):
            continue
        if isinstance(operations, Mapping):
            for method in operations:
                if method.lower() in HTTP_METHODS:
                    pairs.append((method.upper(), path))
    return pairs


def parse_spec_text(text: str, source_url: str) -> SpecData | None:
    """Parse a specification string into :class:`SpecData`.

    Returns None only when the document cannot be parsed at all; a spec that
    parses but has no usable ``paths`` yields an empty (but non-None) SpecData
    so the caller can still record that a spec exists.
    """
    try:
        spec = parse_spec(text, filename=source_url)
    except ParseError as exc:
        log.warning("specification at %s is malformed: %s", source_url, exc)
        return None
    except ValueError as exc:  # defensive: parse_spec subclasses ValueError
        log.warning("specification at %s could not be parsed: %s", source_url, exc)
        return None

    if not isinstance(spec, Mapping):
        log.warning("specification at %s is not a mapping (got %s)",
                    source_url, type(spec).__name__)
        return None

    version = spec.get("openapi") or spec.get("swagger") or "unknown"
    pairs = _extract_paths(spec)
    log.info("parsed spec %s (version %s): %d documented paths",
             source_url, version, len(pairs))
    return SpecData(source_url=source_url, paths=pairs)
