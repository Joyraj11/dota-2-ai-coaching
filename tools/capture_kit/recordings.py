"""Opens recordings again and checks that they are sound."""

from __future__ import annotations

import gzip
import json
import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from capture_kit.fairplay import fold
from capture_kit.recorder import SCHEMA, STEAM_ID
from capture_kit.snapshot import format_clock, get

SUFFIX = ".jsonl.gz"
LIVE_STATES = ("DOTA_GAMERULES_STATE_PRE_GAME", "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS")
# While the clock runs, Dota has something new to send every second.
MAX_SILENCE = 5.0
CLOCK_TOLERANCE = 3.0
_IDENTITY_KEY = re.compile(r'"(steam_?id|account_?id|matchid|token)[^"]*":', re.IGNORECASE)


class RecordingError(ValueError):
    pass


@dataclass
class LoadedRecording:
    path: Path
    header: dict[str, Any]
    snapshots: list[dict[str, Any]]
    cut_short: bool
    raw: str
    playing: dict[str, list[str]] = field(default_factory=dict)
    spectating: dict[str, list[str]] = field(default_factory=dict)
    refused: list[str] = field(default_factory=list)
    checks: dict[str, Any] = field(default_factory=dict)
    fields_found: bool = True
    fields_complete: bool = True

    @property
    def name(self) -> str:
        return self.path.name.removesuffix(SUFFIX)

    @property
    def kind(self) -> str:
        return str(self.header.get("kind"))

    @property
    def role(self) -> int | None:
        return self.header.get("role")

    @property
    def minimap(self) -> bool:
        return self.header.get("minimap") is True

    @property
    def was_spectating(self) -> bool:
        return any(s.get("spectating") for s in self.snapshots)

    def live(self) -> list[dict[str, Any]]:
        """Snapshots of the player's own running match, which are the evidence."""
        return [
            s
            for s in self.snapshots
            if not s.get("spectating") and get(s, "map", "game_state") in LIVE_STATES
        ]

    def own(self) -> list[dict[str, Any]]:
        """Every snapshot of the player's own hero, whatever the game state."""
        return [s for s in self.snapshots if not s.get("spectating")]

    def seen_values(self, block: str, key: str) -> list[Any]:
        """Each different value, in order of first appearance."""
        values = (get(s, block, key) for s in self.live())
        return list(dict.fromkeys(v for v in values if v is not None))


def side_files(path: Path) -> tuple[Path, Path]:
    stem = path.name.removesuffix(SUFFIX)
    return path.with_name(f"{stem}.fields.json"), path.with_name(f"{stem}.check.json")


def load_recording(path: Path) -> LoadedRecording:
    text, cut_short = _read(path)
    records = []
    lines = text.split("\n")
    for number, line in enumerate(lines, 1):
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except ValueError as error:
            if cut_short and number == len(lines):
                break
            raise RecordingError(f"{path.name}: line {number} is damaged") from error
    if not records or records[0].get("type") != "header":
        raise RecordingError(f"{path.name}: this is not a recording")
    if records[0].get("schema") != SCHEMA:
        raise RecordingError(f"{path.name}: made by a different version of the kit")

    loaded = LoadedRecording(
        path=path,
        header=records[0],
        snapshots=[r for r in records if r.get("type") == "snapshot"],
        cut_short=cut_short or records[-1].get("type") != "footer",
        raw=text,
    )
    fields_path, check_path = side_files(path)
    if fields_path.exists():
        content = fields_path.read_text("utf-8")
        loaded.raw += content
        document = json.loads(content)
        loaded.playing = document["playing"]
        loaded.spectating = document["spectating"]
        loaded.refused = document["refused"]
        loaded.fields_complete = document["complete"]
    else:
        loaded.fields_found = False
    if check_path.exists():
        content = check_path.read_text("utf-8")
        loaded.raw += content
        loaded.checks = json.loads(content)
    return loaded


def _read(path: Path) -> tuple[str, bool]:
    """Read as far as possible: closing the window mid-game cuts the file short."""
    data = bytearray()
    cut_short = False
    try:
        with gzip.open(path, "rb") as file:
            while chunk := file.read1(65536):
                data += chunk
    except EOFError:
        cut_short = True
    except (OSError, zlib.error) as error:
        raise RecordingError(f"{path.name}: cannot be opened ({error})") from error
    return data.decode("utf-8", errors="ignore" if cut_short else "strict"), cut_short


def clock_problems(recording: LoadedRecording) -> list[str]:
    """Compare the game clock with real time between neighbouring snapshots."""
    live = [
        (s["t"], get(s, "map", "clock_time"), get(s, "map", "paused")) for s in recording.live()
    ]
    if len(live) < 2:
        return ["too few snapshots of a running game to judge the clock"]
    problems = []
    if any(clock is None for _, clock, _ in live):
        problems.append("the clock is missing from some snapshots")
    known = [entry for entry in live if entry[1] is not None]
    for (t0, clock0, paused0), (t1, clock1, paused1) in zip(known, known[1:], strict=False):
        real, game = t1 - t0, clock1 - clock0
        at = format_clock(clock0)
        if game < 0:
            problems.append(f"the clock went back {-game} s after {at}")
        elif paused0 or paused1:
            # A pause can start or end between two snapshots.
            if game > real + CLOCK_TOLERANCE:
                problems.append(f"the clock jumped {game} s during a pause at {at}")
        elif real > MAX_SILENCE:
            problems.append(f"no messages for {real:.0f} s after {at}")
        elif abs(game - real) > CLOCK_TOLERANCE:
            problems.append(f"the clock moved {game} s in {real:.0f} real seconds after {at}")
    return problems


def identity_problems(recording: LoadedRecording, extra: list[str] | None = None) -> list[str]:
    problems = []
    if STEAM_ID.search(recording.raw):
        problems.append("contains a Steam ID")
    if _IDENTITY_KEY.search(recording.raw):
        problems.append("contains an ID or token field")
    for number, secret in enumerate(extra or [], 1):
        pattern = rf"(?<![A-Za-z0-9]){re.escape(json.dumps(secret)[1:-1])}(?![A-Za-z0-9])"
        if re.search(pattern, recording.raw, re.IGNORECASE):
            problems.append(f"contains entry {number} of what you typed")
    return problems


def message_interval(recording: LoadedRecording) -> float | None:
    times = [s["t"] for s in recording.live() if not get(s, "map", "paused")]
    gaps = sorted(b - a for a, b in zip(times, times[1:], strict=False))
    return gaps[len(gaps) // 2] if gaps else None


def folded_paths(snapshot: dict[str, Any]) -> set[str]:
    """Paths of the stored values, in the form policy.yaml uses."""
    own = get(snapshot, "player", "team_name")
    paths: set[str] = set()

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                part = "{own}" if path == "buildings" and key == own else fold(key)
                walk(value, f"{path}.{part}" if path else part)
        elif isinstance(node, list):
            for entry in node:
                label = entry.get("event_type") if isinstance(entry, dict) else None
                walk(entry, f"{path}[{label}]")
        else:
            paths.add(path)

    walk(snapshot["game"], "")
    return paths
