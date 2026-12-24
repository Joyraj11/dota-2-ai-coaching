"""Decision contracts (roadmap v3.1 section 7.2): candidate.v1, recommendation.v2, results.

Confidence is a word, never a percentage. Every candidate carries evidence with a fact
kind (observed, entered, derived, assumed) and a reference.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from core.phases import game_phase
from core.state.models import ASSUMED, DERIVED, ENTERED, OBSERVED

CANDIDATE_SCHEMA = 1
RECOMMENDATION_SCHEMA = 2
DECISION_RESULT_SCHEMA = 1
RULES_VERSION = "decide-1"

T0, T1, T2, T3 = 0, 1, 2, 3
TIER_NAMES = {T0: "survive", T1: "window", T2: "strategic", T3: "economy"}
CONFIDENCE = ("low", "close call", "moderate", "strong")
CONFIDENCE_RANK = {name: index for index, name in enumerate(CONFIDENCE)}
# A tier's top candidate below this confidence means the arbiter abstains for that tier.
TIER_MIN_CONFIDENCE = {T0: "moderate", T1: "moderate", T2: "close call", T3: "low"}
FACT_KINDS = (OBSERVED, ENTERED, DERIVED, ASSUMED)
DOMAINS = ("items", "readiness", "objectives", "corrective")


def evidence(text: str, fact: str, ref: str, source: str | None = None) -> dict[str, Any]:
    if fact not in FACT_KINDS:
        raise ValueError(f"unknown fact kind {fact}")
    row = {"text": text, "fact": fact, "ref": ref}
    if source:
        row["source"] = source
    return row


def candidate(
    *,
    domain: str,
    action: dict[str, Any],
    tier: int,
    headline: str,
    why_now: str,
    evidence_rows: list[dict[str, Any]],
    confidence: str,
    score: float = 0.5,
    game_time: int | None = None,
    expires_in: int | None = None,
    preconditions: list[str] | None = None,
    benefits: list[str] | None = None,
    costs: list[str] | None = None,
    risks: list[str] | None = None,
    assumptions: list[str] | None = None,
    uncertainty: list[str] | None = None,
    reconsider_when: str | None = None,
    alternatives: list[dict[str, Any]] | None = None,
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if domain not in DOMAINS:
        raise ValueError(f"unknown domain {domain}")
    if tier not in TIER_NAMES:
        raise ValueError(f"unknown tier {tier}")
    if confidence not in CONFIDENCE_RANK:
        raise ValueError(f"unknown confidence {confidence}")
    expires = None
    if expires_in is not None and game_time is not None:
        expires = int(game_time) + int(expires_in)
    row = {
        "schema": CANDIDATE_SCHEMA,
        "domain": domain,
        "action": dict(action),
        "tier": tier,
        "horizon": TIER_NAMES[tier],
        "game_phase": game_phase(game_time),
        "expires_at_game_time": expires,
        "headline": headline,
        "why_now": why_now,
        "preconditions": list(preconditions or []),
        "benefits": list(benefits or []),
        "costs": list(costs or []),
        "risks": list(risks or []),
        "evidence": list(evidence_rows),
        "assumptions": list(assumptions or []),
        "confidence": confidence,
        "uncertainty": list(uncertainty or []),
        "score": round(float(score), 4),
        "reconsider_when": reconsider_when,
        "alternatives": list(alternatives or []),
        "detail": dict(detail or {}),
    }
    row["id"] = candidate_id(row)
    return row


def candidate_id(row: dict[str, Any]) -> str:
    """Stable id from domain and action, so the same advice keeps the same id."""
    blob = json.dumps({"d": row["domain"], "a": row["action"]}, sort_keys=True)
    return f"{row['domain']}:{hashlib.sha256(blob.encode()).hexdigest()[:12]}"


def evidence_signature(row: dict[str, Any]) -> str:
    """Changes when the action or its evidence changes. Used to avoid repeats."""
    texts = sorted(e.get("text", "") for e in row.get("evidence") or [])
    blob = json.dumps({"a": row.get("action"), "e": texts}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def only_assumed(row: dict[str, Any]) -> bool:
    facts = [e.get("fact") for e in row.get("evidence") or []]
    return not facts or all(f == ASSUMED for f in facts)


def recommendation(
    chosen: dict[str, Any],
    *,
    others: list[dict[str, Any]],
    game_time: int | None,
    blueprint_version: int | None,
    patch: str,
) -> dict[str, Any]:
    benefit = chosen["benefits"][0] if chosen["benefits"] else None
    tradeoff = chosen["costs"][0] if chosen["costs"] else None
    unknowns = sorted(set(chosen.get("uncertainty") or []))
    return {
        "schema": RECOMMENDATION_SCHEMA,
        "id": chosen["id"],
        "candidate": chosen["id"],
        "domain": chosen["domain"],
        "tier": chosen["tier"],
        "game_phase": chosen.get("game_phase") or game_phase(game_time),
        "action": chosen["action"],
        "headline": chosen["headline"],
        "why_now": chosen["why_now"],
        "expected_benefit": benefit,
        "main_tradeoff": tradeoff,
        "evidence": chosen["evidence"],
        "confidence": chosen["confidence"],
        "reconsider_when": chosen.get("reconsider_when"),
        "alternatives": [
            {"id": o["id"], "headline": o["headline"], "domain": o["domain"]} for o in others[:2]
        ]
        or chosen.get("alternatives", []),
        "unknowns": unknowns,
        "expires_at_game_time": chosen.get("expires_at_game_time"),
        "game_time": game_time,
        "blueprint_version": blueprint_version,
        "rules_version": RULES_VERSION,
        "patch": patch,
    }


def abstention(reason: str, *, game_time: int | None) -> dict[str, Any]:
    return {
        "schema": RECOMMENDATION_SCHEMA,
        "abstain": True,
        "reason": reason,
        "game_time": game_time,
    }


__all__ = [
    "ASSUMED",
    "CANDIDATE_SCHEMA",
    "CONFIDENCE",
    "CONFIDENCE_RANK",
    "DECISION_RESULT_SCHEMA",
    "DERIVED",
    "DOMAINS",
    "ENTERED",
    "OBSERVED",
    "RECOMMENDATION_SCHEMA",
    "RULES_VERSION",
    "T0",
    "T1",
    "T2",
    "T3",
    "TIER_MIN_CONFIDENCE",
    "TIER_NAMES",
    "abstention",
    "candidate",
    "evidence",
    "evidence_signature",
    "only_assumed",
    "recommendation",
]
