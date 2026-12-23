"""Build a patch pack from OpenDota constants, then apply Valve's notes.

OpenDota still lists items that 7.42 removed. The builder drops those by name
from Valve's patch notes, not from the live item list, because Valve's own
item feed still returns them.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OPENDOTA = "https://api.opendota.com/api/constants"
VALVE_HEROES = "https://www.dota2.com/datafeed/herolist?language=english"
USER_AGENT = "dota-2-ai-coaching-pack-builder/0.3"

# Valve 7.42: "Item removed from the game". OpenDota keys in comments.
REMOVED_7_42 = {
    "javelin": "Javelin",
    "angels_demise": "Khanda",
    "helm_of_the_overlord": "Helm of the Overlord",
}
REMOVED_RECIPES_7_42 = {
    "recipe_helm_of_the_overlord",
    "recipe_angels_demise",
    "recipe_khanda",
}

# 7.42 recipe notes. Applied after the OpenDota dump so a stale dump cannot
# put Javelin back into Monkey King Bar or Butterfly.
RECIPE_FIXES_7_42: dict[str, dict[str, Any]] = {
    "monkey_king_bar": {
        "components": ["demon_edge", "blitz_knuckles", "quarterstaff"],
        "recipe_cost": 900,
        "cost": 5000,
    },
    "butterfly": {
        "components": ["eagle", "talisman_of_evasion", "quarterstaff"],
        "recipe_cost": 0,
        "cost": 5000,
    },
    "abyssal_blade": {
        "components": ["basher", "dragon_lance"],
        "recipe_cost": 1275,
        "cost": 6150,
    },
    "harpoon": {
        "components": ["echo_sabre", "dragon_lance"],
        "recipe_cost": 0,
        "cost": 4700,
    },
    "mask_of_madness": {
        "components": ["lifesteal", "quarterstaff"],
        "recipe_cost": 0,
        "cost": 1800,
    },
    "maelstrom": {
        "components": ["mithril_hammer", "gloves"],
        "recipe_cost": 900,
        "cost": 2950,
    },
    "bloodthorn": {
        "components": ["orchid", "oblivion_staff"],
        "recipe_cost": 1350,
        "cost": 6250,
    },
}

# Valve 7.42a: Eye of Skadi attributes 35 -> 32. Cost unchanged.
ITEM_NOTES_7_42A = {
    "skadi": {"notes": "All attributes +32 (7.42a)."},
}

ITEM_TAGS = {
    "black_king_bar": ["spell_immunity"],
    "manta": ["basic_dispel"],
    "guardian_greaves": ["basic_dispel", "save_ally"],
    "satanic": ["basic_dispel", "save_self"],
    "lotus_orb": ["basic_dispel", "save_ally"],
    "cyclone": ["basic_dispel", "save_self"],
    "wind_waker": ["basic_dispel", "save_self", "mobility"],
    "disperser": ["basic_dispel"],
    "nullifier": ["basic_dispel"],
    "monkey_king_bar": ["accuracy"],
    "bloodthorn": ["accuracy"],
    "silver_edge": ["break", "invisibility"],
    "spirit_vessel": ["heal_reduction"],
    "shivas_guard": ["heal_reduction", "armor"],
    "skadi": ["heal_reduction"],
    "eye_of_skadi": ["heal_reduction"],
    "orb_of_corrosion": ["heal_reduction"],
    "blade_mail": ["armor"],
    "assault": ["armor", "armor_reduction"],
    "crimson_guard": ["armor", "save_ally"],
    "vladmir": ["armor"],
    "buckler": ["armor"],
    "headdress": ["armor"],
    "pipe": ["magic_barrier"],
    "eternal_shroud": ["magic_barrier"],
    "hood_of_defiance": ["magic_barrier"],
    "glimmer_cape": ["magic_barrier", "save_ally"],
    "force_staff": ["save_ally", "mobility"],
    "hurricane_pike": ["save_ally", "mobility"],
    "pavise": ["save_ally"],
    "solar_crest": ["save_ally", "armor_reduction"],
    "sphere": ["save_self"],
    "aeon_disk": ["save_self"],
    "ghost": ["save_self"],
    "ethereal_blade": ["save_self"],
    "sheepstick": ["catch"],
    "abyssal_blade": ["catch"],
    "basher": ["catch"],
    "orchid": ["catch"],
    "rod_of_atos": ["catch"],
    "gungir": ["catch"],
    "diffusal_blade": ["catch"],
    "mage_slayer": ["magic_barrier"],
    "maelstrom": ["wave_clear"],
    "mjollnir": ["wave_clear"],
    "bfury": ["wave_clear"],
    "radiance": ["wave_clear"],
    "maelstorm": ["wave_clear"],
    "gem": ["detection"],
    "ward_sentry": ["detection"],
    "dust": ["detection"],
    "necronomicon": ["detection"],
    "blink": ["mobility"],
    "travel_boots": ["mobility"],
    "phase_boots": ["mobility"],
    "power_treads": ["mobility"],
    "force_boots": ["mobility"],
    "invis_sword": ["mobility"],
    "butterfly": ["evasion"],
    "talisman_of_evasion": ["evasion"],
    "heavens_halberd": ["accuracy"],
    "desolator": ["armor_reduction"],
    "desolator_2": ["armor_reduction"],
    "medallion_of_courage": ["armor_reduction"],
    "veil_of_discord": ["armor_reduction"],
}

ROLE_THREATS = {
    "Carry": [("physical_burst", 2)],
    "Nuker": [("magic_burst", 2)],
    "Disabler": [("chain_stun", 2)],
    "Durable": [("high_sustain", 1)],
    "Escape": [("elusive", 2)],
    "Support": [],
    "Pusher": [("summons", 1)],
    "Jungler": [],
    "Initiator": [("chain_stun", 1)],
}

# Hand tags for the default position-1 pool and a few heroes whose threat
# is not captured by roles alone. Strength is 0-3 for early, mid, late.
HAND_HERO_TAGS = {
    "sven": {"physical_burst": [1, 2, 3], "chain_stun": [2, 2, 2]},
    "spectre": {"physical_burst": [1, 2, 3], "elusive": [1, 2, 2]},
    "phantom_assassin": {"physical_burst": [1, 2, 3], "evasion": [0, 2, 3]},
    "slark": {"physical_burst": [1, 2, 2], "elusive": [2, 3, 3]},
    "juggernaut": {"physical_burst": [2, 2, 3], "spell_immunity": [2, 2, 2]},
    "phantom_lancer": {"illusions": [1, 2, 3], "elusive": [1, 2, 2]},
    "naga_siren": {"illusions": [1, 2, 3], "chain_stun": [1, 2, 2]},
    "chaos_knight": {"illusions": [1, 2, 3], "physical_burst": [1, 2, 3]},
    "terrorblade": {"illusions": [1, 2, 3], "physical_burst": [1, 2, 3]},
    "riki": {"invisibility": [2, 3, 3], "physical_burst": [1, 2, 2]},
    "bounty_hunter": {"invisibility": [2, 3, 3]},
    "clinkz": {"invisibility": [2, 2, 2], "physical_burst": [1, 2, 3]},
    "nyx_assassin": {"invisibility": [2, 2, 2], "magic_burst": [2, 2, 1]},
    "weaver": {"elusive": [2, 3, 3], "invisibility": [1, 2, 2]},
    "broodmother": {"summons": [2, 3, 3]},
    "lycan": {"summons": [2, 3, 2]},
    "beastmaster": {"summons": [2, 2, 2]},
    "furion": {"summons": [1, 2, 2]},
    "enchantress": {"summons": [2, 2, 1], "key_passive": [2, 2, 2]},
    "chen": {"summons": [2, 2, 1]},
    "lone_druid": {"summons": [2, 3, 3]},
    "meepo": {"summons": [1, 3, 3], "physical_burst": [1, 2, 3]},
    "arc_warden": {"summons": [1, 2, 3]},
    "visage": {"summons": [1, 2, 3]},
    "undying": {"summons": [2, 2, 1]},
    "warlock": {"summons": [1, 2, 3]},
    "invoker": {"magic_burst": [1, 3, 3], "chain_stun": [1, 2, 2]},
    "lina": {"magic_burst": [2, 3, 2]},
    "lion": {"magic_burst": [2, 2, 2], "chain_stun": [3, 3, 2]},
    "witch_doctor": {"magic_burst": [2, 2, 2], "high_sustain": [1, 2, 2]},
    "zuus": {"magic_burst": [2, 3, 3]},
    "skywrath_mage": {"magic_burst": [3, 2, 1]},
    "tinker": {"magic_burst": [1, 3, 3]},
    "storm_spirit": {"elusive": [1, 3, 2]},
    "queenofpain": {"magic_burst": [2, 3, 2]},
    "puck": {"elusive": [2, 3, 3]},
    "void_spirit": {"elusive": [2, 3, 2]},
    "ember_spirit": {"elusive": [2, 3, 3]},
    "earthshaker": {"chain_stun": [2, 3, 3], "magic_burst": [2, 2, 2]},
    "tidehunter": {"chain_stun": [1, 3, 3]},
    "magnataur": {"chain_stun": [1, 3, 3], "pierces_immunity": [1, 2, 3]},
    "enigma": {"summons": [1, 2, 3]},
    "faceless_void": {"chain_stun": [1, 2, 3], "pierces_immunity": [1, 2, 3]},
    "axe": {"chain_stun": [2, 2, 2], "pierces_immunity": [2, 2, 2], "key_passive": [2, 2, 2]},
    "legion_commander": {"pierces_immunity": [2, 3, 3], "physical_burst": [1, 2, 3]},
    "bane": {"chain_stun": [3, 3, 2], "pierces_immunity": [2, 3, 3]},
    "batrider": {"pierces_immunity": [2, 3, 3], "catch": [2, 3, 3]},
    "primal_beast": {"pierces_immunity": [1, 2, 2], "chain_stun": [2, 2, 2]},
    "pudge": {"high_sustain": [2, 2, 2]},
    "shadow_demon": {"save_ally": [2, 2, 2], "illusions": [1, 2, 2]},
    "oracle": {"save_ally": [2, 3, 3]},
    "dazzle": {"save_ally": [2, 3, 3], "high_sustain": [2, 2, 2]},
    "abaddon": {"save_ally": [2, 2, 2], "high_sustain": [2, 2, 2]},
    "omniknight": {"save_ally": [2, 3, 3], "spell_immunity": [1, 2, 2]},
    "winter_wyvern": {"save_ally": [2, 2, 2]},
    "huskar": {"high_sustain": [2, 3, 2], "magic_burst": [2, 2, 1]},
    "alchemist": {"high_sustain": [1, 2, 3], "physical_burst": [1, 2, 3]},
    "skeleton_king": {"high_sustain": [1, 2, 3]},
    "life_stealer": {"high_sustain": [2, 2, 3], "spell_immunity": [2, 2, 2]},
    "morphling": {"elusive": [1, 2, 3], "physical_burst": [1, 2, 3]},
    "antimage": {"elusive": [1, 2, 3], "physical_burst": [1, 2, 3]},
    "mirana": {"elusive": [2, 2, 2], "invisibility": [0, 1, 2]},
    "windrunner": {"elusive": [2, 2, 2], "evasion": [1, 2, 2]},
    "brewmaster": {"evasion": [1, 2, 2], "chain_stun": [1, 2, 2]},
    "troll_warlord": {"physical_burst": [1, 2, 3], "key_passive": [1, 2, 2]},
    "ursa": {"physical_burst": [2, 3, 3], "key_passive": [2, 3, 3]},
    "sniper": {"physical_burst": [1, 2, 3]},
    "drow_ranger": {"physical_burst": [1, 2, 3]},
    "nevermore": {"physical_burst": [2, 3, 3]},
    "templar_assassin": {"physical_burst": [2, 3, 2], "key_passive": [2, 2, 2]},
    "obsidian_destroyer": {"magic_burst": [1, 2, 3], "pierces_immunity": [1, 2, 2]},
    "necrolyte": {"magic_burst": [1, 2, 2]},
    "bristleback": {"high_sustain": [2, 3, 3], "key_passive": [2, 3, 3]},
    "dragon_knight": {"high_sustain": [1, 2, 2], "physical_burst": [1, 2, 2]},
    "centaur": {"high_sustain": [2, 2, 2], "chain_stun": [2, 2, 2]},
    "abyssal_underlord": {"high_sustain": [1, 2, 2]},
    "shredder": {"elusive": [1, 2, 2]},
    "phoenix": {"high_sustain": [1, 2, 2], "save_ally": [1, 2, 2]},
    "wisp": {"save_ally": [2, 3, 3]},
    "keeper_of_the_light": {"save_ally": [1, 2, 2]},
    "vengefulspirit": {"save_ally": [1, 2, 2], "chain_stun": [2, 2, 2]},
    "shadow_shaman": {"summons": [1, 2, 2]},
    "crystal_maiden": {"chain_stun": [2, 2, 1], "magic_burst": [2, 2, 1]},
    "jakiro": {"magic_burst": [2, 2, 2]},
    "lich": {"magic_burst": [2, 2, 2]},
    "ancient_apparition": {"magic_burst": [1, 2, 3], "heal_reduction": [2, 2, 2]},
    "silencer": {"magic_burst": [1, 2, 2]},
    "death_prophet": {"magic_burst": [1, 2, 3], "summons": [1, 2, 2]},
    "pugna": {"magic_burst": [2, 2, 2], "high_sustain": [1, 2, 2]},
    "leshrac": {"magic_burst": [2, 3, 2]},
    "viper": {"magic_burst": [2, 2, 1], "heal_reduction": [2, 2, 1]},
    "venomancer": {"summons": [1, 2, 2], "magic_burst": [2, 2, 1]},
    "nature_prophet": {"summons": [1, 2, 2]},
    "rattletrap": {"chain_stun": [2, 2, 2]},
    "pangolier": {"elusive": [2, 3, 2], "chain_stun": [1, 2, 2]},
    "mars": {"chain_stun": [2, 2, 2]},
    "snapfire": {"magic_burst": [2, 2, 2], "chain_stun": [1, 2, 2]},
    "hoodwink": {"elusive": [2, 2, 2], "chain_stun": [1, 2, 2]},
    "dawnbreaker": {"physical_burst": [1, 2, 2], "save_ally": [1, 2, 2]},
    "marci": {"physical_burst": [2, 2, 2], "save_ally": [1, 2, 2]},
    "muerta": {"physical_burst": [1, 2, 3], "magic_burst": [1, 2, 2]},
    "kez": {"physical_burst": [2, 2, 3], "elusive": [1, 2, 2]},
    "ringmaster": {"save_ally": [1, 2, 2], "chain_stun": [1, 2, 2]},
    "bex": {"physical_burst": [1, 2, 2]},
}

SKIP_ITEM_PREFIXES = ("item_recipe_",)
NEUTRAL_HINTS = ("enhancement_",)


def fetch_json(url: str) -> Any:
    if not url.startswith("https://"):
        raise SystemExit(f"refusing non-https URL: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def slug_from_hero(name: str) -> str:
    return name.removeprefix("npc_dota_hero_")


def item_key(name: str) -> str:
    return name.removeprefix("item_")


def clean_components(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(part) for part in raw if part]


def build_heroes(od_heroes: dict[str, Any], valve: dict[str, Any]) -> dict[str, Any]:
    valve_heroes = valve["result"]["data"]["heroes"]
    by_name = {row["name"]: row for row in valve_heroes}
    heroes: dict[str, Any] = {}
    for row in od_heroes.values():
        name = row["name"]
        valve_row = by_name.get(name, {})
        heroes[name] = {
            "id": row["id"],
            "name": name,
            "slug": slug_from_hero(name),
            "localized_name": valve_row.get("name_english_loc")
            or valve_row.get("name_loc")
            or row.get("localized_name")
            or slug_from_hero(name),
            "primary_attr": row.get("primary_attr"),
            "attack_type": row.get("attack_type"),
            "roles": list(row.get("roles") or []),
            "patch_checked": "7.42a",
        }
    missing = sorted(set(by_name) - set(heroes))
    if missing:
        raise SystemExit(f"Valve heroes missing from OpenDota: {missing}")
    return heroes


def recipe_cost_for(key: str, items: dict[str, Any]) -> int:
    recipe = items.get(f"recipe_{key}")
    if isinstance(recipe, dict) and isinstance(recipe.get("cost"), int):
        return int(recipe["cost"])
    return 0


def build_items(od_items: dict[str, Any], patch: str) -> dict[str, Any]:
    removed = set(REMOVED_7_42) | REMOVED_RECIPES_7_42 if patch.startswith("7.42") else set()
    items: dict[str, Any] = {}
    for key, row in od_items.items():
        if key in removed or f"recipe_{key}" in removed:
            continue
        if key.startswith("recipe_"):
            built = key.removeprefix("recipe_")
            if built in removed or key in removed:
                continue
        gsi_name = f"item_{key}"
        components = clean_components(row.get("components"))
        cost = row.get("cost")
        recipe_cost = recipe_cost_for(key, od_items) if row.get("created") else 0
        shop = bool(row.get("dname")) and isinstance(cost, int) and cost > 0
        record = {
            "id": row.get("id"),
            "key": key,
            "name": gsi_name,
            "localized_name": row.get("dname") or key.replace("_", " ").title(),
            "cost": cost if isinstance(cost, int) else None,
            "components": components,
            "recipe_cost": recipe_cost,
            "created": bool(row.get("created")),
            "shop": shop,
            "neutral": key.startswith(NEUTRAL_HINTS) or (cost == 0 and not row.get("created")),
            "tags": list(ITEM_TAGS.get(key, [])),
            "patch_checked": patch,
        }
        items[gsi_name] = record
        items[key] = record
    if patch.startswith("7.42"):
        for key, fix in RECIPE_FIXES_7_42.items():
            record = items.get(key)
            if record is None:
                raise SystemExit(f"recipe fix for missing item {key}")
            record["components"] = list(fix["components"])
            record["recipe_cost"] = int(fix["recipe_cost"])
            record["cost"] = int(fix["cost"])
            record["created"] = True
            record["shop"] = True
        for key, extra in ITEM_NOTES_7_42A.items():
            if key in items:
                items[key].update(extra)
        # Reconcile a shop total that Valve still lists when components plus
        # the dumped recipe miss by a small amount. Eternal Shroud is 3900 in
        # Valve item data and 3800 from OpenDota parts.
        for record in {id(v): v for v in items.values()}.values():
            if not record.get("created") or not record.get("shop"):
                continue
            parts = 0
            missing = False
            for part in record["components"]:
                component = items.get(part) or items.get(f"item_{part}")
                if component is None or not isinstance(component.get("cost"), int):
                    missing = True
                    break
                parts += int(component["cost"])
            if missing or not isinstance(record.get("cost"), int):
                continue
            total = parts + int(record.get("recipe_cost") or 0)
            if total != record["cost"] and record["cost"] > parts:
                record["recipe_cost"] = record["cost"] - parts
                record["recipe_cost_reconciled"] = True
    return items


def build_abilities(abilities: dict[str, Any], hero_abilities: dict[str, Any]) -> dict[str, Any]:
    packed: dict[str, Any] = {}
    for hero, block in hero_abilities.items():
        names = list(block.get("abilities") or [])
        for talent in block.get("talents") or []:
            if isinstance(talent, dict) and talent.get("name"):
                names.append(talent["name"])
        for name in names:
            if not name or name == "generic_hidden":
                continue
            info = abilities.get(name) or {}
            packed[name] = {
                "name": name,
                "hero": hero,
                "localized_name": info.get("dname") or name.replace("_", " ").title(),
                "patch_checked": "7.42a",
            }
    # Seasonal and Dota Plus actions appear in GSI. Keep them resolvable.
    for name, info in abilities.items():
        if name.startswith(("plus_", "seasonal_")) and name not in packed:
            packed[name] = {
                "name": name,
                "hero": None,
                "localized_name": info.get("dname") or name.replace("_", " ").title(),
                "patch_checked": "7.42a",
            }
    return packed


def threat_entry(strengths: list[int]) -> dict[str, int]:
    early, mid, late = (strengths + [0, 0, 0])[:3]
    return {"early": int(early), "mid": int(mid), "late": int(late)}


def build_hero_tags(heroes: dict[str, Any]) -> dict[str, Any]:
    tags: dict[str, Any] = {}
    for name, hero in heroes.items():
        slug = hero["slug"]
        found: dict[str, list[int]] = {}
        for role in hero.get("roles") or []:
            for tag, strength in ROLE_THREATS.get(role, []):
                found.setdefault(tag, [strength, strength, strength])
        for tag, strengths in HAND_HERO_TAGS.get(slug, {}).items():
            found[tag] = list(strengths)
        tags[name] = {tag: threat_entry(value) for tag, value in sorted(found.items())}
    return tags


def timings_for(patch: str) -> dict[str, Any]:
    tormentor = 15 * 60 if patch.startswith("7.42") else 20 * 60
    return {
        "patch": patch,
        "day_night_period": 300,
        "bounty_first": 0,
        "bounty_interval": 240,
        "water_runes": [120, 240],
        "power_first": 360,
        "power_interval": 120,
        "wisdom_interval": 420,
        "lotus_interval": 180,
        "tormentor_first": tormentor,
        "tormentor_respawn": 600,
        "glyph_charges": 2 if patch.startswith("7.42") else 1,
        "glyph_replenish": 360,
        "glyph_between": 7,
        "roshan_respawn_min": 480,
        "roshan_respawn_max": 660,
        "roshan_shorten_per_kill": 60 if patch.startswith("7.42") else 0,
        "roshan_respawn_floor": 300,
        "neutral_tiers": (
            [0, 900, 1800, 3000] if patch.startswith("7.42") else [0, 900, 1800, 2700, 3600]
        ),
        "patch_checked": patch,
    }


def unique_records(mapping: dict[str, Any], key: str) -> list[dict[str, Any]]:
    seen: dict[Any, dict[str, Any]] = {}
    for record in mapping.values():
        seen[record[key]] = record
    return list(seen.values())


def write_pack(folder: Path, pack: dict[str, Any]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "pack.json").write_text(json.dumps(pack, indent=2, sort_keys=True) + "\n", "utf-8")


def build_pack(patch: str, sources: dict[str, Any] | None = None) -> dict[str, Any]:
    sources = sources or {}
    od_heroes = sources.get("heroes") or fetch_json(f"{OPENDOTA}/heroes")
    od_items = sources.get("items") or fetch_json(f"{OPENDOTA}/items")
    abilities = sources.get("abilities") or fetch_json(f"{OPENDOTA}/abilities")
    hero_abilities = sources.get("hero_abilities") or fetch_json(f"{OPENDOTA}/hero_abilities")
    valve = sources.get("valve_heroes") or fetch_json(VALVE_HEROES)
    heroes = build_heroes(od_heroes, valve)
    items = build_items(od_items, patch)
    packed_abilities = build_abilities(abilities, hero_abilities)
    return {
        "schema": 1,
        "patch": patch,
        "data_date": date.today().isoformat(),
        "sources": {
            "opendota_constants": OPENDOTA,
            "valve_heroes": VALVE_HEROES,
            "valve_notes": [
                "https://www.dota2.com/patches/7.42",
                "https://www.dota2.com/patches/7.42a",
            ],
        },
        "removed_items": sorted(REMOVED_7_42) if patch.startswith("7.42") else [],
        "heroes": heroes,
        "items": {record["name"]: record for record in unique_records(items, "name")},
        "abilities": packed_abilities,
        "hero_tags": build_hero_tags(heroes),
        "item_tags": {
            record["name"]: record["tags"]
            for record in unique_records(items, "name")
            if record["tags"]
        },
        "timings": timings_for(patch),
    }


def older_pack_from(current: dict[str, Any], od_items: dict[str, Any]) -> dict[str, Any]:
    """A 7.41 pack that still has the items 7.42 removed, with the old recipes."""
    pack = json.loads(json.dumps(current))
    pack["patch"] = "7.41"
    pack["removed_items"] = []
    pack["timings"] = timings_for("7.41")
    items = pack["items"]
    for key, title in REMOVED_7_42.items():
        row = od_items[key]
        record = {
            "id": row.get("id"),
            "key": key,
            "name": f"item_{key}",
            "localized_name": row.get("dname") or title,
            "cost": row.get("cost"),
            "components": clean_components(row.get("components")),
            "recipe_cost": recipe_cost_for(key, od_items),
            "created": bool(row.get("created")),
            "shop": True,
            "neutral": False,
            "tags": [],
            "patch_checked": "7.41",
        }
        items[record["name"]] = record
    # Old recipes that still needed Javelin.
    if "item_monkey_king_bar" in items:
        items["item_monkey_king_bar"]["components"] = [
            "demon_edge",
            "javelin",
            "blitz_knuckles",
        ]
        items["item_monkey_king_bar"]["recipe_cost"] = 900
        items["item_monkey_king_bar"]["cost"] = 5000
        items["item_monkey_king_bar"]["patch_checked"] = "7.41"
    if "item_butterfly" in items:
        items["item_butterfly"]["components"] = [
            "eagle",
            "talisman_of_evasion",
            "quarterstaff",
        ]
        items["item_butterfly"]["patch_checked"] = "7.41"
    if "item_maelstrom" in items:
        items["item_maelstrom"]["components"] = ["mithril_hammer", "javelin"]
        items["item_maelstrom"]["recipe_cost"] = 0
        items["item_maelstrom"]["cost"] = 2700
        items["item_maelstrom"]["patch_checked"] = "7.41"
    pack["items"] = items
    pack["item_tags"] = {
        name: record["tags"] for name, record in items.items() if record.get("tags")
    }
    return pack


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Dota 2 patch packs")
    parser.add_argument("--patch", default="7.42a")
    parser.add_argument("--from-dir", type=Path, default=None)
    args = parser.parse_args()
    sources = None
    if args.from_dir:
        sources = {
            "heroes": json.loads((args.from_dir / "heroes.json").read_text("utf-8")),
            "items": json.loads((args.from_dir / "items.json").read_text("utf-8")),
            "abilities": json.loads((args.from_dir / "abilities.json").read_text("utf-8")),
            "hero_abilities": json.loads(
                (args.from_dir / "hero_abilities.json").read_text("utf-8")
            ),
            "valve_heroes": json.loads((args.from_dir / "herolist.json").read_text("utf-8")),
        }
    pack = build_pack(args.patch, sources)
    write_pack(ROOT / "packs" / "patch" / args.patch, pack)
    if args.patch.startswith("7.42"):
        od_items = (sources or {}).get("items") or fetch_json(f"{OPENDOTA}/items")
        write_pack(ROOT / "packs" / "patch" / "7.41", older_pack_from(pack, od_items))
    print(f"wrote packs for {args.patch}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
