"""FastAPI process: GSI receiver, dashboard, health, current match, entered facts."""

from __future__ import annotations

import hmac
import json
import secrets
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from core.blueprint.live import BlueprintTracker
from core.dashboard import dashboard_payload
from core.decide.engine import DecisionEngine
from core.draft.pack import cached_draft_pack
from core.knowledge.pack import PatchPack, load_pack
from core.pipeline import Pipeline

ADDRESS = "127.0.0.1"
MAX_BODY = 1024 * 1024
SCHEMA = 1
ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_DIST = ROOT / "dashboard" / "dist"


def create_app(
    pipeline: Pipeline,
    token: str,
    *,
    host: str = ADDRESS,
    port: int = 47630,
    clock: Callable[[], float] | None = None,
    pack: PatchPack | None = None,
    phone: bool = False,
    pairing_code: str | None = None,
    pack_outdated: bool = False,
) -> FastAPI:
    if not token:
        raise ValueError("a token is required")
    ticker = _Ticker(pipeline)
    loaded = pack or load_pack("7.42a")
    pair = pairing_code or (secrets.token_hex(3) if phone else None)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        ticker.start()
        try:
            yield
        finally:
            ticker.stop()
            pipeline.close()

    app = FastAPI(title="Dota 2 AI coach", version="0.3.0", lifespan=lifespan)
    app.state.pipeline = pipeline
    app.state.token = token
    app.state.host = host
    app.state.port = port
    app.state.clock = clock or time.monotonic
    app.state.ticker = ticker
    app.state.pack = loaded
    app.state.phone = phone
    app.state.pairing_code = pair
    app.state.clients = set()
    app.state.pack_outdated = pack_outdated or bool(loaded.data.get("outdated"))
    app.state.previous_recommendation = None
    app.state.previous_state = None
    app.state.blueprints = BlueprintTracker(loaded, cached_draft_pack(loaded.patch))
    app.state.blueprint_saved = 0
    app.state.decisions = DecisionEngine(loaded)
    app.state.decisions_saved = 0

    def allowed_hosts() -> set[str]:
        names = {
            f"{app.state.host}:{app.state.port}",
            f"127.0.0.1:{app.state.port}",
            f"localhost:{app.state.port}",
        }
        return names

    def allowed_origins() -> set[str]:
        origins = {f"http://{name}" for name in allowed_hosts()}
        return origins

    def is_local(request: Request) -> bool:
        client = request.client.host if request.client else ""
        return client in {"127.0.0.1", "::1", "localhost", "testclient"}

    def pairing_ok(request: Request) -> bool:
        if is_local(request):
            return True
        if not app.state.phone:
            return False
        code = app.state.pairing_code
        if not code:
            return False
        got = (
            request.headers.get("x-pairing-code")
            or request.cookies.get("coach_pair")
            or request.query_params.get("pair")
        )
        return isinstance(got, str) and hmac.compare_digest(got, code)

    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        got = request.headers.get("host", "")
        local_host = got in allowed_hosts()
        lan_host = app.state.phone and got.endswith(f":{app.state.port}")
        if not local_host and not lan_host:
            return JSONResponse({"error": "wrong host"}, status_code=403)
        origin = request.headers.get("origin")
        if origin is not None and request.url.path != "/gsi":
            origin_ok = origin in allowed_origins() or (
                app.state.phone
                and origin.startswith("http://")
                and origin.endswith(f":{app.state.port}")
            )
            if not origin_ok:
                return JSONResponse({"error": "origin refused"}, status_code=403)
        if origin is not None and request.url.path == "/gsi":
            return JSONResponse({"error": "browser request"}, status_code=403)
        if request.url.path == "/gsi" and not is_local(request):
            return JSONResponse({"error": "gsi is localhost only"}, status_code=403)
        if request.url.path != "/gsi" and not local_host:
            code = app.state.pairing_code
            got_code = (
                request.headers.get("x-pairing-code")
                or request.cookies.get("coach_pair")
                or request.query_params.get("pair")
            )
            if not app.state.phone or not code or not isinstance(got_code, str):
                return JSONResponse({"error": "pairing code required"}, status_code=403)
            if not hmac.compare_digest(got_code, code):
                return JSONResponse({"error": "pairing code required"}, status_code=403)
        if request.url.path != "/gsi" and not local_host and not app.state.phone:
            return JSONResponse({"error": "phone access off"}, status_code=403)
        return await call_next(request)

    def current_payload() -> dict[str, Any]:
        state = pipeline.snapshot()
        health = {
            "schema": SCHEMA,
            "phase": state["phase"],
            "stale": state["stale"],
            "paused": state["paused"],
            "coaching_enabled": state["coaching_enabled"],
            "spectating": state["spectating"],
            "accepted": pipeline.accepted,
            "policy": pipeline.policy.fingerprint,
            "patch": loaded.patch,
        }
        dead_at, kills = _roshan_from_events(pipeline)
        payload = dashboard_payload(
            state,
            loaded,
            health=health,
            roshan_dead_at=dead_at,
            roshan_kills=kills,
            previous_recommendation=app.state.previous_recommendation,
            previous_state=app.state.previous_state,
            pack_outdated=bool(app.state.pack_outdated),
            tracker=app.state.blueprints,
            events=list(pipeline.events),
            decisions=app.state.decisions,
        )
        _save_histories(app, pipeline)
        app.state.previous_recommendation = payload.get("recommendation")
        app.state.previous_state = state
        return payload

    @app.post("/gsi")
    async def gsi(request: Request) -> Response:
        length = request.headers.get("content-length", "")
        if not (length.isascii() and length.isdigit()):
            return Response(status_code=411)
        if int(length) > MAX_BODY:
            return Response(status_code=413)
        body = await request.body()
        if len(body) != int(length):
            return Response(status_code=400)
        try:
            payload = json.loads(body, parse_constant=_refuse_constant)
        except (ValueError, RecursionError):
            return Response(status_code=400)
        if not isinstance(payload, dict):
            return Response(status_code=400)
        auth = payload.pop("auth", None)
        got = auth.get("token") if isinstance(auth, dict) else None
        if not isinstance(got, str) or not hmac.compare_digest(
            got.encode("utf-8", "replace"), token.encode()
        ):
            return Response(status_code=401)
        pipeline.accept_payload(payload)
        return Response(status_code=200)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        state = pipeline.snapshot()
        return {
            "schema": SCHEMA,
            "phase": state["phase"],
            "stale": state["stale"],
            "paused": state["paused"],
            "coaching_enabled": state["coaching_enabled"],
            "spectating": state["spectating"],
            "accepted": pipeline.accepted,
            "policy": pipeline.policy.fingerprint,
            "patch": loaded.patch,
            "phone": bool(app.state.phone),
        }

    @app.get("/api/match/current")
    async def current() -> dict[str, Any]:
        payload = current_payload()
        return {"schema": SCHEMA, "state": pipeline.snapshot(), "dashboard": payload}

    @app.get("/api/dashboard")
    async def dashboard() -> dict[str, Any]:
        return current_payload()

    @app.get("/api/pack")
    async def pack_info() -> dict[str, Any]:
        return {
            "schema": loaded.schema,
            "patch": loaded.patch,
            "heroes": len(loaded.heroes),
            "items": len(loaded.items),
        }

    @app.post("/api/match/setup")
    async def setup(request: Request) -> dict[str, Any]:
        body = await request.json()
        if not isinstance(body, dict):
            return JSONResponse({"error": "expected an object"}, status_code=400)
        version = body.get("schema", SCHEMA)
        if version != SCHEMA:
            return JSONResponse({"error": "incompatible schema"}, status_code=409)
        facts = {k: body[k] for k in ("role", "mode", "heroes", "roles") if k in body}
        heroes = facts.get("heroes")
        if isinstance(heroes, dict):
            state = pipeline.snapshot()
            locked = None
            team = state.get("team")
            slot = state.get("team_slot")
            if team in {"radiant", "dire"} and isinstance(slot, int) and 0 <= slot <= 4:
                locked = f"{team}_{slot + 1}"
            if locked and state.get("hero_name"):
                heroes = dict(heroes)
                heroes[locked] = state["hero_name"]
                facts["heroes"] = heroes
        if facts.get("role") in {1, 2, 3, 4, 5, "1", "2", "3", "4", "5"}:
            state = pipeline.snapshot()
            team = state.get("team")
            slot = state.get("team_slot")
            if team in {"radiant", "dire"} and isinstance(slot, int) and 0 <= slot <= 4:
                roles = dict(facts.get("roles") or {})
                roles[f"{team}_{slot + 1}"] = int(facts["role"])
                facts["roles"] = roles
        pipeline.enter(facts)
        payload = current_payload()
        await _broadcast(app, payload)
        return {"schema": SCHEMA, "state": pipeline.snapshot(), "dashboard": payload}

    @app.post("/api/match/entry")
    async def entry(request: Request) -> dict[str, Any]:
        body = await request.json()
        if not isinstance(body, dict):
            return JSONResponse({"error": "expected an object"}, status_code=400)
        pipeline.enter({"item": body})
        app.state.previous_recommendation = None
        app.state.decisions.items.previous = None
        payload = current_payload()
        await _broadcast(app, payload)
        return {"schema": SCHEMA, "state": pipeline.snapshot(), "dashboard": payload}

    @app.post("/api/decision/rate")
    async def rate(request: Request) -> dict[str, Any]:
        """Useful / not useful for a shown interruption (roadmap v3.1 section 7.10)."""
        body = await request.json()
        if not isinstance(body, dict) or not isinstance(body.get("id"), str):
            return JSONResponse({"error": "expected an id"}, status_code=400)
        useful = body.get("useful")
        if not isinstance(useful, bool):
            return JSONResponse({"error": "useful must be true or false"}, status_code=400)
        found = app.state.decisions.history.rate(body["id"], useful)
        _save_histories(app, pipeline, force=True)
        return {"schema": SCHEMA, "rated": found}

    @app.websocket("/ws")
    async def websocket_endpoint(socket: WebSocket) -> None:
        origin = socket.headers.get("origin")
        host = socket.headers.get("host", "")
        if host not in allowed_hosts() and not (
            app.state.phone and host.endswith(f":{app.state.port}")
        ):
            await socket.close(code=4403)
            return
        lan_origin = (
            app.state.phone
            and origin is not None
            and origin.startswith("http://")
            and origin.endswith(f":{app.state.port}")
        )
        if origin is not None and origin not in allowed_origins() and not lan_origin:
            await socket.close(code=4403)
            return
        client = socket.client.host if socket.client else ""
        local = client in {"127.0.0.1", "::1", "localhost", "testclient"}
        if not local:
            if not app.state.phone:
                await socket.close(code=4403)
                return
            got = socket.query_params.get("pair") or socket.cookies.get("coach_pair")
            code = app.state.pairing_code
            if not code or not isinstance(got, str) or not hmac.compare_digest(got, code):
                await socket.close(code=4403)
                return
        await socket.accept()
        app.state.clients.add(socket)
        try:
            await socket.send_json(current_payload())
            while True:
                await socket.receive_text()
                await socket.send_json(current_payload())
        except WebSocketDisconnect:
            pass
        finally:
            app.state.clients.discard(socket)

    if DASHBOARD_DIST.is_dir():
        assets = DASHBOARD_DIST / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/")
        async def index() -> FileResponse:
            return FileResponse(DASHBOARD_DIST / "index.html")

    return app


async def _broadcast(app: FastAPI, payload: dict[str, Any]) -> None:
    dead = []
    for socket in list(app.state.clients):
        try:
            await socket.send_json(payload)
        except Exception:
            dead.append(socket)
    for socket in dead:
        app.state.clients.discard(socket)


def _save_histories(app: FastAPI, pipeline: Pipeline, *, force: bool = False) -> None:
    """Keep blueprint and decision histories beside the current recording, off /gsi."""
    tracker: BlueprintTracker = app.state.blueprints
    engine: DecisionEngine = app.state.decisions
    changed = (
        len(tracker.history) != app.state.blueprint_saved
        or len(engine.history.rows) != app.state.decisions_saved
    )
    if not changed and not force:
        return
    recorder = pipeline.recorder
    current = getattr(recorder, "current", None) if recorder is not None else None
    path = getattr(current, "path", None)
    if path is None:
        return
    stem = path.name.removesuffix(".jsonl.gz")
    try:
        tracker.save_history(path.parent, stem=f"{stem}.blueprint")
        engine.history.save(path.parent, stem=f"{stem}.decisions")
    except OSError:
        return
    app.state.blueprint_saved = len(tracker.history)
    app.state.decisions_saved = len(engine.history.rows)


def _roshan_from_events(pipeline: Pipeline) -> tuple[int | None, int]:
    dead_at = None
    kills = 0
    for event in pipeline.events:
        if event.kind == "roshan_killed":
            kills += 1
            if event.game_time is not None:
                dead_at = event.game_time
        marked = event.data.get("type") == "roshan" or event.data.get("roshan") == "died"
        if event.kind == "item_entered" and event.data.get("kind") == "entered" and marked:
            kills += 1
            if event.game_time is not None:
                dead_at = event.game_time
    return dead_at, kills


class _Ticker:
    def __init__(self, pipeline: Pipeline) -> None:
        self.pipeline = pipeline
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)

    def _run(self) -> None:
        while not self._stop.wait(0.5):
            self.pipeline.tick()


def _refuse_constant(name: str) -> None:
    raise ValueError(f"{name} is not valid JSON")
