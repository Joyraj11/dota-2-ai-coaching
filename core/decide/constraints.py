"""Hard constraints shared by every domain (roadmap v3.1 sections 5.3 and 7.4).

A candidate lists named preconditions. Each is checked here against observed facts.
A failing precondition rejects the candidate with a reason; no score overrides it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from core.decide.context import DecisionContext

Check = Callable[[DecisionContext, str], str | None]


def _owned(ctx: DecisionContext) -> set[str]:
    items = ctx.state.get("items") or {}
    owned = set()
    if isinstance(items, dict):
        for slot, entry in items.items():
            if slot.startswith(("slot", "stash", "neutral")) and isinstance(entry, dict):
                name = entry.get("name")
                if name and name != "empty":
                    owned.add(str(name))
    return owned


def _alive(ctx: DecisionContext, _arg: str) -> str | None:
    alive = ctx.value("hero_alive")
    if alive is None:
        return "hero alive state is unknown"
    return None if alive else "you are dead"


def _dead(ctx: DecisionContext, _arg: str) -> str | None:
    return None if ctx.value("hero_alive") is False else "you are not dead"


def _afford(ctx: DecisionContext, arg: str) -> str | None:
    gold = ctx.value("gold")
    if not isinstance(gold, int):
        return "gold is unknown"
    return None if gold >= int(arg) else f"needs {arg} gold"


def _not_owned(ctx: DecisionContext, arg: str) -> str | None:
    key = arg if arg.startswith("item_") else f"item_{arg}"
    return "already owned" if key in _owned(ctx) else None


def _available(ctx: DecisionContext, arg: str) -> str | None:
    key = arg if arg.startswith("item_") else f"item_{arg}"
    removed = set(ctx.pack.data.get("removed_items") or [])
    if key in removed or key.removeprefix("item_") in removed:
        return "removed this patch"
    return None


def _tp_ready(ctx: DecisionContext, _arg: str) -> str | None:
    items = ctx.state.get("items") or {}
    tp = items.get("teleport0") if isinstance(items, dict) else None
    if not isinstance(tp, dict) or tp.get("name") in (None, "empty"):
        return "no teleport scroll"
    cooldown = tp.get("cooldown")
    if isinstance(cooldown, int) and cooldown > 0:
        return f"teleport on cooldown for {cooldown} s"
    return None


def _keeps_buyback(ctx: DecisionContext, arg: str) -> str | None:
    gold, cost = ctx.value("gold"), ctx.value("buyback_cost")
    if not isinstance(gold, int) or not isinstance(cost, int):
        return None
    return "would drop below buyback" if gold - int(arg) < cost else None


CHECKS: dict[str, Check] = {
    "alive": _alive,
    "dead": _dead,
    "afford": _afford,
    "not_owned": _not_owned,
    "available": _available,
    "tp_ready": _tp_ready,
    "keeps_buyback": _keeps_buyback,
}


def failed_precondition(ctx: DecisionContext, row: dict[str, Any]) -> str | None:
    for text in row.get("preconditions") or []:
        name, _, arg = str(text).partition(":")
        check = CHECKS.get(name)
        if check is None:
            return f"unknown precondition {name}"
        reason = check(ctx, arg)
        if reason:
            return reason
    expires = row.get("expires_at_game_time")
    if isinstance(expires, int) and ctx.game_time is not None and ctx.game_time > expires:
        return "expired"
    return None
