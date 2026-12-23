"""P2-A7 and P2-A9: dashboard states and phone pairing."""

import http.client
import json
from pathlib import Path

from pipeline_helpers import filtered
from synthetic import message

from core.dashboard import dashboard_payload
from core.state.models import initial_state
from core.state.reducer import reduce

ROOT = Path(__file__).resolve().parents[4]


def get(server, path="/", headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
    try:
        connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        return response.status, body
    finally:
        connection.close()


def playing_state():
    payload = message()
    payload["map"]["game_state"] = "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"
    state, _ = reduce(initial_state(), filtered(payload), 1.0)
    state, _ = reduce(
        state,
        {
            "type": "entered",
            "role": 1,
            "mode": "normal",
            "heroes": {
                "radiant_1": "npc_dota_hero_sven",
                "dire_1": "npc_dota_hero_axe",
            },
        },
        1.1,
    )
    return state


def test_p2_a7_dashboard_states_are_readable_and_different(pack):
    normal = dashboard_payload(playing_state(), pack)
    stale_state = playing_state().to_dict()
    stale_state["stale"] = True
    stale_state["phase"] = "stale"
    stale = dashboard_payload(stale_state, pack)
    unknown_state = playing_state().to_dict()
    unknown_state["gold"] = None
    unknown_state["gold_text"] = "unknown"
    unknown_state["unknowns"] = ["gold", "hero"]
    unknown_state["hero_name"] = "npc_dota_hero_not_real"
    unknown = dashboard_payload(unknown_state, pack)
    down = dashboard_payload(playing_state(), pack, backend="down")

    assert normal["view"] == "normal"
    assert stale["view"] == "stale"
    assert unknown["view"] == "unknown"
    assert down["view"] == "backend_down"
    views = {normal["view"], stale["view"], unknown["view"], down["view"]}
    assert len(views) >= 3
    assert unknown["state"]["hero_display"] == "unknown"
    assert unknown["state"]["gold"] is None
    assert normal["overlay_ready"]["hero"]
    example = json.loads((ROOT / "tests" / "contracts" / "dashboard.v1.json").read_text("utf-8"))
    for key in example:
        assert key in normal


def test_p2_a7_dashboard_page_and_saved_states(live_server, pipeline, pack):
    status, body = get(live_server, "/")
    assert status == 200
    assert b"Dota 2 AI coach" in body
    payload = message()
    payload["map"]["game_state"] = "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"
    pipeline.accept_payload({k: v for k, v in payload.items() if k != "auth"})
    status, body = get(live_server, "/api/dashboard")
    assert status == 200
    data = json.loads(body)
    assert data["state"]["gold"] == 600
    assert data["state"]["hero_display"] == "Sven"
    assert data["timers"]["timers"]
    html = (ROOT / "dashboard" / "src" / "App.tsx").read_text("utf-8")
    for marker in ("Feed stale", "Backend down", "unknown", "Confirm screen", "Choose mode"):
        assert marker in html
    assert data["confirm"]["own_hero"] == "npc_dota_hero_sven"
    assert data["confirm"]["own_slot"] == "radiant_1"
    locked = next(slot for slot in data["confirm"]["slots"] if slot["slot"] == "radiant_1")
    assert locked["locked"] is True
    assert locked["display"] == "Sven"


def test_p2_a9_phone_access_without_pairing_code_is_refused(pipeline, pack):
    import threading
    import time

    import uvicorn

    from core.api.app import create_app
    from tests.phases.phase_2.standalone.conftest import free_port

    port = free_port()
    app = create_app(
        pipeline, "test-token", port=port, pack=pack, phone=True, pairing_code="abc123"
    )
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while not server.started and time.time() < deadline:
        time.sleep(0.01)
    try:
        lan = {"Host": f"192.168.0.20:{port}"}
        status, body = get_port(port, "/api/dashboard", lan)
        assert status == 403
        assert b"pairing" in body
        status, _ = get_port(port, "/api/dashboard", {**lan, "X-Pairing-Code": "abc123"})
        assert status == 200
        status, _ = get_port(port, "/gsi", lan)
        assert status in {403, 405, 411}
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_p2_a9_phone_off_refuses_lan_host(live_server):
    status, _ = get(live_server, "/api/health", {"Host": f"192.168.0.20:{live_server.port}"})
    assert status == 403


def get_port(port, path, headers):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        body = response.read()
        return response.status, body
    finally:
        connection.close()
