"""Post-game findings, grouped by early, mid and late game (roadmap v3.1 section 9).

Rules:
- Every finding has a match time, evidence and a confidence word.
- "could_know" separates what the player could see at the time (own items, own
  cooldowns, the kill feed) from what needs vision we do not have ("unknown").
- A won fight or game is never proof that a choice was right. Results are context.
- Reference numbers come from other players' games, so they are assumed knowledge.
"""

from __future__ import annotations

from typing import Any

from core.phases import PHASES, game_phase
from core.review.extract import FIGHT_LEAD, HeroKeys
from core.state.models import ASSUMED, DERIVED, OBSERVED

FINDINGS_SCHEMA = 1
LATE_ITEM_MARGIN = 60  # seconds past the reference p75 before an item counts as late
ITEM_FOLLOW_WINDOW = 240  # seconds after a shown item message to count it as followed
PARSER_ONLY = (
    "Which enemy you hit in each fight and whether a better target was in range",
    "Exactly when in a fight Black King Bar went up, against which disable",
    "Your position, health and escape options at the moment to leave a fight",
    "What was visible to your team (fog) when each choice was made",
)


NOT_CHECKED = (
    "Vision before each choice: the replay shows whether an enemy was visible when they "
    "hit you, not the whole map at the moment you chose to go in",
)


def clock(seconds: int | float | None) -> str:
    if seconds is None:
        return "?"
    sign = "-" if seconds < 0 else ""
    seconds = abs(int(seconds))
    return f"{sign}{seconds // 60}:{seconds % 60:02d}"


def _name(key: str | None, names: dict[str, str] | None = None) -> str:
    if not key:
        return "?"
    if names and key in names:
        return names[key]
    text = str(key).removeprefix("npc_dota_hero_").removeprefix("item_")
    return text.replace("_", " ").title()


def _finding(
    *,
    kind: str,
    time: int | None,
    text: str,
    should_have: str | None,
    evidence: list[dict[str, Any]],
    could_know: str,
    confidence: str,
    phase: str | None = None,
    fight: int | None = None,
) -> dict[str, Any]:
    return {
        "fight": fight,
        "kind": kind,
        "phase": phase or game_phase(time),
        "time": time,
        "clock": clock(time),
        "text": text,
        "should_have": should_have,
        "evidence": evidence,
        "could_know": could_know,
        "confidence": confidence,
    }


def _ev(text: str, fact: str, ref: str) -> dict[str, Any]:
    return {"text": text, "fact": fact, "ref": ref}


def _sample_confidence(stat: dict[str, Any] | None, reference: dict[str, Any]) -> str:
    n = (stat or {}).get("n", 0)
    return "moderate" if n >= int(reference.get("small_sample_below", 15)) else "low"


def farm_findings(summary: dict[str, Any], reference: dict[str, Any] | None) -> list[dict]:
    out: list[dict[str, Any]] = []
    for minute in (10, 20):
        mine = summary["last_hits"].get(minute) or summary["last_hits"].get(str(minute))
        ref = (reference or {}).get("last_hits", {}).get(str(minute))
        if mine is None or not ref or mine >= ref["p25"]:
            continue
        out.append(
            _finding(
                kind="farm_behind",
                time=minute * 60,
                text=f"{mine} last hits at {minute}:00. The reference range is "
                f"{ref['p25']:.0f} to {ref['p75']:.0f} (median {ref['median']:.0f}).",
                should_have="Spend more of this phase on waves and camps between fights.",
                evidence=[
                    _ev(f"last hits {mine} at {minute}:00", OBSERVED, "replay:lh_t"),
                    _ev(
                        f"reference median {ref['median']:.0f} over {ref['n']} games",
                        ASSUMED,
                        f"reference:{reference['source']}",
                    ),
                ],
                could_know="yes",
                confidence=_sample_confidence(ref, reference),
            )
        )
    return out


def item_findings(
    summary: dict[str, Any], reference: dict[str, Any] | None, keys: HeroKeys
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not reference:
        return out
    bought = summary["first_purchases"]
    for item in keys.key_items:
        name = _name(item, keys.names)
        ref = (reference.get("items") or {}).get(item)
        timing = (ref or {}).get("time")
        if not timing:
            continue
        share = (ref.get("bought_in") or {}).get("share", 0)
        late_after = timing["p75"] + LATE_ITEM_MARGIN
        when = bought.get(item)
        evidence = [
            _ev(
                f"reference {name} median {clock(timing['median'])}, bought in "
                f"{share:.0%} of {reference['games']} games",
                ASSUMED,
                f"reference:{reference['source']}",
            ),
        ]
        if when is None:
            if summary["duration"] < late_after or share < 0.5:
                continue
            out.append(
                _finding(
                    kind="item_missing",
                    time=int(timing["median"]),
                    text=f"No {name} this game.",
                    should_have=f"Most reference games have {name} by "
                    f"{clock(timing['p75'])}. If you skipped it on purpose, note why.",
                    evidence=[
                        _ev(
                            f"{name} not in purchase log",
                            OBSERVED,
                            "replay:purchase_log",
                        ),
                        *evidence,
                    ],
                    could_know="yes",
                    confidence="close call",
                )
            )
            continue
        if when <= late_after:
            continue
        out.append(
            _finding(
                kind="item_late",
                time=when,
                text=f"{name} at {clock(when)}, {clock(when - timing['median'])} after "
                "the reference median.",
                should_have=f"Aim for {name} near {clock(timing['median'])}: fewer "
                "detours and deaths before it.",
                evidence=[
                    _ev(
                        f"{name} bought {clock(when)}",
                        OBSERVED,
                        "replay:purchase_log",
                    ),
                    *evidence,
                ],
                could_know="yes",
                confidence=_sample_confidence(timing, reference),
            )
        )
    return out


def death_findings(summary: dict[str, Any], reference: dict[str, Any] | None) -> list[dict]:
    out: list[dict[str, Any]] = []
    fight_windows = [(f["start"] - FIGHT_LEAD, f["end"] + 1) for f in summary["fights"]]
    for death in summary["deaths"]:
        in_fight = any(a <= death["time"] <= b for a, b in fight_windows)
        if in_fight:
            continue  # covered by the fight findings
        out.append(
            _finding(
                kind="death_outside_fight",
                time=death["time"],
                text=f"Died at {clock(death['time'])} outside a team fight, killed by "
                f"{_name(death['killer'])}.",
                should_have="Check the minimap and missing enemies before farming forward, "
                "and carry a way out.",
                evidence=[_ev(f"death at {clock(death['time'])}", OBSERVED, "replay:deaths_log")],
                could_know="unknown",
                confidence="low",
            )
        )
    for phase in PHASES:
        ref = ((reference or {}).get("deaths_by_phase") or {}).get(phase)
        count = sum(1 for d in summary["deaths"] if d["phase"] == phase)
        if not ref or count <= ref["p75"] or count < 2:
            continue
        out.append(
            _finding(
                kind="deaths_high",
                time=None,
                phase=phase,
                text=f"{count} deaths in the {phase} game. The reference range is "
                f"{ref['p25']:.0f} to {ref['p75']:.0f}.",
                should_have="Fewer deaths in this phase gives the plan more time.",
                evidence=[
                    _ev(f"{count} deaths", OBSERVED, "replay:deaths_log"),
                    _ev(
                        f"reference over {ref['n']} games",
                        ASSUMED,
                        f"reference:{reference['source']}",
                    ),
                ],
                could_know="yes",
                confidence=_sample_confidence(ref, reference),
            )
        )
    return out


def fight_findings(summary: dict[str, Any], keys: HeroKeys) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    ult = _name(keys.ultimate, keys.names) if keys.ultimate else "your ultimate"
    immunity = _name(keys.immunity_item, keys.names) if keys.immunity_item else None
    for fight in summary["fights"]:
        score = f"{fight['their_deaths']}-{fight['our_deaths']}"
        result = (
            f"fight {fight['number']} ({clock(fight['start'])}-{clock(fight['end'])}, "
            f"{fight['result']} {score} in kills)"
        )
        base = [_ev(result, OBSERVED, "replay:teamfights")]
        if (
            immunity
            and fight["died"]
            and fight["immunity_owned"]
            and not fight["used_immunity"]
            and not fight["immunity_maybe_on_cooldown"]
        ):
            out.append(
                _finding(
                    kind="immunity_unused",
                    time=fight["died_at"] or fight["start"],
                    text=f"You died in {result} with {immunity} in your inventory and did "
                    "not use it.",
                    should_have=f"Use {immunity} as you commit, before the enemy disables land.",
                    evidence=[
                        *base,
                        _ev(f"{immunity} owned, no use in the fight", OBSERVED, "replay:item_uses"),
                    ],
                    could_know="yes",
                    confidence="moderate",
                    fight=fight["number"],
                )
            )
        if (
            fight["present"]
            and fight["ultimate_known_learned"]
            and not fight["ultimate_maybe_on_cooldown"]
            and not fight["used_ultimate"]
            and (fight["died"] or fight["damage"] > 0)
        ):
            out.append(
                _finding(
                    kind="ultimate_unused",
                    time=fight["start"],
                    text=f"{ult} was not used in {result}.",
                    should_have=f"If {ult} was ready, a fight you are dealing damage in is "
                    "where it pays off. If it was on cooldown, ignore this.",
                    evidence=[
                        *base,
                        _ev(f"no {ult} use in the fight", OBSERVED, "replay:ability_uses"),
                    ],
                    could_know="yes",
                    confidence="close call",
                    fight=fight["number"],
                )
            )
        if (
            fight["died"]
            and fight["result"] == "lost"
            and (fight["allies_dead_before_me"] or 0) >= 2
        ):
            out.append(
                _finding(
                    kind="late_bail",
                    time=fight["died_at"],
                    text=f"{fight['allies_dead_before_me']} allies were already dead before "
                    f"you died at {clock(fight['died_at'])} in {result}.",
                    should_have="Once two allies are down and the fight is turning, leave and "
                    "save your death for the next fight.",
                    evidence=[
                        *base,
                        _ev("ally deaths before yours", OBSERVED, "replay:deaths_log"),
                    ],
                    could_know="yes",
                    confidence="close call",
                    fight=fight["number"],
                )
            )
        if not fight["present"] and fight["result"] == "lost" and fight["our_deaths"] >= 3:
            out.append(
                _finding(
                    kind="missed_fight",
                    time=fight["start"],
                    text=f"You were not in {result}.",
                    should_have="Ask whether you could have joined or whether the team should "
                    "not have taken it without you.",
                    evidence=base,
                    could_know="unknown",
                    confidence="low",
                    fight=fight["number"],
                )
            )
    return out


def live_findings(
    summary: dict[str, Any], decisions: list[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """Which shown live messages were followed. Only item messages can be checked here."""
    if not decisions:
        return []
    out: list[dict[str, Any]] = []
    bought = summary["first_purchases"]
    seen: set[str] = set()
    for row in decisions:
        attention = row.get("attention") or {}
        now = row.get("now") or {}
        if attention.get("outcome") != "shown" or not now.get("id") or now["id"] in seen:
            continue
        seen.add(now["id"])
        item = str((now.get("action") or {}).get("item") or "").removeprefix("item_")
        shown_at = row.get("game_time")
        if not item or shown_at is None:
            continue
        when = bought.get(item)
        followed = when is not None and shown_at - 30 <= when <= shown_at + ITEM_FOLLOW_WINDOW
        out.append(
            _finding(
                kind="live_followed" if followed else "live_not_followed",
                time=int(shown_at),
                text=f'Coach said "{now.get("headline")}" at {clock(shown_at)}; '
                + (
                    f"you bought {_name(item)} at {clock(when)}."
                    if followed
                    else "no matching purchase followed."
                ),
                should_have=None,
                evidence=[
                    _ev("shown live message", DERIVED, "decisions.jsonl"),
                    _ev("purchase log", OBSERVED, "replay:purchase_log"),
                ],
                could_know="yes",
                confidence=str(now.get("confidence") or "low"),
            )
        )
    return out


def review(
    summary: dict[str, Any],
    keys: HeroKeys,
    reference: dict[str, Any] | None,
    *,
    decisions: list[dict[str, Any]] | None = None,
    replay: dict[str, Any] | None = None,
) -> dict[str, Any]:
    deaths = death_findings(summary, reference)
    if replay:
        # The replay says who killed you and whether they were visible: it replaces the
        # generic note on deaths away from fights.
        deaths = [f for f in deaths if f["kind"] != "death_outside_fight"]
    findings = [
        *farm_findings(summary, reference),
        *item_findings(summary, reference, keys),
        *deaths,
        *fight_findings(summary, keys),
        *live_findings(summary, decisions),
        *((replay or {}).get("findings") or []),
    ]
    # Where the replay judged the moment to leave a fight, drop the OpenDota estimate.
    replay_bails = {f.get("fight") for f in findings if f["kind"] == "bail_moment"}
    findings = [
        f for f in findings if not (f["kind"] == "late_bail" and f.get("fight") in replay_bails)
    ]
    findings.sort(key=lambda f: (PHASES.index(f["phase"]), f["time"] is None, f["time"] or 0))
    by_phase = {phase: [f for f in findings if f["phase"] == phase] for phase in PHASES}
    fights = summary["fights"]
    present = [f for f in fights if f["present"]]
    replay_fights = {d["number"]: d for d in (replay or {}).get("fights") or []}
    return {
        "schema": FINDINGS_SCHEMA,
        "match_id": summary["match_id"],
        "hero": keys.slug,
        "duration": summary["duration"],
        "result": None if summary["won"] is None else ("won" if summary["won"] else "lost"),
        "reference": None
        if not reference
        else {
            "source": reference["source"],
            "games": reference["games"],
            "patches": reference.get("patches"),
        },
        "phases": by_phase,
        "fights": [
            {
                k: f[k]
                for k in (
                    "number",
                    "start",
                    "end",
                    "phase",
                    "present",
                    "result",
                    "our_deaths",
                    "their_deaths",
                    "died",
                    "used_ultimate",
                    "used_immunity",
                    "killed",
                )
            }
            | {"replay": replay_fights.get(f["number"])}
            for f in fights
        ],
        "fight_summary": {
            "fights": len(fights),
            "present": len(present),
            "died_in": sum(1 for f in present if f["died"]),
            "top_damage_targets": dict(list(summary["damage_targets"].items())[:5]),
        },
        "replay_used": bool(replay),
        "needs_replay_parser": [] if replay else list(PARSER_ONLY),
        "not_checked": list(NOT_CHECKED) if replay else [],
        "note": "Results are context, not proof. A won fight does not make a choice right.",
    }


__all__ = ["FINDINGS_SCHEMA", "PARSER_ONLY", "clock", "review"]
