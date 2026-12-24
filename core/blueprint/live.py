"""Live blueprint revision (roadmap v3.1 section 6.5).

The tracker reads match state and reducer events, finds observable triggers, and
rebuilds the blueprint only when a trigger fires or the 30-second view refresh is due.
The primary plan changes only on a hard trigger, or when the alternative is clearly
better at two consecutive soft triggers. Every revision is kept with its evidence.

Deterministic: it reads only state and events with game times, never a wall clock.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.blueprint.engine import build_blueprint, game_phase
from core.blueprint.templates import cached_templates
from core.draft.pack import DraftPack
from core.knowledge.pack import PatchPack
from core.state.models import OBSERVED

HARD, SOFT = "hard", "soft"
REFRESH_SECONDS = 30
# Own buildings whose loss is a hard trigger. Names come from GSI building keys.
BUILDING_WORDS = ("tower", "rax", "fort")
KEY_ITEM_COST = 2000
AEGIS_SECONDS = 300


class BlueprintTracker:
    def __init__(
        self,
        pack: PatchPack,
        draft: DraftPack | None,
        *,
        templates: dict[str, Any] | None = None,
    ) -> None:
        self.pack = pack
        self.draft = draft
        self.templates = templates or cached_templates()
        self.rules = dict(self.templates.get("revision") or {})
        self.current: dict[str, Any] | None = None
        self.history: list[dict[str, Any]] = []
        self.version = 0
        self._event_index = 0
        self._lineup_key: str | None = None
        self._phase: str | None = None
        self._refreshed_at: int | None = None
        self._streak: dict[str, int] = {}
        self._buildings_seen: set[str] = set()
        self._buildings_lost: set[str] = set()
        self._deaths: list[int] = []
        self._scores: list[tuple[int, int, int]] = []  # (game_time, ours, theirs)
        self._aegis: tuple[str, int] | None = None  # ("ours" | "theirs", game_time)
        self._swing_at: int | None = None
        self._enemy_items: list[str] = []

    # -- public -----------------------------------------------------------

    def reset(self) -> None:
        self.__init__(self.pack, self.draft, templates=self.templates)  # type: ignore[misc]

    def update(
        self,
        state: dict[str, Any],
        events: list[Any],
        *,
        roles: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Feed the newest state and the full event list. Only new events are read."""
        if self._event_index > len(events):
            self.reset()
        fresh = events[self._event_index :]
        self._event_index = len(events)
        restarts = [i for i, e in enumerate(fresh) if _kind(e) == "match_restarted"]
        if restarts:
            index = self._event_index
            self.reset()
            self._event_index = index
            fresh = fresh[restarts[-1] + 1 :]
        game_time = _int(state.get("clock_time"))
        triggers = self._triggers(state, fresh, game_time)
        lineup_key = _lineup_key(state)
        if lineup_key != self._lineup_key:
            first = self._lineup_key is None
            self._lineup_key = lineup_key
            self._streak.clear()
            if not first:
                changed = _trigger(HARD, "lineup_changed", "The lineup changed.", game_time)
                triggers.insert(0, changed)
        phase = game_phase(game_time)
        if self._phase is not None and phase != self._phase:
            triggers.append(
                _trigger(SOFT, "window_changed", f"The {phase} game has started.", game_time)
            )
        self._phase = phase

        refresh = game_time is not None and (
            self._refreshed_at is None or game_time - self._refreshed_at >= REFRESH_SECONDS
        )
        due = self.current is None or bool(triggers) or refresh
        if not due:
            return self.current  # type: ignore[return-value]
        self._refreshed_at = game_time
        return self._rebuild(state, roles, triggers, game_time)

    def save_history(self, folder: Path, stem: str = "blueprint") -> Path:
        path = folder / f"{stem}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for row in self.history:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
        return path

    # -- revision ----------------------------------------------------------

    def _situation(self, game_time: int | None) -> dict[str, Any]:
        flags = []
        lead = self._lead()
        swing = int(self.rules.get("kill_swing", 5))
        if lead is not None and lead >= swing:
            flags.append("ahead")
        elif lead is not None and lead <= -swing:
            flags.append("behind")
        if len(self._buildings_lost) >= 2:
            flags.append("towers_lost")
        if self._aegis and game_time is not None and game_time - self._aegis[1] <= AEGIS_SECONDS:
            flags.append(f"aegis_{self._aegis[0]}")
        return {"flags": flags, "enemy_items": list(self._enemy_items), "lead": lead}

    def _rebuild(
        self,
        state: dict[str, Any],
        roles: dict[str, Any] | None,
        triggers: list[dict[str, Any]],
        game_time: int | None,
    ) -> dict[str, Any]:
        situation = self._situation(game_time)
        current_plan = (self.current or {}).get("we_win_by", {}).get("plan")
        hard = any(t["kind"] == HARD for t in triggers)
        soft = any(t["kind"] == SOFT for t in triggers)
        free = build_blueprint(
            state,
            self.pack,
            self.draft,
            roles=roles,
            templates=self.templates,
            version=self.version + 1,
            previous=self.current,
            situation=situation,
        )
        best = free["we_win_by"]["plan"]
        keep = current_plan
        if current_plan is None or hard:
            keep = None
        elif best != current_plan and soft:
            scores = {row["plan"]: row["score"] for row in free["ranking"]["ours"]}
            margin = scores.get(best, 0.0) - scores.get(current_plan, 0.0)
            if margin >= float(self.rules.get("clearly_better", 0.08)):
                self._streak[best] = self._streak.get(best, 0) + 1
            else:
                self._streak.pop(best, None)
            if self._streak.get(best, 0) >= 2:
                keep = None
        elif best == current_plan:
            self._streak.clear()

        changed = None
        if triggers:
            changed = {
                "triggers": triggers,
                "game_time": game_time,
                "text": "; ".join(t["text"] for t in triggers),
            }
        blueprint = (
            free
            if keep is None or keep == best
            else build_blueprint(
                state,
                self.pack,
                self.draft,
                roles=roles,
                templates=self.templates,
                version=self.version + 1,
                previous=self.current,
                situation=situation,
                keep_plan=keep,
            )
        )
        new_plan = blueprint["we_win_by"]["plan"]
        if self.current is not None and new_plan == current_plan and not triggers:
            # A view refresh: keep the version and the last revision reason.
            blueprint["version"] = self.version
            blueprint["changed_because"] = self.current.get("changed_because")
            self.current = blueprint
            return blueprint
        if self.current is not None and new_plan == current_plan:
            blueprint["changed_because"] = self.current.get("changed_because")
        else:
            blueprint["changed_because"] = changed
            if keep is None and new_plan != current_plan:
                self._streak.clear()
        self.version += 1
        blueprint["version"] = self.version
        self.history.append(
            {
                "version": self.version,
                "game_time": game_time,
                "old_plan": current_plan,
                "new_plan": new_plan,
                "backup": blueprint["backup"]["plan"],
                "triggers": triggers,
                "situation": situation,
                "held_by_stability_rule": keep is not None and keep != best,
                "evidence": [e["text"] for e in blueprint.get("evidence", [])][:8],
            }
        )
        self.current = blueprint
        return blueprint

    def _lead(self) -> int | None:
        if not self._scores:
            return None
        _, ours, theirs = self._scores[-1]
        return ours - theirs

    # -- triggers ----------------------------------------------------------

    def _triggers(
        self, state: dict[str, Any], events: list[Any], game_time: int | None
    ) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        team = state.get("team")
        for raw in events:
            event = raw.to_dict() if hasattr(raw, "to_dict") else dict(raw)
            kind = event.get("kind")
            data = event.get("data") or {}
            at = _int(event.get("game_time"))
            if kind == "roshan_killed":
                found.append(_trigger(HARD, "roshan_killed", "Roshan was killed.", at))
            elif kind in {"aegis_picked_up", "aegis_denied"}:
                side = _side_of(data.get("killed_by_team") or data.get("team"), team)
                if kind == "aegis_picked_up" and side and at is not None:
                    self._aegis = (side, at)
                found.append(_trigger(HARD, kind, "The Aegis was taken.", at))
            elif kind == "hero_died" and at is not None:
                self._deaths = [t for t in self._deaths if at - t <= self._deaths_window()]
                self._deaths.append(at)
                if len(self._deaths) >= int(self.rules.get("deaths_count", 2)):
                    found.append(
                        _trigger(SOFT, "repeated_deaths", "You died twice in a short time.", at)
                    )
                    self._deaths.clear()
            elif kind in {"item_bought", "item_delivered", "item_combined", "item_gained"}:
                for name in data.get("items") or ([data.get("item")] if data.get("item") else []):
                    item = self.pack.item(name)
                    cost = item.get("cost") if isinstance(item, dict) else None
                    if isinstance(cost, int) and cost >= KEY_ITEM_COST:
                        display = self.pack.display_item(name)
                        found.append(
                            _trigger(SOFT, "key_item", f"You completed {display}.", at)
                        )
            elif kind == "item_entered":
                name = str(data.get("item") or "")
                key = name if name.startswith("item_") else f"item_{name}"
                if key not in self._enemy_items:
                    self._enemy_items.append(key)
                    if self._plan_breaking(key):
                        display = self.pack.display_item(key)
                        found.append(
                            _trigger(HARD, "enemy_item", f"The enemy has {display}.", at)
                        )
            elif kind == "item_entry_undone":
                name = str(data.get("item") or "")
                key = name if name.startswith("item_") else f"item_{name}"
                if key in self._enemy_items:
                    self._enemy_items.remove(key)
        found += self._building_triggers(state, game_time)
        found += self._score_triggers(state, game_time)
        return found

    def _deaths_window(self) -> int:
        return int(self.rules.get("deaths_seconds", 240))

    def _plan_breaking(self, item: str) -> bool:
        plan = (self.current or {}).get("we_win_by", {}).get("plan")
        template = self.templates["templates"].get(plan or "") or {}
        return item in set(template.get("breaking_items") or [])

    def _building_triggers(
        self, state: dict[str, Any], game_time: int | None
    ) -> list[dict[str, Any]]:
        buildings = state.get("buildings")
        if not isinstance(buildings, dict):
            return []
        found = []
        present = set()
        for name, block in buildings.items():
            if not any(word in name for word in BUILDING_WORDS) or not isinstance(block, dict):
                continue
            # Gone from the block, or at zero health, is lost. Unknown health is not.
            health = block.get("health")
            if not (isinstance(health, int) and health <= 0):
                present.add(name)
            self._buildings_seen.add(name)
        for name in sorted(self._buildings_seen - present - self._buildings_lost):
            self._buildings_lost.add(name)
            found.append(
                _trigger(HARD, "building_lost", f"We lost {_building_text(name)}.", game_time)
            )
        return found

    def _score_triggers(
        self, state: dict[str, Any], game_time: int | None
    ) -> list[dict[str, Any]]:
        team = state.get("team")
        radiant, dire = state.get("radiant_score"), state.get("dire_score")
        if team not in {"radiant", "dire"} or game_time is None:
            return []
        if not isinstance(radiant, int) or not isinstance(dire, int):
            return []
        ours, theirs = (radiant, dire) if team == "radiant" else (dire, radiant)
        if self._scores and self._scores[-1][1:] == (ours, theirs):
            return []
        self._scores.append((game_time, ours, theirs))
        window = int(self.rules.get("kill_swing_seconds", 180))
        size = int(self.rules.get("kill_swing", 5))
        self._scores = [row for row in self._scores if game_time - row[0] <= window]
        first = self._scores[0]
        swing = (ours - first[1]) - (theirs - first[2])
        if abs(swing) >= size and (self._swing_at is None or game_time - self._swing_at > window):
            self._swing_at = game_time
            who = "We" if swing > 0 else "They"
            return [
                _trigger(
                    HARD,
                    "kill_swing",
                    f"{who} won {abs(swing)} more kills in {window // 60} minutes.",
                    game_time,
                )
            ]
        return []


def _trigger(kind: str, name: str, text: str, game_time: int | None) -> dict[str, Any]:
    return {"kind": kind, "trigger": name, "text": text, "game_time": game_time, "fact": OBSERVED}


def _kind(event: Any) -> str | None:
    return getattr(event, "kind", None) or (event.get("kind") if isinstance(event, dict) else None)


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _side_of(value: Any, team: Any) -> str | None:
    if value in {"radiant", "dire", 2, 3} and team in {"radiant", "dire"}:
        name = {2: "radiant", 3: "dire"}.get(value, value)
        return "ours" if name == team else "theirs"
    return None


def _lineup_key(state: dict[str, Any]) -> str:
    return json.dumps(
        {
            "heroes": state.get("entered_heroes") or {},
            "roles": state.get("entered_roles") or {},
            "role": state.get("entered_role"),
            "team": state.get("team"),
            "hero": state.get("hero_name"),
        },
        sort_keys=True,
    )


def _building_text(name: str) -> str:
    text = name.replace("dota_goodguys_", "").replace("dota_badguys_", "")
    text = text.replace("good_", "").replace("bad_", "").replace("_", " ")
    return text.replace("rax", "barracks").replace("fort", "Ancient")
