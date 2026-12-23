"""Own-hero changes, through the real filter and recorder. Values are made up."""

import copy

import pytest
from capture_kit.changes import hero_changes, source_status
from capture_kit.fairplay import FairPlayFilter
from capture_kit.policy import load_policy
from capture_kit.recorder import MatchRecorder
from capture_kit.recordings import load_recording
from capture_kit.report import build_report
from synthetic import SECRETS, message, record_game, spectator_message

FURY, WARD = "juggernaut_blade_fury", "juggernaut_healing_ward"


class Demo:
    """A Juggernaut hero demo, one message a second. Changes stay until changed again."""

    def __init__(self):
        first = message(0, hero="juggernaut", gold=600)
        first["hero"] |= {"level": 1, "health": 620, "max_health": 620, "buyback_cost": 250}
        first["abilities"] = {
            f"ability{i}": {"name": name, "level": 0, "can_cast": False, "cooldown": 0}
            for i, name in enumerate((FURY, WARD))
        }
        self.messages = [first]

    def then(self, *, wait=1, hero=None, player=None, levels=None, map=None):
        for _ in range(wait):
            payload = copy.deepcopy(self.messages[-1])
            payload["map"]["clock_time"] += 1
            payload["map"]["game_time"] += 1
            if payload["hero"]["respawn_seconds"]:
                payload["hero"]["respawn_seconds"] -= 1
            self.messages.append(payload)
        payload["hero"] |= hero or {}
        payload["player"] |= player or {}
        payload["map"] |= map or {}
        for ability in payload["abilities"].values():
            ability["level"] = (levels or {}).get(ability["name"], ability["level"])
        return self

    def die(self, seconds, cost=250, **more):
        hero = {"health": 0, "alive": False, "respawn_seconds": seconds, "buyback_cost": cost}
        return self.then(hero=hero, **more)

    def back(self, **more):
        hero = {"health": 620, "alive": True, "respawn_seconds": 0} | more.pop("hero", {})
        return self.then(hero=hero, **more)


@pytest.fixture
def listed(tmp_path, clock):
    def run(messages):
        recording = load_recording(record_game(tmp_path, clock, messages, kind="demo"))
        return [change.line().strip() for change in hero_changes(recording.own())]

    return run


def full_demo():
    demo = Demo().then(hero={"level": 2}).then(levels={FURY: 1})
    demo.then(hero={"health": 500}).then(hero={"health": 380}).then(wait=5)
    demo.die(12, player={"deaths": 3}).then(wait=11).back()
    demo.then(player={"gold": 900}).die(12)
    return demo.back(player={"gold": 650}, hero={"buyback_cooldown": 480}).then(wait=2)


EXPECTED = [
    "0:00  playing juggernaut, level 1",
    "0:01  hero level 1 -> 2",
    f"0:02  ability {FURY}: level 0 -> 1",
    "0:04  lost 240 health, 380 of 620 left",
    "0:10  K/D/A 1/2/3 -> 1/3/3",
    "0:10  lost 380 health, 0 of 620 left",
    "0:10  died, respawn in 12 s",
    "0:22  respawned",
    "0:24  lost 620 health, 0 of 620 left",
    "0:24  died, respawn in 12 s",
    "0:25  bought back, gold 900 -> 650, next buyback in 480 s",
    "0:25  alive again after the buyback",
]


def test_everything_the_player_did_is_listed(listed):
    assert listed(full_demo().messages) == EXPECTED


def test_live_window_shows_the_same_lines(tmp_path, clock):
    said = []
    recorder = MatchRecorder(tmp_path, {"kind": "demo", "role": None}, say=said.append)
    fairplay = FairPlayFilter(load_policy())
    for payload in full_demo().messages:
        recorder.add(fairplay.apply(payload), "0")
        clock.now += 1
    recorder.close()
    assert [line.strip() for line in said if "Recording" not in line] == EXPECTED
    assert not [secret for secret in SECRETS if secret in "".join(said)]


def test_health_loss_that_is_still_going_on_is_shown_at_the_end(listed):
    assert listed(Demo().then(hero={"health": 600}).messages)[-1] == (
        "0:01  lost 20 health, 600 of 620 left"
    )


def test_lower_maximum_and_healing_are_not_lost_health(listed):
    demo = Demo().then(hero={"health": 500, "max_health": 500}).then(wait=5)
    demo.then(hero={"health": 700, "max_health": 700}).then(wait=5)
    assert len(listed(demo.messages)) == 1


def test_buyback_is_seen_by_its_price_when_there_is_no_cooldown(listed):
    lines = listed(Demo().die(12).back(player={"gold": 350}).messages)
    assert "0:02  bought back (judged by the price of 250), gold 600 -> 350" in lines


def test_early_return_without_a_price_is_not_called_a_buyback(listed):
    lines = listed(Demo().die(12).back().messages)
    assert lines[-1] == (
        "0:02  alive again 11 s early, gold 600 -> 600: a free buyback or a demo reset"
    )
    assert not [line for line in lines if "bought back" in line]


def test_buyback_cooldown_that_arrives_before_the_hero_is_alive(listed):
    demo = Demo().die(12).then(hero={"buyback_cooldown": 480}, player={"gold": 350}).back()
    assert listed(demo.messages)[-2:] == [
        "0:02  bought back, gold 600 -> 350, next buyback in 480 s",
        "0:03  alive again after the buyback",
    ]


def test_missing_values_are_not_changes(listed):
    demo = Demo().then(wait=4)
    del demo.messages[1]["hero"]
    del demo.messages[2]["abilities"], demo.messages[2]["items"], demo.messages[2]["player"]
    for key in ("alive", "health", "level"):
        del demo.messages[3]["hero"][key]
    assert listed(demo.messages) == EXPECTED[:1]


def test_abilities_are_followed_by_name_when_they_change_place(listed):
    demo = Demo().then(levels={FURY: 1}).then()
    abilities = demo.messages[-1]["abilities"]
    abilities["ability0"], abilities["ability1"] = abilities["ability1"], abilities["ability0"]
    assert listed(demo.messages) == [EXPECTED[0], f"0:01  ability {FURY}: level 0 -> 1"]


def test_long_fight_is_shown_in_parts_while_it_goes_on(listed):
    demo = Demo()
    for health in range(600, 440, -20):
        demo.then(hero={"health": health})
    assert listed(demo.messages)[1:] == [
        "0:05  lost 100 health, 520 of 620 left",
        "0:08  lost 60 health, 460 of 620 left",
    ]


def test_price_is_recognised_although_income_hides_a_part_of_it(listed):
    lines = listed(Demo().die(12).back(player={"gold": 354}).messages)
    assert "0:02  bought back (judged by the price of 250), gold 600 -> 354" in lines


def test_shape_of_the_first_real_hero_demo(tmp_path, clock):
    """Written by hand after the real one: no hero yet, 99999 gold, a huge GPM."""
    demo = Demo().then(player={"gold": 99999, "gpm": 12_000_000})
    demo.then(player={"gpm": 3_700_000}).then(wait=40)
    demo.messages[0]["map"] |= {
        "clock_time": -59,
        "game_state": "DOTA_GAMERULES_STATE_HERO_SELECTION",
    }
    demo.messages[0]["hero"] = {"id": 0}
    del demo.messages[0]["abilities"], demo.messages[0]["items"]
    for payload in demo.messages:
        payload["player"]["gold_from_summon_kills"] = 0
    demo.die(3, player={"gold": 97451}, cost=7847)
    demo.back(player={"gold": 89606}, hero={"buyback_cooldown": 628, "buyback_cost": 7243})
    recording = load_recording(record_game(tmp_path, clock, demo.messages, kind="demo"))
    assert [change.line().strip() for change in hero_changes(recording.own())] == [
        "0:01  playing juggernaut, level 1",
        "0:43  lost 620 health, 0 of 620 left",
        "0:43  died, respawn in 3 s",
        "0:44  bought back, gold 97451 -> 89606, next buyback in 628 s",
        "0:44  alive again after the buyback",
    ]
    text, _ = build_report([recording], load_policy())
    assert "GPM, XPM, K/D/A | confirmed | not done | in all 1 recordings; a few values" in text
    assert "no unclassified field: 0 open" in text


def test_talent_and_attribute_bonus(listed):
    demo = Demo().then(hero={"attributes_level": 0})
    demo.then(hero={"talent_1": True, "attributes_level": 1})
    assert listed(demo.messages)[1:] == [
        "0:02  talent 1 taken",
        "0:02  attribute bonus: level 0 -> 1",
    ]


def test_another_hero_starts_afresh(listed):
    demo = Demo().then(hero={"name": "npc_dota_hero_sven", "level": 9, "health": 100})
    assert listed(demo.messages) == [EXPECTED[0], "0:01  now playing sven, level 9"]


def test_players_that_are_only_watched_are_not_shown(listed):
    assert listed([spectator_message() for _ in range(3)]) == []


def test_enemy_and_unknown_values_are_not_shown(listed):
    demo = Demo().then()
    last = demo.messages[-1]
    last["hero"]["new_stat"] = "canary"
    last["hero"]["team3"] = {"player5": {"level": 25, "health": 1, "name": "canary"}}
    last["events"] = [{"event_type": "generic_event", "data": "canary"}]
    assert listed(demo.messages) == EXPECTED[:1]


def test_report_tells_not_sent_from_refused_and_from_unchanged(tmp_path, clock):
    messages = full_demo().messages
    for payload in messages:
        del payload["hero"]["respawn_seconds"]
        payload["hero"]["buyback_cooldown"] = 1.5
    recording = load_recording(record_game(tmp_path, clock, messages, kind="demo"))
    status = {path: text for _, path, text in source_status(recording.playing, recording.refused)}
    assert status["hero.level"] == "sent and saved"
    assert status["hero.respawn_seconds"].startswith("NOT SENT")
    assert "refused" in status["hero.buyback_cooldown"]
    text, _ = build_report([recording], load_policy())
    assert "hero level 1 -> 2" in text
    assert "| Your death and respawn timer | unreliable |" in text
    assert f"| {recording.name} | 1 | 1 | 3 | 2 |" in text


def test_demo_in_another_game_state_is_still_shown(tmp_path, clock):
    messages = full_demo().messages
    for payload in messages:
        payload["map"]["game_state"] = "DOTA_GAMERULES_STATE_CUSTOM_GAME_SETUP"
    recording = load_recording(record_game(tmp_path, clock, messages, kind="demo"))
    text, _ = build_report([recording], load_policy())
    assert "hero level 1 -> 2" in text
    assert "game state was only DOTA_GAMERULES_STATE_CUSTOM_GAME_SETUP" in text
