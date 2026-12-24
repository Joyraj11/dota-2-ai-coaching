"""One arbitration point (roadmap v3.1 sections 5.2, 5.3 and 7.1).

Urgency tiers first, vetoes second, scores only within a tier. Only this module turns
candidates into a recommendation. Domains return candidates and never publish.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from core.decide.constraints import failed_precondition
from core.decide.context import DecisionContext
from core.decide.contracts import (
    CONFIDENCE_RANK,
    DECISION_RESULT_SCHEMA,
    T2,
    T3,
    TIER_MIN_CONFIDENCE,
    abstention,
    only_assumed,
    recommendation,
)

Domain = Callable[[DecisionContext], list[dict[str, Any]]]
ECONOMY_DOMAINS = {"items"}


def abstain_reason(ctx: DecisionContext) -> str | None:
    state = ctx.state
    if state.get("spectating"):
        return "spectating"
    if state.get("stale"):
        return "stale"
    if state.get("phase") in {"unsupported", "idle"}:
        return "not in a coached match"
    if state.get("hero_name") is None:
        return "own hero is unknown"
    return None


def rank_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (row["tier"], -CONFIDENCE_RANK[row["confidence"]], -row["score"], row["id"])


def decide(ctx: DecisionContext, domains: dict[str, Domain]) -> dict[str, Any]:
    game_time = ctx.game_time
    reason = abstain_reason(ctx)
    candidates: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    # Abstaining blanks the Now line only. Standing panels still fill, except while
    # spectating, when coaching is off.
    if not ctx.state.get("spectating"):
        for name, domain in domains.items():
            try:
                produced = domain(ctx) or []
            except Exception as error:  # noqa: BLE001 - a domain must not stop the cycle
                errors.append({"domain": name, "error": f"{type(error).__name__}: {error}"})
                continue
            candidates.extend(produced)

    survivors: list[dict[str, Any]] = []
    for row in candidates:
        why = failed_precondition(ctx, row)
        if why:
            rejected.append({"id": row["id"], "domain": row["domain"], "reason": why})
            continue
        if row["tier"] < T2 and only_assumed(row):
            # Assumed facts never trigger an urgent message alone.
            row = {**row, "tier": T2, "demoted": "assumed evidence only"}
        survivors.append(row)
    survivors.sort(key=rank_key)

    now: dict[str, Any]
    if reason is not None:
        now = abstention(reason, game_time=game_time)
    elif ctx.state.get("paused"):
        now = abstention("paused", game_time=game_time)
    else:
        urgent = [row for row in survivors if row["tier"] < T3]
        if not urgent:
            now = abstention("nothing urgent", game_time=game_time)
        else:
            top = urgent[0]
            same_tier = [row for row in urgent if row["tier"] == top["tier"]]
            minimum = TIER_MIN_CONFIDENCE[top["tier"]]
            if CONFIDENCE_RANK[top["confidence"]] < CONFIDENCE_RANK[minimum]:
                now = abstention(
                    f"top {top['domain']} candidate is only {top['confidence']}",
                    game_time=game_time,
                )
            else:
                now = recommendation(
                    top,
                    others=same_tier[1:],
                    game_time=game_time,
                    blueprint_version=ctx.blueprint.get("version"),
                    patch=ctx.pack.patch,
                )

    # The standing "next item" panel: the item engine's main pick, else any item candidate.
    items = [r for r in survivors if r["domain"] in ECONOMY_DOMAINS]
    main = [r for r in items if r["detail"].get("item_recommendation")]
    economy = (main or items or [None])[0]
    panels = {
        "plan": _plan_panel(ctx.blueprint),
        "economy": economy,
        "timers": ctx.timers,
    }
    result = {
        "schema": DECISION_RESULT_SCHEMA,
        "game_time": game_time,
        "now": now,
        "panels": panels,
        "candidates": [_brief(row) for row in survivors],
        "rejected": rejected,
        "errors": errors,
    }
    result["cycle_id"] = cycle_id(result)
    return result


def _plan_panel(blueprint: dict[str, Any]) -> dict[str, Any]:
    return {
        "version": blueprint.get("version"),
        "stub": bool(blueprint.get("stub")),
        "we_win_by": (blueprint.get("we_win_by") or {}).get("name")
        or (blueprint.get("we_win_by") or {}).get("text"),
        "your_job_now": blueprint.get("your_job_now"),
        "power_spike": blueprint.get("power_spike"),
        "changed_because": (blueprint.get("changed_because") or {}).get("text"),
    }


def _brief(row: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "id",
        "domain",
        "tier",
        "game_phase",
        "headline",
        "confidence",
        "score",
        "expires_at_game_time",
    )
    out = {key: row.get(key) for key in keys}
    if row.get("demoted"):
        out["demoted"] = row["demoted"]
    return out


def result_signature(result: dict[str, Any]) -> str:
    """What the player could see change: the now line, the economy panel, the rejections."""
    now = result.get("now") or {}
    economy = (result.get("panels") or {}).get("economy") or {}
    blob = json.dumps(
        {
            "now": now.get("id") or now.get("reason"),
            "economy": economy.get("id"),
            "candidates": [c["id"] for c in result.get("candidates") or []],
            "rejected": [(r["id"], r["reason"]) for r in result.get("rejected") or []],
        },
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def cycle_id(result: dict[str, Any]) -> str:
    return f"{result.get('game_time')}:{result_signature(result)}"
