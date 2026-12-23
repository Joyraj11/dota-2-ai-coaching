"""Turns recordings into the signal table of plan section 4."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from capture_kit.changes import (
    ABILITY,
    BUYBACK,
    DEATH,
    HEALTH,
    ITEMS,
    LEVEL,
    RESPAWN,
    hero_changes,
    source_status,
)
from capture_kit.moments import COMPARED, ENEMY_MARKERS, minimap_heroes, paused_moments
from capture_kit.policy import AMBER, GREEN, PRIVATE, RED, UNCLASSIFIED, Policy
from capture_kit.recordings import (
    LoadedRecording,
    clock_problems,
    folded_paths,
    identity_problems,
    message_interval,
)
from capture_kit.snapshot import get

CONFIRMED, ABSENT, UNRELIABLE = "confirmed", "absent", "unreliable"
NOT_TESTED = "NOT TESTED"

# A field may be missing for a moment, for example while the hero spawns.
ENOUGH = 0.95
MOST_LINES = 150

RELAXATIONS = (
    (
        "P0-A3",
        "20 paused moments match the screen",
        "2 moments. Both match. They were compared outside this kit, so they are not counted here",
    ),
    (
        "P0-A7",
        "Frame rate with GSI off, at 0.5 and at 0.1",
        "GSI off and 0.1 only. 0.5 only if 0.1 loses 3% or more",
    ),
    (
        "P0-A8",
        "WGC and DXcam measured, one chosen",
        "Postponed to Phase 8, before any screen reading",
    ),
    (
        "Icon matching (no number)",
        "Tested on the user's own bot-game screenshots",
        "Postponed to Phase 8, before any screen reading",
    ),
)
"""Test, what the plan asks, what the user approved. See docs/decisions/0003."""


@dataclass
class Row:
    signal: str
    status: str
    detail: str
    screen: str = "-"


@dataclass
class Evidence:
    recordings: list[LoadedRecording]
    shares: list[dict[str, float]] = field(default_factory=list)
    """For each recording, how often each stored path was present."""
    sent: set[str] = field(default_factory=set)
    """Every path Dota sent while the player was playing, stored or not."""

    def __post_init__(self) -> None:
        self.recordings = [r for r in self.recordings if r.live()]
        for recording in self.recordings:
            counts: dict[str, int] = {}
            live = recording.live()
            for snapshot in live:
                for path in folded_paths(snapshot):
                    counts[path] = counts.get(path, 0) + 1
            self.shares.append({path: n / len(live) for path, n in counts.items()})
            self.sent |= recording.playing.keys()

    def sent_matching(self, *patterns: str) -> list[str]:
        return sorted(p for p in self.sent if any(re.search(x, p) for x in patterns))


@dataclass(frozen=True)
class OwnSignal:
    name: str
    paths: tuple[str, ...]
    compared: tuple[str, ...] = ()


OWN_SIGNALS = (
    OwnSignal(
        "Clock, game state, day/night, pause",
        ("map.clock_time", "map.game_state", "map.daytime", "map.paused"),
        ("clock",),
    ),
    OwnSignal(
        "Your hero, level, health, mana, position",
        ("hero.name", "hero.level", "hero.health", "hero.max_health", "hero.mana",
         "hero.max_mana", "hero.xpos", "hero.ypos"),
        ("hero", "level", "health", "mana"),
    ),
    OwnSignal(
        "Your status effects",
        ("hero.silenced", "hero.stunned", "hero.disarmed", "hero.magicimmune", "hero.hexed",
         "hero.muted", "hero.break"),
    ),
    OwnSignal(
        "Your gold, last hits, denies, GPM, XPM, K/D/A",
        ("player.gold", "player.last_hits", "player.denies", "player.gpm", "player.xpm",
         "player.kills", "player.deaths", "player.assists"),
        ("gold", "last hits", "K/D/A"),
    ),
    OwnSignal(
        "Your abilities and cooldowns",
        ("abilities.ability#.name", "abilities.ability#.level", "abilities.ability#.cooldown"),
    ),
    OwnSignal("Your items", ("items.slot#.name",), ("items",)),
    OwnSignal("Your stash", ("items.stash#.name",)),
    OwnSignal("Your TP scroll slot", ("items.teleport#.name",)),
    OwnSignal("Your death and respawn timer", ("hero.alive", "hero.respawn_seconds")),
    OwnSignal("Your buyback cost and cooldown", ("hero.buyback_cost", "hero.buyback_cooldown")),
    OwnSignal(
        "Your team's buildings", ("buildings.{own}.*.health", "buildings.{own}.*.max_health")
    ),
)  # fmt: skip


def _share(shares: dict[str, float], path: str) -> float:
    if "*" not in path:
        return shares.get(path, 0.0)
    pattern = re.compile(re.escape(path).replace(r"\*", r"[^.]+"))
    return max((n for p, n in shares.items() if pattern.fullmatch(p)), default=0.0)


def _screen(evidence: Evidence, names: tuple[str, ...]) -> tuple[str, list[str]]:
    """How the paused moments compared, and the clock of each mismatch."""
    checked = [m for r in evidence.recordings for m in r.checks.get("moments", [])]
    if not names:
        return "-", []
    wrong = [
        f"{', '.join(n for n in names if n in m['wrong'])} at {m['clock']}"
        for m in checked
        if any(n in m["wrong"] for n in names)
    ]
    return (f"{len(checked) - len(wrong)} of {len(checked)}" if checked else "not done"), wrong


def own_row(signal: OwnSignal, evidence: Evidence) -> Row:
    screen, wrong = _screen(evidence, signal.compared)
    if not evidence.recordings:
        return Row(signal.name, NOT_TESTED, "no recording of a running game", screen)
    worst = {p: min(_share(s, p) for s in evidence.shares) for p in signal.paths}
    best = {p: max(_share(s, p) for s in evidence.shares) for p in signal.paths}
    refused = sorted({p for r in evidence.recordings for p in r.refused if p in signal.paths})
    if not any(best.values()) and not refused:
        return Row(signal.name, ABSENT, "never stored in any recording", screen)
    faults = [
        f"{path} " + ("never arrived" if not best[path] else f"in only {low:.0%} of a recording")
        for path, low in worst.items()
        if low < ENOUGH
    ]
    # Several slots share a "#" path, so its share cannot show that one is missing.
    rare = [p for p in refused if "#" not in p and worst[p] >= ENOUGH]
    if serious := [p for p in refused if p not in rare]:
        faults.append(f"unexpected type or size refused: {_some(serious)}")
    if "clock" in signal.compared:
        faults += [
            f"{r.name}: {problem}" for r in evidence.recordings for problem in clock_problems(r)[:2]
        ]
    faults += [f"differs from the screen: {w}" for w in wrong]
    if faults:
        return Row(signal.name, UNRELIABLE, "; ".join(faults), screen)
    detail = f"in all {len(evidence.recordings)} recordings"
    if rare:
        detail += f"; a few values were refused: {_some(rare)}"
    return Row(signal.name, CONFIRMED, detail, screen)


def _sent_row(
    name: str, evidence: Evidence, patterns: tuple[str, ...], absent: str, present: str
) -> Row:
    if not evidence.recordings:
        return Row(name, NOT_TESTED, "no recording of a running game")
    if not all(r.fields_found and r.fields_complete for r in evidence.recordings):
        return Row(name, NOT_TESTED, "a .fields.json file is missing or incomplete")
    found = evidence.sent_matching(*patterns)
    if found:
        return Row(name, UNRELIABLE, f"{present} Fields: {_some(found)}")
    return Row(name, ABSENT, absent)


def _some(paths: Iterable[str], limit: int = 6) -> str:
    listed = list(paths)
    more = f" and {len(listed) - limit} more" if len(listed) > limit else ""
    return ", ".join(f"`{p}`" for p in listed[:limit]) + more


def _investigated(evidence: Evidence) -> list[LoadedRecording]:
    """Bot games recorded with the minimap block on. A demo has too few heroes."""
    return [r for r in evidence.recordings if r.minimap and r.kind == "bot"]


def heroes_row(evidence: Evidence) -> Row:
    name = "Allied and enemy heroes"
    draft = evidence.sent_matching(r"^draft\.")
    seen = []
    for recording in _investigated(evidence):
        allies: set[str] = set()
        enemies: set[str] = set()
        for snapshot in recording.live():
            found = minimap_heroes(snapshot)
            allies |= found[0]
            enemies |= found[1] | found[2]
        seen.append((len(allies), len(enemies)))
    if not seen:
        note = f" Draft fields were sent: {_some(draft)}." if draft else ""
        return Row(name, NOT_TESTED, f"needs a bot game with the minimap investigation on.{note}")
    counts = ", ".join(f"{a} allies and {e} enemies" for a, e in seen)
    if all(a == 5 and e == 5 for a, e in seen):
        return Row(name, CONFIRMED, f"minimap markers named {counts}, by the end of each game")
    if any(a or e for a, e in seen) or draft:
        return Row(name, UNRELIABLE, f"minimap markers named {counts}")
    return Row(name, ABSENT, "no hero markers and no draft fields")


def positions_row(evidence: Evidence) -> Row:
    name = "Visible enemy positions (Amber)"
    investigated = _investigated(evidence)
    if not investigated:
        return Row(name, NOT_TESTED, "needs a bot game with the minimap investigation on")
    with_enemies = sum(bool(minimap_heroes(s)[1]) for r in investigated for s in r.live())
    if not with_enemies:
        return Row(name, ABSENT, "no enemy hero markers in the minimap block")
    checked = [m for r in investigated for m in r.checks.get("moments", [])]
    hidden = [m["clock"] for m in checked if ENEMY_MARKERS in m["wrong"]]
    useful = [m for m in checked if m.get("enemies_shown")]
    screen = f"{len(checked) - len(hidden)} of {len(checked)}" if checked else "not done"
    if hidden:
        detail = f"did not match your screen at {', '.join(hidden)}. Mark `minimap.**` Red"
        return Row(name, UNRELIABLE, detail, screen)
    if not useful:
        detail = (
            "sent. Not proven: that an enemy is in the data only while you can see it. "
            "The feature stays off"
        )
        return Row(name, UNRELIABLE, detail, screen)
    detail = (
        f"{len(useful)} moments with markers matched the screen. Not proven: that an enemy "
        "disappears from the data as soon as you lose sight of it. The feature stays off"
    )
    return Row(name, UNRELIABLE, detail, screen)


def roshan_row(evidence: Evidence) -> Row:
    name = "Roshan and Aegis"
    if not evidence.recordings:
        return Row(name, NOT_TESTED, "no recording of a running game")
    events = evidence.sent_matching(r"^events\[(roshan|aegis)_")
    killed = [r for r in evidence.recordings if r.checks.get("roshan_died")]
    reported = [r for r in killed if any(p.startswith("events[roshan_killed]") for p in r.playing)]
    if killed and len(reported) == len(killed):
        return Row(name, CONFIRMED, f"event sent in {len(killed)} of {len(killed)} games: "
                   + _some(events))  # fmt: skip
    if events and not killed:
        return Row(name, UNRELIABLE, "sent, but the check command was not used to confirm that "
                   f"Roshan died. Fields: {_some(events)}")  # fmt: skip
    if events:
        return Row(name, UNRELIABLE, f"sent in {len(reported)} of {len(killed)} games where you "
                   f"said Roshan died. Fields: {_some(events)}")  # fmt: skip
    if killed:
        return Row(name, ABSENT, "Roshan died, and no event arrived")
    return Row(name, NOT_TESTED, "needs a game in which Roshan dies. If he died and no event "
               "came, say so with the check command")  # fmt: skip


def signal_table(evidence: Evidence) -> list[Row]:
    held = "The policy stores path and type only."
    rows = [own_row(signal, evidence) for signal in OWN_SIGNALS]
    rows += [
        _sent_row("Enemy towers", evidence, (r"^buildings\.(\{enemy\}|radiant|dire)",),
                  "only your side is sent", f"Something was sent. {held}"),
        heroes_row(evidence),
        positions_row(evidence),
        _sent_row("Enemy items", evidence, (r"^items\.team#",),
                  "not sent", f"All-player item blocks were sent. {held}"),
        _sent_row("Enemy gold, levels, cooldowns", evidence, (r"^(player|hero|abilities)\.team#",),
                  "not sent", f"All-player blocks were sent. {held}"),
        _sent_row("Allied items", evidence, (r"^items\.team#",),
                  "not sent", f"All-player item blocks were sent. {held}"),
        roshan_row(evidence),
        _sent_row("Game mode (Turbo or normal)", evidence, (r"game_?mode", r"lobby_?type"),
                  "no such field", f"A possible field exists. {held}"),
        _sent_row("Your role", evidence, (r"(^|[._])role($|[._])",),
                  "no such field", f"A possible field exists. {held}"),
        Row("Everything, for all ten players", ABSENT,
            "never live by design; it comes from the replay after the match"),
    ]  # fmt: skip
    return rows


def requirements(evidence: Evidence, rows: list[Row], unclassified: list[str],
                 unsafe: bool) -> list[tuple[bool, str]]:  # fmt: skip
    bots = [r for r in evidence.recordings if r.kind == "bot"]
    demos = [r for r in evidence.recordings if r.kind == "demo"]
    roles = sorted({r.role for r in bots if r.role})
    sides = sorted({t for r in bots for t in r.seen_values("player", "team_name")})
    heroes = {h for r in bots for h in r.seen_values("hero", "name")}
    checked = [m for r in evidence.recordings for m in r.checks.get("moments", [])]
    matched = sum(not set(m["wrong"]) & set(COMPARED) for m in checked)
    compared = f"every compared moment matches: {matched} of {len(checked)}"
    open_rows = [r.signal for r in rows if r.status == NOT_TESTED]
    return [
        (len(demos) >= 1, f"at least 1 hero demo: {len(demos)}"),
        (len(bots) >= 3, f"at least 3 bot games: {len(bots)}"),
        (len(heroes) >= 3, f"at least 3 different heroes in bot games: {len(heroes)}"),
        ({"radiant", "dire"} <= set(sides), f"both sides: {', '.join(sides) or 'none'}"),
        (len(roles) >= 3, f"at least 3 roles: {', '.join(map(str, roles)) or 'none'}"),
        *([(matched == len(checked), compared)] if checked else []),
        (bool(evidence.recordings) and not any(clock_problems(r) for r in evidence.recordings),
         "continuous game clock in every recording"),
        (bool(evidence.recordings) and not unsafe, "no Steam ID in any recording"),
        (not open_rows, f"no signal left untested: {len(open_rows)} open"),
        (bool(evidence.recordings) and not unclassified,
         f"no unclassified field: {len(unclassified)} open"),
    ]  # fmt: skip


def fields_by_tier(evidence: Evidence, policy: Policy) -> dict[str, dict[str, set[str]]]:
    tiers: dict[str, dict[str, set[str]]] = {
        t: {} for t in (GREEN, AMBER, RED, PRIVATE, UNCLASSIFIED)
    }
    for recording in evidence.recordings:
        for path, kinds in recording.playing.items():
            # An empty container says nothing about what it would hold.
            if set(kinds) <= {"object", "array", "null"} and policy.classify(path)[1] is None:
                continue
            tiers[policy.classify(path)[0]].setdefault(path, set()).update(kinds)
    return tiers


def cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def table(header: tuple[str, ...], rows: Iterable[Iterable[object]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *("| " + " | ".join(cell(c) for c in row) + " |" for row in rows),
    ]


def build_report(
    recordings: list[LoadedRecording],
    policy: Policy,
    unreadable: list[str] | None = None,
    identity: list[str] | None = None,
) -> tuple[str, bool]:
    """Return the Markdown report and whether every requirement is met."""
    evidence = Evidence(recordings)
    rows = signal_table(evidence)
    tiers = fields_by_tier(evidence, policy)
    problems = {r.name: identity_problems(r, identity) for r in recordings}
    needs = requirements(evidence, rows, sorted(tiers[UNCLASSIFIED]), any(problems.values()))
    if unreadable:
        needs.append((False, f"every recording opens: {len(unreadable)} do not"))
    complete = all(met for met, _ in needs)

    out = ["# Phase 0 report", ""]
    out.append(
        "Everything on the automatic list is done. The list leaves out the relaxed tests below."
        if complete
        else "**Not finished.** The open points are listed first. Until they are done, "
        "read the signal table as provisional."
    )
    out += ["", "## Checklist", ""]
    out += [f"- [{'x' if met else ' '}] {text}" for met, text in needs]

    out += [
        "",
        "## Relaxed by the user",
        "",
        "These tests of the plan were changed or postponed with the user's approval. "
        "**None of them is a pass of the original test.** "
        "See `docs/decisions/0003-shorter-phase-0.md`.",
        "",
    ]
    out += table(("Test", "The plan asks", "Approved instead"), RELAXATIONS)

    out += ["", "## Signals", ""]
    out += table(("Signal", "Status", "Compared with screen", "Detail"),
                 ((r.signal, r.status, r.screen, r.detail) for r in rows))  # fmt: skip
    out += [
        "",
        f"*Confirmed*: in at least {ENOUGH:.0%} of snapshots in every recording, with no "
        "mismatch reported. It proves that the value is right only where the third column "
        "shows matching moments. *Not done* there means that `capture check` was not used. "
        "*Absent*: never sent in these recordings. *Unreliable*: "
        "sometimes missing, different from the screen, or sent but not verified.",
    ]

    out += ["", "## Recordings", ""]
    out += table(
        ("Recording", "Kind", "Role", "Side", "Hero", "Snapshots", "Typical gap", "Pauses",
         "Clock", "Private data", "Notes"),
        (_recording_line(r, problems[r.name], policy) for r in recordings),
    )  # fmt: skip
    out += [f"\nCould not be opened: {name}" for name in unreadable or []]

    out += _hero_sections([r for r in recordings if r.own()])
    out += _field_sections(tiers, evidence)
    return "\n".join(out) + "\n", complete


def _recording_line(r: LoadedRecording, problems: list[str], policy: Policy) -> tuple[object, ...]:
    gap = message_interval(r)
    clock = clock_problems(r)
    notes = []
    if r.cut_short:
        notes.append("cut short, read up to the last saved point")
    if r.was_spectating:
        notes.append("spectating, not used as evidence")
    if r.own() and not r.live():
        states = {str(get(s, "map", "game_state")) for s in r.own()}
        notes.append(f"NOT USED AS EVIDENCE: the game state was only {', '.join(sorted(states))}")
    if r.minimap:
        notes.append("minimap investigation")
    if r.header.get("policy") != policy.fingerprint:
        notes.append("made with an earlier policy.yaml")
    if not r.fields_found:
        notes.append("field list missing")
    if r.header.get("rate"):
        notes.append(f"GSI rate {r.header['rate']}")
    heroes = [h.removeprefix("npc_dota_hero_") for h in r.seen_values("hero", "name")]
    return (
        r.name,
        r.kind,
        r.role or "-",
        ", ".join(r.seen_values("player", "team_name")) or "-",
        ", ".join(heroes[:3]) + (" ..." if len(heroes) > 3 else "") or "-",
        len(r.snapshots),
        f"{gap:.2f} s" if gap is not None else "-",
        len(paused_moments(r)),
        "continuous" if not clock else f"{len(clock)} problems: {'; '.join(clock[:3])}",
        "none found" if not problems else "**" + "; ".join(problems) + "**",
        "; ".join(notes) or "-",
    )


def _hero_sections(recordings: list[LoadedRecording]) -> list[str]:
    """Own-hero changes, and whether Dota sent the fields they are read from."""
    out = ["", "## What happened to your hero", ""]
    if not recordings:
        return [*out, "No recording of your own hero."]
    kinds = (LEVEL, ABILITY, HEALTH, DEATH, RESPAWN, BUYBACK, ITEMS)
    found = [(r, hero_changes(r.own())) for r in recordings]
    out += table(
        ("Recording", "Level", "Abilities", "Health lost", "Deaths", "Alive again", "Buybacks",
         "Items"),
        ([r.name, *(sum(c.kind == kind for c in changes) for kind in kinds)]
         for r, changes in found),
    )  # fmt: skip
    out += [
        "",
        "Hits close together count as one. Anything that happens and is undone between two "
        "messages is not seen.",
        "",
        "### Fields behind these changes",
        "",
        "*Sent and saved* with no change listed means that the value stayed the same in the "
        "recording. If a field was not sent, the kit cannot show the change.",
        "",
    ]
    out += table(
        ("Recording", "Change", "Field", "What happened to it"),
        (
            (r.name, what, f"`{path}`", status)
            for r in recordings
            if r.fields_found
            for what, path, status in source_status(r.playing, r.refused)
        ),
    )
    for r, changes in found:
        out += ["", f"### {r.name}", "", "```text"]
        out += [c.line() for c in changes[:MOST_LINES]] or ["no changes"]
        out.append("```")
        if len(changes) > MOST_LINES:
            out.append(f"{len(changes) - MOST_LINES} more: `.\\capture changes {r.name}`")
    return out


def _field_sections(tiers: dict[str, dict[str, set[str]]], evidence: Evidence) -> list[str]:
    def section(title: str, intro: str, tier: str) -> list[str]:
        found = sorted(tiers[tier].items())
        body = (
            table(("Path", "Type"), ((f"`{p}`", ", ".join(sorted(k))) for p, k in found))
            if found
            else ["None."]
        )
        return ["", f"## {title}", "", intro, "", *body]

    refused = sorted({p for r in evidence.recordings for p in r.refused})
    lines = section(
        "Unclassified fields",
        "Give each one a tier in `policy.yaml`. Values were not stored.",
        UNCLASSIFIED,
    )
    lines += section("Red fields that Dota sent", "Values were not stored.", RED)
    lines += section(
        "Amber fields that Dota sent",
        "Values were stored only for the minimap, and only in investigation recordings.",
        AMBER,
    )
    lines += section("Private fields that Dota sent", "Values were not stored.", PRIVATE)
    lines += [
        "",
        "## Refused values",
        "",
        "The policy allows these fields, but at least one value had another type or was above "
        "9,999,999, so it was not stored. That limit keeps out account numbers. GPM can pass it "
        "in the first seconds of a hero demo, because the demo starts with 99,999 gold.",
        "",
        ", ".join(f"`{p}`" for p in refused) or "None.",
    ]
    return lines


def print_summary(recordings: list[LoadedRecording], say: Callable[[str], None] = print) -> None:
    rows = signal_table(Evidence(recordings))
    width = max(len(row.signal) for row in rows)
    for row in rows:
        screen = "" if row.screen == "-" else f"  (compared with screen: {row.screen})"
        say(f"  {row.signal:<{width}}  {row.status}{screen}")
