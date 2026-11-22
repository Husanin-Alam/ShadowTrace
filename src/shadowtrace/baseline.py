"""Learn the target's 'not found' fingerprint and classify responses.

The verifier's false-positive defence works in two steps:

1. **Probe** several guaranteed-non-existent paths — both at the site root and
   under ``/api/`` (so catch-all routes inside ``/api/`` are seen too).
2. **Cluster** the probe responses into groups (status + content type) and
   score every later response by its closest group. A candidate that looks
   exactly like the "not found" group is rejected even if its status code is
   200 (the classic catch-all decoy: every random path returns the same
   200 page).
"""

from __future__ import annotations

import difflib
import logging
import secrets
from urllib.parse import urljoin

from .config import ScanConfig
from .http_client import SafeHttpClient
from .models import BaselineGroup, BaselineProfile

log = logging.getLogger("shadowtrace.baseline")

_SIMILARITY_BODY_LIMIT = 4000  # compare at most this many chars (speed)


def random_probe_path(under_api: bool) -> str:
    """An obviously random path that no real application should serve."""
    token = secrets.token_hex(8)
    return f"/api/__shadowtrace_{token}__" if under_api else f"/__shadowtrace_{token}__"


def _normalise_body(text: str) -> str:
    return " ".join(text.split())[:_SIMILARITY_BODY_LIMIT]


def _body_similarity(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, _normalise_body(a), _normalise_body(b)).ratio()


def _len_factor(length: int, avg: float) -> float:
    if avg <= 0:
        return 0.0
    return max(0.0, 1.0 - abs(length - avg) / max(avg, 200.0))


def learn_baseline(client: SafeHttpClient, config: ScanConfig) -> BaselineProfile:
    """Request random non-existent paths and build the baseline profile."""
    probes = [random_probe_path(under_api=(i % 2 == 1))
              for i in range(config.baseline_probes)]
    raw: list[tuple[int, str, str]] = []  # (status, content_type, body)
    for path in probes:
        response = client.get(urljoin(client.origin_root + "/", path.lstrip("/")))
        if response is None:
            log.warning("baseline probe %s failed (network error); continuing", path)
            continue
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip()
        raw.append((response.status_code, content_type, response.text))

    profile = BaselineProfile(probe_paths=probes)
    if not raw:
        log.warning("no baseline probes succeeded; using empty profile")
        return profile

    # Cluster probe responses by (status, content_type).
    for status, content_type, body in raw:
        for group in profile.groups:
            if group.status == status and group.content_type == content_type:
                group.bodies.append(body)
                break
        else:
            profile.groups.append(BaselineGroup(status=status,
                                                content_type=content_type,
                                                bodies=[body]))

    for group in profile.groups:
        group.avg_len = sum(len(b) for b in group.bodies) / len(group.bodies)

    # Catch-all detection: a 200 group whose bodies are near-identical and
    # came from random paths means "every path returns the same fake page".
    for group in profile.groups:
        if group.status != 200 or len(group.bodies) < 2:
            continue
        sims = [_body_similarity(group.bodies[i], group.bodies[j])
                for i in range(len(group.bodies))
                for j in range(i + 1, len(group.bodies))]
        if sims and min(sims) >= 0.9:
            profile.catch_all_suspect = True
            log.info("catch-all response detected (random paths return stable 200s)")

    log.info("baseline profile: %s", ", ".join(
        f"{g.status} {g.content_type or '?'}"
        f" (n={len(g.bodies)}, avg {g.avg_len:.0f}B)" for g in profile.groups))
    return profile


def similarity(body: str, status: int, content_type: str,
               profile: BaselineProfile) -> float:
    """Score how closely a response matches the learned baseline (0.0–1.0).

    Weighted sum (architecture §5.2): status 0.4, content type 0.2,
    body similarity 0.3, length closeness 0.1. The best-matching group wins.
    """
    if not profile.groups:
        return 0.0
    best = 0.0
    for group in profile.groups:
        status_part = 1.0 if status == group.status else 0.0
        ct_part = 1.0 if content_type == group.content_type else 0.0
        body_part = max((_body_similarity(body, g) for g in group.bodies),
                        default=0.0)
        len_part = _len_factor(len(body), group.avg_len)
        score = 0.4 * status_part + 0.2 * ct_part + 0.3 * body_part + 0.1 * len_part
        best = max(best, score)
    return round(best, 3)


def classify(body: str, status: int, content_type: str,
             profile: BaselineProfile, config: ScanConfig) -> tuple[float, str, str]:
    """Return ``(similarity, verdict, reason)`` for a verified response.

    Verdicts: ``exists`` | ``not_found`` | ``uncertain``.
    """
    sim = similarity(body, status, content_type, profile)
    if sim >= config.reject_threshold:
        return sim, "not_found", (
            f"response matches the not-found baseline (similarity {sim:.2f})"
        )
    if sim >= config.uncertain_threshold:
        return sim, "uncertain", (
            f"borderline similarity to the not-found baseline ({sim:.2f})"
        )
    if status == 404:
        return sim, "uncertain", (
            "HTTP 404 but the body differs from the baseline; custom error page?"
        )
    if 200 <= status < 300 or status in (401, 403):
        return sim, "exists", (
            f"response is distinct from the baseline (status {status})"
        )
    return sim, "uncertain", f"unexpected HTTP status {status}"
