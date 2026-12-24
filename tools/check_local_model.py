"""Ask the local model for one next-item pick. Needs Ollama and the model weights."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.items.advisor import ItemAdvisor  # noqa: E402
from core.items.local_model import OllamaClient  # noqa: E402
from core.knowledge.pack import load_pack  # noqa: E402
from core.stats.baseline import BaselineStore  # noqa: E402
from tests.scenarios.helpers import empty_items, lineup, roles  # noqa: E402


def earthshaker_state() -> dict:
    return {
        "schema": 2,
        "phase": "playing",
        "team": "radiant",
        "team_slot": 0,
        "hero_name": "npc_dota_hero_earthshaker",
        "gold": 2100,
        "gpm": 420,
        "clock_time": 15 * 60 + 28,
        "items": empty_items(
            "boots",
            "bottle",
            "blink",
            "soul_ring",
            "kaya",
            "magic_wand",
        ),
        "entered_role": 2,
        "entered_mode": "normal",
        "entered_heroes": lineup(
            radiant=(
                "npc_dota_hero_earthshaker",
                "npc_dota_hero_juggernaut",
                "npc_dota_hero_tidehunter",
                "npc_dota_hero_lion",
                "npc_dota_hero_crystal_maiden",
            ),
            dire=(
                "npc_dota_hero_drow_ranger",
                "npc_dota_hero_dazzle",
                "npc_dota_hero_axe",
                "npc_dota_hero_zuus",
                "npc_dota_hero_warlock",
            ),
        ),
        "entered_roles": roles(),
        "entered_items": [],
        "buyback_cost": 800,
        "buyback_cooldown": 0,
        "deaths": 1,
    }


def main() -> int:
    client = OllamaClient()
    status = client.status()
    print(json.dumps(status, indent=2))
    if not status.get("ready"):
        print("Local model is not installed. This check needs Ollama and the weights.")
        return 2
    pack = load_pack("7.42a")
    store = BaselineStore(ROOT / "data" / "opendota-cache", live=False)
    stats = store.for_hero("npc_dota_hero_earthshaker", pack)
    rec = ItemAdvisor(client).pick_blocking(earthshaker_state(), pack, stats)
    print(
        json.dumps(
            {k: rec.get(k) for k in ("headline", "item", "why", "source", "model")}, indent=2
        )
    )
    return 0 if rec.get("source") == "local_model" else 1


if __name__ == "__main__":
    raise SystemExit(main())
