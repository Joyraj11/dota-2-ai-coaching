"""Seed corrective candidates (roadmap v3.1 section 7.7).

Dead with gold and purchases that would remove buyback are in the item domain. Here:
no TP scroll after laning, and unspent gold for a sustained time.
"""

from __future__ import annotations

from typing import Any

from core.decide.context import DecisionContext
from core.decide.contracts import DERIVED, OBSERVED, T1, T2, candidate, evidence

LANING_ENDS = 600
TP_COST = 100
UNSPENT_GOLD = 2000
UNSPENT_SECONDS = 60


class CorrectiveDomain:
    def __init__(self) -> None:
        self.rich_since: int | None = None

    def reset(self) -> None:
        self.__init__()  # type: ignore[misc]

    def __call__(self, ctx: DecisionContext) -> list[dict[str, Any]]:
        out = []
        for build in (self._no_tp, self._unspent):
            row = build(ctx)
            if row:
                out.append(row)
        return out

    def _no_tp(self, ctx: DecisionContext) -> dict[str, Any] | None:
        game_time, gold = ctx.game_time, ctx.value("gold")
        items = ctx.value("items")
        if game_time is None or game_time < LANING_ENDS or not isinstance(items, dict):
            return None
        tp = items.get("teleport0")
        if not isinstance(tp, dict) or tp.get("name") not in (None, "empty"):
            return None
        if not isinstance(gold, int) or gold < TP_COST:
            return None
        return candidate(
            domain="corrective",
            action={"type": "buy_tp"},
            tier=T1,
            headline="Buy a TP scroll",
            why_now="After laning, a TP is how you join defences and objectives.",
            evidence_rows=[
                evidence("Your TP slot is empty", OBSERVED, "gsi.items.teleport0"),
                evidence(f"You have {gold} gold", OBSERVED, "gsi.gold"),
            ],
            confidence="moderate",
            score=0.55,
            game_time=game_time,
            expires_in=60,
            preconditions=[f"afford:{TP_COST}"],
        )

    def _unspent(self, ctx: DecisionContext) -> dict[str, Any] | None:
        game_time, gold = ctx.game_time, ctx.value("gold")
        if game_time is None or not isinstance(gold, int):
            return None
        if gold < UNSPENT_GOLD:
            self.rich_since = None
            return None
        if self.rich_since is None or self.rich_since > game_time:
            self.rich_since = game_time
        held = game_time - self.rich_since
        if held < UNSPENT_SECONDS:
            return None
        cost = ctx.value("buyback_cost")
        if isinstance(cost, int) and game_time >= 1920 and gold - UNSPENT_GOLD < cost:
            return None  # Late game: the gold is buyback.
        return candidate(
            domain="corrective",
            action={"type": "spend_gold"},
            tier=T2,
            headline=f"You have held {gold} gold for {held} s: spend it",
            why_now="Unspent gold is lost if you die and does nothing for you now.",
            evidence_rows=[
                evidence(f"You have {gold} gold", OBSERVED, "gsi.gold"),
                evidence(f"Above {UNSPENT_GOLD} for {held} s", DERIVED, "decide.corrective"),
            ],
            confidence="moderate",
            score=0.5,
            game_time=game_time,
            expires_in=60,
        )
