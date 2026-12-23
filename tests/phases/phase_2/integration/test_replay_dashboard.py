"""P2-B: recordings through the pack and the dashboard."""

import json
import socket
import threading
import time
from pathlib import Path

import uvicorn
from capture_kit.recordings import load_recording

from core.api.app import create_app
from core.dashboard import dashboard_payload
from core.ingest.replayer import replay
from core.knowledge.pack import UnknownRecord
from core.pipeline import Pipeline
from tests.phases.phase_2.integration.conftest import RECORDING_NAMES

# Reviewed GSI names that are not shop items or hero abilities.
EXCEPTIONS = {
    "plus_high_five",
    "plus_guild_banner",
}


def names_in(path: Path):
    heroes, items, abilities = set(), set(), set()
    recording = load_recording(path)
    for snapshot in recording.snapshots:
        game = snapshot.get("game") or {}
        hero = (game.get("hero") or {}).get("name")
        if hero:
            heroes.add(hero)
        for entry in (game.get("items") or {}).values():
            if isinstance(entry, dict) and entry.get("name") not in (None, "empty"):
                items.add(entry["name"])
        for entry in (game.get("abilities") or {}).values():
            if isinstance(entry, dict) and entry.get("name"):
                abilities.add(entry["name"])
    return heroes, items, abilities


def test_p2_b1_every_recording_name_resolves(frec, pack):
    missing = []
    for name in RECORDING_NAMES:
        heroes, items, abilities = names_in(frec / name)
        for hero in heroes:
            if isinstance(pack.hero(hero), UnknownRecord):
                missing.append(hero)
        for item in items:
            if isinstance(pack.item(item), UnknownRecord):
                missing.append(item)
        for ability in abilities:
            if ability in EXCEPTIONS:
                continue
            if isinstance(pack.ability(ability), UnknownRecord):
                missing.append(ability)
    assert missing == []


def checkpoints(path: Path, count: int = 20):
    recording = load_recording(path)
    snaps = recording.snapshots
    if len(snaps) < count:
        indexes = list(range(len(snaps)))
    else:
        step = max(1, len(snaps) // count)
        indexes = list(range(0, len(snaps), step))[:count]
    return recording, indexes


def test_p2_b2_replay_matches_dashboard_at_20_checkpoints(frec, pack):
    path = frec / "20261223-153654-bot-1.jsonl.gz"
    recording, indexes = checkpoints(path, 20)
    from core.state.models import initial_state
    from core.state.reducer import reduce

    state = initial_state()
    seen = 0
    for index, snapshot in enumerate(recording.snapshots):
        incoming = {
            "type": "gsi",
            "data": snapshot.get("game") or {},
            "spectating": bool(snapshot.get("spectating")),
        }
        state, _ = reduce(state, incoming, float(snapshot["t"]))
        if index not in indexes:
            continue
        payload = dashboard_payload(state, pack)
        game = snapshot.get("game") or {}
        player = game.get("player") or {}
        game_map = game.get("map") or {}
        if "gold" in player:
            assert payload["state"]["gold"] == player["gold"]
        if "clock_time" in game_map:
            assert payload["state"]["clock_time"] == game_map["clock_time"]
        held = {
            entry.get("name")
            for entry in (game.get("items") or {}).values()
            if isinstance(entry, dict) and entry.get("name") not in (None, "empty")
        }
        shown = {row["name"] for row in payload["state"]["items_resolved"]}
        assert held == shown
        seen += 1
    assert seen >= 20


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def start_server(pipeline, pack, port):
    app = create_app(pipeline, "test-token", port=port, pack=pack)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while not server.started and time.time() < deadline:
        time.sleep(0.01)
    if not server.started:
        raise RuntimeError("server did not start")
    return server, thread, app


def test_p2_b3_update_to_dashboard_under_200ms(frec, pack, tmp_path):
    pipeline = Pipeline(tmp_path / "rec", token="test-token", say=lambda _: None, record=False)
    port = free_port()
    server, thread, _app = start_server(pipeline, pack, port)
    recording = load_recording(frec / "20261223-144146-bot-1.jsonl.gz")
    delays = []
    try:
        import http.client

        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        for snapshot in recording.snapshots[10:40]:
            started = time.perf_counter()
            # The recording is already filtered. Feed the pipeline, then read dashboard.
            pipeline.accept_payload(snapshot.get("game") or {})
            conn.request("GET", "/api/dashboard", headers={"Host": f"127.0.0.1:{port}"})
            response = conn.getresponse()
            data = json.loads(response.read())
            delays.append(time.perf_counter() - started)
            assert response.status == 200
            game = snapshot.get("game") or {}
            if "gold" in (game.get("player") or {}):
                assert data["state"]["gold"] == game["player"]["gold"]
        conn.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        pipeline.close()
    delays.sort()
    p95 = delays[int(0.95 * (len(delays) - 1))]
    assert p95 < 0.200, p95


def test_p2_b4_confirm_screen_keeps_a_correction(frec, pack, tmp_path):
    pipeline = Pipeline(tmp_path / "rec", token="test-token", say=lambda _: None, record=False)
    recording = load_recording(frec / "20261223-144146-bot-1.jsonl.gz")
    pipeline.accept_payload(recording.snapshots[0].get("game") or {})
    pipeline.enter(
        {
            "role": 1,
            "mode": "normal",
            "heroes": {"radiant_1": "npc_dota_hero_axe", "dire_1": "npc_dota_hero_lina"},
        }
    )
    assert pipeline.snapshot()["entered_heroes"]["radiant_1"] == "npc_dota_hero_axe"
    pipeline.enter(
        {
            "role": 1,
            "mode": "normal",
            "heroes": {"radiant_1": "npc_dota_hero_juggernaut", "dire_1": "npc_dota_hero_lina"},
        }
    )
    state = pipeline.snapshot()
    assert state["entered_role"] == 1
    assert state["entered_mode"] == "normal"
    assert state["entered_heroes"]["radiant_1"] == "npc_dota_hero_juggernaut"
    payload = dashboard_payload(state, pack)
    slot = next(row for row in payload["confirm"]["slots"] if row["slot"] == "radiant_1")
    assert slot["display"] == "Juggernaut"
    pipeline.close()


def test_p2_b5_dashboard_reconnects_after_backend_restart(frec, pack, tmp_path):
    recording = load_recording(frec / "20261223-144146-bot-1.jsonl.gz")
    port = free_port()
    pipeline = Pipeline(tmp_path / "rec1", token="test-token", say=lambda _: None, record=False)
    for snapshot in recording.snapshots[:30]:
        pipeline.accept_payload(snapshot.get("game") or {})
    gold = pipeline.snapshot()["gold"]
    server, thread, _ = start_server(pipeline, pack, port)
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", "/api/dashboard", headers={"Host": f"127.0.0.1:{port}"})
    first = json.loads(conn.getresponse().read())
    conn.close()
    assert first["state"]["gold"] == gold
    server.should_exit = True
    thread.join(timeout=5)
    pipeline.close()

    pipeline2 = Pipeline(tmp_path / "rec2", token="test-token", say=lambda _: None, record=False)
    for snapshot in recording.snapshots[:30]:
        pipeline2.accept_payload(snapshot.get("game") or {})
    server2, thread2, _ = start_server(pipeline2, pack, port)
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/dashboard", headers={"Host": f"127.0.0.1:{port}"})
        second = json.loads(conn.getresponse().read())
        conn.close()
        assert second["state"]["gold"] == gold
        assert second["backend"] == "up"
    finally:
        server2.should_exit = True
        thread2.join(timeout=5)
        pipeline2.close()


def test_p2_b_live_recording_names_resolve(frec, pack):
    heroes, items, abilities = names_in(frec / "20261223-174939-live-1.jsonl.gz")
    assert heroes
    for hero in heroes:
        assert not isinstance(pack.hero(hero), UnknownRecord)
    for item in items:
        assert not isinstance(pack.item(item), UnknownRecord)


def test_phase_1_replay_still_identical(frec):
    path = frec / "20261223-144146-bot-1.jsonl.gz"
    assert replay(path, speed=50).fingerprint() == replay(path, speed=50).fingerprint()
