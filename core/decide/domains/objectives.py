"""Slice C: objectives and defence (roadmap v3.1 section 7.6).

Defence reads own buildings only. Enemy numbers are unknown, so a defend message is
capped at moderate confidence and says so.
"""

from __future__ import annotations

from typing import Any

from core.decide.context import DecisionContext
from core.decide.contracts import DERIVED, OBSERVED, T1, candidate, evidence
from core.decide.domains._shared import side_of

PREPARE_SECONDS = 90
AEGIS_SECONDS = 60
TRADE_PLANS = {"split_push", "tempo_snowball"}
TIMER_OBJECTIVES = {"roshan": {"roshan", "roshan_late"}, "tormentor": {"tormentor"}}


def _building_name(name: str) -> str:
    text = name.replace("dota_goodguys_", "").replace("dota_badguys_", "")
    text = text.replace("good_", "").replace("bad_", "").replace("_", " ")
    return text.replace("rax", "barracks").replace("fort", "Ancient")


class ObjectivesDomain:
    def __init__(self) -> None:
        self.falling: dict[str, int] = {}  # building -> consecutive drops
        self.last_health: dict[str, int] = {}
        self.aegis_at: int | None = None
        self.seen_events = 0

    def reset(self) -> None:
        self.__init__()  # type: ignore[misc]

    def __call__(self, ctx: DecisionContext) -> list[dict[str, Any]]:
        out = []
        defend = self._defend(ctx)
        if defend:
            out.append(defend)
        out += self._prepare(ctx)
        aegis = self._aegis(ctx)
        if aegis:
            out.append(aegis)
        return out

    def _defend(self, ctx: DecisionContext) -> dict[str, Any] | None:
        buildings = ctx.value("buildings")
        if not isinstance(buildings, dict):
            return None
        worst: tuple[str, int, int] | None = None
        for name, block in buildings.items():
            if not isinstance(block, dict) or "tower" not in name and "rax" not in name:
                continue
            health, top = block.get("health"), block.get("max_health")
            if not isinstance(health, int) or health <= 0:
                continue
            before = self.last_health.get(name)
            self.last_health[name] = health
            if before is not None and health < before:
                self.falling[name] = self.falling.get(name, 0) + 1
            elif before is not None:
                self.falling[name] = 0
            if self.falling.get(name, 0) >= 2 and (worst is None or health < worst[1]):
                worst = (name, health, top if isinstance(top, int) else 0)
        if worst is None:
            return None
        name, health, top = worst
        label = _building_name(name)
        rows = [
            evidence(f"Our {label} is losing health ({health}/{top})", OBSERVED, "gsi.buildings"),
            evidence("Enemy numbers are unknown", DERIVED, "policy.observable"),
        ]
        plan = (ctx.blueprint.get("we_win_by") or {}).get("plan")
        if plan in TRADE_PLANS:
            rows.append(
                evidence(
                    f"The plan ({ctx.blueprint['we_win_by'].get('name')}) prefers trading",
                    DERIVED,
                    "blueprint.we_win_by",
                )
            )
            return candidate(
                domain="objectives",
                action={"type": "trade_instead", "building": name},
                tier=T1,
                headline=f"Our {label} is under attack: trade, push elsewhere instead",
                why_now="Your plan wins by pressure, not by defending.",
                evidence_rows=rows,
                confidence="close call",
                score=0.55,
                game_time=ctx.game_time,
                expires_in=20,
                preconditions=["alive"],
                uncertainty=["Enemy numbers are unknown"],
            )
        return candidate(
            domain="objectives",
            action={"type": "tp_defend", "building": name},
            tier=T1,
            headline=f"Our {label} is under attack: TP to defend if it is safe",
            why_now="The building is losing health now.",
            evidence_rows=rows,
            confidence="moderate",
            score=0.6,
            game_time=ctx.game_time,
            expires_in=20,
            preconditions=["alive", "tp_ready"],
            uncertainty=["Enemy numbers are unknown", "Travel distance is not estimated yet"],
            reconsider_when="the building stops losing health",
        )

    def _prepare(self, ctx: DecisionContext) -> list[dict[str, Any]]:
        if ctx.value("hero_alive") is not True:
            return []
        pct = ctx.value("health_pct")
        if isinstance(pct, float) and pct < 0.5:
            return []
        wanted = set(ctx.blueprint.get("objectives") or [])
        out = []
        for row in ctx.timers.get("timers") or []:
            names = TIMER_OBJECTIVES.get(str(row.get("id")))
            remaining = row.get("remaining")
            if not names or not isinstance(remaining, int) or not 0 < remaining <= PREPARE_SECONDS:
                continue
            if wanted and not names & wanted:
                continue
            label = row.get("label") or row["id"]
            rows = [evidence(f"{label} in {remaining} s", DERIVED, f"timers.{row['id']}")]
            if isinstance(pct, float):
                rows.append(evidence(f"Health {round(pct * 100)}%", DERIVED, "gsi.health"))
            if wanted:
                rows.append(evidence(f"The plan names {label}", DERIVED, "blueprint.objectives"))
            out.append(
                candidate(
                    domain="objectives",
                    action={"type": "prepare_objective", "objective": row["id"]},
                    tier=T1,
                    headline=f"Prepare for {label} in {remaining} s",
                    why_now="The window opens soon and the plan wants it.",
                    evidence_rows=rows,
                    confidence="moderate" if wanted else "close call",
                    score=0.5,
                    game_time=ctx.game_time,
                    expires_in=remaining,
                    preconditions=["alive"],
                )
            )
        return out

    def _aegis(self, ctx: DecisionContext) -> dict[str, Any] | None:
        events = ctx.events
        if self.seen_events > len(events):
            self.seen_events = 0
        team = ctx.value("team")
        for event in events[self.seen_events :]:
            if event.get("kind") != "aegis_picked_up":
                continue
            data = event.get("data") or {}
            if side_of(data.get("killed_by_team") or data.get("team"), team) == "ours":
                self.aegis_at = event.get("game_time")
        self.seen_events = len(events)
        game_time = ctx.game_time
        if self.aegis_at is None or game_time is None:
            return None
        age = game_time - int(self.aegis_at)
        if age < 0 or age > AEGIS_SECONDS:
            return None
        plan = ctx.blueprint.get("we_win_by") or {}
        what = plan.get("phase_text") or "push or fight while it lasts"
        return candidate(
            domain="objectives",
            action={"type": "use_aegis"},
            tier=T1,
            headline=f"Aegis is ours: {what}",
            why_now="The Aegis window is the best time to take risks for the plan.",
            evidence_rows=[evidence("Our team took the Aegis", OBSERVED, "gsi.events")],
            confidence="moderate",
            score=0.6,
            game_time=game_time,
            expires_in=AEGIS_SECONDS - age,
        )
