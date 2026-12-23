import os
from pathlib import Path

import pytest

RECORDING_NAMES = (
    "20261223-140418-demo-1.jsonl.gz",
    "20261223-144146-bot-1.jsonl.gz",
    "20261223-153654-bot-1.jsonl.gz",
    "20261223-161156-bot-1.jsonl.gz",
    "20261223-174939-live-1.jsonl.gz",
)

STORE_UPLOADS = Path("/cursor/stores/bc-6e717d2e-af07-4150-8f63-64f7dd93a621/uploads")


def recordings_folder() -> Path | None:
    candidates = []
    if env := os.environ.get("DOTA_COACH_RECORDINGS"):
        candidates.append(Path(env))
    candidates.append(Path("tests/fixtures/recordings"))
    candidates.append(STORE_UPLOADS)
    for folder in candidates:
        if folder.is_dir() and all((folder / name).is_file() for name in RECORDING_NAMES):
            return folder
    return None


@pytest.fixture(scope="session")
def frec():
    folder = recordings_folder()
    if folder is None:
        pytest.skip("F-REC recordings are private and were not found")
    return folder


@pytest.fixture(scope="session")
def pack():
    from core.knowledge.pack import load_pack

    return load_pack("7.42a")
