"""Decision context (roadmap v3.1 section 7.1 step 2): each fact with value, kind and source.

Domains read facts from here, not from raw state, so every claim can name its kind.
Missing data is unknown, never zero or false.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.knowledge.pack import PatchPack
from core.state.models import DERIVED, ENTERED, OBSERVED

OBSERVED_FIELDS = (
    "game_time",
    "clock_time",
    "paused",
    "daytime",
    "team",
    "hero_name",
    "hero_level",
    "hero_alive",
    "health",
    "max_health",
    "mana",
    "max_mana",
    "respawn_seconds",
    "buyback_cost",
    "buyback_cooldown",
    "gold",
    "gpm",
    "last_hits",
    "deaths",
    "items",
    "abilities",
    "buildings",
    "radiant_score",
    "dire_score",
    "status",
)
ENTERED_FIELDS = ("entered_role", "entered_mode", "entered_heroes", "entered_items")


@dataclass
class Fact:
    value: Any
    kind: str
    source: str

    @property
    def known(self) -> bool:
        return self.value is not None


@dataclass
class DecisionContext:
    state: dict[str, Any]
    pack: PatchPack
    blueprint: dict[str, Any]
    timers: dict[str, Any]
    facts: dict[str, Fact] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    previous: dict[str, Any] | None = None  # previous state, for trends

    def fact(self, name: str) -> Fact:
        return self.facts.get(name) or Fact(None, DERIVED, "missing")

    def value(self, name: str) -> Any:
        return self.fact(name).value

    @property
    def game_time(self) -> int | None:
        value = self.state.get("clock_time")
        return value if isinstance(value, int) else None

    @property
    def role(self) -> int | None:
        role = self.state.get("entered_role")
        return role if role in {1, 2, 3, 4, 5} else None


def build_context(
    state: dict[str, Any],
    pack: PatchPack,
    *,
    blueprint: dict[str, Any],
    timers: dict[str, Any],
    events: list[Any] | None = None,
    previous: dict[str, Any] | None = None,
) -> DecisionContext:
    facts: dict[str, Fact] = {}
    for name in OBSERVED_FIELDS:
        facts[name] = Fact(state.get(name), OBSERVED, f"gsi.{name}")
    for name in ENTERED_FIELDS:
        facts[name] = Fact(state.get(name), ENTERED, f"entered.{name}")
    health, top = state.get("health"), state.get("max_health")
    if isinstance(health, int) and isinstance(top, int) and top > 0:
        facts["health_pct"] = Fact(health / top, DERIVED, "gsi.health/max_health")
    mana, mana_top = state.get("mana"), state.get("max_mana")
    if isinstance(mana, int) and isinstance(mana_top, int) and mana_top > 0:
        facts["mana_pct"] = Fact(mana / mana_top, DERIVED, "gsi.mana/max_mana")
    team = state.get("team")
    radiant, dire = state.get("radiant_score"), state.get("dire_score")
    if team in {"radiant", "dire"} and isinstance(radiant, int) and isinstance(dire, int):
        lead = radiant - dire if team == "radiant" else dire - radiant
        facts["kill_lead"] = Fact(lead, DERIVED, "gsi.map.score")
    rows = [e.to_dict() if hasattr(e, "to_dict") else dict(e) for e in events or []]
    return DecisionContext(
        state=state,
        pack=pack,
        blueprint=blueprint,
        timers=timers,
        facts=facts,
        events=rows,
        previous=previous,
    )
