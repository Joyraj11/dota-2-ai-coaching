"""Replay parser bridge and fight analysis (decision 0015, item 8).

Runs tools/replay_parser (Java 21, Clarity) on a .dem file and reads its JSON lines:
hero-to-hero damage, disables, ability and item use, deaths with team visibility, and a
snapshot of every hero's position and health each second.

From those it answers, per team fight: whom you hit first and whether a weaker enemy
was in reach; which disables landed and whether Black King Bar went up before or after
them; how things stood when the fight turned and you stayed; and whether the hero who
killed you was visible to your team when the damage started.

Replay-only. Nothing here may reach core/decide.
"""

from __future__ import annotations

import bisect
import bz2
import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from core.phases import game_phase
from core.review.extract import FIGHT_LEAD, HeroKeys
from core.state.models import OBSERVED

ROOT = Path(__file__).resolve().parents[2]
PARSER = ROOT / "tools" / "replay_parser"
PARSER_CLASS = "coach.ReplayParser"
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
REPLAY_URL = re.compile(r"^http://replay\d+\.valve\.net/570/\d+_\d+\.dem\.bz2$")

TEAM_RADIANT, TEAM_DIRE = 2, 3
ACTION_KINDS = {"dmg", "mod", "abil", "item", "death"}
REACH = 700  # units: a melee hero's reach in a fight, with a step
NEAR = 1200  # units: close enough to matter in a fight
LOW_HEALTH, HEALTHY = 0.35, 0.6
DISABLE_WORDS = (
    "stun",
    "hex",
    "voodoo",
    "sheep",
    "silence",
    "root",
    "taunt",
    "fear",
    "sleep",
    "cyclone",
    "impale",
    "ensnare",
    "shackle",
    "black_hole",
    "chronosphere",
    "duel",
    "doom",
    "malefice",
    "polarity",
    "fissure",
    "frozen",
    "petrify",
    "berserkers_call",
)
# Not disables even though the name contains one of the words above.
NOT_DISABLES = ("_slow", "_aura", "stunned_counter")


class ReplayError(RuntimeError):
    pass


# --- Running the parser -----------------------------------------------------------


def _java() -> str:
    home = os.environ.get("JAVA_HOME")
    if home:
        for name in ("java.exe", "java"):
            candidate = Path(home) / "bin" / name
            if candidate.is_file():
                return str(candidate)
    found = shutil.which("java")
    if not found:
        raise ReplayError(
            "Java not found. Install Java 21 and run 'python tools/replay_parser/build.py'."
        )
    return found


def parser_classpath() -> str:
    classes = PARSER / "build" / "classes"
    jars = sorted((PARSER / "lib").glob("*.jar"))
    if not (classes / "coach" / "ReplayParser.class").is_file() or not jars:
        raise ReplayError(
            "The replay parser is not built. Run 'python tools/replay_parser/build.py'."
        )
    return os.pathsep.join([str(classes), *(str(j) for j in jars)])


def unpack(path: Path, folder: Path) -> Path:
    """A .dem file as is; a compressed one (bzip2 or zstd, both named .bz2) unpacked."""
    with path.open("rb") as handle:
        head = handle.read(8)
    if head.startswith(b"PBDEMS2"):
        return path
    target = folder / (path.name.split(".")[0] + ".dem")
    if target.is_file() and target.stat().st_size > 0:
        return target
    if head.startswith(ZSTD_MAGIC):
        try:
            import zstandard
        except ImportError as error:
            raise ReplayError(
                "This replay is zstd-compressed. Run 'pip install zstandard' and try again."
            ) from error
        with path.open("rb") as src, target.open("wb") as dst:
            zstandard.ZstdDecompressor().copy_stream(src, dst)
    elif head.startswith(b"BZh"):
        with bz2.open(path) as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    else:
        raise ReplayError(f"{path.name} is not a Dota 2 replay")
    return target


def find_local_replay(match_id: int) -> Path | None:
    """The replay the Dota client downloaded, if any: <dota>/game/dota/replays/<id>.dem."""
    try:
        from capture_kit.gsi_config import find_dota
    except ImportError:
        return None
    for dota in find_dota():
        candidate = Path(dota) / "game" / "dota" / "replays" / f"{match_id}.dem"
        if candidate.is_file():
            return candidate
    return None


def download_replay(match: dict[str, Any], folder: Path) -> Path:
    """Fetch the replay from Valve's replay server named in the OpenDota match."""
    url = str(match.get("replay_url") or "")
    if not REPLAY_URL.match(url):
        raise ReplayError("No Valve replay link for this match (too old, or not parsed).")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / url.rsplit("/", 1)[1]
    if not target.is_file():
        request = Request(url, headers={"User-Agent": "dota-2-ai-coaching/0.3"})  # noqa: S310
        with urlopen(request, timeout=300) as reply, target.open("wb") as out:  # noqa: S310
            shutil.copyfileobj(reply, out)
    return unpack(target, folder)


def run_parser(replay: Path, out: Path) -> Path:
    if out.is_file() and out.stat().st_mtime >= replay.stat().st_mtime:
        return out
    command = [_java(), "-cp", parser_classpath(), PARSER_CLASS, str(replay), str(out)]
    # Fixed arguments: our java, our parser, a replay path the player chose.
    done = subprocess.run(command, capture_output=True, text=True, timeout=900)  # noqa: S603
    if done.returncode != 0:
        raise ReplayError(f"Replay parser failed: {done.stderr.strip()[-400:]}")
    return out


def load_events(lines: Iterable[str]) -> list[dict[str, Any]]:
    return [json.loads(line) for line in lines if line.strip()]


# --- Reading the events ------------------------------------------------------------


def hero_key(name: str | None) -> str:
    """One spelling for 'npc_dota_hero_void_spirit' and the entity name 'Void_Spirit'."""
    return str(name or "").removeprefix("npc_dota_hero_").replace("_", "").lower()


@dataclass
class Snapshots:
    times: list[float] = field(default_factory=list)
    rows: list[dict[str, tuple[int, int, int, int, int, int]]] = field(default_factory=list)

    @classmethod
    def from_events(cls, events: list[dict[str, Any]]) -> Snapshots:
        snaps = cls()
        for event in events:
            if event.get("k") != "snap":
                continue
            snaps.times.append(float(event["t"]))
            snaps.rows.append({hero_key(h[0]): tuple(h[1:]) for h in event.get("h") or []})
        return snaps

    def at(self, t: float) -> dict[str, tuple[int, int, int, int, int, int]]:
        if not self.times:
            return {}
        index = max(0, bisect.bisect_right(self.times, t) - 1)
        return self.rows[index]


def _health(row: tuple[int, ...]) -> float:
    _team, _x, _y, hp, max_hp, _life = row
    return hp / max_hp if max_hp else 0.0


def _alive(row: tuple[int, ...]) -> bool:
    return row[5] == 0 and row[3] > 0


def _distance(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    return ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def is_disable(modifier: str | None, stun: float) -> bool:
    name = str(modifier or "")
    if stun > 0:
        return True
    if any(part in name for part in NOT_DISABLES):
        return False
    return any(word in name for word in DISABLE_WORDS)


def _clock(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    seconds = int(seconds)
    sign = "-" if seconds < 0 else ""
    seconds = abs(seconds)
    return f"{sign}{seconds // 60}:{seconds % 60:02d}"


def _pretty(name: str | None) -> str:
    text = str(name or "?").removeprefix("npc_dota_hero_").removeprefix("item_")
    text = text.removeprefix("modifier_")
    return text.replace("_", " ").title()


# --- Fight analysis ---------------------------------------------------------------


def analyse(
    events: list[dict[str, Any]], summary: dict[str, Any], keys: HeroKeys, hero_npc: str
) -> dict[str, Any]:
    """Per-fight details and findings from the parsed replay."""
    snaps = Snapshots.from_events(events)
    actions = [e for e in events if e.get("k") in ACTION_KINDS]
    me = hero_key(hero_npc)
    my_team = TEAM_RADIANT if summary.get("radiant") else TEAM_DIRE
    seen_by_us = "vr" if my_team == TEAM_RADIANT else "vd"
    immunity = f"item_{keys.immunity_item}" if keys.immunity_item else None
    immunity_name = keys.names.get(keys.immunity_item or "", _pretty(immunity))

    def team_of(key: str, t: float) -> int | None:
        row = snaps.at(t).get(key)
        return row[0] if row else None

    details: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    for fight in summary.get("fights") or []:
        if not fight.get("present"):
            continue
        start, end = fight["start"] - FIGHT_LEAD, fight["end"] + 2
        window = [e for e in actions if start <= e["t"] <= end]
        label = f"fight {fight['number']} ({_clock(fight['start'])}-{_clock(fight['end'])})"
        detail: dict[str, Any] = {"number": fight["number"], "phase": fight["phase"]}

        # 1. Targets.
        hits = [
            e
            for e in window
            if e["k"] == "dmg"
            and hero_key(e["a"]) == me
            and team_of(hero_key(e["tg"]), e["t"]) not in (None, my_team)
        ]
        totals: dict[str, int] = {}
        for hit in hits:
            totals[hit["tg"]] = totals.get(hit["tg"], 0) + int(hit["v"])
        detail["damage_to"] = dict(sorted(totals.items(), key=lambda kv: -kv[1]))
        if hits:
            first = hits[0]
            detail["first_target"] = first["tg"]
            detail["first_hit_at"] = first["t"]
            choice = _target_choice(snaps, me, my_team, first)
            if choice:
                findings.append(
                    _f(
                        "target_choice",
                        first["t"],
                        f"In {label} you started on {_pretty(first['tg'])} at "
                        f"{choice['chosen_health']:.0%} health while {_pretty(choice['better'])} "
                        f"was in reach at {choice['better_health']:.0%}.",
                        "When a weak enemy is in reach as you go in, finish them first: one "
                        "kill early changes the fight more than damage spread on a healthy hero.",
                        [
                            _ev(
                                f"{_pretty(first['tg'])} {choice['chosen_health']:.0%}, "
                                f"{_pretty(choice['better'])} {choice['better_health']:.0%}, "
                                f"{choice['distance']:.0f} units away",
                                "replay:snapshots",
                            )
                        ],
                        could_know="yes",
                        confidence="close call",
                        phase=fight["phase"],
                        fight=fight["number"],
                    )
                )

        # 2. Disables and the immunity item.
        disables = [
            e
            for e in window
            if e["k"] == "mod"
            and hero_key(e["tg"]) == me
            and hero_key(e["a"]) != me
            and is_disable(e.get("m"), float(e["stun"]))
        ]
        disables = _first_per_source(disables)
        detail["disabled_by"] = [{"t": d["t"], "by": d["a"], "what": d["m"]} for d in disables]
        bkb = next(
            (
                e
                for e in window
                if e["k"] == "item" and hero_key(e["a"]) == me and e["n"] == immunity
            ),
            None,
        )
        detail["immunity_at"] = bkb["t"] if bkb else None
        if bkb and disables:
            before = [d for d in disables if d["t"] < bkb["t"] and bkb["t"] - d["t"] <= 15]
            if before:
                names = ", ".join(
                    f"{_pretty(d['m'])} from {_pretty(d['a'])} at {_clock(d['t'])}"
                    for d in before[:3]
                )
                findings.append(
                    _f(
                        "immunity_after_disable",
                        bkb["t"],
                        f"In {label} {immunity_name} went up at {_clock(bkb['t'])}, after {names}.",
                        f"Turn on {immunity_name} as you commit, before their disables land, "
                        "not in answer to them.",
                        [
                            _ev(
                                f"{len(before)} disable(s) before {immunity_name}",
                                "replay:combat_log",
                            )
                        ],
                        could_know="yes",
                        confidence="moderate",
                        phase=fight["phase"],
                        fight=fight["number"],
                    )
                )
        elif (
            not bkb
            and fight.get("immunity_owned")
            and not fight.get("immunity_maybe_on_cooldown")
            and len(disables) >= 2
        ):
            names = ", ".join(
                f"{_pretty(d['m'])} ({_pretty(d['a'])}, {_clock(d['t'])})" for d in disables[:3]
            )
            findings.append(
                _f(
                    "disabled_without_immunity",
                    disables[0]["t"],
                    f"In {label} you were disabled {len(disables)} times with {immunity_name} "
                    f"unused: {names}.",
                    f"{immunity_name} is for exactly this. Use it as you go in.",
                    [_ev(f"{len(disables)} disables, no {immunity_name} use", "replay:combat_log")],
                    could_know="yes",
                    confidence="moderate",
                    phase=fight["phase"],
                    fight=fight["number"],
                )
            )

        # 3. Ultimate timing.
        ult = next(
            (
                e
                for e in window
                if e["k"] == "abil" and hero_key(e["a"]) == me and e["n"] == keys.ultimate
            ),
            None,
        )
        detail["ultimate_at"] = ult["t"] if ult else None

        # 4. When to leave, and 5. whether the killer was visible.
        deaths = [e for e in window if e["k"] == "death"]
        mine = [d for d in deaths if hero_key(d["tg"]) == me]
        if mine:
            death = mine[-1]
            detail["died_at"] = death["t"]
            ally_deaths = [
                d
                for d in deaths
                if hero_key(d["tg"]) != me
                and team_of(hero_key(d["tg"]), d["t"] - 1) == my_team
                and d["t"] < death["t"]
            ]
            if fight.get("result") == "lost" and len(ally_deaths) >= 2:
                turn = ally_deaths[1]["t"]
                state = _situation(snaps, me, my_team, turn)
                # Only if you were in it then: an enemy near you, not fresh from the fountain.
                if state and state["enemies"] >= 1 and death["t"] - turn >= 2:
                    findings.append(
                        _f(
                            "bail_moment",
                            turn,
                            f"In {label} two allies were down at {_clock(turn)}. You had "
                            f"{state['health']:.0%} health, {state['enemies']} enemies and "
                            f"{state['allies']} allies within {NEAR} units. You died "
                            f"{death['t'] - turn:.0f} s later.",
                            "That was the moment to leave: walk out of their reach, use your "
                            "escape item, and come back for the next fight.",
                            [
                                _ev(
                                    "ally deaths and your health from the replay",
                                    "replay:snapshots",
                                )
                            ],
                            could_know="yes",
                            confidence="close call",
                            phase=fight["phase"],
                            fight=fight["number"],
                        )
                    )
            findings += _killer_visibility(window, death, me, seen_by_us, label, fight["phase"])
        details.append(detail)
    findings += _deaths_outside_fights(actions, summary, me, seen_by_us)
    return {"fights": details, "findings": findings}


def _deaths_outside_fights(
    events: list[dict[str, Any]], summary: dict[str, Any], me: str, seen_by_us: str
) -> list[dict[str, Any]]:
    """Pick-offs: who killed you, and could your team see them when the damage started."""
    windows = [(f["start"] - FIGHT_LEAD, f["end"] + 2) for f in summary.get("fights") or []]
    out = []
    for death in (e for e in events if e.get("k") == "death" and hero_key(e["tg"]) == me):
        if any(a <= death["t"] <= b for a, b in windows):
            continue
        killer = death.get("a")
        first = next(
            (
                e
                for e in events
                if e.get("k") == "dmg"
                and e["a"] == killer
                and hero_key(e["tg"]) == me
                and death["t"] - 15 <= e["t"] <= death["t"]
            ),
            None,
        )
        phase = game_phase(death["t"])
        if first is None:
            continue
        if first.get(seen_by_us, True):
            out.append(
                _f(
                    "pickoff_seen",
                    death["t"],
                    f"Died at {_clock(death['t'])} away from a team fight. "
                    f"{_pretty(killer)} was visible to your team when the damage started at "
                    f"{_clock(first['t'])}.",
                    "You could have seen them coming: keep an eye on the minimap while farming "
                    "and leave as soon as they show up near you.",
                    [_ev("combat log visibility for your team", "replay:combat_log")],
                    could_know="yes",
                    confidence="moderate",
                    phase=phase,
                )
            )
        else:
            out.append(
                _f(
                    "pickoff_from_fog",
                    death["t"],
                    f"Died at {_clock(death['t'])} away from a team fight. "
                    f"{_pretty(killer)} hit you first from fog at {_clock(first['t'])}.",
                    "Count the enemies missing from the map before farming far from your team.",
                    [_ev("combat log visibility for your team", "replay:combat_log")],
                    could_know="no",
                    confidence="moderate",
                    phase=phase,
                )
            )
    return out


def _first_per_source(disables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per caster and modifier within two seconds: auras re-apply every tick."""
    out: list[dict[str, Any]] = []
    last: dict[tuple[str, str], float] = {}
    for row in disables:
        key = (row["a"], row["m"])
        if key in last and row["t"] - last[key] < 2:
            continue
        last[key] = row["t"]
        out.append(row)
    return out


def _target_choice(
    snaps: Snapshots, me: str, my_team: int, hit: dict[str, Any]
) -> dict[str, Any] | None:
    rows = snaps.at(hit["t"])
    mine = rows.get(me)
    chosen = rows.get(hero_key(hit["tg"]))
    if not mine or not chosen:
        return None
    chosen_health = _health(chosen)
    if chosen_health < HEALTHY:
        return None
    best = None
    for key, row in rows.items():
        if row[0] == my_team or key == hero_key(hit["tg"]) or not _alive(row):
            continue
        distance = _distance(mine, row)
        weak = distance <= REACH and _health(row) <= LOW_HEALTH
        if weak and (best is None or _health(row) < best[1]):
            best = (key, _health(row), distance)
    if best is None:
        return None
    return {
        "chosen_health": chosen_health,
        "better": best[0],
        "better_health": best[1],
        "distance": best[2],
    }


def _situation(snaps: Snapshots, me: str, my_team: int, t: float) -> dict[str, Any] | None:
    rows = snaps.at(t)
    mine = rows.get(me)
    if not mine or not _alive(mine):
        return None
    enemies = allies = 0
    for key, row in rows.items():
        if key == me or not _alive(row) or _distance(mine, row) > NEAR:
            continue
        if row[0] == my_team:
            allies += 1
        else:
            enemies += 1
    return {"health": _health(mine), "enemies": enemies, "allies": allies}


def _killer_visibility(
    window: list[dict[str, Any]],
    death: dict[str, Any],
    me: str,
    seen_by_us: str,
    label: str,
    phase: str,
) -> list[dict[str, Any]]:
    killer = death.get("a")
    if not str(killer or "").startswith("npc_dota_hero_"):
        return []
    first = next(
        (e for e in window if e["k"] == "dmg" and e["a"] == killer and hero_key(e["tg"]) == me),
        None,
    )
    if first is None or first.get(seen_by_us, True):
        return []
    return [
        _f(
            "killer_from_fog",
            first["t"],
            f"In {label} {_pretty(killer)}, who killed you, was not visible to your team "
            f"when their first damage landed at {_clock(first['t'])}.",
            "You could not see this coming. Ask whether the map showed them missing before.",
            [_ev("combat log visibility for your team", "replay:combat_log")],
            could_know="no",
            confidence="moderate",
            phase=phase,
        )
    ]


def _f(
    kind: str,
    time: float,
    text: str,
    should: str,
    evidence: list[dict[str, Any]],
    *,
    could_know: str,
    confidence: str,
    phase: str,
    fight: int | None = None,
) -> dict[str, Any]:
    return {
        "fight": fight,
        "kind": kind,
        "phase": phase,
        "time": int(time),
        "clock": _clock(time),
        "text": text,
        "should_have": should,
        "evidence": evidence,
        "could_know": could_know,
        "confidence": confidence,
        "source": "replay",
    }


def _ev(text: str, ref: str) -> dict[str, Any]:
    return {"text": text, "fact": OBSERVED, "ref": ref}


__all__ = [
    "ReplayError",
    "Snapshots",
    "analyse",
    "download_replay",
    "find_local_replay",
    "hero_key",
    "is_disable",
    "load_events",
    "parser_classpath",
    "run_parser",
    "unpack",
]
