"""Live pipeline: filter, record, reduce. Newest state wins for readers."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from capture_kit.fairplay import FairPlayFilter, Filtered
from capture_kit.policy import load_policy
from capture_kit.recorder import MatchRecorder

from core.state.models import Event, MatchState, initial_state
from core.state.reducer import reduce


class Pipeline:
    def __init__(
        self,
        recordings: Path,
        session: dict[str, Any] | None = None,
        *,
        token: str = "",
        clock: Callable[[], float] | None = None,
        say: Callable[[str], None] | None = None,
        record: bool = True,
    ) -> None:
        self.clock = clock or time.monotonic
        self.say = say or (lambda _line: None)
        self.policy = load_policy()
        self.fairplay = FairPlayFilter(self.policy)
        self.recordings = recordings
        self.session = session or {
            "kind": "live",
            "role": None,
            "rate": "0.1",
            "minimap": False,
            "policy": self.policy.fingerprint,
            "policy_status": self.policy.status,
            "player": "local-player",
        }
        self.recorder = MatchRecorder(recordings, self.session, say=self.say) if record else None
        self.token = token
        self.state = initial_state()
        self.events: list[Event] = []
        self.latest: MatchState = self.state
        self.accepted = 0
        self.recorded = 0
        self._lock = threading.Lock()
        self._log: list[str] = []

    def log(self, line: str) -> None:
        self._log.append(line)
        self.say(line)

    def logs(self) -> list[str]:
        return list(self._log)

    def accept_payload(self, payload: dict[str, Any]) -> Filtered:
        """Filter, record, reduce. The receiver has already checked the token."""
        match_id = None
        game_map = payload.get("map")
        if isinstance(game_map, dict):
            match_id = game_map.get("matchid")
        filtered = self.fairplay.apply(payload)
        now = self.clock()
        with self._lock:
            if self.recorder is not None:
                self.recorder.add(filtered, match_id)
                self.recorded += 1
            incoming = {
                "type": "gsi",
                "data": filtered.data,
                "spectating": filtered.spectating,
            }
            self.state, produced = reduce(self.state, incoming, now)
            self.events.extend(produced)
            self.latest = self.state
            self.accepted += 1
        return filtered

    def enter(self, facts: dict[str, Any]) -> list[Event]:
        now = self.clock()
        with self._lock:
            incoming = {"type": "entered", **facts}
            self.state, produced = reduce(self.state, incoming, now)
            self.events.extend(produced)
            self.latest = self.state
            return produced

    def tick(self) -> list[Event]:
        now = self.clock()
        with self._lock:
            self.state, produced = reduce(self.state, {"type": "tick"}, now)
            self.events.extend(produced)
            self.latest = self.state
            return produced

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self.latest.to_dict()

    def close(self) -> None:
        if self.recorder is not None:
            self.recorder.close()
