"""Talk to a local Ollama process. No online API and no API key."""

from __future__ import annotations

import json
import os
from http.client import HTTPConnection
from typing import Any
from urllib.parse import urlparse

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:7b"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class LocalModelError(Exception):
    """The local model could not be reached or did not return a usable reply."""


def ollama_url() -> str:
    return os.environ.get("DOTA_COACH_OLLAMA_URL", DEFAULT_OLLAMA_URL).rstrip("/")


def model_name() -> str:
    return os.environ.get("DOTA_COACH_MODEL", DEFAULT_MODEL)


def _local_target(url: str) -> tuple[str, int]:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if parsed.scheme != "http" or host not in LOCAL_HOSTS:
        raise LocalModelError("The local model URL must be http on localhost")
    port = parsed.port or 80
    return host, port


class OllamaClient:
    """Minimal Ollama client bound to localhost."""

    def __init__(
        self,
        url: str | None = None,
        model: str | None = None,
        *,
        timeout: float = 180.0,
        probe_timeout: float = 0.4,
    ) -> None:
        self.url = (url or ollama_url()).rstrip("/")
        self.model = model or model_name()
        self.timeout = timeout
        self.probe_timeout = probe_timeout
        self.host, self.port = _local_target(self.url)

    def status(self) -> dict[str, Any]:
        try:
            payload = self._request("GET", "/api/tags", timeout=self.probe_timeout)
        except LocalModelError as exc:
            return {
                "ready": False,
                "running": False,
                "model": self.model,
                "reason": str(exc),
                "install": _install_hint(self.model),
            }
        names = _model_names(payload)
        if not _has_model(names, self.model):
            return {
                "ready": False,
                "running": True,
                "model": self.model,
                "models": names,
                "reason": f"Ollama is running, but {self.model} is not pulled.",
                "install": _install_hint(self.model),
            }
        return {
            "ready": True,
            "running": True,
            "model": self.model,
            "models": names,
            "reason": None,
            "install": None,
        }

    def chat(self, system: str, user: str) -> str:
        body = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        payload = self._request("POST", "/api/chat", body=body, timeout=self.timeout)
        message = payload.get("message") if isinstance(payload, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LocalModelError("The local model returned an empty reply")
        return content

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        timeout: float,
    ) -> dict[str, Any]:
        raw = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Accept": "application/json"}
        if raw is not None:
            headers["Content-Type"] = "application/json"
        connection = HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            connection.request(method, path, body=raw, headers=headers)
            response = connection.getresponse()
            data = response.read()
        except OSError as exc:
            raise LocalModelError(
                "Ollama is not running on this PC. Install Ollama and pull the model."
            ) from exc
        finally:
            connection.close()
        if response.status >= 400:
            raise LocalModelError(f"Ollama returned HTTP {response.status}")
        try:
            payload = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LocalModelError("Ollama returned a reply that is not JSON") from exc
        if not isinstance(payload, dict):
            raise LocalModelError("Ollama returned a reply that is not an object")
        return payload


def _model_names(payload: dict[str, Any]) -> list[str]:
    names = []
    for row in payload.get("models") or []:
        if isinstance(row, dict) and row.get("name"):
            names.append(str(row["name"]))
        elif isinstance(row, str):
            names.append(row)
    return names


def _has_model(names: list[str], wanted: str) -> bool:
    for name in names:
        if name == wanted or name.startswith(f"{wanted}-"):
            return True
        if ":" not in wanted and name.split(":")[0] == wanted:
            return True
    return False


def _install_hint(model: str) -> str:
    return (
        "Install Ollama from https://ollama.com/download, then run "
        f"`ollama pull {model}`. See docs/local-model-windows.md."
    )
