"""Fixed blueprint stub for Phase 3. The real blueprint arrives in Phase 4."""

from __future__ import annotations

from typing import Any

BLUEPRINT_SCHEMA = 1

ROLE_JOB = {
    1: "Farm toward the next core item, then fight with the team.",
    2: "Keep tempo and take fights while the lead lasts.",
    3: "Start fights and stand in front of the carry.",
    4: "Move with smokes, catch, and set up kills.",
    5: "Keep the carry alive and keep vision up.",
}


def fixed_blueprint(
    *,
    hero: str | None = None,
    role: int | None = None,
    game_time: int | None = None,
) -> dict[str, Any]:
    job_role = role if role in ROLE_JOB else 1
    needs = []
    if job_role in {1, 2}:
        needs.append("core_item_timing")
    if job_role in {4, 5}:
        needs.append("save_ally")
    if job_role == 3:
        needs.append("initiation")
    return {
        "schema": BLUEPRINT_SCHEMA,
        "version": 1,
        "stub": True,
        "game_time": game_time,
        "you": {"hero": hero, "role": role},
        "we_win_by": {
            "plan": "role_default",
            "text": ROLE_JOB[job_role],
            "needs": needs,
        },
        "they_win_by": {
            "plan": "unknown",
            "text": "The real match plan is not built yet.",
            "deny": "Play your role and buy for the threats you can see.",
        },
        "your_job_now": ROLE_JOB[job_role],
        "next_window": None,
        "do_not": [],
        "backup": None,
        "changed_because": None,
        "assumptions": [
            "Phase 3 uses a fixed blueprint stub. Team plans arrive in Phase 4.",
        ],
        "needs": needs,
    }
