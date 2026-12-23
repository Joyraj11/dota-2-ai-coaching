"""Benchmark statistics. Small samples shrink toward a neutral value."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from core.stats.client import OpenDotaClient

# Neutral win rate and a prior strength of 20 games.
NEUTRAL = 0.5
PRIOR_GAMES = 20


def shrink(
    value: float, sample: int, *, prior: float = NEUTRAL, strength: int = PRIOR_GAMES
) -> float:
    if sample < 0:
        raise ValueError("sample size cannot be negative")
    return (sample * value + strength * prior) / (sample + strength)


class StatisticsStore:
    def __init__(self, path: Path, client: OpenDotaClient | None = None) -> None:
        self.path = path
        self.client = client
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS build_statistics (
                hero_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                patch TEXT NOT NULL,
                sample INTEGER NOT NULL,
                payload TEXT NOT NULL,
                PRIMARY KEY (hero_id, kind, patch)
            )
            """
        )
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def put(
        self, hero_id: int, kind: str, patch: str, sample: int, payload: dict[str, Any]
    ) -> None:
        self._db.execute(
            """
            INSERT OR REPLACE INTO build_statistics (hero_id, kind, patch, sample, payload)
            VALUES (?, ?, ?, ?, ?)
            """,
            (hero_id, kind, patch, sample, json.dumps(payload)),
        )
        self._db.commit()

    def get(self, hero_id: int, kind: str, patch: str) -> dict[str, Any] | None:
        row = self._db.execute(
            "SELECT sample, payload FROM build_statistics WHERE hero_id=? AND kind=? AND patch=?",
            (hero_id, kind, patch),
        ).fetchone()
        if row is None:
            return None
        payload = json.loads(row[1])
        payload["sample"] = row[0]
        return payload

    def hero_win_rate(self, hero_id: int, wins: int, picks: int, patch: str) -> dict[str, Any]:
        raw = (wins / picks) if picks else NEUTRAL
        value = shrink(raw, picks)
        record = {
            "hero_id": hero_id,
            "kind": "win_rate",
            "raw": raw,
            "value": value,
            "sample": picks,
            "shrunk": picks < PRIOR_GAMES * 2,
            "patch": patch,
        }
        self.put(hero_id, "win_rate", patch, picks, record)
        return record

    def fetch_benchmarks(self, hero_id: int, patch: str) -> dict[str, Any]:
        if self.client is None:
            raise RuntimeError("no OpenDota client")
        payload = self.client.get(f"/benchmarks?hero_id={hero_id}")
        sample = _benchmark_sample(payload)
        record = {
            "hero_id": hero_id,
            "result": payload.get("result"),
            "sample": sample,
            "patch": patch,
        }
        self.put(hero_id, "benchmarks", patch, sample, record)
        return record


def _benchmark_sample(payload: dict[str, Any]) -> int:
    result = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(result, dict):
        return 0
    series = result.get("gold_per_min") or []
    return len(series)
