"""Plain-text review summary, grouped by early, mid and late game."""

from __future__ import annotations

from typing import Any

from core.phases import PHASES
from core.review.findings import clock

TITLES = {
    "early": "Early game (0:00-15:00)",
    "mid": "Mid game (15:00-35:00)",
    "late": "Late game (35:00 on)",
}
KNOW = {"yes": "you could see this", "unknown": "needs vision we do not have", "no": "hidden"}


def to_markdown(result: dict[str, Any]) -> str:
    lines = [
        f"# Match {result['match_id']} review: {result['hero'].title()}",
        "",
        f"Length {clock(result['duration'])}. Result: {result['result'] or 'unknown'}. "
        + result["note"],
    ]
    ref = result.get("reference")
    if ref:
        lines.append(
            f"Compared with {ref['games']} reference games ({ref['source']}, patch "
            f"{', '.join(ref.get('patches') or ['?'])})."
        )
    else:
        lines.append("No reference pack for this hero yet: only the fight and death checks ran.")
    for phase in PHASES:
        found = result["phases"][phase]
        if result["duration"] < {"early": 0, "mid": 900, "late": 2100}[phase] and not found:
            continue
        lines += ["", f"## {TITLES[phase]}", ""]
        if not found:
            lines.append("Nothing to flag.")
            continue
        for f in found:
            when = f"**{f['clock']}** " if f["time"] is not None else ""
            lines.append(f"- {when}{f['text']}")
            if f.get("should_have"):
                lines.append(f"  - What to try: {f['should_have']}")
            lines.append(f"  - Confidence: {f['confidence']}; {KNOW.get(f['could_know'], '')}.")
    summary = result["fight_summary"]
    lines += [
        "",
        "## Team fights",
        "",
        f"{summary['fights']} fights; you were in {summary['present']} and died in "
        f"{summary['died_in']}.",
    ]
    for fight in result["fights"]:
        mark = "in" if fight["present"] else "not in"
        extra = []
        if fight["present"]:
            extra.append("ultimate used" if fight["used_ultimate"] else "no ultimate")
            extra.append("BKB used" if fight["used_immunity"] else "no BKB")
            if fight["died"]:
                extra.append("you died")
        lines.append(
            f"- Fight {fight['number']} {clock(fight['start'])}-{clock(fight['end'])} "
            f"({fight['phase']}): {fight['result']} {fight['their_deaths']}-"
            f"{fight['our_deaths']}, you were {mark}" + (f": {', '.join(extra)}." if extra else ".")
        )
    if summary["top_damage_targets"]:
        parts = [
            f"{k.removeprefix('npc_dota_hero_').replace('_', ' ').title()} {v}"
            for k, v in summary["top_damage_targets"].items()
        ]
        lines.append(f"\nHero damage over the whole match: {', '.join(parts)}.")
    lines += ["", "## Not checked yet (needs the replay parser)", ""]
    lines += [f"- {item}" for item in result["needs_replay_parser"]]
    return "\n".join(lines) + "\n"


__all__ = ["to_markdown"]
