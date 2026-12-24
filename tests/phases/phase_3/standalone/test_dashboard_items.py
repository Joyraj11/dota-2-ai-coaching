"""Dashboard shows readable slots, role guesses, recommendation and enemy items."""

from core.dashboard import dashboard_payload
from tests.scenarios.helpers import state


def test_readable_slot_names_and_recommendation(pack):
    data = state()
    data["entered_roles"] = {"radiant_1": 1}
    payload = dashboard_payload(data, pack)
    labels = [row["slot_label"] for row in payload["state"]["items_resolved"]]
    assert labels
    assert all(not label.startswith("slot") for label in labels)
    assert any(label.startswith("Inventory") for label in labels)
    rec = payload["recommendation"]
    assert rec["headline"]
    assert rec["why"]
    assert rec["strength"] in {"strong", "moderate", "close call"}
    # Side and lineup are known, so the real blueprint replaces the role default (v3.1 Sprint 3).
    assert payload["blueprint"]["stub"] is False
    assert payload["blueprint"]["schema"] == 2
    slots = payload["confirm"]["slots"]
    assert all(slot.get("role") in {1, 2, 3, 4, 5} for slot in slots)
    guessed = [slot for slot in slots if slot.get("role_guess")]
    entered = [slot for slot in slots if slot.get("role_kind") == "entered"]
    assert entered
    assert guessed
    enemies = payload["enemy_items"]["enemies"]
    assert enemies
    assert 6 <= len(enemies[0]["buttons"]) <= 8
    assert "No enemy items entered" in payload["enemy_items"]["unknowns"]


def test_entered_enemy_item_is_marked(pack):
    data = state(
        entered_items=[{"hero": "npc_dota_hero_juggernaut", "item": "butterfly", "kind": "entered"}]
    )
    payload = dashboard_payload(data, pack)
    entered = payload["enemy_items"]["enemies"][0]["entered"]
    assert entered
    assert entered[0]["kind"] == "entered"
    assert payload["enemy_items"]["unknowns"] == []
