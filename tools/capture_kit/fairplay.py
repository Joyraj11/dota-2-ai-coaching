"""The fair-play filter. Nothing from Dota reaches the disk without passing it."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from capture_kit.policy import AMBER, GREEN, Policy, value_fits

HIDDEN = "<hidden>"
MAX_DEPTH = 12

_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,47}")
_LONG_NUMBER = re.compile(r"\d{4,}")
_NUMBER = re.compile(r"\d+")
_IDENTITY_KEYS = {"name", "steamid", "accountid"}


@dataclass
class Filtered:
    data: dict[str, Any]
    spectating: bool
    fields: set[tuple[str, str]] = field(default_factory=set)
    """(path, type) of every field in the message. Never a value."""
    refused: set[str] = field(default_factory=set)
    """Allowed paths whose value did not have the type the policy expects."""


def fold(key: str) -> str:
    """slot3 -> slot#, so that numbered fields share one policy line."""
    return _NUMBER.sub("#", key)


def json_type(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    return "object" if isinstance(value, dict) else "array"


def is_spectating(payload: dict[str, Any]) -> bool:
    """A spectator gets player.team2.player0..., a player gets player.gold."""
    return any(
        isinstance(payload.get(block), dict)
        and any(re.fullmatch(r"team\d", str(key)) for key in payload[block])
        for block in ("player", "hero", "items", "abilities")
    )


class FairPlayFilter:
    def __init__(self, policy: Policy, investigate_minimap: bool = False) -> None:
        self.policy = policy
        self.investigate_minimap = investigate_minimap

    def apply(self, payload: dict[str, Any]) -> Filtered:
        result = Filtered(data={}, spectating=is_spectating(payload))
        player = payload.get("player")
        own_team = player.get("team_name") if isinstance(player, dict) else None
        walk = _Walk(self, result, own_team, _identities(payload))
        visible = {k: v for k, v in payload.items() if k not in self.policy.ignored}
        result.data = walk.object(visible, "", 0)
        return result

    def may_store(self, path: str) -> tuple[bool, str | None]:
        tier, kind = self.policy.classify(path)
        allowed = tier == GREEN or (
            tier == AMBER and self.investigate_minimap and path.startswith("minimap.")
        )
        return allowed, kind


def _identities(payload: dict[str, Any]) -> frozenset[str]:
    """Names and IDs in this message, so that a key equal to one can be hidden."""
    found: set[str] = set()

    def look(node: object, depth: int) -> None:
        if depth > MAX_DEPTH:
            return
        if isinstance(node, dict):
            for key, value in node.items():
                if key in _IDENTITY_KEYS and isinstance(value, str | int):
                    found.add(str(value).casefold())
                look(value, depth + 1)

    look(payload.get("player"), 0)
    return frozenset(found)


class _Walk:
    def __init__(
        self,
        owner: FairPlayFilter,
        result: Filtered,
        own_team: object,
        identities: frozenset[str],
    ) -> None:
        self.owner = owner
        self.result = result
        self.own_team = own_team if own_team in ("radiant", "dire") else None
        self.identities = identities

    def segment(self, key: str, path: str) -> str:
        if not _KEY.fullmatch(key) or _LONG_NUMBER.search(key) or key.casefold() in self.identities:
            return HIDDEN
        if path == "buildings" and key in ("radiant", "dire") and self.own_team:
            return "{own}" if key == self.own_team else "{enemy}"
        return fold(key)

    def object(self, node: dict[str, Any], path: str, depth: int) -> dict[str, Any]:
        kept: dict[str, Any] = {}
        for key, value in node.items():
            segment = self.segment(str(key), path)
            child = f"{path}.{segment}" if path else segment
            stored, clean = self.value(value, child, depth + 1)
            # A hidden key is itself something that must not reach the disk.
            if stored and segment != HIDDEN:
                kept[str(key)] = clean
        return kept

    def value(self, value: Any, path: str, depth: int) -> tuple[bool, Any]:
        if isinstance(value, dict) and value and depth < MAX_DEPTH:
            clean = self.object(value, path, depth)
            return bool(clean), clean
        if isinstance(value, list) and value and depth < MAX_DEPTH:
            clean_list = self.array(value, path, depth)
            return bool(clean_list), clean_list

        self.result.fields.add((path, json_type(value)))
        allowed, kind = self.owner.may_store(path)
        if not allowed or value is None or isinstance(value, dict | list):
            return False, None
        if kind is None or not value_fits(kind, value):
            self.result.refused.add(path)
            return False, None
        return True, value

    def array(self, node: list[Any], path: str, depth: int) -> list[Any]:
        kept = []
        for entry in node:
            child = f"events[{self.event_label(entry)}]" if path == "events" else f"{path}[]"
            stored, clean = self.value(entry, child, depth + 1)
            if stored:
                kept.append(clean)
        return kept

    def event_label(self, entry: object) -> str:
        """Name an event only with words that are already in policy.yaml.

        The type of an event is itself a value, so an event the policy does not
        know is recorded as "unlisted" and its name is not stored.
        """
        if not isinstance(entry, dict):
            return "unlisted"
        known = self.owner.policy.event_types
        event_type = entry.get("event_type")
        if event_type == "generic_event":
            inner = entry.get("data")
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (ValueError, RecursionError):
                    inner = None
            inner_type = inner.get("type") if isinstance(inner, dict) else None
            label = f"generic_event:{inner_type}"
            return label if label in known else "generic_event"
        return event_type if isinstance(event_type, str) and event_type in known else "unlisted"
