"""Rule out, measure needs, subtract coverage, score, time, compare, explain.

Strength is a band: strong, moderate or close call. Never a percentage.
Guessed roles stay assumed. Unknown enemy items are stated, never treated as absent.
"""

from __future__ import annotations

from typing import Any

from core.items.blueprint_stub import fixed_blueprint
from core.items.roles import assign_roles, load_hero_notes, load_role_pack
from core.knowledge.pack import PatchPack, UnknownRecord
from core.state.models import ASSUMED, DERIVED, ENTERED, OBSERVED
from core.stats.baseline import (
    baseline_fit,
    hero_bought,
    opendota_phase,
    usual_finished,
)
from core.stats.store import shrink

RULES_VERSION = "items-1.1"
RECOMMENDATION_SCHEMA = 1

# Threat tag -> item capability tags that answer it.
DEFINING_THREATS = frozenset({"evasion", "invisibility", "key_passive"})

ANSWERS = {
    "evasion": ("accuracy",),
    "key_passive": ("break",),
    "high_sustain": ("heal_reduction",),
    "magic_burst": ("magic_barrier", "spell_immunity"),
    "physical_burst": ("armor",),
    "chain_stun": ("spell_immunity", "basic_dispel", "strong_dispel"),
    "pierces_immunity": ("save_self", "armor", "magic_barrier"),
    "invisibility": ("detection",),
    "illusions": ("wave_clear", "armor"),
    "elusive": ("catch",),
    "summons": ("wave_clear",),
}

# Capability on an owned item covers this much of a matching need.
COVER_STRENGTH = 2.0

BOOTS = {
    "item_boots",
    "item_power_treads",
    "item_phase_boots",
    "item_arcane_boots",
    "item_travel_boots",
    "item_tranquil_boots",
    "item_guardian_greaves",
}
UPGRADED_BOOTS = BOOTS - {"item_boots"}

CONSUMABLE = {
    "item_tango",
    "item_flask",
    "item_clarity",
    "item_enchanted_mango",
    "item_faerie_fire",
    "item_blood_grenade",
    "item_tpscroll",
    "item_ward_observer",
    "item_ward_sentry",
    "item_smoke_of_deceit",
    "item_dust",
}

SUPPORT_CHEAP = {
    "item_dust",
    "item_ward_sentry",
    "item_ward_observer",
    "item_smoke_of_deceit",
    "item_magic_wand",
    "item_boots",
    "item_wind_lace",
    "item_urn_of_shadows",
    "item_tranquil_boots",
    "item_arcane_boots",
}

# Extra candidates that are not always `created` but still a next buy.
ALWAYS_CONSIDER = SUPPORT_CHEAP | {
    "item_blink",
    "item_force_staff",
    "item_glimmer_cape",
    "item_ghost",
    "item_pavise",
    "item_urn_of_shadows",
    "item_spirit_vessel",
    "item_blade_mail",
    "item_vladmir",
    "item_hood_of_defiance",
    "item_bracer",
    "item_wraith_band",
    "item_null_talisman",
    "item_soul_ring",
    "item_bottle",
    "item_magic_wand",
    "item_power_treads",
    "item_phase_boots",
    "item_quelling_blade",
    "item_maelstrom",
    "item_bfury",
    "item_orchid",
    "item_echo_sabre",
    "item_desolator",
    "item_invis_sword",
    "item_yasha",
    "item_sange",
    "item_kaya",
    "item_drum_of_endurance",
}

# Pointless on this hero: melee farm items on a hard support, and so on.
HERO_VETOES = {
    "crystal_maiden": {"item_bfury", "item_radiance", "item_butterfly", "item_satanic"},
    "lion": {"item_bfury", "item_radiance", "item_butterfly"},
    "witch_doctor": {"item_bfury", "item_radiance", "item_butterfly"},
}

CONFLICTS = (({"item_manta", "item_sange_and_yasha"}, "two Yasha upgrades"),)


def recommend(
    state: dict[str, Any],
    pack: PatchPack,
    *,
    blueprint: dict[str, Any] | None = None,
    stats: dict[str, Any] | None = None,
    previous: dict[str, Any] | None = None,
    role_override: int | None = None,
) -> dict[str, Any]:
    """Pure recommendation. Same input always gives the same output."""
    data = dict(state)
    unknowns: list[str] = []
    own_slot = _own_slot(data)
    heroes = dict(data.get("entered_heroes") or {})
    if own_slot and data.get("hero_name"):
        heroes[own_slot] = data["hero_name"]
    assigned = assign_roles(
        heroes,
        pack,
        entered_roles=dict(data.get("entered_roles") or {}),
        own_slot=own_slot,
        own_role=data.get("entered_role") if role_override is None else role_override,
    )
    # Own role is the player's Role choice. Never fall back to a hero guess.
    role = role_override or data.get("entered_role")
    if role not in {1, 2, 3, 4, 5}:
        role = None
        unknowns.append("Your role is unknown")

    if not heroes:
        unknowns.append("Enemy lineup is unknown")
    missing_enemies = _missing_enemies(data, heroes)
    if missing_enemies:
        unknowns.append("Some enemy heroes are unknown")

    entered_items = [
        entry
        for entry in (data.get("entered_items") or [])
        if isinstance(entry, dict) and entry.get("item")
    ]
    if not entered_items:
        unknowns.append("No enemy items entered")

    if data.get("gold") is None:
        unknowns.append("Gold is unknown")
    if data.get("items") is None:
        unknowns.append("Inventory is unknown")
    if data.get("gpm") == 0 and (data.get("clock_time") or 0) > 0:
        unknowns.append("Income is unknown")

    pack_outdated = bool(data.get("pack_outdated"))
    if pack_outdated:
        unknowns.append("Patch pack is outdated")

    role_pack = load_role_pack(role or 1)
    weights = dict(role_pack.get("item_weights") or {})
    plan = blueprint or fixed_blueprint(
        hero=data.get("hero_name"),
        role=role,
        game_time=data.get("clock_time"),
    )

    owned = _owned_keys(data, pack)
    inventory_full = _inventory_full(data)
    period = _period(data.get("clock_time"))
    threats, threat_notes = _measure_threats(
        data, pack, heroes, assigned, entered_items, period, unknowns
    )
    team_needs, team_notes = _team_needs(data, pack, heroes, assigned, role, plan)
    coverage = _coverage(data, pack, owned)
    unmet_threats = _subtract(threats, coverage)
    unmet_team = _subtract(team_needs, coverage)

    keep_gold = _keep_gold_option(data, pack, role)
    candidates = _candidates(pack, role_pack, data, owned, inventory_full, stats)
    scored: list[dict[str, Any]] = []
    vetoed: list[str] = []
    for item in candidates:
        reason = _ruled_out(item, pack, data, owned, inventory_full, role, stats, role_pack)
        if reason:
            vetoed.append(item["name"])
            continue
        row = _score_item(
            item,
            pack,
            data,
            role,
            role_pack,
            weights,
            unmet_threats,
            unmet_team,
            owned,
            stats,
            plan,
            threats,
        )
        scored.append(row)
    scored.sort(key=lambda row: (-row["score"], row["cost"] or 0, row["name"]))

    top_cost = (scored[0].get("cost") or 0) if scored else 0
    gold_now = data.get("gold")
    buyback_now = data.get("buyback_cost")
    purchase_breaks_buyback = (
        keep_gold
        and isinstance(gold_now, int)
        and isinstance(buyback_now, int)
        and scored
        and gold_now - top_cost < buyback_now
    )
    if purchase_breaks_buyback:
        keep_gold["score"] = max(float(keep_gold["score"]), float(scored[0]["score"]) + 0.05)
    if keep_gold and purchase_breaks_buyback:
        chosen = keep_gold
        runner = scored[0] if scored else None
    elif scored:
        chosen = scored[0]
        runner = scored[1] if len(scored) > 1 else keep_gold
    elif keep_gold:
        chosen = keep_gold
        runner = None
    else:
        chosen = {
            "name": None,
            "display": "No item",
            "score": 0.0,
            "cost": None,
            "terms": {},
            "covers": [],
        }
        runner = None

    strength = _strength(chosen, runner)
    eta, eta_unknown = _eta(data, chosen, owned, pack)
    if eta_unknown:
        unknowns.append(eta_unknown)

    why, against, alternatives = _explain(
        chosen,
        runner,
        threat_notes,
        team_notes,
        unmet_threats,
        coverage,
        data,
        pack,
        entered_items,
        assigned,
        role,
        plan,
        stats,
        owned,
    )
    action_type = "keep_gold" if chosen.get("keep_gold") else "buy_next"
    item_key = None if chosen.get("keep_gold") else _key(chosen.get("name"))
    headline = (
        "Keep gold for buyback"
        if chosen.get("keep_gold")
        else (
            f"{chosen.get('display') or 'No item'} next"
            if chosen.get("name")
            else "No item recommendation yet"
        )
    )
    component = None
    if chosen.get("name") and not chosen.get("keep_gold"):
        component = _next_component(chosen["name"], owned, pack)

    clock = data.get("clock_time")
    expires = None if clock is None else int(clock) + 90
    rec_id = _rec_id(data, chosen)
    return {
        "schema": RECOMMENDATION_SCHEMA,
        "id": rec_id,
        "kind": "item",
        "action": {"type": action_type, "item": item_key},
        "headline": headline,
        "why": why,
        "against": against,
        "alternatives": alternatives,
        "component_next": component,
        "eta_seconds": eta,
        "eta_text": _eta_text(eta),
        "strength": strength,
        "unknowns": _unique(unknowns),
        "patch": pack.patch,
        "rules_version": RULES_VERSION,
        "expires_at_game_time": expires,
        "role": role,
        "role_kind": ENTERED if role in {1, 2, 3, 4, 5} else None,
        "roles": assigned,
        "vetoed": vetoed,
        "blueprint_stub": bool(plan.get("stub")),
        "outdated_warning": pack_outdated,
        "score_terms": chosen.get("terms") or {},
        "display": chosen.get("display"),
        "item": item_key,
        "change_reason": _change_reason(previous, data),
        "baseline": _baseline_summary(stats, data, owned, chosen, pack),
    }


def hold_if_unchanged(
    previous: dict[str, Any] | None,
    current: dict[str, Any],
    state: dict[str, Any],
    previous_state: dict[str, Any] | None,
) -> dict[str, Any]:
    """Keep the last recommendation when nothing that should change it has changed."""
    if not previous or not previous_state:
        current["change_reason"] = current.get("change_reason") or "first"
        return current
    reason = advice_change_reason(previous_state, state)
    if reason is None:
        held = dict(previous)
        held["held"] = True
        held["change_reason"] = None
        return held
    current["change_reason"] = reason
    return current


def advice_change_reason(previous_state: dict[str, Any], state: dict[str, Any]) -> str | None:
    if _owned_signature(previous_state) != _owned_signature(state):
        return "inventory"
    if previous_state.get("entered_heroes") != state.get("entered_heroes"):
        return "lineup"
    if previous_state.get("entered_roles") != state.get("entered_roles"):
        return "roles"
    if previous_state.get("entered_role") != state.get("entered_role"):
        return "roles"
    if previous_state.get("entered_items") != state.get("entered_items"):
        return "entered_item"
    prev_gold = previous_state.get("gold")
    gold = state.get("gold")
    if isinstance(prev_gold, int) and isinstance(gold, int) and abs(gold - prev_gold) >= 150:
        return "gold"
    prev_clock = previous_state.get("clock_time")
    clock = state.get("clock_time")
    if isinstance(prev_clock, int) and isinstance(clock, int):
        if prev_clock // 60 != clock // 60:
            return "time"
        if _period(prev_clock) != _period(clock):
            return "time"
    return None


def _owned_signature(state: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    raw = state.get("items") or {}
    rows = []
    if isinstance(raw, dict):
        for slot, entry in sorted(raw.items()):
            if isinstance(entry, dict) and entry.get("name") not in (None, "empty"):
                rows.append((str(slot), str(entry.get("name"))))
    return tuple(rows)


def _change_reason(previous: dict[str, Any] | None, state: dict[str, Any]) -> str:
    _ = previous, state
    return "fresh"


def _own_slot(state: dict[str, Any]) -> str | None:
    team = state.get("team")
    slot = state.get("team_slot")
    if team not in {"radiant", "dire"} or not isinstance(slot, int) or slot < 0 or slot > 4:
        return None
    return f"{team}_{slot + 1}"


def _enemy_side(state: dict[str, Any]) -> str | None:
    team = state.get("team")
    if team == "radiant":
        return "dire"
    if team == "dire":
        return "radiant"
    return None


def _missing_enemies(state: dict[str, Any], heroes: dict[str, str]) -> bool:
    side = _enemy_side(state)
    if not side:
        return not any(heroes.values())
    return any(not heroes.get(f"{side}_{i}") for i in range(1, 6))


def _period(clock: int | None) -> str:
    if clock is None:
        return "mid"
    if clock < 600:
        return "early"
    if clock < 1500:
        return "mid"
    return "late"


def _key(name: str | None) -> str | None:
    if not name:
        return None
    return str(name).removeprefix("item_")


def _item_name(key: str) -> str:
    return key if key.startswith("item_") else f"item_{key}"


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


def _inventory_full(state: dict[str, Any]) -> bool:
    raw = state.get("items")
    if not isinstance(raw, dict):
        return False
    filled = 0
    for index in range(6):
        entry = raw.get(f"slot{index}")
        if isinstance(entry, dict) and entry.get("name") not in (None, "empty"):
            filled += 1
    return filled >= 6


def _measure_threats(
    state: dict[str, Any],
    pack: PatchPack,
    heroes: dict[str, str],
    assigned: dict[str, dict[str, Any]],
    entered_items: list[dict[str, Any]],
    period: str,
    unknowns: list[str],
) -> tuple[dict[str, float], list[dict[str, Any]]]:
    threats: dict[str, float] = {}
    notes: list[dict[str, Any]] = []
    side = _enemy_side(state)
    enemy_slots = (
        [f"{side}_{i}" for i in range(1, 6)]
        if side
        else [slot for slot in heroes if not slot.startswith(str(state.get("team") or ""))]
    )
    unknown_hero = False
    for slot in enemy_slots:
        name = heroes.get(slot)
        if not name:
            continue
        hero = pack.hero(name)
        if isinstance(hero, UnknownRecord):
            unknown_hero = True
            continue
        tags = pack.hero_tags.get(hero["name"]) or {}
        role_row = assigned.get(slot) or {}
        role_weight = _role_threat_weight(role_row)
        for tag, strengths in tags.items():
            if tag not in ANSWERS:
                continue
            value = float((strengths or {}).get(period, 0) or 0)
            if value <= 0:
                continue
            threats[tag] = threats.get(tag, 0.0) + value * role_weight
            notes.append(
                {
                    "tag": tag,
                    "hero": hero["localized_name"],
                    "role": role_row.get("role"),
                    "role_kind": role_row.get("kind", ASSUMED),
                    "strength": value,
                    "fact": ENTERED,
                }
            )
        # Entered enemy items raise the matching threat and are marked entered.
        for entry in entered_items:
            if entry.get("hero") not in {name, hero["name"], slot, hero.get("slug")}:
                continue
            item = pack.item(entry.get("item"))
            if isinstance(item, UnknownRecord):
                continue
            for cap in item.get("tags") or pack.item_tags.get(item["name"]) or []:
                raised = _item_raises_threat(cap)
                if not raised:
                    continue
                threats[raised] = threats.get(raised, 0.0) + 2.0
                notes.append(
                    {
                        "tag": raised,
                        "hero": hero["localized_name"],
                        "item": item["localized_name"],
                        "role": role_row.get("role"),
                        "role_kind": role_row.get("kind", ASSUMED),
                        "strength": 2.0,
                        "fact": ENTERED,
                        "entered_item": True,
                    }
                )
    if unknown_hero:
        unknowns.append("An unknown hero is in the lineup")
    deaths = state.get("deaths")
    if isinstance(deaths, int) and deaths >= 3:
        threats["chain_stun"] = threats.get("chain_stun", 0.0) + 1.0
        notes.append(
            {
                "tag": "chain_stun",
                "hero": "recent deaths",
                "strength": 1.0,
                "fact": DERIVED,
            }
        )
    return threats, notes


def _role_threat_weight(role_row: dict[str, Any]) -> float:
    role = role_row.get("role")
    # Cores' damage and lockdown weigh more. Guessed roles are damped, never treated as certain.
    base = {1: 1.25, 2: 1.2, 3: 1.05, 4: 0.9, 5: 0.8}.get(role, 1.0)
    if role_row.get("kind") == ASSUMED:
        return 0.85 * base
    return base


def _item_raises_threat(capability: str) -> str | None:
    return {
        "evasion": "evasion",
        "spell_immunity": "pierces_immunity",
        "heal_reduction": None,
        "invisibility": "invisibility",
        "break": "key_passive",
        "accuracy": None,
    }.get(capability)


def _team_needs(
    state: dict[str, Any],
    pack: PatchPack,
    heroes: dict[str, str],
    assigned: dict[str, dict[str, Any]],
    role: int | None,
    plan: dict[str, Any],
) -> tuple[dict[str, float], list[dict[str, Any]]]:
    needs: dict[str, float] = {}
    notes: list[dict[str, Any]] = []
    team = state.get("team")
    ally_slots = [f"{team}_{i}" for i in range(1, 6)] if team in {"radiant", "dire"} else []
    ally_caps: set[str] = set()
    for slot in ally_slots:
        name = heroes.get(slot)
        if not name:
            continue
        hero = pack.hero(name)
        if isinstance(hero, UnknownRecord):
            continue
        tags = pack.hero_tags.get(hero["name"]) or {}
        if "save_ally" in tags:
            ally_caps.add("save_ally")
        if "chain_stun" in tags or "catch" in tags:
            ally_caps.add("catch")
        if "invisibility" in tags:
            pass
        item_tags_needed = []
        _ = item_tags_needed
    # What the enemy asks of the team.
    side = _enemy_side(state)
    enemy_invis = 0.0
    enemy_heal = 0.0
    enemy_elusive = 0.0
    if side:
        period = _period(state.get("clock_time"))
        for index in range(1, 6):
            name = heroes.get(f"{side}_{index}")
            if not name:
                continue
            hero = pack.hero(name)
            if isinstance(hero, UnknownRecord):
                continue
            tags = pack.hero_tags.get(hero["name"]) or {}
            enemy_invis += float((tags.get("invisibility") or {}).get(period, 0) or 0)
            enemy_heal += float((tags.get("high_sustain") or {}).get(period, 0) or 0)
            enemy_elusive += float((tags.get("elusive") or {}).get(period, 0) or 0)
    if enemy_invis and "detection" not in ally_caps:
        needs["detection"] = enemy_invis + (2.0 if role in {4, 5} else 0.5)
        notes.append({"need": "detection", "text": "The enemy has invisibility", "fact": ENTERED})
    if enemy_heal:
        needs["heal_reduction"] = enemy_heal + (1.5 if role in {3, 4, 5} else 0.0)
        notes.append({"need": "heal_reduction", "text": "The enemy heals heavily", "fact": ENTERED})
    if enemy_elusive and "catch" not in ally_caps:
        needs["catch"] = enemy_elusive
        notes.append({"need": "catch", "text": "The team lacks catch", "fact": DERIVED})
    if "save_ally" not in ally_caps and role in {4, 5, None}:
        needs["save_ally"] = 2.0 if role in {4, 5} else 1.0
        notes.append(
            {
                "need": "save_ally",
                "text": "The team has no dedicated save",
                "fact": DERIVED,
            }
        )
    if role == 3:
        needs["initiation"] = 2.5
        notes.append({"need": "initiation", "text": "The team has no initiation", "fact": DERIVED})
    for need in plan.get("needs") or []:
        if need == "save_ally":
            needs["save_ally"] = max(needs.get("save_ally", 0.0), 2.0)
        if need == "initiation":
            needs["initiation"] = max(needs.get("initiation", 0.0), 2.0)
    return needs, notes


def _coverage(state: dict[str, Any], pack: PatchPack, owned: set[str]) -> dict[str, float]:
    covered: dict[str, float] = {}
    hero = pack.hero(state.get("hero_name") or state.get("hero_id"))
    if isinstance(hero, dict):
        tags = pack.hero_tags.get(hero["name"]) or {}
        if "spell_immunity" in tags:
            covered["chain_stun"] = covered.get("chain_stun", 0.0) + 1.5
            covered["magic_burst"] = covered.get("magic_burst", 0.0) + 1.0
        if "save_ally" in tags:
            covered["save_ally"] = covered.get("save_ally", 0.0) + COVER_STRENGTH
        if "evasion" in tags:
            covered["physical_burst"] = covered.get("physical_burst", 0.0) + 0.5
    for key in owned:
        item = pack.item(key)
        if isinstance(item, UnknownRecord):
            continue
        for cap in item.get("tags") or pack.item_tags.get(item["name"]) or []:
            for threat, answers in ANSWERS.items():
                if cap in answers:
                    covered[threat] = covered.get(threat, 0.0) + COVER_STRENGTH
            covered[cap] = covered.get(cap, 0.0) + COVER_STRENGTH
            if item["key"] == "blink":
                covered["initiation"] = covered.get("initiation", 0.0) + COVER_STRENGTH
    return covered


def _subtract(needs: dict[str, float], coverage: dict[str, float]) -> dict[str, float]:
    unmet = {}
    for tag, value in needs.items():
        left = value - coverage.get(tag, 0.0)
        if left > 0.15:
            unmet[tag] = left
    return unmet


def _candidates(
    pack: PatchPack,
    role_pack: dict[str, Any],
    state: dict[str, Any],
    owned: set[str],
    inventory_full: bool,
    stats: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    wanted = set()
    for key in list(role_pack.get("core_items") or []) + list(role_pack.get("cheap_items") or []):
        wanted.add(_item_name(str(key)))
    notes = None
    hero = pack.hero(state.get("hero_name") or state.get("hero_id"))
    if isinstance(hero, dict):
        notes = load_hero_notes(str(hero.get("slug") or ""))
        if notes:
            for key in notes.get("core_items") or []:
                wanted.add(_item_name(_alias_item(str(key))))
            if notes.get("first_big_item"):
                wanted.add(_item_name(_alias_item(str(notes["first_big_item"]))))
    if stats and stats.get("phases"):
        phase = opendota_phase(state.get("clock_time"))
        for key in ((stats.get("phases") or {}).get(phase) or {}).get("finished") or []:
            wanted.add(_item_name(str(key)))
    wanted |= ALWAYS_CONSIDER
    # Counter items for every answering tag.
    for answers in ANSWERS.values():
        for cap in answers:
            for name, tags in pack.item_tags.items():
                if cap in (tags or []):
                    wanted.add(name)
    clock = state.get("clock_time") or 0
    gold = state.get("gold")
    rows = []
    for name in sorted(wanted):
        item = pack.item(name)
        if isinstance(item, UnknownRecord):
            continue
        if item.get("neutral"):
            continue
        if str(item.get("key") or "").startswith("recipe"):
            continue
        cost = item.get("cost")
        if not isinstance(cost, int):
            continue
        # Early and poor games stay on cheap items unless a counter is urgent.
        if clock < 480 and cost > 2200 and item["name"] not in owned:
            continue
        if isinstance(gold, int) and gold < 400 and cost > 900:
            continue
        if clock >= 600 and cost < 600 and item["name"] not in SUPPORT_CHEAP:
            continue
        if inventory_full and not _combines_with(item, owned, pack) and cost > 500:
            continue
        rows.append(item)
    _ = notes
    return rows


def _alias_item(key: str) -> str:
    return {
        "battle_fury": "bfury",
        "deso": "desolator",
        "bkb": "black_king_bar",
        "mkb": "monkey_king_bar",
    }.get(key, key)


def _ruled_out(
    item: dict[str, Any],
    pack: PatchPack,
    state: dict[str, Any],
    owned: set[str],
    inventory_full: bool,
    role: int | None,
    stats: dict[str, Any] | None = None,
    role_pack: dict[str, Any] | None = None,
) -> str | None:
    name = item["name"]
    key = item["key"]
    if name in owned or key in owned:
        return "owned"
    if pack.patch.startswith("7.42") and key in {
        "javelin",
        "angels_demise",
        "helm_of_the_overlord",
    }:
        return "unbuildable"
    if name == "item_tpscroll" and role in {1, 2, 3}:
        return "consumable"
    if name == "item_boots" and owned & {k.removeprefix("item_") for k in UPGRADED_BOOTS}:
        return "conflict"
    if name in UPGRADED_BOOTS and any(other in owned for other in UPGRADED_BOOTS if other != name):
        return "conflict"
    hero = pack.hero(state.get("hero_name") or state.get("hero_id"))
    if isinstance(hero, dict):
        vetoes = set(HERO_VETOES.get(hero.get("slug"), set()))
        notes = load_hero_notes(str(hero.get("slug") or ""))
        if notes:
            for veto in notes.get("vetoes") or []:
                vetoes.add(_item_name(str(veto)))
        if name in vetoes:
            return "veto"
        if stats and stats.get("phases") and not hero_bought(stats, key):
            tags = list(item.get("tags") or pack.item_tags.get(name) or [])
            answers_defining = any(
                tag in DEFINING_THREATS and any(answer in tags for answer in ANSWERS.get(tag, ()))
                for tag in DEFINING_THREATS
            )
            packed = role_pack or {}
            role_keys = {
                _alias_item(str(entry))
                for entry in list(packed.get("core_items") or [])
                + list(packed.get("cheap_items") or [])
            }
            if not answers_defining and key not in role_keys:
                return "unseen"
        if role in {4, 5} and name in {"item_bfury", "item_radiance", "item_butterfly"}:
            return "veto"
        if role == 1 and name in {
            "item_shivas_guard",
            "item_crimson_guard",
            "item_vladmir",
            "item_pipe",
            "item_guardian_greaves",
            "item_blade_mail",
            "item_assault",
        }:
            return "veto"
        if role in {1, 2, 3} and name in {
            "item_dust",
            "item_ward_sentry",
            "item_ward_observer",
            "item_smoke_of_deceit",
        }:
            return "veto"
        if (
            inventory_full
            and not _combines_with(item, owned, pack)
            and name not in {"item_dust", "item_ward_sentry", "item_tpscroll"}
        ):
            return "no_slot"
    for group, _label in CONFLICTS:
        if name in group and (owned & group):
            return "conflict"
    return None


def _combines_with(item: dict[str, Any], owned: set[str], pack: PatchPack) -> bool:
    parts = item.get("components") or []
    if not parts:
        return False
    return any(part in owned or f"item_{part}" in owned for part in parts)


def _score_item(
    item: dict[str, Any],
    pack: PatchPack,
    state: dict[str, Any],
    role: int | None,
    role_pack: dict[str, Any],
    weights: dict[str, Any],
    unmet_threats: dict[str, float],
    unmet_team: dict[str, float],
    owned: set[str],
    stats: dict[str, Any] | None,
    plan: dict[str, Any],
    threats: dict[str, float] | None = None,
) -> dict[str, Any]:
    tags = list(item.get("tags") or pack.item_tags.get(item["name"]) or [])
    fit = _fit(item, pack, state, role, role_pack, stats)
    threat, covers = _threat_cover(tags, unmet_threats)
    team = _team_cover(tags, unmet_team, item)
    timing = _timing_value(item, state, owned, pack)
    plan_score = _plan_alignment(item, tags, plan, role)
    delay = _delay_cost(item, state, role_pack, owned, pack, stats)
    if stats and stats.get("phases") and _answers_defining(tags, unmet_threats):
        delay = 0.0
    score = (
        float(weights.get("fit", 0.2)) * fit
        + float(weights.get("threat", 0.2)) * threat
        + float(weights.get("team", 0.2)) * team
        + float(weights.get("timing", 0.15)) * timing
        + float(weights.get("plan", 0.15)) * plan_score
        - float(weights.get("delay", 0.05)) * delay
    )
    baseline_score = 0.0
    if stats and stats.get("phases"):
        baseline_score = baseline_fit(item, stats, opendota_phase(state.get("clock_time")), pack)
        score += 0.42 * baseline_score
        if not hero_bought(stats, item["key"]) and not _answers_defining(tags, unmet_threats):
            score -= 0.4
        usual = usual_finished(stats, opendota_phase(state.get("clock_time")), owned)
        defining_open = any(unmet_threats.get(tag, 0) > 0 for tag in DEFINING_THREATS)
        answers_defining = _answers_defining(tags, unmet_threats)
        if usual and item["key"] == usual and not (defining_open and not answers_defining):
            score += 0.38
        if defining_open and answers_defining:
            score += 0.7
    # Cheap useful items beat ideal ones when gold is low.
    gold = state.get("gold")
    cost = item.get("cost") or 0
    if isinstance(gold, int) and gold < 900 and cost <= gold + 200:
        score += 0.12
    if isinstance(gold, int) and gold < 600 and cost > gold + 400:
        score -= 0.25
    gpm = state.get("gpm")
    if isinstance(gold, int) and gpm:
        remain = max(0, cost - gold)
        eta = remain / (float(gpm) / 60.0)
        if eta > 480:
            score -= 0.35
    if isinstance(gold, int) and gold < 500:
        score += max(0.0, 0.2 - cost / 4000.0)
    clock = state.get("clock_time") or 0
    has_blink = "blink" in owned or "item_blink" in owned
    if (
        role in {4, 5}
        and unmet_team.get("detection", 0) > 0
        and item["key"] in {"dust", "ward_sentry", "gem"}
    ):
        score += 0.45
    if role == 2 and 300 <= clock <= 720:
        if item["key"] == "bottle" and "bottle" not in owned and "item_bottle" not in owned:
            score += 0.4
        if item["key"] in {"magic_wand", "null_talisman"}:
            score -= 0.1
    if role == 3 and not has_blink and clock >= 480:
        if item["key"] == "blink":
            score += 0.35
        if item["key"] == "black_king_bar":
            score -= 0.25
    if role == 3 and unmet_team.get("heal_reduction", 0) >= 2 and has_blink:
        if "heal_reduction" in tags:
            score += 0.3
        if item["key"] == "black_king_bar":
            score -= 0.15
    return {
        "name": item["name"],
        "key": item["key"],
        "display": item["localized_name"],
        "cost": cost,
        "score": score,
        "covers": covers,
        "terms": {
            "fit": round(fit, 4),
            "threat": round(threat, 4),
            "team": round(team, 4),
            "timing": round(timing, 4),
            "plan": round(plan_score, 4),
            "delay": round(delay, 4),
            "baseline": round(baseline_score, 4),
        },
    }


def _fit(
    item: dict[str, Any],
    pack: PatchPack,
    state: dict[str, Any],
    role: int | None,
    role_pack: dict[str, Any],
    stats: dict[str, Any] | None,
) -> float:
    key = item["key"]
    name = item["name"]
    score = 0.25
    core = [_alias_item(str(entry)) for entry in (role_pack.get("core_items") or [])]
    cheap = [str(entry) for entry in (role_pack.get("cheap_items") or [])]
    if key in core or name in {_item_name(entry) for entry in core}:
        score = 0.75
    if key in cheap:
        score = max(score, 0.55)
    clock_now = state.get("clock_time") or 0
    cheap_late = {"blade_mail", "orb_of_corrosion", "magic_wand", "wraith_band"}
    if clock_now >= 600 and key in cheap_late and role == 1:
        score = min(score, 0.35)
    hero = pack.hero(state.get("hero_name") or state.get("hero_id"))
    if isinstance(hero, dict):
        notes = load_hero_notes(str(hero.get("slug") or ""))
        if notes:
            hero_core = [_alias_item(str(entry)) for entry in (notes.get("core_items") or [])]
            if key in hero_core:
                score = max(score, 0.9)
            first = _alias_item(str(notes.get("first_big_item") or ""))
            clock = state.get("clock_time") or 0
            if first and key == first and clock < 1500:
                score = max(score, 0.95)
    if stats and stats.get("phases"):
        phase = opendota_phase(state.get("clock_time"))
        usual = baseline_fit(item, stats, phase, pack)
        score = 0.35 * score + 0.65 * usual
        if role in {1, 2, 3} and usual >= 0.7:
            score = max(score, 0.88)
        if role in {4, 5} and key in {"blink", "black_king_bar"} and usual < 0.35:
            score = min(score, 0.4)
    elif stats:
        popularity = stats.get("popularity") or {}
        sample = int(stats.get("sample") or 0)
        raw = float(popularity.get(str(item.get("id")), 0.0) or 0.0)
        # Popularity is a share, not a win rate. Shrink small samples toward neutral.
        shrunk = shrink(min(1.0, raw), sample, prior=0.35, strength=20)
        score = 0.6 * score + 0.4 * shrunk
    clock = state.get("clock_time") or 0
    if clock < 480 and key in {"boots", "power_treads", "phase_boots", "magic_wand", "wraith_band"}:
        score = max(score, 0.8)
    return max(0.0, min(1.0, score))


def _threat_cover(tags: list[str], unmet: dict[str, float]) -> tuple[float, list[str]]:
    if not unmet:
        return 0.0, []
    ranked = sorted(unmet.items(), key=lambda row: -row[1])
    top = ranked[:3]
    denom = sum(value for _tag, value in top) or 1.0
    covered = 0.0
    names = []
    for threat, value in ranked:
        answers = ANSWERS.get(threat, ())
        if any(tag in answers for tag in tags):
            # Marginal: a second item of the same kind earns little once covered.
            covered += value
            names.append(threat)
    score = covered / denom
    if ranked and ranked[0][0] in names:
        score += 0.35
    if any(tag in DEFINING_THREATS and unmet.get(tag, 0) >= 3 for tag in names):
        score = max(score, 0.92)
    return max(0.0, min(1.0, score)), names


def _team_cover(tags: list[str], unmet: dict[str, float], item: dict[str, Any]) -> float:
    if not unmet:
        return 0.0
    ranked = sorted(unmet.items(), key=lambda row: -row[1])
    denom = sum(value for _need, value in ranked[:3]) or 1.0
    covered = 0.0
    names = []
    mapping = {
        "detection": "detection",
        "heal_reduction": "heal_reduction",
        "save_ally": "save_ally",
        "catch": "catch",
        "initiation": "mobility",
        "armor": "armor",
        "magic_barrier": "magic_barrier",
    }
    for need, value in ranked:
        cap = mapping.get(need, need)
        if cap in tags or (need == "initiation" and item["key"] == "blink"):
            covered += value
            names.append(need)
    score = covered / denom
    if ranked and ranked[0][0] in names:
        score += 0.3
    if item["key"] in {"dust", "ward_sentry", "gem"} and "detection" in unmet:
        score = max(score, 0.95)
    if "heal_reduction" in names and unmet.get("heal_reduction", 0) >= 2:
        score = max(score, 0.95)
    if "initiation" in unmet and item["key"] == "blink":
        score = max(score, 0.98)
    return max(0.0, min(1.0, score))


def _timing_value(
    item: dict[str, Any], state: dict[str, Any], owned: set[str], pack: PatchPack
) -> float:
    clock = state.get("clock_time")
    cost = item.get("cost") or 0
    gold = state.get("gold") or 0
    gpm = state.get("gpm")
    if clock is None:
        return 0.5
    remaining = max(0, cost - (gold if isinstance(gold, int) else 0))
    if remaining == 0:
        finish_in = 0
    elif not gpm:
        finish_in = None
    else:
        finish_in = int(remaining / (gpm / 60.0))
    period = _period(clock)
    key = item["key"]
    if period == "early" and cost <= 1400:
        return 0.9
    if period == "early" and cost >= 4000:
        return 0.25
    if key in {"black_king_bar", "manta"} and period in {"mid", "late"}:
        return 0.85
    if finish_in is not None and finish_in <= 90:
        return 0.9
    if period == "late" and cost <= 2000:
        return 0.4
    return 0.6


def _plan_alignment(
    item: dict[str, Any], tags: list[str], plan: dict[str, Any], role: int | None
) -> float:
    needs = set(plan.get("needs") or [])
    if "save_ally" in needs and "save_ally" in tags:
        return 0.95
    if "initiation" in needs and (item["key"] == "blink" or "mobility" in tags):
        return 0.9
    if "core_item_timing" in needs and item.get("created"):
        return 0.7
    if role in {4, 5} and "save_ally" in tags:
        return 0.85
    return 0.45


def _delay_cost(
    item: dict[str, Any],
    state: dict[str, Any],
    role_pack: dict[str, Any],
    owned: set[str],
    pack: PatchPack,
    stats: dict[str, Any] | None = None,
) -> float:
    gold = state.get("gold")
    if not isinstance(gold, int):
        return 0.0
    hero = pack.hero(state.get("hero_name") or state.get("hero_id"))
    first = None
    if isinstance(hero, dict):
        notes = load_hero_notes(str(hero.get("slug") or ""))
        if notes:
            first = _alias_item(str(notes.get("first_big_item") or ""))
    if not first and stats and stats.get("phases"):
        first = usual_finished(stats, opendota_phase(state.get("clock_time")), owned)
    if not first:
        cores = role_pack.get("core_items") or []
        first = cores[1] if len(cores) > 1 else (cores[0] if cores else None)
    if not first:
        return 0.0
    first_item = pack.item(first)
    if isinstance(first_item, UnknownRecord):
        return 0.0
    if first_item["name"] in owned or first_item["key"] in owned:
        return 0.0
    if item["key"] == first_item["key"]:
        return 0.0
    cost = first_item.get("cost") or 0
    # If the core item is about a minute away, buying something else is a delay.
    if gold >= cost * 0.7 and (item.get("cost") or 0) >= 1500:
        return 0.8
    return 0.15 if (item.get("cost") or 0) > 2500 else 0.0


def _keep_gold_option(
    data: dict[str, Any], pack: PatchPack, role: int | None
) -> dict[str, Any] | None:
    clock = data.get("clock_time") or 0
    mode = data.get("entered_mode") or "normal"
    late_at = 20 * 60 if mode == "turbo" else 32 * 60
    if clock < late_at:
        return None
    gold = data.get("gold")
    buyback = data.get("buyback_cost")
    cooldown = data.get("buyback_cooldown")
    if not isinstance(gold, int) or not isinstance(buyback, int) or buyback <= 0:
        return None
    if isinstance(cooldown, int) and cooldown > 0:
        return None
    # If current gold covers buyback but a typical next item would spend it, keep gold competes.
    if gold < buyback:
        return None
    score = 0.55 if role in {1, 2} else 0.42
    if gold < buyback + 800:
        score += 0.2
    return {
        "name": None,
        "key": None,
        "display": "Keep gold for buyback",
        "cost": 0,
        "score": score,
        "covers": [],
        "keep_gold": True,
        "terms": {"fit": 0.0, "threat": 0.0, "team": 0.0, "timing": 0.8, "plan": 0.4, "delay": 0.0},
    }


def _eta(
    state: dict[str, Any], chosen: dict[str, Any], owned: set[str], pack: PatchPack
) -> tuple[int | None, str | None]:
    if chosen.get("keep_gold") or not chosen.get("name"):
        return 0, None
    item = pack.item(chosen["name"])
    if isinstance(item, UnknownRecord):
        return None, "Finish time is unknown"
    cost = item.get("cost")
    gold = state.get("gold")
    if not isinstance(cost, int) or not isinstance(gold, int):
        return None, "Finish time is unknown"
    remaining = _remaining_cost(item, gold, owned, pack)
    if remaining <= 0:
        return 0, None
    gpm = state.get("gpm")
    if not gpm:
        return None, "Finish time is unknown"
    seconds = int(remaining / (float(gpm) / 60.0))
    return max(0, seconds), None


def _remaining_cost(item: dict[str, Any], gold: int, owned: set[str], pack: PatchPack) -> int:
    cost = int(item.get("cost") or 0)
    saved = 0
    for part in item.get("components") or []:
        if part in owned or f"item_{part}" in owned:
            found = pack.item(part)
            if isinstance(found, dict) and isinstance(found.get("cost"), int):
                saved += found["cost"]
    return max(0, cost - saved - gold)


def _eta_text(eta: int | None) -> str:
    if eta is None:
        return "unknown"
    if eta <= 0:
        return "You can buy this now"
    minutes = max(1, round(eta / 60))
    if minutes == 1:
        return "about 1 minute at your current pace"
    return f"about {minutes} minutes at your current pace"


def _next_component(name: str, owned: set[str], pack: PatchPack) -> str | None:
    item = pack.item(name)
    if isinstance(item, UnknownRecord):
        return None
    for part in item.get("components") or []:
        if part not in owned and f"item_{part}" not in owned:
            found = pack.item(part)
            if isinstance(found, dict):
                return found["key"]
            return part
    return None


def _strength(chosen: dict[str, Any], runner: dict[str, Any] | None) -> str:
    if runner is None:
        return "moderate"
    gap = float(chosen.get("score") or 0) - float(runner.get("score") or 0)
    if gap >= 0.12:
        return "strong"
    if gap >= 0.05:
        return "moderate"
    return "close call"


def _explain(
    chosen: dict[str, Any],
    runner: dict[str, Any] | None,
    threat_notes: list[dict[str, Any]],
    team_notes: list[dict[str, Any]],
    unmet: dict[str, float],
    coverage: dict[str, float],
    state: dict[str, Any],
    pack: PatchPack,
    entered_items: list[dict[str, Any]],
    assigned: dict[str, dict[str, Any]],
    role: int | None,
    plan: dict[str, Any],
    stats: dict[str, Any] | None = None,
    owned: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    why: list[dict[str, Any]] = []
    against: list[dict[str, Any]] = []
    alternatives: list[dict[str, Any]] = []
    if chosen.get("keep_gold"):
        why.append(
            {
                "text": "Spending this gold would drop you below buyback",
                "fact": DERIVED,
                "ref": "buyback",
            }
        )
        return why, against, alternatives

    baseline_line = _baseline_why(chosen, stats, state, pack, owned or set())
    if baseline_line:
        why.append(baseline_line)

    covers = chosen.get("covers") or []
    stun_heroes = [
        note["hero"]
        for note in threat_notes
        if note.get("tag") == "chain_stun" and note.get("hero") not in {None, "recent deaths"}
    ]
    if "chain_stun" in covers and stun_heroes:
        count = len(set(stun_heroes))
        why.append(
            {
                "text": f"{count} enemies have long disables"
                if count != 1
                else f"{stun_heroes[0]} has a long disable",
                "fact": ENTERED,
                "ref": "lineup",
            }
        )
    for tag in covers:
        if tag == "chain_stun":
            continue
        heroes = [note["hero"] for note in threat_notes if note.get("tag") == tag]
        entered = [
            note for note in threat_notes if note.get("tag") == tag and note.get("entered_item")
        ]
        if entered:
            why.append(
                {
                    "text": (f"{entered[0]['hero']} has {entered[0]['item']}, which you entered"),
                    "fact": ENTERED,
                    "ref": "entered_item",
                }
            )
        elif heroes:
            why.append(
                {
                    "text": f"{heroes[0]} brings {tag.replace('_', ' ')}",
                    "fact": ENTERED,
                    "ref": "lineup",
                }
            )
    if "chain_stun" in unmet and coverage.get("chain_stun", 0) < 1:
        why.append(
            {
                "text": "You have no dispel or immunity yet",
                "fact": OBSERVED,
                "ref": "inventory",
            }
        )
    if role:
        why.append(
            {
                "text": f"This fits position {role}",
                "fact": ENTERED if state.get("entered_role") else ASSUMED,
                "ref": "role",
            }
        )
    if plan.get("your_job_now"):
        why.append(
            {
                "text": str(plan["your_job_now"]),
                "fact": DERIVED,
                "ref": "blueprint.stub",
            }
        )
    guessed = [
        f"{slot} position {row['role']}"
        for slot, row in assigned.items()
        if row.get("kind") == ASSUMED
    ]
    if guessed:
        why.append(
            {
                "text": "Some roles are guesses and may be wrong",
                "fact": ASSUMED,
                "ref": "roles",
            }
        )
    if not entered_items:
        why.append(
            {
                "text": "No enemy items have been entered, so this uses heroes alone",
                "fact": ASSUMED,
                "ref": "enemy_items",
            }
        )
    if not why:
        why.append(
            {
                "text": "This is the best remaining fit for your hero and role",
                "fact": DERIVED,
                "ref": "fit",
            }
        )

    terms = chosen.get("terms") or {}
    if (terms.get("delay") or 0) >= 0.5:
        against.append(
            {
                "text": "It slows your next core item. If they stop fighting, finish that first",
                "fact": DERIVED,
                "ref": "timing",
            }
        )
    if runner and runner.get("key"):
        choose_if = "the other need matters more"
        if "accuracy" in (pack.item_tags.get(runner.get("name") or "") or []):
            choose_if = "evasion is the bigger problem"
        elif "save_ally" in (pack.item_tags.get(runner.get("name") or "") or []):
            choose_if = "your carry is dying first"
        alternatives.append({"item": runner.get("key"), "choose_if": choose_if})
        if chosen.get("score", 0) - runner.get("score", 0) < 0.05:
            against.append(
                {
                    "text": (f"{runner.get('display')} is close. Choose it if {choose_if}"),
                    "fact": DERIVED,
                    "ref": "close_call",
                }
            )
    return why[:7], against, alternatives


def _answers_defining(tags: list[str], threats: dict[str, float]) -> bool:
    for tag, value in threats.items():
        if tag not in DEFINING_THREATS or value <= 0:
            continue
        if any(answer in tags for answer in ANSWERS.get(tag, ())):
            return True
    return False


def _baseline_summary(
    stats: dict[str, Any] | None,
    state: dict[str, Any],
    owned: set[str],
    chosen: dict[str, Any],
    pack: PatchPack,
) -> dict[str, Any] | None:
    if not stats or not stats.get("phases"):
        return None
    phase = opendota_phase(state.get("clock_time"))
    usual = usual_finished(stats, phase, owned)
    chosen_key = chosen.get("key")
    adjusted = bool(usual and chosen_key and chosen_key != usual)
    usual_item = pack.item(usual) if usual else None
    return {
        "source": stats.get("source"),
        "page": stats.get("page"),
        "patch": stats.get("patch"),
        "origin": stats.get("origin"),
        "phase": phase,
        "hero": stats.get("hero"),
        "usual_item": usual,
        "usual_display": None
        if not isinstance(usual_item, dict)
        else usual_item.get("localized_name"),
        "adjusted": adjusted,
        "stale": bool(stats.get("stale")),
        "limits": list(stats.get("limits") or []),
    }


def _baseline_why(
    chosen: dict[str, Any],
    stats: dict[str, Any] | None,
    state: dict[str, Any],
    pack: PatchPack,
    owned: set[str],
) -> dict[str, Any] | None:
    if not stats or not stats.get("phases") or chosen.get("keep_gold"):
        return None
    phase = opendota_phase(state.get("clock_time"))
    usual = usual_finished(stats, phase, owned)
    hero = stats.get("hero") or "This hero"
    chosen_key = chosen.get("key")
    chosen_name = chosen.get("display") or chosen_key
    if usual and chosen_key == usual:
        return {
            "text": (
                f"{hero} usually buys {chosen_name} in the {phase} game. "
                "This pick follows that OpenDota hero baseline."
            ),
            "fact": DERIVED,
            "ref": "baseline",
        }
    if usual:
        usual_item = pack.item(usual)
        usual_name = usual_item["localized_name"] if isinstance(usual_item, dict) else usual
        return {
            "text": (
                f"Live adjustment: {hero} usually buys {usual_name} in the {phase} game. "
                f"{chosen_name} is preferred for this role, lineup, inventory or clock."
            ),
            "fact": DERIVED,
            "ref": "live_adjustment",
        }
    return {
        "text": (
            f"No remaining OpenDota {phase}-game baseline item for {hero}. "
            "This pick is a live adjustment."
        ),
        "fact": DERIVED,
        "ref": "live_adjustment",
    }


def _rec_id(state: dict[str, Any], chosen: dict[str, Any]) -> str:
    clock = state.get("clock_time")
    item = chosen.get("key") or "keep_gold"
    return f"rec-{clock if clock is not None else 'x'}-{item}"


def _unique(values: list[str]) -> list[str]:
    seen = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen


def enemy_item_buttons(hero_query: str | None, pack: PatchPack) -> list[dict[str, Any]]:
    """Six to eight decision-changing items for one enemy hero."""
    defaults = [
        "black_king_bar",
        "butterfly",
        "monkey_king_bar",
        "satanic",
        "skadi",
        "silver_edge",
        "manta",
        "nullifier",
    ]
    hero = pack.hero(hero_query) if hero_query else None
    extra: list[str] = []
    if isinstance(hero, dict):
        tags = pack.hero_tags.get(hero["name"]) or {}
        if "evasion" in tags:
            extra.append("butterfly")
        if "high_sustain" in tags:
            extra.extend(["satanic", "heart"])
        if "invisibility" in tags:
            extra.append("silver_edge")
        if "physical_burst" in tags:
            extra.append("daedalus")
        if "magic_burst" in tags:
            extra.extend(["sheepstick", "shivas_guard"])
        notes = load_hero_notes(str(hero.get("slug") or ""))
        if notes:
            extra.extend(_alias_item(str(key)) for key in (notes.get("core_items") or [])[:4])
    keys = []
    for key in extra + defaults:
        if key not in keys:
            keys.append(key)
    buttons = []
    for key in keys:
        item = pack.item(key)
        if isinstance(item, UnknownRecord):
            continue
        buttons.append({"item": item["key"], "display": item["localized_name"]})
        if len(buttons) >= 8:
            break
    return buttons
