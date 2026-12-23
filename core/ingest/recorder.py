"""Recorder wrapper around the Phase 0 match recorder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from capture_kit.fairplay import Filtered
from capture_kit.recorder import MatchRecorder, Recording
from capture_kit.recordings import LoadedRecording, load_recording

__all__ = ["MatchRecorder", "Recording", "LoadedRecording", "load_recording", "open_recorder"]


def open_recorder(folder: Path, session: dict[str, Any], say=print) -> MatchRecorder:
    folder.mkdir(parents=True, exist_ok=True)
    return MatchRecorder(folder, session, say=say)


def record_filtered(recorder: MatchRecorder, filtered: Filtered, match_id: object) -> None:
    recorder.add(filtered, match_id)
