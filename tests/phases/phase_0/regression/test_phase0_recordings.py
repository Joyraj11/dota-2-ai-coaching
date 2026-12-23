"""Phase 0 recording checks, rerun as Phase 1 stage C when F-REC is present."""

import os
from pathlib import Path

import pytest
from capture_kit.recordings import clock_problems, identity_problems, load_recording

RECORDING_NAMES = (
    "20261223-140418-demo-1.jsonl.gz",
    "20261223-144146-bot-1.jsonl.gz",
    "20261223-153654-bot-1.jsonl.gz",
    "20261223-161156-bot-1.jsonl.gz",
)
STORE_UPLOADS = Path("/cursor/stores/bc-6e717d2e-af07-4150-8f63-64f7dd93a621/uploads")


def _folder() -> Path | None:
    candidates = []
    if env := os.environ.get("DOTA_COACH_RECORDINGS"):
        candidates.append(Path(env))
    candidates.append(Path("tests/fixtures/recordings"))
    candidates.append(STORE_UPLOADS)
    for folder in candidates:
        if folder.is_dir() and all((folder / name).is_file() for name in RECORDING_NAMES):
            return folder
    return None


def test_phase_0_recording_checks_still_hold():
    folder = _folder()
    if folder is None:
        pytest.skip("F-REC recordings are private and were not found")
    for name in RECORDING_NAMES:
        loaded = load_recording(folder / name)
        assert clock_problems(loaded) == []
        assert identity_problems(loaded) == []
        assert loaded.snapshots
