"""Slice A: the item domain (roadmap v3.1 section 7.4).

Wraps the Phase 3 scoring engine as a candidate source. Economy candidates are T3 and
live in the standing panel. They become T1 only for: dead with gold and an affordable
component; a purchase that drops below buyback after the buyback time; a key defensive
item affordable right before a known objective window.
"""

from __future__ import annotations

from typing import Any

from core.decide.context import DecisionContext
from core.decide.contracts import (
    DERIVED,
    OBSERVED,
    T1,
    T2,
    T3,
    candidate,
    evidence,
)
from core.decide.domains._shared import item_cost
from core.items import hold_if_unchanged, load_role_pack, recommend
from core.items.roles import load_hero_notes

DEFENSIVE_TAGS = {"save_self", "spell_immunity", "magic_barrier", "basic_dispel"}
OBJECTIVE_TIMERS = {"roshan", "tormentor"}
OBJECTIVE_LEAD_SECONDS = 90
SPIKE_GOLD_GAP = 1000
CONFIDENCE_FROM_STRENGTH = {"strong": "strong", "moderate": "moderate", "close call": "close call"}


def _minutes(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} s"
    return f"{round(seconds / 60)} min"


def _spike_items(ctx: DecisionContext, role: int) -> set[str]:
    """The hero's spike items when its notes list them, else the role's core items."""
    hero = ctx.pack.hero(ctx.state.get("hero_name") or ctx.state.get("hero_id"))
    if isinstance(hero, dict):
        notes = load_hero_notes(str(hero.get("slug") or ""))
        if notes and notes.get("spikes"):
            return {
                str(ctx.pack.item(s).get("key") or s)
                for s in notes["spikes"]
                if isinstance(ctx.pack.item(s), dict)
            }
    return {str(x) for x in load_role_pack(role).get("core_items") or []}


def _item_key(name: str | None) -> str | None:
    if not name:
        return None
    return name if name.startswith("item_") else f"item_{name}"


class ItemsDomain:
    def __init__(self) -> None:
        self.previous: dict[str, Any] | None = None
        self.latest: dict[str, Any] | None = None

    def reset(self) -> None:
        self.previous = None
        self.latest = None

    def __call__(self, ctx: DecisionContext) -> list[dict[str, Any]]:
        state = ctx.state
        rec = recommend(state, ctx.pack, blueprint=ctx.blueprint, previous=self.previous)
        rec = hold_if_unchanged(self.previous, rec, state, ctx.previous)
        self.previous = rec
        self.latest = rec
        game_time = ctx.game_time
        out = [self._main(ctx, rec, game_time)]
        component = self._component(ctx, rec, game_time)
        if component:
            out.append(component)
        spike = self._spike_gap(ctx, rec, game_time)
        if spike:
            out.append(spike)
        return out

    def _main(self, ctx: DecisionContext, rec: dict[str, Any], game_time: int | None) -> dict:
        action = dict(rec.get("action") or {})
        item = _item_key(action.get("item"))
        rows = [
            evidence(r["text"], r.get("fact", DERIVED), str(r.get("ref") or "items"))
            for r in rec.get("why") or []
        ]
        tier, expires, why_now = T3, None, "This is your next purchase."
        preconditions: list[str] = []
        if action.get("type") == "keep_gold":
            gold, cost = ctx.value("gold"), ctx.value("buyback_cost")
            if isinstance(gold, int) and isinstance(cost, int):
                tier, expires = T1, 60
                why_now = "Buying now would drop you below buyback."
                rows.insert(0, evidence(f"You have {gold} gold", OBSERVED, "gsi.gold"))
                rows.insert(1, evidence(f"Buyback costs {cost}", OBSERVED, "gsi.buyback_cost"))
        elif item:
            preconditions = [f"available:{item}", f"not_owned:{item}"]
            promoted = self._objective_promotion(ctx, item)
            if promoted:
                tier, expires = T1, promoted["expires_in"]
                why_now = promoted["why"]
                rows += promoted["evidence"]
        return candidate(
            domain="items",
            action={"type": action.get("type") or "buy_next", "item": item},
            tier=tier,
            headline=str(rec.get("headline") or "No item recommendation yet"),
            why_now=why_now,
            evidence_rows=rows,
            confidence=CONFIDENCE_FROM_STRENGTH.get(str(rec.get("strength")), "low"),
            score=float((rec.get("score_terms") or {}).get("fit") or 0.5),
            game_time=game_time,
            expires_in=expires,
            preconditions=preconditions,
            costs=[str(r.get("text")) for r in rec.get("against") or []],
            uncertainty=list(rec.get("unknowns") or []),
            reconsider_when="the enemy items or your gold change",
            alternatives=list(rec.get("alternatives") or []),
            detail={"item_recommendation": rec},
        )

    def _component(
        self, ctx: DecisionContext, rec: dict[str, Any], game_time: int | None
    ) -> dict[str, Any] | None:
        component = _item_key(rec.get("component_next"))
        cost = item_cost(ctx, component)
        gold = ctx.value("gold")
        if not component or cost is None or not isinstance(gold, int) or gold < cost:
            return None
        display = ctx.pack.display_item(component)
        rows = [
            evidence(f"You have {gold} gold", OBSERVED, "gsi.gold"),
            evidence(f"{display} costs {cost}", DERIVED, "pack.items"),
        ]
        dead = ctx.value("hero_alive") is False
        tier, expires, why = T3, None, f"It is the next part of {rec.get('display')}."
        preconditions = [f"afford:{cost}", f"available:{component}"]
        if dead:
            respawn = ctx.value("respawn_seconds")
            tier = T1
            expires = respawn if isinstance(respawn, int) and respawn > 0 else 15
            why = "You are dead with gold. Buy it now so you lose no time."
            rows.insert(0, evidence("You are dead", OBSERVED, "gsi.hero.alive"))
            preconditions.insert(0, "dead")
        if ctx.value("buyback_cost") is not None and (ctx.game_time or 0) >= 1920:
            preconditions.append(f"keeps_buyback:{cost}")
        return candidate(
            domain="items",
            action={"type": "finish_component", "item": component, "for": rec.get("item")},
            tier=tier,
            headline=f"Buy {display}",
            why_now=why,
            evidence_rows=rows,
            confidence="moderate" if dead else "close call",
            score=0.4,
            game_time=game_time,
            expires_in=expires,
            preconditions=preconditions,
            benefits=[f"Progress toward {rec.get('display')}"],
        )

    def _objective_promotion(self, ctx: DecisionContext, item: str) -> dict[str, Any] | None:
        tags = set(ctx.pack.item_tags.get(item) or [])
        if not tags & DEFENSIVE_TAGS:
            return None
        cost, gold = item_cost(ctx, item), ctx.value("gold")
        if cost is None or not isinstance(gold, int) or gold < cost:
            return None
        objectives = set(ctx.blueprint.get("objectives") or [])
        plan_objectives = (ctx.blueprint.get("next_window") or {}).get("objective")
        for row in ctx.timers.get("timers") or []:
            remaining = row.get("remaining")
            if row.get("id") not in OBJECTIVE_TIMERS or not isinstance(remaining, int):
                continue
            if not 0 < remaining <= OBJECTIVE_LEAD_SECONDS:
                continue
            if objectives and row["id"] not in objectives and plan_objectives != row["id"]:
                continue
            label = row.get("label") or row["id"]
            return {
                "expires_in": remaining,
                "why": f"{label} is in {remaining} s and you can afford it now.",
                "evidence": [
                    evidence(f"{label} in {remaining} s", DERIVED, f"timers.{row['id']}"),
                    evidence(f"You have {gold} gold", OBSERVED, "gsi.gold"),
                ],
            }
        return None

    def _spike_gap(
        self, ctx: DecisionContext, rec: dict[str, Any], game_time: int | None
    ) -> dict[str, Any] | None:
        """Slice B: "Your spike is N gold away; keep farming before joining"."""
        role = ctx.role
        item = rec.get("item")
        if role not in {1, 2} or not item or ctx.value("hero_alive") is False:
            return None
        if str(item).removeprefix("item_") not in _spike_items(ctx, role):
            return None
        cost, gold, gpm = item_cost(ctx, _item_key(item)), ctx.value("gold"), ctx.value("gpm")
        if cost is None or not isinstance(gold, int):
            return None
        gap = cost - gold
        if not 0 < gap <= SPIKE_GOLD_GAP:
            return None
        rows = [
            evidence(f"You have {gold} gold", OBSERVED, "gsi.gold"),
            evidence(f"{rec.get('display')} costs {cost}", DERIVED, "pack.items"),
        ]
        eta = None
        if isinstance(gpm, int) and gpm > 0:
            eta = int(gap * 60 / gpm)
            rows.append(evidence(f"Income {gpm} gold per minute", OBSERVED, "gsi.gpm"))
        spike = ctx.blueprint.get("power_spike")
        if spike:
            rows.append(evidence(f"Your plan's power spike: {spike}", DERIVED, "blueprint"))
        when = f", about {_minutes(eta)}" if eta is not None else ""
        return candidate(
            domain="readiness",
            action={"type": "farm_to_spike", "item": _item_key(item)},
            tier=T2,
            headline=f"{rec.get('display')}: {gap} gold to go{when}. Keep farming lanes and "
            "camps until you have it",
            why_now="It is your next power spike. Fights you take before it are weaker and "
            "cost farm.",
            evidence_rows=rows,
            confidence="close call",
            score=0.45,
            game_time=game_time,
            expires_in=eta if eta is not None else 60,
            preconditions=["alive"],
            reconsider_when="the item is bought or a fight starts near you",
        )
