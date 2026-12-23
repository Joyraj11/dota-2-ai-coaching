"""Nothing Red, unknown or private may get past the filter."""

import json
from pathlib import Path

import pytest
import yaml
from capture_kit.fairplay import HIDDEN, FairPlayFilter
from capture_kit.policy import DEFAULT_POLICY, RED, PolicyError, load_policy
from synthetic import PLAYER_NAME, SECRETS, STEAM_ID, buildings, marker, message, spectator_message

POLICY = load_policy()


def apply(payload, minimap=False):
    payload.pop("auth", None)
    return FairPlayFilter(POLICY, investigate_minimap=minimap).apply(payload)


def everything(result):
    return json.dumps([result.data, sorted(result.fields), sorted(result.refused)])


def test_own_state_is_kept():
    data = apply(message(gold=1234)).data
    assert data["player"]["gold"] == 1234
    assert data["hero"]["name"] == "npc_dota_hero_sven"
    assert data["map"]["clock_time"] == 60
    assert data["items"]["teleport0"]["name"] == "item_tpscroll"
    assert data["buildings"]["radiant"]["dota_goodguys_tower1_top"]["health"] == 1800


def test_missing_and_null_fields_stay_missing():
    payload = message()
    del payload["player"]["gold"]
    payload["hero"]["health"] = None
    data = apply(payload).data
    assert "gold" not in data["player"]
    assert "health" not in data["hero"]


@pytest.mark.parametrize("payload", [message(match_id=SECRETS[3]), spectator_message()])
def test_no_identity_in_output(payload):
    output = everything(apply(payload, minimap=True))
    assert not [secret for secret in SECRETS if secret in output]


def test_unknown_field_leaves_only_path_and_type():
    payload = message()
    payload["hero"]["enemy_secret"] = "canary-value"
    payload["brand_new"] = {"thing3": [{"deep": 987654}]}
    result = apply(payload)
    assert ("hero.enemy_secret", "string") in result.fields
    assert ("brand_new.thing#[].deep", "integer") in result.fields
    assert "canary-value" not in everything(result)
    assert "987654" not in everything(result)
    assert "enemy_secret" not in result.data["hero"]


def test_red_fields_leave_only_path_and_type():
    payload = message()
    payload["map"]["roshan_state"] = "canary-value"
    payload["buildings"]["dire"] = buildings("dire")
    result = apply(payload)
    assert ("map.roshan_state", "string") in result.fields
    assert ("buildings.{enemy}.dota_badguys_tower#_top.health", "integer") in result.fields
    assert "canary-value" not in everything(result)
    assert set(result.data["buildings"]) == {"radiant"}


def test_roshan_and_aegis_events_do_not_store_which_player_it_was():
    payload = message()
    payload["events"] = [
        {"game_time": 613, "event_type": "roshan_killed", "killed_by_team": "radiant",
         "killer_player_id": 7},
        {"game_time": 613, "event_type": "aegis_picked_up", "player_id": 7, "snatched": False},
    ]  # fmt: skip
    result = apply(payload)
    assert result.data["events"] == [
        {"game_time": 613, "event_type": "roshan_killed", "killed_by_team": "radiant"},
        {"game_time": 613, "event_type": "aegis_picked_up", "snatched": False},
    ]
    for path in ("events[roshan_killed].killer_player_id", "events[aegis_picked_up].player_id"):
        assert (path, "integer") in result.fields
        assert POLICY.classify(path)[0] == RED


def test_buildings_are_dropped_when_own_team_is_unknown():
    payload = message()
    del payload["player"]["team_name"]
    assert "buildings" not in apply(payload).data


@pytest.mark.parametrize(
    "key", [PLAYER_NAME, STEAM_ID, "id_76561198012345678", "a.b", "x" * 80, "", "Ünïcode"]
)
def test_keys_that_could_identify_someone_are_hidden(key):
    payload = message()
    payload["player"]["damage_by"] = {key: 5}
    payload["buildings"]["radiant"][key] = {"health": 1}
    result = apply(payload)
    assert (f"player.damage_by.{HIDDEN}", "integer") in result.fields
    assert key not in result.data["buildings"]["radiant"]
    assert not key or key not in json.dumps([path for path, _ in result.fields])


def test_single_word_name_used_as_a_key_is_hidden():
    payload = message()
    payload["player"]["name"] = "Joyraj"
    payload["player"]["damage_by"] = {"joyraj": 5}
    assert "joyraj" not in everything(apply(payload)).lower()


@pytest.mark.parametrize(
    ("block", "key", "value"),
    [
        ("player", "gold", 76561198012345678),
        ("player", "gold", "600"),
        ("player", "gold", True),
        ("player", "team_name", PLAYER_NAME),
        ("hero", "name", PLAYER_NAME),
        ("hero", "level", 5.5),
        ("map", "game_state", "Joy"),
    ],
)
def test_allowed_field_with_unexpected_value_is_refused(block, key, value):
    payload = message()
    payload[block][key] = value
    result = apply(payload)
    assert key not in result.data[block]
    assert f"{block}.{key}" in result.refused


def test_events_use_only_words_from_the_policy():
    payload = message()
    payload["events"] = [
        {"game_time": 900, "event_type": "roshan_killed", "killed_by_team": "dire",
         "killer_player_id": 7},
        {"game_time": 901, "event_type": "enemy_did_something", "player_id": 8},
        {"game_time": 902, "event_type": "chat_message", "message": "canary-value"},
        {"game_time": 903, "event_type": "generic_event",
         "data": json.dumps({"type": "CHAT_MESSAGE_GLYPH_USED", "value": 3})},
        {"game_time": 904, "event_type": "generic_event",
         "data": json.dumps({"type": "CHAT_MESSAGE_NEVER_HEARD_OF"})},
        {"game_time": 905, "event_type": "generic_event", "data": "{broken"},
        "canary-value",
    ]  # fmt: skip
    result = apply(payload)
    assert result.data["events"] == [
        {"game_time": 900, "event_type": "roshan_killed", "killed_by_team": "dire"}
    ]
    paths = {path for path, _ in result.fields}
    assert "events[unlisted].event_type" in paths
    assert "events[generic_event:CHAT_MESSAGE_GLYPH_USED].data" in paths
    assert "events[generic_event].data" in paths
    for word in ("canary", "enemy_did_something", "NEVER_HEARD_OF"):
        assert word not in everything(result)


def test_minimap_values_need_the_investigation_switch():
    payload = message()
    payload["minimap"] = {"o0": marker("axe", 3, "minimap_enemyicon")}
    normal, investigating = apply(dict(payload)), apply(dict(payload), minimap=True)
    assert "minimap" not in normal.data
    assert ("minimap.o#.unitname", "string") in normal.fields
    assert investigating.data["minimap"]["o0"]["unitname"] == "npc_dota_hero_axe"
    assert "name" not in investigating.data["minimap"]["o0"]


def test_investigation_switch_opens_nothing_else():
    payload = message()
    payload["draft"] = {"team3": {"pick0_class": "axe"}}
    result = apply(payload, minimap=True)
    assert "draft" not in result.data
    assert ("draft.team#.pick#_class", "string") in result.fields


def test_spectating_is_recognised_and_stores_no_player():
    result = apply(spectator_message())
    assert result.spectating
    assert "player" not in result.data
    assert ("player.team#.player#.gold", "integer") in result.fields


def test_very_deep_message_is_handled():
    deep = {}
    for _ in range(500):
        deep = {"a": deep}
    assert apply(message() | {"deep": deep}).data["player"]["gold"] == 600


def test_strictest_tier_wins(tmp_path):
    document = yaml.safe_load(DEFAULT_POLICY.read_text("utf-8"))
    document["fields"]["red"].append("player.gold")
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    result = FairPlayFilter(load_policy(path)).apply(message())
    assert "gold" not in result.data["player"]


@pytest.mark.parametrize("entry", [{"hero.**": "int"}, {"hero": {"name": "anything"}}])
def test_policy_refuses_loose_green_entries(tmp_path, entry):
    document = yaml.safe_load(DEFAULT_POLICY.read_text("utf-8"))
    document["fields"]["green"].update(entry)
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(PolicyError):
        load_policy(path)


def test_policy_is_marked_provisional_and_amber_features_are_off():
    document = yaml.safe_load(Path(DEFAULT_POLICY).read_text("utf-8"))
    assert document["status"] == "provisional"
    assert not any(document["features"]["amber"].values())
