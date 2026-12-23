"""Loads policy.yaml and says what may happen to one GSI field."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

DEFAULT_POLICY = Path(__file__).resolve().parents[2] / "policy.yaml"

GREEN, AMBER, RED = "green", "amber", "red"
PRIVATE, UNCLASSIFIED = "private", "unclassified"

# Large enough for any in-game number, too small for a match ID, a SteamID64 or
# almost any account ID. A leaked ID in a numeric field is therefore refused.
MAX_NUMBER = 9_999_999

_TEXT_TYPES = {
    "provider_name": re.compile(r"Dota 2"),
    "slug": re.compile(r"[a-z][a-z0-9_]{0,63}"),
    "hero": re.compile(r"npc_dota_hero_[a-z0-9_]{1,40}"),
    "unit": re.compile(r"npc_[a-z0-9_]{1,60}"),
    "item": re.compile(r"empty|item_[a-z0-9_]{1,60}"),
    "team": re.compile(r"radiant|dire|none|neutral|spectator|undefined"),
    "game_state": re.compile(r"DOTA_GAMERULES_STATE_[A-Z_]{1,40}"),
}
_OTHER_TYPES = {"int", "number", "bool", "any"}


class PolicyError(ValueError):
    pass


def value_fits(kind: str, value: object) -> bool:
    if kind == "bool":
        return isinstance(value, bool)
    if isinstance(value, bool):
        return False
    if kind == "int":
        return isinstance(value, int) and abs(value) <= MAX_NUMBER
    if kind == "number":
        return isinstance(value, int | float) and abs(value) <= MAX_NUMBER
    pattern = _TEXT_TYPES.get(kind)
    return pattern is not None and isinstance(value, str) and bool(pattern.fullmatch(value))


def _compile(pattern: str) -> re.Pattern[str]:
    everything_below = pattern.endswith(".**")
    text = re.escape(pattern.removesuffix(".**")).replace(r"\*", r"[^.]+")
    return re.compile(text + (r"(\..+)?" if everything_below else ""))


@dataclass
class Policy:
    status: str
    fingerprint: str
    typed: dict[str, list[tuple[re.Pattern[str], str]]]
    listed: dict[str, list[re.Pattern[str]]]
    ignored: frozenset[str]
    event_types: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        self.classify = lru_cache(maxsize=8192)(self._classify)

    def _classify(self, path: str) -> tuple[str, str | None]:
        """Return (tier, value type). The strictest matching tier wins."""
        for tier in (PRIVATE, RED):
            if any(p.fullmatch(path) for p in self.listed[tier]):
                return tier, None
        for tier in (AMBER, GREEN):
            for pattern, kind in self.typed[tier]:
                if pattern.fullmatch(path):
                    return tier, kind
        return UNCLASSIFIED, None


def load_policy(path: Path = DEFAULT_POLICY) -> Policy:
    raw = path.read_bytes()
    doc = yaml.safe_load(raw)
    if not isinstance(doc, dict) or doc.get("schema") != 1:
        raise PolicyError(f"{path} is not a schema 1 policy file")
    fields = doc["fields"]

    typed: dict[str, list[tuple[re.Pattern[str], str]]] = {}
    paths: list[str] = []
    for tier in (GREEN, AMBER):
        typed[tier] = []
        for prefix, children in fields[tier].items():
            entries = (
                {f"{prefix}.{name}": kind for name, kind in children.items()}
                if isinstance(children, dict)
                else {prefix: children}
            )
            for full, kind in entries.items():
                if kind not in _TEXT_TYPES and kind not in _OTHER_TYPES:
                    raise PolicyError(f"{full}: unknown type {kind!r}")
                if tier == GREEN and (kind == "any" or full.endswith("**")):
                    raise PolicyError(f"{full}: a green field needs an exact path and type")
                typed[tier].append((_compile(full), kind))
                paths.append(full)

    listed = {tier: [_compile(p) for p in fields[tier]] for tier in (RED, PRIVATE)}
    paths += fields[RED] + fields[PRIVATE]
    events = frozenset(m.group(1) for p in paths if (m := re.match(r"events\[([^\]]+)\]", p)))
    return Policy(
        status=doc["status"],
        fingerprint=hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()[:12],
        typed=typed,
        listed=listed,
        ignored=frozenset(fields["ignored"]),
        event_types=events,
    )
