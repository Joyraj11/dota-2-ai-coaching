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
        detail = fight.get("replay") or {}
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
        lines += _replay_lines(detail)
    if summary["top_damage_targets"]:
        parts = [
            f"{k.removeprefix('npc_dota_hero_').replace('_', ' ').title()} {v}"
            for k, v in summary["top_damage_targets"].items()
        ]
        lines.append(f"\nHero damage over the whole match: {', '.join(parts)}.")
    if result.get("needs_replay_parser"):
        lines += ["", "## Not checked yet (needs the replay parser)", ""]
        lines += [f"- {item}" for item in result["needs_replay_parser"]]
    if result.get("not_checked"):
        lines += ["", "## Not checked", ""]
        lines += [f"- {item}" for item in result["not_checked"]]
    return "\n".join(lines) + "\n"


def _replay_lines(detail: dict[str, Any]) -> list[str]:
    lines = []
    if detail.get("damage_to"):
        hit = ", ".join(f"{_hero(k)} {v}" for k, v in list(detail["damage_to"].items())[:3])
        lines.append(f"  - You hit: {hit}. First target: {_hero(detail.get('first_target'))}.")
    if detail.get("disabled_by"):
        dis = ", ".join(
            f"{_hero(d['what'])} ({_hero(d['by'])}, {clock(d['t'])})"
            for d in detail["disabled_by"][:4]
        )
        lines.append(f"  - Disabled by: {dis}.")
    timing = []
    if detail.get("immunity_at") is not None:
        timing.append(f"BKB at {clock(detail['immunity_at'])}")
    if detail.get("ultimate_at") is not None:
        timing.append(f"ultimate at {clock(detail['ultimate_at'])}")
    if detail.get("died_at") is not None:
        timing.append(f"died at {clock(detail['died_at'])}")
    if timing:
        lines.append(f"  - {'; '.join(timing)}.")
    return lines


def _hero(name: str | None) -> str:
    text = str(name or "?").removeprefix("npc_dota_hero_").removeprefix("modifier_")
    return text.replace("_", " ").title()


__all__ = ["to_markdown"]
