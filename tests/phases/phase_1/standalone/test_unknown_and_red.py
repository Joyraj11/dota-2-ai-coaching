"""P1-A3 and P1-A4: missing is unknown; Red and invented fields never leak."""

import json

from capture_kit.fairplay import FairPlayFilter
from capture_kit.policy import load_policy
from pipeline_helpers import filtered
from synthetic import SECRETS, message

from core.pipeline import Pipeline
from core.state.models import initial_state
from core.state.reducer import reduce


def test_p1_a3_missing_fields_stay_unknown():
    payload = message()
    del payload["player"]["gold"]
    del payload["hero"]["health"]
    del payload["hero"]["alive"]
    payload.pop("items")
    state, _ = reduce(initial_state(), filtered(payload), 1.0)
    assert state.gold is None
    assert state.health is None
    assert state.hero_alive is None
    assert state.items is None
    dumped = json.dumps(state.to_dict())
    assert '"gold": 0' not in dumped
    assert state.gold != 0
    assert state.hero_alive is not False


def test_p1_a3_missing_ancient_health_is_unknown_not_zero():
    payload = message()
    # Radiant demo and one Radiant bot game never sent the Ancient.
    state, _ = reduce(initial_state(), filtered(payload), 1.0)
    assert state.ancient_health is None
    assert state.ancient_health_known is False
    assert "ancient_health" in state.unknowns


def test_p1_a4_red_and_invented_fields_leave_no_trace(tmp_path):
    payload = message()
    payload["map"]["roshan_state"] = "canary-roshan"
    payload["hero"]["enemy_secret"] = "canary-hero"
    payload["brand_new"] = {"leak": "canary-new"}
    payload["player"]["steamid"] = SECRETS[0]
    pipe = Pipeline(tmp_path, say=lambda _: None)
    filtered_result = pipe.accept_payload(payload)
    state = pipe.snapshot()
    blob = json.dumps(
        {
            "state": state,
            "events": [e.to_dict() for e in pipe.events],
            "filtered": filtered_result.data,
            "logs": pipe.logs(),
        }
    )
    pipe.close()
    for canary in ("canary-roshan", "canary-hero", "canary-new", SECRETS[0], "roshan_state"):
        assert canary not in blob
    recording = next((tmp_path).glob("*.jsonl.gz"))
    import gzip

    with gzip.open(recording, "rt") as handle:
        text = handle.read()
    fields = (tmp_path / recording.name.replace(".jsonl.gz", ".fields.json")).read_text()
    for canary in ("canary-roshan", "canary-hero", "canary-new", SECRETS[0]):
        assert canary not in text
        assert canary not in fields
    # Path and type may be listed; the value must not.
    assert "map.roshan_state" in fields


def test_filter_still_drops_red_before_the_reducer():
    payload = message()
    payload["map"]["roshan_state"] = "canary-value"
    result = FairPlayFilter(load_policy()).apply(payload)
    assert "roshan_state" not in result.data.get("map", {})
