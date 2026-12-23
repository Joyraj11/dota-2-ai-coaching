"""Own role comes from the Role choice, never from a hero guess."""

from core.dashboard import dashboard_payload
from core.items.engine import recommend
from core.items.roles import assign_roles
from core.state.models import initial_state
from core.state.reducer import reduce
from tests.scenarios.helpers import empty_items, lineup, state


def test_earthshaker_own_role_is_the_choice_not_a_support_guess(pack):
    assigned = assign_roles(
        {"radiant_1": "npc_dota_hero_earthshaker"},
        pack,
        own_slot="radiant_1",
        own_role=2,
    )
    assert assigned["radiant_1"]["role"] == 2
    assert assigned["radiant_1"]["kind"] == "entered"
    assert assigned["radiant_1"]["guess"] is False


def test_position_2_advice_does_not_say_position_5(pack):
    rec = recommend(
        state(
            hero_name="npc_dota_hero_earthshaker",
            entered_role=2,
            gold=1296,
            clock_time=366,
            items=empty_items("boots"),
        ),
        pack,
    )
    assert rec["role"] == 2
    assert rec["role_kind"] == "entered"
    why = " ".join(row["text"] for row in rec["why"])
    assert "position 5" not in why.lower()
    assert "guess" not in why.lower()
    assert rec["action"]["item"] not in {"glimmer_cape", "dust", "pavise"}


def test_save_clears_lineup_mode_and_role_unknowns(pack):
    current = initial_state()
    current.hero_name = "npc_dota_hero_earthshaker"
    current.team = "radiant"
    current.team_slot = 0
    current, _ = reduce(
        current,
        {
            "type": "entered",
            "role": 2,
            "mode": "normal",
            "heroes": lineup(
                radiant=(
                    "npc_dota_hero_earthshaker",
                    "npc_dota_hero_lina",
                    "npc_dota_hero_axe",
                    "npc_dota_hero_lion",
                    "npc_dota_hero_crystal_maiden",
                )
            ),
        },
        1.0,
    )
    assert current.entered_role == 2
    assert current.entered_mode == "normal"
    assert current.entered_heroes
    assert "role" not in current.unknowns
    assert "game_mode" not in current.unknowns
    assert "lineup" not in current.unknowns
    payload = dashboard_payload(current, pack)
    own = next(slot for slot in payload["confirm"]["slots"] if slot["slot"] == "radiant_1")
    assert own["role"] == 2
    assert own["role_guess"] is False
    assert payload["confirm"]["role"] == 2
    assert payload["recommendation"]["role"] == 2
    why = " ".join(row["text"] for row in payload["recommendation"]["why"])
    assert "position 5" not in why.lower()


def test_unsaved_lineup_is_flagged_on_the_dashboard(pack):
    payload = dashboard_payload(
        state(entered_heroes={}, entered_role=2, entered_mode=None),
        pack,
    )
    assert payload["lineup_saved"] is False
    assert payload["setup_needed"] is True
    saved = dashboard_payload(state(), pack)
    assert saved["lineup_saved"] is True
    assert saved["setup_needed"] is False
