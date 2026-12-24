"""Slice B: readiness and power spikes (roadmap v3.1 section 7.5).

Own-hero data plus the blueprint only. Wording says what the player has and what the
plan needs; it never claims a fight is happening or where enemies are.
"""

from __future__ import annotations

from typing import Any

from core.decide.context import DecisionContext
from core.decide.contracts import DERIVED, OBSERVED, T0, T1, T2, candidate, evidence
from core.decide.domains._shared import REGEN_ITEMS, inventory, item_cost, ready, ultimate

SPIKE_LEVELS = (6, 12, 18)
SPIKE_SECONDS = 60
KEY_ITEM_COST = 2000
ULT_COOLDOWN_WARN = 20
LOW_HP = 0.30
# Own HP falling this much between two cycles reads as "probably fighting": stay quiet.
FIGHTING_DROP = 0.15
KEY_ACTIVE_TAGS = {"spell_immunity", "mobility", "save_self"}
FIGHT_PLANS = {"teamfight_combo", "pickoff_choke", "deathball_push", "roshan_control"}


CHARGED = {"item_magic_wand", "item_magic_stick", "item_bottle"}


def _usable(entry: dict[str, Any]) -> bool:
    if entry.get("name") in CHARGED:
        charges = entry.get("charges")
        return isinstance(charges, int) and charges > 0
    cooldown = entry.get("cooldown")
    return not (isinstance(cooldown, int) and cooldown > 0)


class ReadinessDomain:
    def __init__(self) -> None:
        self.last_level: int | None = None
        self.spike: dict[str, Any] | None = None  # {"what", "at", "fact_ref"}
        self.seen_events = 0

    def reset(self) -> None:
        self.__init__()  # type: ignore[misc]

    def __call__(self, ctx: DecisionContext) -> list[dict[str, Any]]:
        self._note_spikes(ctx)
        out = []
        for build in (self._at_spike, self._ult_cooldown, self._key_active, self._low_hp):
            row = build(ctx)
            if row:
                out.append(row)
        return out

    def _note_spikes(self, ctx: DecisionContext) -> None:
        game_time = ctx.game_time
        level = ctx.value("hero_level")
        if isinstance(level, int):
            if self.last_level is not None and game_time is not None:
                for mark in SPIKE_LEVELS:
                    if self.last_level < mark <= level:
                        self.spike = {
                            "what": f"level {mark}",
                            "at": game_time,
                            "ref": "gsi.hero.level",
                        }
            self.last_level = level
        events = ctx.events
        if self.seen_events > len(events):
            self.seen_events = 0
        for event in events[self.seen_events :]:
            if event.get("kind") not in {"item_bought", "item_combined", "item_delivered"}:
                continue
            for name in (event.get("data") or {}).get("items") or []:
                cost = item_cost(ctx, name)
                at = event.get("game_time")
                if isinstance(cost, int) and cost >= KEY_ITEM_COST and isinstance(at, int):
                    self.spike = {
                        "what": ctx.pack.display_item(name),
                        "at": at,
                        "ref": "events.item",
                    }
        self.seen_events = len(events)

    def _at_spike(self, ctx: DecisionContext) -> dict[str, Any] | None:
        game_time = ctx.game_time
        if not self.spike or game_time is None:
            return None
        age = game_time - int(self.spike["at"])
        if age < 0 or age > SPIKE_SECONDS or ctx.value("hero_alive") is False:
            return None
        ult = ultimate(ctx)
        if ready(ult) is False:
            return None
        plan = ctx.blueprint
        objective = (plan.get("next_window") or {}).get("text")
        job = plan.get("we_win_by", {}).get("phase_text") or plan.get("your_job_now")
        target = objective or job or "use it with the team"
        rows = [evidence(f"You reached {self.spike['what']}", OBSERVED, self.spike["ref"])]
        if ready(ult):
            rows.append(evidence("Your ultimate is ready", OBSERVED, "gsi.abilities"))
        if plan.get("power_spike"):
            rows.append(evidence(f"Your plan's spike: {plan['power_spike']}", DERIVED, "blueprint"))
        return candidate(
            domain="readiness",
            action={"type": "use_spike", "spike": self.spike["what"]},
            tier=T1,
            headline=f"You are at your spike ({self.spike['what']}): {target}",
            why_now="A spike is worth most right after you reach it.",
            evidence_rows=rows,
            confidence="moderate" if ready(ult) else "close call",
            score=0.7,
            game_time=game_time,
            expires_in=SPIKE_SECONDS - age,
            preconditions=["alive"],
            reconsider_when="your ultimate or key item goes on cooldown",
        )

    def _ult_cooldown(self, ctx: DecisionContext) -> dict[str, Any] | None:
        ult = ultimate(ctx)
        if not ult or not isinstance(ult.get("cooldown"), int):
            return None
        cooldown = int(ult["cooldown"])
        if cooldown < ULT_COOLDOWN_WARN or (ult.get("level") or 0) <= 0:
            return None
        plan = (ctx.blueprint.get("we_win_by") or {}).get("plan")
        fights = plan in FIGHT_PLANS
        rows = [evidence(f"Ultimate cooldown {cooldown} s", OBSERVED, "gsi.abilities")]
        if fights:
            name = ctx.blueprint.get("we_win_by", {}).get("name")
            rows.append(
                evidence(
                    f"The plan ({name}) needs fights with ultimates", DERIVED, "blueprint.we_win_by"
                )
            )
        return candidate(
            domain="readiness",
            action={"type": "wait_for_ultimate"},
            tier=T2,
            headline=f"Your ultimate is back in {cooldown} s; do not force a fight before then",
            why_now="Fights without your ultimate are weaker.",
            evidence_rows=rows,
            confidence="moderate" if fights else "close call",
            score=0.5 if fights else 0.3,
            game_time=ctx.game_time,
            expires_in=cooldown,
            preconditions=["alive"],
        )

    def _key_active(self, ctx: DecisionContext) -> dict[str, Any] | None:
        for name, entry in inventory(ctx).items():
            tags = set(ctx.pack.item_tags.get(name) or [])
            cooldown = entry.get("cooldown")
            if not tags & KEY_ACTIVE_TAGS or not isinstance(cooldown, int) or cooldown < 10:
                continue
            display = ctx.pack.display_item(name)
            return candidate(
                domain="readiness",
                action={"type": "wait_for_item", "item": name},
                tier=T2,
                headline=f"{display} is on cooldown for {cooldown} s",
                why_now="Your key active is not ready.",
                evidence_rows=[evidence(f"{display} cooldown {cooldown} s", OBSERVED, "gsi.items")],
                confidence="close call",
                score=0.35,
                game_time=ctx.game_time,
                expires_in=cooldown,
                preconditions=["alive"],
            )
        return None

    def _low_hp(self, ctx: DecisionContext) -> dict[str, Any] | None:
        pct = ctx.value("health_pct")
        if not isinstance(pct, float) or pct >= LOW_HP or ctx.value("hero_alive") is not True:
            return None
        previous = ctx.previous or {}
        before_hp, before_top = previous.get("health"), previous.get("max_health")
        known = isinstance(before_hp, int) and isinstance(before_top, int) and before_top > 0
        if known and before_hp / before_top - pct >= FIGHTING_DROP:
            return None  # Probably fighting: a message now would distract.
        owned = inventory(ctx)
        regen = [name for name in REGEN_ITEMS if name in owned and _usable(owned[name])]
        rows = [evidence(f"Health {round(pct * 100)}%", DERIVED, "gsi.health/max_health")]
        if regen:
            name = regen[0]
            display = ctx.pack.display_item(name)
            rows.append(evidence(f"You carry {display}", OBSERVED, "gsi.items"))
            headline, action = f"Use {display}: you are low", {"type": "use_regen", "item": name}
        else:
            headline, action = "You are low with no regen: go back or heal", {"type": "go_back"}
        return candidate(
            domain="readiness",
            action=action,
            tier=T0,
            headline=headline,
            why_now="Low health with no recent heavy damage.",
            evidence_rows=rows,
            confidence="moderate",
            score=0.8,
            game_time=ctx.game_time,
            expires_in=10,
            preconditions=["alive"],
        )
