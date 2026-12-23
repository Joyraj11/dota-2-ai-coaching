import pytest
from capture_kit import recorder
from synthetic import Clock


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(recorder.time, "monotonic", fake)
    return fake


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("DOTA_CAPTURE_HOME", str(tmp_path / "home"))
    return tmp_path / "home"
