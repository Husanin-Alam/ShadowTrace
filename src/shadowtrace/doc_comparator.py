"""Compare findings with the OpenAPI/Swagger documentation (FR9)."""

from __future__ import annotations

import logging
import re

from .models import Finding, SpecData

log = logging.getLogger("shadowtrace.comparator")

_TEMPLATE_RE = re.compile(r"\{[^}]*\}")


def normalize_path(path: str) -> str:
    """Normalise a path for comparison: lowercase, no query/fragment,
    no trailing slash, template parameters equalised (``{id}`` -> ``{}``)."""
    path = path.split("#")[0].split("?")[0].strip().lower()
    path = _TEMPLATE_RE.sub("{}", path)
    if len(path) > 1:
        path = path.rstrip("/")
    return path


def _segments(path: str) -> list[str]:
    return [s for s in normalize_path(path).split("/") if s]


def _matches_template(path_segments: list[str],
                      template_segments: list[str]) -> bool:
    """Segment-level match where a ``{}`` template segment matches anything."""
    if len(path_segments) != len(template_segments):
        return False
    return all(tmpl == "{}" or seg == tmpl
               for seg, tmpl in zip(path_segments, template_segments))


def label_findings(findings: list[Finding], spec: SpecData | None) -> list[Finding]:
    """Set ``documented`` on every finding: "yes", "no", or "unknown" when no
    specification was available."""
    if spec is None:
        for finding in findings:
            finding.documented = "unknown"
        return findings

    templates = [_segments(path) for _, path in spec.paths]
    documented_count = 0
    for finding in findings:
        if any(_matches_template(_segments(finding.path), tmpl)
               for tmpl in templates):
            finding.documented = "yes"
            documented_count += 1
        else:
            finding.documented = "no"
    log.info("documentation status: %d documented, %d not documented",
             documented_count, len(findings) - documented_count)
    return findings
