"""Writes one compressed recording per match.

A recording is two files:
  <name>.jsonl.gz      header, filtered snapshots, footer
  <name>.fields.json   every field path and type seen, without values or times
"""

from __future__ import annotations

import gzip
import json
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from capture_kit import __version__
from capture_kit.changes import Change, HeroChanges
from capture_kit.fairplay import Filtered
from capture_kit.snapshot import format_clock

SCHEMA = 1
FLUSH_EVERY = 10
MAX_FIELD_PATHS = 5000

STEAM_ID = re.compile(r"7656119\d{10}|STEAM_[0-5]:[01]:\d+|\[U:1:\d+\]")


class UnsafeRecordError(RuntimeError):
    pass


class Recording:
    def __init__(self, folder: Path, session: dict[str, Any]) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        stem = f"{datetime.now():%Y%m%d-%H%M%S}-{session['kind']}"
        number = 1
        while (folder / f"{stem}-{number}.jsonl.gz").exists():
            number += 1
        self.path = folder / f"{stem}-{number}.jsonl.gz"
        self.fields_path = folder / f"{stem}-{number}.fields.json"
        self._file = gzip.open(self.path, "xt", encoding="utf-8", newline="\n")  # noqa: SIM115
        self._started = time.monotonic()
        self.snapshots = 0
        self._fields: dict[str, set[tuple[str, str]]] = {"playing": set(), "spectating": set()}
        self._refused: set[str] = set()
        self._fields_complete = True
        self._write({"type": "header", "schema": SCHEMA, "kit": __version__, **session})
        self._file.flush()

    def add(self, filtered: Filtered) -> dict[str, Any]:
        record: dict[str, Any] = {
            "type": "snapshot",
            "n": self.snapshots + 1,
            "t": round(time.monotonic() - self._started, 3),
            "game": filtered.data,
        }
        if filtered.spectating:
            record["spectating"] = True
        self._write(record)
        self.snapshots += 1
        if self.snapshots % FLUSH_EVERY == 0:
            self._file.flush()
        self._note_fields(filtered)
        return record

    def _write(self, record: dict[str, Any]) -> None:
        line = json.dumps(record, separators=(",", ":"))
        # The filter should make this impossible. It is checked again because
        # a recording may later be shared.
        if STEAM_ID.search(line):
            raise UnsafeRecordError("a Steam ID got past the filter; snapshot not written")
        self._file.write(line + "\n")

    def _note_fields(self, filtered: Filtered) -> None:
        seen = self._fields["spectating" if filtered.spectating else "playing"]
        new = filtered.fields - seen
        new_refused = filtered.refused - self._refused
        if len(seen) + len(new) > MAX_FIELD_PATHS:
            self._fields_complete = False
            new = set()
        if new or new_refused:
            seen |= new
            self._refused |= new_refused
            self._save_fields()

    def _save_fields(self) -> None:
        document = {
            "schema": SCHEMA,
            "note": "Paths and types only. Values are never written here.",
            **{mode: _by_path(found) for mode, found in self._fields.items()},
            "refused": sorted(self._refused),
            "complete": self._fields_complete,
        }
        temporary = self.fields_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(document, indent=1), encoding="utf-8")
        temporary.replace(self.fields_path)

    def close(self, reason: str) -> None:
        if self._file.closed:
            return
        self._write({"type": "footer", "reason": reason, "snapshots": self.snapshots})
        self._file.close()
        self._save_fields()


def _by_path(found: set[tuple[str, str]]) -> dict[str, list[str]]:
    paths: dict[str, list[str]] = {}
    for path, kind in sorted(found):
        paths.setdefault(path, []).append(kind)
    return paths


class MatchRecorder:
    """Splits the incoming stream into one recording per match."""

    def __init__(
        self,
        folder: Path,
        session: dict[str, Any],
        say: Callable[[str], None] = print,
    ) -> None:
        self.folder = folder
        self.session = session
        self.say = say
        self.current: Recording | None = None
        self.finished: list[Path] = []
        self._match: tuple[str, object] | None = None
        self._last_game_time: int | None = None
        self._paused = False
        self._changes = HeroChanges()
        self._closed = False
        self._lock = threading.Lock()

    def add(self, filtered: Filtered, match_id: object) -> None:
        """match_id is only compared in memory. It is never written."""
        with self._lock:
            game_map = filtered.data.get("map")
            # A message that is still in progress must not open a new file after close().
            if not game_map or self._closed:
                return
            match = (str(match_id), game_map.get("name"))
            game_time = game_map.get("game_time")
            restarted = (
                game_time is not None
                and self._last_game_time is not None
                and game_time < self._last_game_time - 1
            )
            if self.current and (match != self._match or restarted):
                self._finish("next match")
            if self.current is None:
                self.current = Recording(self.folder, self.session)
                self._last_game_time = None
                self._changes = HeroChanges()
                self.say(f"Recording started: {self.current.path.name}")
            self._match = match
            if game_time is not None:
                self._last_game_time = game_time
            record = self.current.add(filtered)
            self._show(self._changes.update(record))
            self._report_pause(game_map)

    def _show(self, changes: list[Change]) -> None:
        for change in changes:
            self.say(change.line())

    def _report_pause(self, game_map: dict[str, Any]) -> None:
        paused = game_map.get("paused") is True
        if paused and not self._paused:
            self.say(f"Paused moment saved at {format_clock(game_map.get('clock_time'))}")
        self._paused = paused

    def _finish(self, reason: str) -> None:
        if self.current is None:
            return
        self._show(self._changes.finish())
        self.current.close(reason)
        self.finished.append(self.current.path)
        self.say(f"Recording saved: {self.current.path} ({self.current.snapshots} snapshots)")
        self.current = None

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._finish("capture stopped")
