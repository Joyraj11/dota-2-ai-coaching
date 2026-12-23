"""Browser test: confirm-screen picks survive live dashboard updates."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from capture_kit.recordings import load_recording
from synthetic import message

from core.api.app import create_app
from core.pipeline import Pipeline
from tests.phases.phase_2.standalone.conftest import TOKEN, free_port

ROOT = Path(__file__).resolve().parents[4]
STORE = Path("/cursor/stores/bc-6e717d2e-af07-4150-8f63-64f7dd93a621/uploads")
RECORDING = STORE / "20261223-144146-bot-1.jsonl.gz"


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("playwright is not installed")
    return sync_playwright


@pytest.fixture
def coach(tmp_path, pack):
    import uvicorn

    pipeline = Pipeline(tmp_path / "recordings", token=TOKEN, say=lambda _: None, record=False)
    port = free_port()
    app = create_app(pipeline, TOKEN, port=port, pack=pack)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while not server.started and time.time() < deadline:
        time.sleep(0.01)
    if not server.started:
        raise RuntimeError("server did not start")
    yield pipeline, port
    server.should_exit = True
    thread.join(timeout=5)
    pipeline.close()


def _feed(pipeline: Pipeline, stop: threading.Event) -> None:
    if RECORDING.is_file():
        snapshots = load_recording(RECORDING).snapshots
        index = 0
        while not stop.is_set():
            game = snapshots[index % len(snapshots)].get("game") or {}
            pipeline.accept_payload(game)
            index += 1
            stop.wait(0.4)
        return
    clock = 60
    while not stop.is_set():
        payload = message(clock=clock, hero="dragon_knight", team="radiant")
        payload.pop("auth", None)
        pipeline.accept_payload(payload)
        clock += 1
        stop.wait(0.4)


def test_confirm_picks_survive_live_updates(coach):
    sync_playwright = _playwright()
    pipeline, port = coach
    stop = threading.Event()
    feeder = threading.Thread(target=_feed, args=(pipeline, stop), daemon=True)
    feeder.start()
    time.sleep(0.6)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/", wait_until="domcontentloaded")
            page.wait_for_selector("[data-testid=confirm]")
            page.wait_for_selector("[data-testid=own-hero]")
            page.wait_for_function(
                """() => {
                  const text = document.querySelector('[data-testid=own-hero]')?.textContent || '';
                  return text.includes('Juggernaut') || text.includes('Dragon Knight');
                }"""
            )
            own = page.locator("[data-testid=own-hero]").inner_text()
            assert "unknown" not in own.lower()
            locked_select = page.locator("select[data-testid^=hero-][disabled]")
            assert locked_select.count() == 1
            page.locator("[data-testid=role]").select_option("2")
            page.locator("[data-testid=mode]").select_option("normal")
            radiant_locked = page.locator("[data-testid=hero-radiant_1]").is_disabled()
            target = "hero-dire_1" if radiant_locked else "hero-radiant_1"
            search = target.removeprefix("hero-")
            page.locator(f"[data-testid=search-{search}]").fill("axe")
            page.locator(f"[data-testid={target}]").select_option("npc_dota_hero_axe")
            before = page.locator(f"[data-testid={target}]").input_value()
            assert before == "npc_dota_hero_axe"
            page.wait_for_timeout(2500)
            assert page.locator("[data-testid=role]").input_value() == "2"
            assert page.locator("[data-testid=mode]").input_value() == "normal"
            assert page.locator(f"[data-testid={target}]").input_value() == "npc_dota_hero_axe"
            page.locator("button[type=submit]").click()
            page.wait_for_selector("[data-testid=save-status]")
            assert "saved" in page.locator("[data-testid=save-status]").inner_text().lower()
            browser.close()
    finally:
        stop.set()
        feeder.join(timeout=2)
    state = pipeline.snapshot()
    assert state["entered_role"] == 2
    assert state["entered_mode"] == "normal"
    assert "npc_dota_hero_axe" in state["entered_heroes"].values()
    assert state["hero_name"] in state["entered_heroes"].values()
    # Keep json imported for a failed snapshot dump if needed.
    assert json.dumps(state["entered_heroes"])
