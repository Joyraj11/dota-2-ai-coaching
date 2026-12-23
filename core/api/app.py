"""FastAPI process: GSI receiver, health, current match, entered facts."""

from __future__ import annotations

import hmac
import json
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from core.pipeline import Pipeline

ADDRESS = "127.0.0.1"
MAX_BODY = 1024 * 1024
SCHEMA = 1


def create_app(
    pipeline: Pipeline,
    token: str,
    *,
    host: str = ADDRESS,
    port: int = 47630,
    clock: Callable[[], float] | None = None,
) -> FastAPI:
    if not token:
        raise ValueError("a token is required")
    ticker = _Ticker(pipeline)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        ticker.start()
        try:
            yield
        finally:
            ticker.stop()
            pipeline.close()

    app = FastAPI(title="Dota 2 AI coach", version="0.2.0", lifespan=lifespan)
    app.state.pipeline = pipeline
    app.state.token = token
    app.state.host = host
    app.state.port = port
    app.state.clock = clock or time.monotonic
    app.state.ticker = ticker

    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        expected = f"{app.state.host}:{app.state.port}"
        got = request.headers.get("host", "")
        if got != expected:
            return JSONResponse({"error": "wrong host"}, status_code=403)
        origin = request.headers.get("origin")
        if origin is not None and request.url.path != "/gsi":
            allowed = {f"http://{expected}", f"http://127.0.0.1:{app.state.port}"}
            if origin not in allowed:
                return JSONResponse({"error": "origin refused"}, status_code=403)
        if origin is not None and request.url.path == "/gsi":
            return JSONResponse({"error": "browser request"}, status_code=403)
        return await call_next(request)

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
        }

    @app.get("/api/match/current")
    async def current() -> dict[str, Any]:
        return {"schema": SCHEMA, "state": pipeline.snapshot()}

    @app.post("/api/match/setup")
    async def setup(request: Request) -> dict[str, Any]:
        body = await request.json()
        if not isinstance(body, dict):
            return JSONResponse({"error": "expected an object"}, status_code=400)
        version = body.get("schema", SCHEMA)
        if version != SCHEMA:
            return JSONResponse({"error": "incompatible schema"}, status_code=409)
        facts = {k: body[k] for k in ("role", "mode", "heroes") if k in body}
        pipeline.enter(facts)
        return {"schema": SCHEMA, "state": pipeline.snapshot()}

    @app.post("/api/match/entry")
    async def entry(request: Request) -> dict[str, Any]:
        body = await request.json()
        if not isinstance(body, dict):
            return JSONResponse({"error": "expected an object"}, status_code=400)
        pipeline.enter({"item": body})
        return {"schema": SCHEMA, "state": pipeline.snapshot()}

    return app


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
