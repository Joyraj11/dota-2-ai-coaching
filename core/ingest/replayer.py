"""Feed a recording back through the reducer. Speed changes wall time only."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from capture_kit.recordings import LoadedRecording, load_recording

from core.state.models import Event, MatchState, initial_state
from core.state.reducer import reduce


@dataclass
class ReplayResult:
    state: MatchState
    events: list[Event] = field(default_factory=list)
    snapshots: int = 0

    def fingerprint(self) -> dict[str, Any]:
        return {
            "state": self.state.to_dict(),
            "events": [event.to_dict() for event in self.events],
            "snapshots": self.snapshots,
        }


def replay(
    source: LoadedRecording | Path,
    *,
    speed: float = 1.0,
    sleep: Callable[[float], None] | None = None,
    entered: list[dict[str, Any]] | None = None,
) -> ReplayResult:
    """Replay at 1x to 50x. The reducer sees recording time, never wall time."""
    if speed <= 0:
        raise ValueError("speed must be positive")
    recording = source if isinstance(source, LoadedRecording) else load_recording(Path(source))
    waiter = sleep
    state = initial_state()
    events: list[Event] = []
    applied = 0
    last_t: float | None = None
    previous_t: float | None = None

    for extra in entered or []:
        state, produced = reduce(state, extra, 0.0)
        events.extend(produced)

    for snapshot in recording.snapshots:
        t = float(snapshot["t"])
        if waiter is not None and last_t is not None:
            delay = max(0.0, (t - last_t) / speed)
            if delay:
                waiter(delay)
        if previous_t is not None and t > previous_t:
            state, produced = reduce(state, {"type": "tick"}, t)
            events.extend(produced)
        incoming = {
            "type": "gsi",
            "data": snapshot.get("game") or {},
            "spectating": bool(snapshot.get("spectating")),
        }
        state, produced = reduce(state, incoming, t)
        events.extend(produced)
        applied += 1
        previous_t = t
        last_t = t

    if recording.snapshots:
        end = float(recording.snapshots[-1]["t"])
        state, produced = reduce(state, {"type": "tick"}, end)
        events.extend(produced)
    return ReplayResult(state=state, events=events, snapshots=applied)


def replay_path(path: Path, speed: float = 50.0) -> ReplayResult:
    return replay(path, speed=speed, sleep=None)


wall_sleep = time.sleep
