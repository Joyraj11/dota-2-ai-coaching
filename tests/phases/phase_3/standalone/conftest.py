import json
from pathlib import Path

import pytest

from core.knowledge.pack import PatchPack, load_pack

ROOT = Path(__file__).resolve().parents[4]
F_PACK = ROOT / "tests" / "fixtures" / "f-pack" / "pack.json"


@pytest.fixture
def pack():
    return load_pack("7.42a")


@pytest.fixture
def tiny_pack():
    return PatchPack(json.loads(F_PACK.read_text("utf-8")), F_PACK)
