"""Receives GSI posts on 127.0.0.1 and hands them to the filter."""

from __future__ import annotations

import hmac
import json
import os
import socket
from collections import Counter
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from capture_kit.fairplay import FairPlayFilter
from capture_kit.recorder import MatchRecorder, UnsafeRecordError

ADDRESS = "127.0.0.1"
MAX_BODY = 1024 * 1024
IDLE_SECONDS = 60


class LocalServer(ThreadingHTTPServer):
    """Listens on this computer only."""

    daemon_threads = True
    # On Windows, address reuse would let another program share the port.
    allow_reuse_address = os.name != "nt"

    def __init__(
        self,
        port: int,
        handler: type[BaseHTTPRequestHandler],
        say: Callable[[str], None] = print,
    ) -> None:
        self.say = say
        self.counts: Counter[str] = Counter()
        super().__init__((ADDRESS, port), handler)

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request: Any, client_address: Any) -> None:
        self.note("connection error", "A connection ended early. Still listening.")

    def note(self, what: str, first_time: str) -> None:
        self.counts[what] += 1
        if self.counts[what] == 1:
            self.say(first_time)


class CaptureServer(LocalServer):
    def __init__(
        self,
        port: int,
        token: str,
        fairplay: FairPlayFilter,
        recorder: MatchRecorder,
        say: Callable[[str], None] = print,
    ) -> None:
        if not token:
            raise ValueError("a token is required")
        self.token = token
        self.fairplay = fairplay
        self.recorder = recorder
        super().__init__(port, _CaptureHandler, say)

    def accept_payload(self, payload: dict[str, Any]) -> None:
        self.note("accepted", "First message from Dota received.")
        game_map = payload.get("map")
        match_id = game_map.get("matchid") if isinstance(game_map, dict) else None
        filtered = self.fairplay.apply(payload)
        if filtered.spectating:
            self.note(
                "spectating",
                "This looks like spectating or a replay. It will not count as evidence.",
            )
        self.recorder.add(filtered, match_id)


class SilenceServer(LocalServer):
    """Only notices whether GSI messages still arrive. It never looks inside one."""

    def __init__(self, port: int, say: Callable[[str], None] = print) -> None:
        super().__init__(port, _SilenceHandler, say)


class _Handler(BaseHTTPRequestHandler):
    server: LocalServer
    protocol_version = "HTTP/1.1"
    server_version = "capture"
    sys_version = ""
    timeout = IDLE_SECONDS
    disable_nagle_algorithm = True

    def _read_checked_body(self) -> bytes | None:
        expected_host = f"{ADDRESS}:{self.server.server_address[1]}"
        if self.headers.get_all("Host") != [expected_host]:
            self._refuse(403, "wrong host")
        elif self.headers.get("Origin") is not None:
            self._refuse(403, "browser request")
        elif self.path != "/gsi":
            self._refuse(404, "wrong path")
        elif self.headers.get("Transfer-Encoding") or self.headers.get("Content-Encoding"):
            self._refuse(415, "unsupported encoding")
        else:
            length = self.headers.get("Content-Length", "")
            if not (length.isascii() and length.isdigit()):
                self._refuse(411, "missing length")
            elif len(length) > 10 or int(length) > MAX_BODY:
                self._refuse(413, "oversized message")
            else:
                body = self.rfile.read(int(length))
                if len(body) == int(length):
                    return body
                self._refuse(400, "broken message")
        return None

    def _refuse(self, status: int, what: str, first_time: str | None = None) -> None:
        self.server.note(what, first_time or f"Refused a request: {what}.")
        # The body may be unread, so the connection cannot be reused.
        self.close_connection = True
        self._reply(status)

    def _reply(self, status: int) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        """Request lines come from outside, so they are never printed."""


class _CaptureHandler(_Handler):
    server: CaptureServer

    def do_POST(self) -> None:
        body = self._read_checked_body()
        if body is None:
            return
        try:
            payload = json.loads(body, parse_constant=_refuse_constant)
        except (ValueError, RecursionError):
            self._refuse(400, "broken message")
            return
        if not isinstance(payload, dict):
            self._refuse(400, "broken message")
            return
        auth = payload.pop("auth", None)
        token = auth.get("token") if isinstance(auth, dict) else None
        if not isinstance(token, str) or not hmac.compare_digest(
            token.encode("utf-8", "replace"), self.server.token.encode()
        ):
            self._refuse(
                401,
                "wrong token",
                "A message with the wrong token was refused. If it came from Dota, "
                "restart Dota so that it reads the current config file.",
            )
            return
        try:
            self.server.accept_payload(payload)
        except (OSError, UnsafeRecordError) as error:
            self.server.note("write error", f"COULD NOT SAVE a snapshot: {error}")
            self._reply(500)
            return
        self._reply(200)


class _SilenceHandler(_Handler):
    server: SilenceServer

    def do_POST(self) -> None:
        if self._read_checked_body() is not None:
            self.server.note("still sending", "A GSI message ARRIVED. Dota is still sending.")
            self._reply(200)


def _refuse_constant(name: str) -> None:
    raise ValueError(f"{name} is not valid JSON")
