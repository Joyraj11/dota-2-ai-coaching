"""Ask a local model for the next item. Scoring rules are not the pick."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

from core.items.local_model import DEFAULT_MODEL, LocalModelError, model_name
from core.items.slots import slot_label
from core.knowledge.pack import PatchPack, UnknownRecord
from core.state.models import ASSUMED, DERIVED, ENTERED, OBSERVED
from core.stats.baseline import opendota_phase

PICKER_VERSION = "local-model-1.0"
RECOMMENDATION_SCHEMA = 1
MISSING_HEADLINE = "Local model is not installed"
PENDING_HEADLINE = "Choosing the next item"
UNUSABLE_HEADLINE = "Local model reply was not a usable item"

SYSTEM_PROMPT = (
    "You are a Dota 2 coach. Pick the single next item this player should buy. "
    "Use the match state in the user message. OpenDota purchase counts are context, "
    "not an order you must follow. Reply with one JSON object and nothing else: "
    '{"item":"<item key from the legal list>","why":"<one or two sentences>",'
    '"alternative":"<item key or empty>"}. '
    "The item must be a key from the legal item list. Do not pick an item already owned."
)


class ModelClient(Protocol):
    model: str

    def status(self) -> dict[str, Any]: ...

    def chat(self, system: str, user: str) -> str: ...


def missing_recommendation(
    state: dict[str, Any],
    pack: PatchPack,
    status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    status = status or {}
    reason = status.get("reason") or (
        "Ollama is not running on this PC. Install Ollama and pull the model."
    )
    hint = status.get("install") or (
        f"Install Ollama, then run `ollama pull {status.get('model') or model_name()}`. "
        "See docs/local-model-windows.md."
    )
    rec = _base_recommendation(state, pack)
    rec.update(
        {
            "action": {"type": "model_missing", "item": None},
            "headline": MISSING_HEADLINE,
            "why": [
                {"text": reason, "fact": OBSERVED, "ref": "local_model"},
                {"text": hint, "fact": DERIVED, "ref": "install"},
            ],
            "strength": "unavailable",
            "source": "missing",
            "model_ready": False,
            "model": status.get("model") or model_name(),
            "display": MISSING_HEADLINE,
        }
    )
    return rec


def pending_recommendation(state: dict[str, Any], pack: PatchPack) -> dict[str, Any]:
    rec = _base_recommendation(state, pack)
    rec.update(
        {
            "action": {"type": "pending", "item": None},
            "headline": PENDING_HEADLINE,
            "why": [
                {
                    "text": "The local model is choosing. The game feed is not waiting.",
                    "fact": DERIVED,
                    "ref": "local_model",
                }
            ],
            "strength": "pending",
            "source": "pending",
            "model_ready": True,
            "pending": True,
            "display": PENDING_HEADLINE,
        }
    )
    return rec


def unusable_recommendation(
    state: dict[str, Any],
    pack: PatchPack,
    reason: str,
    *,
    model: str | None = None,
) -> dict[str, Any]:
    rec = _base_recommendation(state, pack)
    rec.update(
        {
            "action": {"type": "model_unusable", "item": None},
            "headline": UNUSABLE_HEADLINE,
            "why": [{"text": reason, "fact": DERIVED, "ref": "local_model"}],
            "strength": "unavailable",
            "source": "unusable",
            "model_ready": True,
            "model": model or model_name(),
            "display": UNUSABLE_HEADLINE,
        }
    )
    return rec


def build_prompt(
    state: dict[str, Any],
    pack: PatchPack,
    stats: dict[str, Any] | None = None,
) -> str:
    """Match facts and OpenDota counts. No hero vetoes and no item order."""
    hero = pack.hero(state.get("hero_name") or state.get("hero_id"))
    hero_name = "unknown" if isinstance(hero, UnknownRecord) else hero["localized_name"]
    role = state.get("entered_role")
    clock = state.get("clock_time")
    lines = [
        f"Patch: {pack.patch}",
        f"Hero: {hero_name}",
        f"Role: {_role_text(role)}",
        f"Clock: {_clock_text(clock)} ({clock if clock is not None else 'unknown'} seconds)",
        f"Gold: {state.get('gold') if state.get('gold') is not None else 'unknown'}",
        f"GPM: {state.get('gpm') if state.get('gpm') is not None else 'unknown'}",
        "Inventory:",
    ]
    owned = _owned_rows(state, pack)
    if owned:
        lines.extend(f"- {row}" for row in owned)
    else:
        lines.append("- unknown or empty")
    lines.append("Saved lineup:")
    heroes = dict(state.get("entered_heroes") or {})
    own_slot = _own_slot(state)
    if own_slot and state.get("hero_name"):
        heroes[own_slot] = state["hero_name"]
    roles = dict(state.get("entered_roles") or {})
    if not heroes:
        lines.append("- lineup not saved")
    else:
        for slot, name in heroes.items():
            display = pack.display_hero(name)
            slot_role = roles.get(slot)
            if slot == own_slot and role in {1, 2, 3, 4, 5}:
                slot_role = role
            role_bit = f", position {slot_role}" if slot_role in {1, 2, 3, 4, 5} else ""
            side = "ally" if own_slot and slot.split("_")[0] == own_slot.split("_")[0] else "enemy"
            if not own_slot:
                side = slot
            lines.append(f"- {side} {slot}: {display}{role_bit}")
    lines.append("Enemy heroes:")
    enemies = _enemy_heroes(state, pack, heroes)
    if enemies:
        lines.extend(f"- {name}" for name in enemies)
    else:
        lines.append("- unknown")
    lines.append("Entered enemy items:")
    entered = [
        entry
        for entry in (state.get("entered_items") or [])
        if isinstance(entry, dict) and entry.get("item")
    ]
    if not entered:
        lines.append("- none entered")
    else:
        for entry in entered:
            hero_label = pack.display_hero(entry.get("hero"))
            item_label = pack.display_item(entry.get("item"))
            lines.append(f"- {hero_label}: {item_label} (entered)")
    lines.append("OpenDota professional purchase counts for this hero:")
    lines.extend(_opendota_lines(stats, state, pack))
    lines.append("Legal items (key, name, cost):")
    lines.extend(_legal_item_lines(pack))
    return "\n".join(lines)


def parse_model_reply(text: str, pack: PatchPack, owned: set[str]) -> dict[str, Any]:
    payload = _extract_json(text)
    raw_item = payload.get("item")
    if not isinstance(raw_item, str) or not raw_item.strip():
        raise LocalModelError("The local model reply did not name an item")
    item = pack.item(raw_item.strip())
    if isinstance(item, UnknownRecord):
        item = pack.item(raw_item.strip().lower().replace(" ", "_"))
    if isinstance(item, UnknownRecord):
        raise LocalModelError(f"The local model named an unknown item: {raw_item}")
    if item.get("neutral") or str(item.get("key") or "").startswith("recipe"):
        raise LocalModelError("The local model named an item that is not a shop buy")
    if item["name"] in owned or item["key"] in owned:
        raise LocalModelError("The local model named an item already owned")
    why = payload.get("why")
    alternative = payload.get("alternative")
    alt_item = None
    if isinstance(alternative, str) and alternative.strip():
        found = pack.item(alternative.strip())
        if isinstance(found, dict):
            alt_item = found
    return {
        "item": item,
        "why": why.strip()
        if isinstance(why, str) and why.strip()
        else "The local model picked this item.",
        "alternative": alt_item,
    }


def recommendation_from_pick(
    state: dict[str, Any],
    pack: PatchPack,
    pick: dict[str, Any],
    *,
    stats: dict[str, Any] | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    item = pick["item"]
    owned = _owned_keys(state, pack)
    rec = _base_recommendation(state, pack)
    eta, eta_unknown = _eta(state, item, owned, pack)
    unknowns = list(rec["unknowns"])
    if eta_unknown:
        unknowns.append(eta_unknown)
    why = [
        {"text": pick["why"], "fact": DERIVED, "ref": "local_model"},
        {
            "text": f"Picked by the local model {model or model_name()} on this PC",
            "fact": DERIVED,
            "ref": "local_model",
        },
    ]
    if stats and stats.get("phases"):
        phase = opendota_phase(state.get("clock_time"))
        count = ((stats.get("phases") or {}).get(phase) or {}).get("by_key") or {}
        hero = stats.get("hero") or "This hero"
        why.append(
            {
                "text": (
                    f"OpenDota {phase}-game purchase count for {hero} "
                    f"{item['localized_name']}: {int(count.get(item['key'], 0) or 0)}. "
                    "This count was context for the model."
                ),
                "fact": DERIVED,
                "ref": "baseline",
            }
        )
    if not (state.get("entered_items") or []):
        why.append(
            {
                "text": "No enemy items have been entered, so this uses heroes alone",
                "fact": ASSUMED,
                "ref": "enemy_items",
            }
        )
    alternatives = []
    if pick.get("alternative"):
        alternatives.append(
            {
                "item": pick["alternative"]["key"],
                "choose_if": "the local model named this as the alternative",
            }
        )
    rec.update(
        {
            "id": (
                f"rec-{state.get('clock_time') if state.get('clock_time') is not None else 'x'}"
                f"-{item['key']}"
            ),
            "action": {"type": "buy_next", "item": item["key"]},
            "headline": f"{item['localized_name']} next",
            "why": why[:7],
            "alternatives": alternatives,
            "component_next": _next_component(item, owned, pack),
            "eta_seconds": eta,
            "eta_text": _eta_text(eta),
            "strength": "moderate",
            "unknowns": _unique(unknowns),
            "source": "local_model",
            "model_ready": True,
            "model": model or model_name(),
            "display": item["localized_name"],
            "item": item["key"],
            "baseline": _baseline_context(stats, state),
        }
    )
    return rec


def pick_with_model(
    state: dict[str, Any],
    pack: PatchPack,
    client: ModelClient,
    stats: dict[str, Any] | None = None,
) -> dict[str, Any]:
    status = client.status()
    if not status.get("ready"):
        return missing_recommendation(state, pack, status)
    prompt = build_prompt(state, pack, stats)
    try:
        reply = client.chat(SYSTEM_PROMPT, prompt)
        parsed = parse_model_reply(reply, pack, _owned_keys(state, pack))
    except LocalModelError as exc:
        return unusable_recommendation(state, pack, str(exc), model=client.model)
    return recommendation_from_pick(state, pack, parsed, stats=stats, model=client.model)


def _base_recommendation(state: dict[str, Any], pack: PatchPack) -> dict[str, Any]:
    role = state.get("entered_role")
    if role not in {1, 2, 3, 4, 5}:
        role = None
    unknowns: list[str] = []
    if role is None:
        unknowns.append("Your role is unknown")
    if not state.get("entered_heroes"):
        unknowns.append("Enemy lineup is unknown")
    if not any(
        isinstance(entry, dict) and entry.get("item")
        for entry in (state.get("entered_items") or [])
    ):
        unknowns.append("No enemy items entered")
    if state.get("gold") is None:
        unknowns.append("Gold is unknown")
    if state.get("items") is None:
        unknowns.append("Inventory is unknown")
    clock = state.get("clock_time")
    return {
        "schema": RECOMMENDATION_SCHEMA,
        "id": f"rec-{clock if clock is not None else 'x'}-none",
        "kind": "item",
        "action": {"type": "buy_next", "item": None},
        "headline": "No item recommendation yet",
        "why": [],
        "against": [],
        "alternatives": [],
        "component_next": None,
        "eta_seconds": None,
        "eta_text": None,
        "strength": "unavailable",
        "unknowns": unknowns,
        "patch": pack.patch,
        "rules_version": PICKER_VERSION,
        "expires_at_game_time": None if clock is None else int(clock) + 90,
        "role": role,
        "role_kind": ENTERED if role in {1, 2, 3, 4, 5} else None,
        "outdated_warning": bool(state.get("pack_outdated")),
        "display": None,
        "item": None,
        "change_reason": "fresh",
        "baseline": None,
        "source": None,
        "model_ready": False,
        "model": DEFAULT_MODEL,
        "pending": False,
    }


def _role_text(role: Any) -> str:
    if role in {1, 2, 3, 4, 5}:
        return f"position {role} (entered)"
    return "unknown"


def _clock_text(clock: Any) -> str:
    if not isinstance(clock, int):
        return "unknown"
    sign = "-" if clock < 0 else ""
    value = abs(clock)
    return f"{sign}{value // 60}:{value % 60:02d}"


def _own_slot(state: dict[str, Any]) -> str | None:
    team = state.get("team")
    slot = state.get("team_slot")
    if team not in {"radiant", "dire"} or not isinstance(slot, int) or slot < 0 or slot > 4:
        return None
    return f"{team}_{slot + 1}"


def _owned_rows(state: dict[str, Any], pack: PatchPack) -> list[str]:
    rows = []
    raw = state.get("items") or {}
    if not isinstance(raw, dict):
        return rows
    for slot, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if name in (None, "empty"):
            continue
        rows.append(f"{slot_label(str(slot))}: {pack.display_item(name)}")
    return rows


def _owned_keys(state: dict[str, Any], pack: PatchPack) -> set[str]:
    owned: set[str] = set()
    raw = state.get("items") or {}
    if not isinstance(raw, dict):
        return owned
    for entry in raw.values():
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if name in (None, "empty"):
            continue
        found = pack.item(name)
        if isinstance(found, UnknownRecord):
            owned.add(str(name))
        else:
            owned.add(found["name"])
            owned.add(found["key"])
    return owned


def _enemy_heroes(state: dict[str, Any], pack: PatchPack, heroes: dict[str, str]) -> list[str]:
    team = state.get("team")
    side = "dire" if team == "radiant" else "radiant" if team == "dire" else None
    names = []
    if side:
        for index in range(1, 6):
            raw = heroes.get(f"{side}_{index}")
            if raw:
                names.append(pack.display_hero(raw))
    return names


def _opendota_lines(
    stats: dict[str, Any] | None, state: dict[str, Any], pack: PatchPack
) -> list[str]:
    if not stats or not stats.get("phases"):
        return ["- no OpenDota counts available"]
    phase = opendota_phase(state.get("clock_time"))
    row = (stats.get("phases") or {}).get(phase) or {}
    by_key = dict(row.get("by_key") or {})
    ranked = sorted(by_key.items(), key=lambda pair: (-int(pair[1] or 0), pair[0]))[:12]
    lines = [
        f"- source: {stats.get('source') or 'OpenDota'}",
        f"- phase: {phase}",
        f"- limits: {'; '.join(stats.get('limits') or [])}",
    ]
    if not ranked:
        lines.append("- no counts for this phase")
        return lines
    for key, count in ranked:
        lines.append(f"- {pack.display_item(key)} ({key}): {count}")
    return lines


def _legal_item_lines(pack: PatchPack) -> list[str]:
    rows = []
    for item in pack.items.values():
        if item.get("neutral"):
            continue
        if str(item.get("key") or "").startswith("recipe"):
            continue
        cost = item.get("cost")
        if not isinstance(cost, int) or cost <= 0:
            continue
        rows.append(f"- {item['key']}: {item['localized_name']} ({cost})")
    rows.sort()
    return rows


def _extract_json(text: str) -> dict[str, Any]:
    blob = text.strip()
    try:
        payload = json.loads(blob)
        if isinstance(payload, dict):
            return payload
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", blob, flags=re.DOTALL)
    if not match:
        raise LocalModelError("The local model reply was not JSON")
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise LocalModelError("The local model reply was not JSON") from exc
    if not isinstance(payload, dict):
        raise LocalModelError("The local model reply was not a JSON object")
    return payload


def _eta(
    state: dict[str, Any], item: dict[str, Any], owned: set[str], pack: PatchPack
) -> tuple[int | None, str | None]:
    cost = item.get("cost")
    gold = state.get("gold")
    if not isinstance(cost, int) or not isinstance(gold, int):
        return None, "Finish time is unknown"
    remaining = cost
    for part in item.get("components") or []:
        if part in owned or f"item_{part}" in owned:
            found = pack.item(part)
            if isinstance(found, dict) and isinstance(found.get("cost"), int):
                remaining -= found["cost"]
    remaining = max(0, remaining - gold)
    if remaining <= 0:
        return 0, None
    gpm = state.get("gpm")
    if not gpm:
        return None, "Finish time is unknown"
    return max(0, int(remaining / (float(gpm) / 60.0))), None


def _eta_text(eta: int | None) -> str:
    if eta is None:
        return "unknown"
    if eta <= 0:
        return "You can buy this now"
    minutes = max(1, round(eta / 60))
    if minutes == 1:
        return "about 1 minute at your current pace"
    return f"about {minutes} minutes at your current pace"


def _next_component(item: dict[str, Any], owned: set[str], pack: PatchPack) -> str | None:
    for part in item.get("components") or []:
        if part not in owned and f"item_{part}" not in owned:
            found = pack.item(part)
            if isinstance(found, dict):
                return found["key"]
            return part
    return None


def _baseline_context(stats: dict[str, Any] | None, state: dict[str, Any]) -> dict[str, Any] | None:
    if not stats or not stats.get("phases"):
        return None
    return {
        "source": stats.get("source"),
        "page": stats.get("page"),
        "patch": stats.get("patch"),
        "origin": stats.get("origin"),
        "phase": opendota_phase(state.get("clock_time")),
        "hero": stats.get("hero"),
        "stale": bool(stats.get("stale")),
        "limits": list(stats.get("limits") or []),
        "used_as": "context",
    }


def _unique(values: list[str]) -> list[str]:
    seen = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen
