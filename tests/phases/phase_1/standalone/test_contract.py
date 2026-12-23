"""The MatchState contract keeps unknown as null, never as zero."""

import json
from pathlib import Path

from pipeline_helpers import filtered
from synthetic import message

from core.state.models import MATCH_STATE_SCHEMA, initial_state
from core.state.reducer import reduce

CONTRACT = Path(__file__).resolve().parents[3] / "contracts" / "match_state.v1.json"


def test_saved_example_has_schema_2():
    example = json.loads(CONTRACT.read_text("utf-8"))
    assert example["schema"] == MATCH_STATE_SCHEMA
    assert example["ancient_health"] is None
    assert example["gold"] == 600
    assert example["entered_roles"] == {}


def test_live_state_matches_the_contract_shape():
    state, _ = reduce(initial_state(), filtered(message()), 1.0)
    produced = state.to_dict()
    example = json.loads(CONTRACT.read_text("utf-8"))
    for key in example:
        assert key in produced
    assert produced["schema"] == 2
    assert produced["gold"] == 600
    assert produced["hero_name"] == "npc_dota_hero_sven"
    assert produced["entered_roles"] == {}
