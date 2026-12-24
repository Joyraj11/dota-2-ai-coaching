"""Keep the local-model pick off the GSI reply path."""

from __future__ import annotations

import threading
from typing import Any

from core.items.engine import advice_change_reason
from core.items.local_model import OllamaClient
from core.items.picker import (
    missing_recommendation,
    pending_recommendation,
    pick_with_model,
)
from core.knowledge.pack import PatchPack


class MissingAdvisor:
    """Used when the live model is not attached, including automated tests."""

    def current(
        self,
        state: dict[str, Any],
        pack: PatchPack,
        stats: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        _ = stats
        return missing_recommendation(
            state,
            pack,
            {
                "ready": False,
                "model": "qwen2.5:7b",
                "reason": "Ollama is not running on this PC. Install Ollama and pull the model.",
            },
        )

    def close(self) -> None:
        return None


class ItemAdvisor:
    """Probe and query the local model on a worker thread."""

    def __init__(self, client: OllamaClient | Any | None = None) -> None:
        self.client = client or OllamaClient()
        self._lock = threading.Lock()
        self._latest: dict[str, Any] | None = None
        self._latest_state: dict[str, Any] | None = None
        self._status: dict[str, Any] | None = None
        self._running = False
        self._closed = False
        self._generation = 0

    def current(
        self,
        state: dict[str, Any],
        pack: PatchPack,
        stats: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if self._closed:
                return missing_recommendation(state, pack)
            status = self._status
            latest = self._latest
            latest_state = self._latest_state
            running = self._running
        if status is None:
            self._ensure_worker(state, pack, stats, probe_only=True)
            if latest:
                return latest
            return pending_recommendation(state, pack)
        if not status.get("ready"):
            self._ensure_worker(state, pack, stats, probe_only=True)
            return missing_recommendation(state, pack, status)
        if latest and latest_state and advice_change_reason(latest_state, state) is None:
            held = dict(latest)
            held["held"] = True
            held["change_reason"] = None
            return held
        if not running:
            self._ensure_worker(state, pack, stats, probe_only=False)
        if latest:
            held = dict(latest)
            held["pending"] = True
            return held
        return pending_recommendation(state, pack)

    def pick_blocking(
        self,
        state: dict[str, Any],
        pack: PatchPack,
        stats: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        status = self.client.status()
        with self._lock:
            self._status = status
        if not status.get("ready"):
            return missing_recommendation(state, pack, status)
        rec = pick_with_model(state, pack, self.client, stats)
        with self._lock:
            self._latest = rec
            self._latest_state = dict(state)
        return rec

    def close(self) -> None:
        with self._lock:
            self._closed = True

    def _ensure_worker(
        self,
        state: dict[str, Any],
        pack: PatchPack,
        stats: dict[str, Any] | None,
        *,
        probe_only: bool,
    ) -> None:
        with self._lock:
            if self._closed or self._running:
                return
            self._running = True
            self._generation += 1
            generation = self._generation
        snapshot = dict(state)
        thread = threading.Thread(
            target=self._run,
            args=(generation, snapshot, pack, stats, probe_only),
            daemon=True,
        )
        thread.start()

    def _run(
        self,
        generation: int,
        state: dict[str, Any],
        pack: PatchPack,
        stats: dict[str, Any] | None,
        probe_only: bool,
    ) -> None:
        try:
            status = self.client.status()
            rec = None
            if status.get("ready") and not probe_only:
                rec = pick_with_model(state, pack, self.client, stats)
            with self._lock:
                if self._closed or generation != self._generation:
                    return
                self._status = status
                if rec is not None:
                    self._latest = rec
                    self._latest_state = dict(state)
        finally:
            with self._lock:
                if generation == self._generation:
                    self._running = False
