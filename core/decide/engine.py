"""Decision Intelligence Engine (roadmap v3.1 section 7): one cycle, one result."""

from __future__ import annotations

from typing import Any

from core.attention import AttentionManager
from core.decide.arbiter import decide
from core.decide.context import build_context
from core.decide.domains.corrective import CorrectiveDomain
from core.decide.domains.items import ItemsDomain
from core.decide.domains.objectives import ObjectivesDomain
from core.decide.domains.readiness import ReadinessDomain
from core.decide.history import DecisionHistory
from core.knowledge.pack import PatchPack


class DecisionEngine:
    def __init__(self, pack: PatchPack, *, enabled: set[str] | None = None) -> None:
        self.pack = pack
        self.items = ItemsDomain()
        self.readiness = ReadinessDomain()
        self.objectives = ObjectivesDomain()
        self.corrective = CorrectiveDomain()
        self.attention = AttentionManager()
        self.history = DecisionHistory()
        self.enabled = enabled or {"items", "readiness", "objectives", "corrective"}
        self._match_key: str | None = None

    def domains(self) -> dict[str, Any]:
        table = {
            "items": self.items,
            "readiness": self.readiness,
            "objectives": self.objectives,
            "corrective": self.corrective,
        }
        return {name: fn for name, fn in table.items() if name in self.enabled}

    def reset(self) -> None:
        for domain in (self.items, self.readiness, self.objectives, self.corrective):
            domain.reset()
        self.attention.reset()
        self.history = DecisionHistory()

    def run(
        self,
        state: dict[str, Any],
        *,
        blueprint: dict[str, Any],
        timers: dict[str, Any],
        events: list[Any] | None = None,
        previous: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = state.get("match_key")
        if self._match_key is not None and key is not None and key != self._match_key:
            self.reset()
        if key is not None:
            self._match_key = key
        ctx = build_context(
            state,
            self.pack,
            blueprint=blueprint,
            timers=timers,
            events=events,
            previous=previous,
        )
        result = decide(ctx, self.domains())
        live_ids = {row["id"] for row in result.get("candidates") or []}
        outcome = self.attention.offer(result["now"], state, live_ids)
        result["attention"] = outcome
        result["interruption"] = self.attention.current(state)
        self.history.append(
            result,
            attention=outcome,
            state_ref={
                "game_time": state.get("clock_time"),
                "snapshots_applied": state.get("snapshots_applied"),
            },
        )
        return result
