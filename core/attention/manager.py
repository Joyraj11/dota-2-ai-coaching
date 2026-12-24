"""Minimal attention manager (roadmap v3.1 section 7.3).

- At most one unprompted interruption per minute of game time.
- No repeat of the same action unless its evidence changed.
- Every interruption expires; expired advice is dropped, not shown late.
- A shown message is withdrawn as soon as the engine stops proposing it (the item was
  bought, the window closed). It is hidden, not withdrawn, while the game is paused.
- Silent while paused, stale, spectating, or dead when the action needs you alive.
- Every outcome is recorded with its reason.

It imports decide contracts only. Game time, not wall time, keeps replay identical.
"""

from __future__ import annotations

from typing import Any

from core.decide.contracts import evidence_signature

INTERRUPT_SECONDS = 60
DEFAULT_SHOW_SECONDS = 45
# Actions that still make sense while dead.
DEAD_ACTIONS = {"buy_next", "finish_component", "keep_gold", "buyback", "buy_while_dead"}


class AttentionManager:
    def __init__(self) -> None:
        self.last_shown_at: int | None = None
        self.shown: dict[str, str] = {}  # recommendation id -> evidence signature
        self.active: dict[str, Any] | None = None
        self.log: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.__init__()  # type: ignore[misc]

    def offer(
        self,
        now: dict[str, Any] | None,
        state: dict[str, Any],
        live_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        """Offer this cycle's Now candidate. live_ids: every candidate that survived."""
        game_time = state.get("clock_time")
        self._expire(game_time)
        self._withdraw(live_ids, game_time)
        if not now or now.get("abstain"):
            return self._record("none", (now or {}).get("reason") or "no recommendation", now)
        if state.get("paused") or state.get("stale") or state.get("spectating"):
            return self._record("suppressed", "silent while paused, stale or spectating", now)
        action = (now.get("action") or {}).get("type")
        if state.get("hero_alive") is False and action not in DEAD_ACTIONS:
            return self._record("suppressed", "dead and the action needs you alive", now)
        expires = now.get("expires_at_game_time")
        if isinstance(expires, int) and isinstance(game_time, int) and game_time > expires:
            return self._record("expired", "expired before it could be shown", now)
        signature = evidence_signature(now)
        if self.shown.get(now["id"]) == signature:
            return self._record("suppressed", "already shown with the same evidence", now)
        if not isinstance(game_time, int):
            return self._record("suppressed", "game time is unknown", now)
        if self.last_shown_at is not None and game_time - self.last_shown_at < INTERRUPT_SECONDS:
            return self._record("suppressed", "one interruption per minute", now)
        self.last_shown_at = game_time
        self.shown[now["id"]] = signature
        until = expires if isinstance(expires, int) else game_time + DEFAULT_SHOW_SECONDS
        self.active = {**now, "shown_at": game_time, "show_until": until}
        return self._record("shown", "interrupts", now)

    def current(self, state: dict[str, Any]) -> dict[str, Any] | None:
        """The message on the Now line, if it has not expired. Hidden while paused."""
        self._expire(state.get("clock_time"))
        if state.get("paused"):
            return None
        return self.active

    def _withdraw(self, live_ids: set[str] | None, game_time: Any) -> None:
        if self.active is None or live_ids is None or self.active["id"] in live_ids:
            return
        self.log.append(
            {
                "outcome": "withdrawn",
                "id": self.active["id"],
                "game_time": game_time,
                "reason": "no longer applies",
            }
        )
        self.active = None

    def _expire(self, game_time: Any) -> None:
        if self.active is None or not isinstance(game_time, int):
            return
        if game_time > int(self.active.get("show_until") or 0):
            self.log.append(
                {
                    "outcome": "expired",
                    "id": self.active["id"],
                    "game_time": game_time,
                    "reason": "shown time ended",
                }
            )
            self.active = None

    def _record(self, outcome: str, reason: str, now: dict[str, Any] | None) -> dict[str, Any]:
        row = {
            "outcome": outcome,
            "reason": reason,
            "id": (now or {}).get("id"),
            "game_time": (now or {}).get("game_time"),
        }
        if outcome != "none":
            self.log.append(row)
        return row
