"""Helpers for Phase 1 tests. Synthetic GSI still goes through the Phase 0 filter."""

from __future__ import annotations

import json
from typing import Any

from capture_kit.fairplay import FairPlayFilter
from capture_kit.policy import load_policy
from synthetic import message

from core.state.models import MatchState, initial_state
from core.state.reducer import reduce

POLICY = load_policy()
FILTER = FairPlayFilter(POLICY)


def filtered(payload: dict[str, Any] | None = None, **kwargs: Any) -> dict[str, Any]:
    raw = payload if payload is not None else message(**kwargs)
    raw = json.loads(json.dumps(raw))
    raw.pop("auth", None)
    result = FILTER.apply(raw)
    return {"type": "gsi", "data": result.data, "spectating": result.spectating}


def apply_all(
    payloads: list[dict[str, Any]],
    *,
    start: float = 0.0,
    step: float = 1.1,
    state: MatchState | None = None,
) -> tuple[MatchState, list]:
    current = state or initial_state()
    events = []
    clock = start
    for payload in payloads:
        typed = payload.get("type") in {"gsi", "tick", "entered"}
        incoming = payload if typed else filtered(payload)
        current, produced = reduce(current, incoming, clock)
        events.extend(produced)
        clock += step
    return current, events
