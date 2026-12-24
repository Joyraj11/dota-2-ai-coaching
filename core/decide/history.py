"""Decision history (roadmap v3.1 section 7.8): one line per changed cycle, beside the recording."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.decide.arbiter import result_signature


class DecisionHistory:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self._last: str | None = None

    def append(
        self,
        result: dict[str, Any],
        *,
        attention: dict[str, Any] | None,
        state_ref: dict[str, Any] | None = None,
    ) -> bool:
        """Store the cycle if what it decided changed, or if a message was shown or expired.

        A suppression repeats every cycle while it holds, so it is stored only with a change.
        """
        signature = result_signature(result)
        acted = bool(attention) and attention.get("outcome") in {"shown", "expired"}
        if signature == self._last and not acted:
            return False
        self._last = signature
        economy = (result.get("panels") or {}).get("economy") or {}
        self.rows.append(
            {
                "cycle_id": result.get("cycle_id"),
                "game_time": result.get("game_time"),
                "state": state_ref or {},
                "blueprint_version": (result.get("panels") or {}).get("plan", {}).get("version"),
                "candidates": result.get("candidates") or [],
                "rejected": result.get("rejected") or [],
                "errors": result.get("errors") or [],
                "now": result.get("now"),
                "economy": economy.get("id"),
                "attention": attention,
                "rating": None,
            }
        )
        return True

    def rate(self, recommendation_id: str, useful: bool) -> bool:
        for row in reversed(self.rows):
            now = row.get("now") or {}
            if now.get("id") == recommendation_id:
                row["rating"] = "useful" if useful else "not useful"
                return True
        return False

    def save(self, folder: Path, stem: str = "decisions") -> Path:
        path = folder / f"{stem}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for row in self.rows:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
        return path
