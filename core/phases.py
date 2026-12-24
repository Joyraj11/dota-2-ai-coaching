"""Game phases. One split for live advice, the blueprint and post-game review.

Early ends at 15:00 and mid at 35:00 of game time. Pre-game counts as early.
"""

from __future__ import annotations

PHASES = ("early", "mid", "late")
PHASE_EDGES = (900, 2100)


def game_phase(game_time: int | float | None) -> str:
    if game_time is None or game_time < PHASE_EDGES[0]:
        return "early"
    if game_time < PHASE_EDGES[1]:
        return "mid"
    return "late"


__all__ = ["PHASES", "PHASE_EDGES", "game_phase"]
