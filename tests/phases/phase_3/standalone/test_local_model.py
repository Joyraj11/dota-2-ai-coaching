"""Local-model item pick. These tests do not need the model weights."""

from __future__ import annotations

import json
import statistics
import threading
import time
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import uvicorn

from core.api.app import create_app
from core.dashboard import dashboard_payload
from core.items.advisor import ItemAdvisor
from core.items.engine import recommend
from core.items.local_model import OllamaClient
from core.items.picker import (
    SYSTEM_PROMPT,
    build_prompt,
    parse_model_reply,
    pick_with_model,
)
from core.pipeline import Pipeline
from tests.phases.phase_2.standalone.conftest import TOKEN, free_port
from tests.scenarios.helpers import empty_items, lineup, roles, state

FORBIDDEN_RULES = (
    "never buys Tranquil",
    "never buy Tranquil",
    "buy Sange after Kaya",
    "Sange after Kaya",
    "Earthshaker never",
)


class FakeClient:
    def __init__(self, reply: str, *, ready: bool = True, delay: float = 0.0) -> None:
        self.model = "qwen2.5:7b"
        self.reply = reply
        self.ready = ready
        self.delay = delay
        self.calls = 0
        self.prompts: list[str] = []

    def status(self) -> dict:
        if not self.ready:
            return {
                "ready": False,
                "running": False,
                "model": self.model,
                "reason": "Ollama is not running on this PC. Install Ollama and pull the model.",
                "install": "Install Ollama, then run `ollama pull qwen2.5:7b`.",
            }
        return {"ready": True, "running": True, "model": self.model, "reason": None}

    def chat(self, system: str, user: str) -> str:
        self.calls += 1
        self.prompts.append(user)
        if self.delay:
            time.sleep(self.delay)
        assert "JSON" in system or "json" in system.lower() or system == SYSTEM_PROMPT
        return self.reply


def earthshaker_eval_state() -> dict:
    return state(
        hero_name="npc_dota_hero_earthshaker",
        entered_role=2,
        gold=2100,
        gpm=420,
        clock_time=15 * 60 + 28,
        items=empty_items("boots", "bottle", "blink", "soul_ring", "kaya", "magic_wand"),
        entered_heroes=lineup(
            radiant=(
                "npc_dota_hero_earthshaker",
                "npc_dota_hero_juggernaut",
                "npc_dota_hero_tidehunter",
                "npc_dota_hero_lion",
                "npc_dota_hero_crystal_maiden",
            ),
            dire=(
                "npc_dota_hero_drow_ranger",
                "npc_dota_hero_dazzle",
                "npc_dota_hero_axe",
                "npc_dota_hero_zuus",
                "npc_dota_hero_warlock",
            ),
        ),
        entered_roles=roles(),
        entered_items=[
            {"hero": "npc_dota_hero_drow_ranger", "item": "butterfly", "kind": "entered"}
        ],
    )


def test_prompt_includes_match_facts_and_opendota_context(pack):
    stats = {
        "hero": "Earthshaker",
        "source": "https://api.opendota.com/api/heroes/7/itemPopularity",
        "limits": ["Counts come from professional games."],
        "phases": {
            "late": {"by_key": {"black_king_bar": 12, "sange": 4, "blink": 20}},
            "mid": {"by_key": {"blink": 30}},
        },
    }
    prompt = build_prompt(earthshaker_eval_state(), pack, stats)
    for needle in (
        "Earthshaker",
        "position 2",
        "15:28",
        "Gold: 2100",
        "Boots of Speed",
        "Bottle",
        "Blink Dagger",
        "Soul Ring",
        "Kaya",
        "Magic Wand",
        "Drow Ranger",
        "Dazzle",
        "Axe",
        "Zeus",
        "Warlock",
        "Butterfly",
        "OpenDota",
        "black_king_bar",
    ):
        assert needle in prompt
    for banned in FORBIDDEN_RULES:
        assert banned not in prompt
        assert banned not in SYSTEM_PROMPT


def test_parse_accepts_a_legal_item_and_rejects_owned(pack):
    owned = {"item_kaya", "kaya"}
    parsed = parse_model_reply(
        json.dumps({"item": "sange", "why": "Need strength.", "alternative": "black_king_bar"}),
        pack,
        owned,
    )
    assert parsed["item"]["key"] == "sange"
    with pytest.raises(Exception, match="already owned"):
        parse_model_reply(json.dumps({"item": "kaya", "why": "again"}), pack, owned)


def test_missing_model_does_not_use_scoring_rules(pack, monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("scoring rules must not pick the item")

    monkeypatch.setattr("core.items.engine.recommend", boom)
    payload = dashboard_payload(earthshaker_eval_state(), pack)
    rec = payload["recommendation"]
    assert rec["headline"] == "Local model is not installed"
    assert rec["source"] == "missing"
    assert rec["action"]["item"] is None
    assert rec["action"]["type"] != "buy_next" or rec["item"] is None


def test_fake_model_pick_is_shown_without_scoring(pack, monkeypatch):
    monkeypatch.setattr(
        "core.items.engine.recommend",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("no scoring fallback")),
    )
    client = FakeClient(
        json.dumps({"item": "sange", "why": "The model chose Sange.", "alternative": ""})
    )
    rec = pick_with_model(earthshaker_eval_state(), pack, client)
    assert rec["source"] == "local_model"
    assert rec["action"]["item"] == "sange"
    assert rec["headline"] == "Sange next"
    assert client.calls == 1
    assert "Drow Ranger" in client.prompts[0]


def test_unusable_reply_does_not_fall_back_to_rules(pack):
    client = FakeClient("not json")
    rec = pick_with_model(earthshaker_eval_state(), pack, client)
    assert rec["source"] == "unusable"
    assert rec["action"]["item"] is None
    scoring = recommend(earthshaker_eval_state(), pack)
    assert (
        scoring["action"]["item"] != rec["action"]["item"] or scoring["headline"] != rec["headline"]
    )


def test_advisor_returns_before_slow_model_finishes(pack):
    client = FakeClient(
        json.dumps({"item": "black_king_bar", "why": "Need BKB.", "alternative": "sange"}),
        delay=0.6,
    )
    advisor = ItemAdvisor(client)
    started = time.perf_counter()
    first = advisor.current(earthshaker_eval_state(), pack)
    elapsed = time.perf_counter() - started
    assert elapsed < 0.2
    assert first["source"] in {"pending", "missing"} or first.get("pending")
    deadline = time.time() + 3
    latest = first
    while time.time() < deadline:
        latest = advisor.current(earthshaker_eval_state(), pack)
        if latest.get("source") == "local_model" and not latest.get("pending"):
            break
        time.sleep(0.05)
    advisor.close()
    assert latest["action"]["item"] == "black_king_bar"


def test_gsi_reply_does_not_wait_for_the_model(pack, tmp_path):
    client = FakeClient(
        json.dumps({"item": "sange", "why": "Need Sange.", "alternative": ""}),
        delay=1.0,
    )
    advisor = ItemAdvisor(client)
    pipeline = Pipeline(tmp_path / "recordings", token=TOKEN, say=lambda _: None)
    port = free_port()
    app = create_app(pipeline, TOKEN, port=port, pack=pack, item_advisor=advisor)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while not server.started and time.time() < deadline:
        time.sleep(0.01)
    try:
        from synthetic import message

        body = json.dumps(message()).encode()
        times = []
        connection = HTTPConnection("127.0.0.1", port, timeout=5)
        for _ in range(10):
            started = time.perf_counter()
            connection.request(
                "POST",
                "/gsi",
                body,
                headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"},
            )
            response = connection.getresponse()
            response.read()
            times.append(time.perf_counter() - started)
            assert response.status == 200
        connection.close()
        assert statistics.median(times) < 0.05
        dash = HTTPConnection("127.0.0.1", port, timeout=5)
        started = time.perf_counter()
        dash.request("GET", "/api/dashboard", headers={"Host": f"127.0.0.1:{port}"})
        payload = json.loads(dash.getresponse().read())
        dash.close()
        assert time.perf_counter() - started < 0.3
        assert payload["recommendation"]["headline"]
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        advisor.close()
        pipeline.close()


def test_ollama_client_refuses_a_remote_url():
    with pytest.raises(Exception, match="localhost"):
        OllamaClient(url="https://example.com")


class _OllamaStub(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        return

    def do_GET(self):
        body = json.dumps({"models": [{"name": "qwen2.5:7b"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        body = json.dumps(
            {
                "message": {
                    "content": json.dumps({"item": "sange", "why": "stub", "alternative": ""})
                }
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_ollama_client_reads_localhost_stub(pack):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _OllamaStub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = OllamaClient(url=f"http://127.0.0.1:{server.server_address[1]}")
        assert client.status()["ready"] is True
        rec = pick_with_model(earthshaker_eval_state(), pack, client)
        assert rec["action"]["item"] == "sange"
    finally:
        server.shutdown()
        thread.join(timeout=2)
