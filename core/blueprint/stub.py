"""Role-default blueprint, shown until the lineup is known. Marked stub: no team plan yet."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from core.knowledge.pack import packs_root

STUB_SCHEMA = 1


@lru_cache(maxsize=8)
def _role_default(role: int, root: str) -> tuple[str, tuple[str, ...]]:
    data = yaml.safe_load((Path(root) / "roles" / f"pos{role}.yaml").read_text("utf-8")) or {}
    return str(data.get("default_job") or ""), tuple(data.get("default_needs") or ())


def fixed_blueprint(
    *,
    hero: str | None = None,
    role: int | None = None,
    game_time: int | None = None,
    root: Path | None = None,
    guide: dict[str, Any] | None = None,
) -> dict[str, Any]:
    job_role = role if role in {1, 2, 3, 4, 5} else 1
    role_job, needs = _role_default(job_role, str(root or packs_root()))
    job = (guide or {}).get("job") or role_job
    return {
        "schema": STUB_SCHEMA,
        "version": 1,
        "stub": True,
        "game_time": game_time,
        "you": {"hero": hero, "role": role},
        "we_win_by": {"plan": "role_default", "text": job, "needs": list(needs)},
        "they_win_by": {
            "plan": "unknown",
            "text": "Enter both lineups to build the match plan.",
            "deny": "Play your role and buy for the threats you can see.",
        },
        "your_job_now": job,
        "team_job": None,
        "power_spike": (guide or {}).get("next_spike_text"),
        "next_item": (guide or {}).get("next_item_text"),
        "hero_guide": guide,
        "next_window": None,
        "do_not": [],
        "backup": None,
        "changed_because": None,
        "assumptions": ["No lineup yet, so this is your role's default job, not a match plan."],
        "needs": list(needs),
    }
