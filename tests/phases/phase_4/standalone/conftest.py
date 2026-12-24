import pytest

from core.knowledge.pack import load_pack


@pytest.fixture(scope="session")
def pack():
    return load_pack("7.42a")
