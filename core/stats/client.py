"""OpenDota HTTP client. Success is cached, 429 waits, timeout retries, junk is set aside."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USER_AGENT = "dota-2-ai-coaching/0.3"
BASE = "https://api.opendota.com/api"


@dataclass
class RateLimit:
    per_minute: int = 60
    per_day: int = 3000


class OpenDotaError(RuntimeError):
    pass


class OpenDotaClient:
    def __init__(
        self,
        cache_dir: Path,
        *,
        limits: RateLimit | None = None,
        opener: Callable[..., Any] | None = None,
        sleeper: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
        timeout: float = 10.0,
        retries: int = 2,
    ) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.limits = limits or RateLimit()
        self.opener = opener or urlopen
        self.sleeper = sleeper or time.sleep
        self.clock = clock or time.time
        self.timeout = timeout
        self.retries = retries
        self._minute: list[float] = []
        self._day: list[float] = []
        self.set_aside: list[dict[str, Any]] = []

    def get(self, path: str, *, keep: Callable[[Any], bool] | None = None) -> Any:
        """GET with caching. keep decides whether a reply is cached (default: always)."""
        cached = self._read_cache(path)
        if cached is not None:
            return cached
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait_for_slot()
            try:
                payload = self._fetch(path)
            except HTTPError as error:
                if error.code == 429:
                    wait = _retry_after(error)
                    self.sleeper(wait)
                    last_error = error
                    continue
                if error.code >= 500 and attempt < self.retries:
                    self.sleeper(0.5 * (attempt + 1))
                    last_error = error
                    continue
                raise
            except (TimeoutError, URLError) as error:
                last_error = error
                if attempt < self.retries:
                    self.sleeper(0.5 * (attempt + 1))
                    continue
                raise OpenDotaError(f"timeout for {path}") from error
            if not _looks_valid(payload):
                self.set_aside.append({"path": path, "reason": "malformed", "payload": payload})
                raise OpenDotaError(f"malformed reply for {path}")
            if keep is None or keep(payload):
                self._write_cache(path, payload)
            return payload
        raise OpenDotaError(f"gave up on {path}: {last_error}")

    def post(self, path: str) -> Any:
        """POST without a body and without caching, for example /request/<match_id>."""
        self._wait_for_slot()
        try:
            return self._fetch(path, method="POST")
        except HTTPError as error:
            raise OpenDotaError(f"POST {path} failed with {error.code}") from error
        except (TimeoutError, URLError) as error:
            raise OpenDotaError(f"timeout for {path}") from error

    def _fetch(self, path: str, method: str = "GET") -> Any:
        url = path if path.startswith("https://") else f"{BASE}{path}"
        if not url.startswith("https://api.opendota.com/"):
            raise OpenDotaError("refusing a non-OpenDota URL")
        request = Request(url, headers={"User-Agent": USER_AGENT}, method=method)  # noqa: S310
        with self.opener(request, timeout=self.timeout) as response:  # noqa: S310
            raw = response.read()
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            self.set_aside.append({"path": path, "reason": "malformed", "payload": None})
            raise OpenDotaError(f"malformed reply for {path}") from error

    def _wait_for_slot(self) -> None:
        now = self.clock()
        self._minute = [t for t in self._minute if now - t < 60]
        self._day = [t for t in self._day if now - t < 86400]
        if len(self._minute) >= self.limits.per_minute:
            wait = 60 - (now - self._minute[0]) + 0.01
            self.sleeper(max(wait, 0.01))
            now = self.clock()
            self._minute = [t for t in self._minute if now - t < 60]
        if len(self._day) >= self.limits.per_day:
            raise OpenDotaError("daily OpenDota limit reached")
        stamp = self.clock()
        self._minute.append(stamp)
        self._day.append(stamp)

    def _cache_path(self, path: str) -> Path:
        safe = path.strip("/").replace("/", "_").replace("?", "_").replace("&", "_")
        return self.cache_dir / f"{safe}.json"

    def _read_cache(self, path: str) -> Any | None:
        cached = self._cache_path(path)
        if not cached.is_file():
            return None
        return json.loads(cached.read_text("utf-8"))

    def _write_cache(self, path: str, payload: Any) -> None:
        self._cache_path(path).write_text(json.dumps(payload), "utf-8")


def _retry_after(error: HTTPError) -> float:
    header = error.headers.get("Retry-After") if error.headers else None
    if header and str(header).isdigit():
        return float(header)
    return 1.0


def _looks_valid(payload: Any) -> bool:
    return isinstance(payload, (dict, list))
