import json

import pytest
from capture_kit.changes import ITEMS, hero_changes
from capture_kit.moments import describe, minimap_heroes, paused_moments, run_check
from capture_kit.policy import load_policy
from capture_kit.recordings import load_recording
from capture_kit.report import Evidence, build_report, signal_table
from synthetic import SECRETS, marker, message, record_game, spectator_message, steady_game

ALLIES = ("sven", "lion", "axe", "luna", "tiny")
ENEMIES = ("zuus", "lina", "slark", "pudge", "sniper")


def with_minimap(messages):
    for payload in messages:
        heroes = [marker(h, 2, "minimap_herocircle") for h in ALLIES]
        heroes += [marker(h, 3, "minimap_enemyicon") for h in ENEMIES]
        payload["minimap"] = {f"o{i}": m for i, m in enumerate(heroes)}
    return messages


def pauses(count, **options):
    messages = []
    for clock in range(count * 2):
        messages.append(message(clock, paused=False, **options))
        if clock % 2:
            messages.append(message(clock, paused=True, **options))
    return messages


def answer(recording, *answers):
    replies = iter(answers)
    run_check(recording, ask=lambda _: next(replies), say=lambda _: None)


def rows(paths):
    evidence = Evidence([load_recording(p) for p in paths])
    return {r.signal: r for r in signal_table(evidence)}


@pytest.fixture
def full_set(tmp_path, clock):
    """One demo and four bot games, compared by a player who found no mistake."""
    roshan = pauses(6, team="dire", hero="lion")
    roshan[-1]["events"] = [
        {"game_time": 90, "event_type": "roshan_killed", "killed_by_team": "dire"}
    ]
    paths = [
        record_game(tmp_path, clock, pauses(3), kind="demo", role=None),
        record_game(tmp_path, clock, pauses(6)),
        record_game(tmp_path, clock, pauses(6, hero="juggernaut"), role=3),
        record_game(tmp_path, clock, roshan, role=5),
        record_game(tmp_path, clock, with_minimap(pauses(6)), minimap=True),
    ]
    for path in paths:
        recording = load_recording(path)
        count = len(paused_moments(recording))
        answer(recording, *["y"] * count, "y" if path == paths[3] else "n")
    return paths


def test_complete_set_passes(full_set):
    text, complete = build_report([load_recording(p) for p in full_set], load_policy())
    assert complete, text
    assert "| Your items | confirmed | 27 of 27 |" in text
    assert "| Enemy items | absent |" in text
    assert "| Roshan and Aegis | confirmed |" in text
    assert "| Visible enemy positions (Amber) | unreliable |" in text
    assert "| Allied and enemy heroes | confirmed |" in text
    assert "| Enemy towers | absent |" in text
    assert "NOT TESTED" not in text
    assert not [secret for secret in SECRETS if secret in text]


def test_relaxed_tests_are_named_and_not_counted_as_passed(tmp_path, clock):
    path = record_game(tmp_path, clock, steady_game())
    text, _ = build_report([load_recording(path)], load_policy())
    checklist, relaxed = text.split("## Signals")[0].split("## Relaxed by the user")
    assert "moment" not in checklist
    assert "None of them is a pass of the original test" in relaxed
    assert all(f"| {test} |" in relaxed for test in ("P0-A3", "P0-A7", "P0-A8"))
    assert "| Icon matching (no number) |" in relaxed

    answer(load_recording(path), "n", "4", "n")
    text, _ = build_report([load_recording(path)], load_policy())
    assert "- [ ] every compared moment matches: 0 of 1" in text


def test_nothing_recorded_is_never_reported_as_absent():
    text, complete = build_report([], load_policy())
    assert not complete
    statuses = {r.signal: r.status for r in signal_table(Evidence([]))}
    replay_only = statuses.pop("Everything, for all ten players")
    assert replay_only == "absent"
    assert set(statuses.values()) == {"NOT TESTED"}


def test_missing_and_partial_signals(tmp_path, clock):
    messages = steady_game()
    for number, payload in enumerate(messages):
        del payload["hero"]["buyback_cost"], payload["hero"]["buyback_cooldown"]
        del payload["items"]["teleport0"]
        if number % 2:
            del payload["player"]["gold"]
        payload["hero"]["silenced"] = 0
    table = rows([record_game(tmp_path, clock, messages)])
    assert table["Your buyback cost and cooldown"].status == "absent"
    assert table["Your TP scroll slot"].status == "absent"
    gold = table["Your gold, last hits, denies, GPM, XPM, K/D/A"]
    assert gold.status == "unreliable"
    assert "player.gold in only 5" in gold.detail
    assert "unexpected type or size" in table["Your status effects"].detail


def test_mismatch_with_the_screen_makes_a_signal_unreliable(tmp_path, clock):
    path = record_game(tmp_path, clock, steady_game())
    answer(load_recording(path), "n", "4, 6", "s")
    table = rows([path])
    assert table["Your hero, level, health, mana, position"].status == "unreliable"
    assert "health at 0:30" in table["Your hero, level, health, mana, position"].detail
    assert table["Your items"].status == "confirmed"
    assert table["Your items"].screen == "1 of 1"


def test_enemy_marker_that_was_hidden_on_screen(tmp_path, clock):
    path = record_game(tmp_path, clock, with_minimap(steady_game()), minimap=True)
    assert rows([path])["Visible enemy positions (Amber)"].status == "unreliable"
    answer(load_recording(path), "n", "10", "n")
    row = rows([path])["Visible enemy positions (Amber)"]
    assert row.status == "unreliable"
    assert "Mark `minimap.**` Red" in row.detail


def test_dead_enemies_are_not_compared_with_the_minimap(tmp_path, clock):
    messages = with_minimap(steady_game())
    for payload in messages:
        for enemy in payload["minimap"].values():
            if enemy["unitname"] in ("npc_dota_hero_zuus", "npc_dota_hero_lina"):
                enemy["visionrange"] = 0
    recording = load_recording(record_game(tmp_path, clock, messages, minimap=True))
    said = []
    replies = iter(["y", "n"])
    run_check(recording, ask=lambda _: next(replies), say=said.append)
    assert "  enemy markers pudge, slark, sniper" in said
    assert "  (left out, normally dead: lina, zuus)" in said


def test_a_living_marker_wins_over_a_dead_one_of_the_same_hero():
    living, dead = (marker("zuus", 3, "minimap_enemyicon") for _ in range(2))
    dead["visionrange"] = 0
    game = {"player": {"team_name": "radiant"}, "minimap": {"o0": dead, "o1": living}}
    assert minimap_heroes({"game": game}) == (set(), {"zuus"}, set())


def test_roshan_event_counts_without_the_check_command(tmp_path, clock):
    messages = steady_game()
    messages[-1]["events"] = [
        {"game_time": 90, "event_type": "roshan_killed", "killed_by_team": "dire"}
    ]
    row = rows([record_game(tmp_path, clock, messages)])["Roshan and Aegis"]
    assert row.status == "unreliable"
    assert "check command was not used" in row.detail


def test_roshan_died_without_an_event(tmp_path, clock):
    path = record_game(tmp_path, clock, steady_game())
    assert rows([path])["Roshan and Aegis"].status == "NOT TESTED"
    answer(load_recording(path), "y", "y")
    assert rows([path])["Roshan and Aegis"].status == "absent"


def test_spectating_is_not_evidence(tmp_path, clock):
    spectated = record_game(tmp_path, clock, [spectator_message() for _ in range(5)])
    recording = load_recording(spectated)
    text, _ = build_report([recording], load_policy())
    assert "spectating, not used as evidence" in text
    assert rows([spectated])["Enemy items"].status == "NOT TESTED"


def test_new_and_red_fields_are_listed_without_values(tmp_path, clock):
    messages = steady_game()
    for payload in messages:
        payload["hero"]["new_stat"] = "canary-value"
        payload["map"]["roshan_state"] = "canary-value"
    text, complete = build_report(
        [load_recording(record_game(tmp_path, clock, messages))], load_policy()
    )
    unclassified = text.split("## Unclassified fields")[1].split("## ")[0]
    red = text.split("## Red fields that Dota sent")[1].split("## ")[0]
    assert "| `hero.new_stat` | string |" in unclassified
    assert "`map.roshan_state`" in red
    assert "canary" not in text
    assert not complete


def test_lost_field_list_is_not_reported_as_absent(tmp_path, clock):
    path = record_game(tmp_path, clock, steady_game())
    path.with_name(path.name.replace(".jsonl.gz", ".fields.json")).unlink()
    assert rows([path])["Enemy items"].status == "NOT TESTED"


def test_paused_moment_uses_the_settled_values(tmp_path, clock):
    messages = [message(1), message(2, paused=True, gold=600), message(2, paused=True, gold=700)]
    recording = load_recording(record_game(tmp_path, clock, messages))
    (moment,) = paused_moments(recording)
    shown = describe(moment)
    assert shown["gold"] == "700"
    assert shown["clock"] == "0:02"
    assert shown["K/D/A"] == "1/2/3"
    assert shown["items"] == "teleport0: tpscroll (1)"


def test_item_changes_can_be_told_apart(tmp_path, clock):
    steps = [
        ({}, 1000),
        ({"slot0": "ogre_axe"}, 0),
        ({"slot3": "ogre_axe"}, 0),
        ({"slot3": "ogre_axe", "slot1": "mithril_hammer"}, 0),
        ({"slot0": "black_king_bar"}, 0),
        ({}, 2000),
        ({"slot2": "branches"}, 1950),
        ({}, 1950),
    ]
    messages = [message(n, slots=s, gold=g + 100) for n, (s, g) in enumerate(steps)]
    recording = load_recording(record_game(tmp_path, clock, messages))
    lines = [c.line() for c in hero_changes(recording.own()) if c.kind == ITEMS]
    assert [line[9:] for line in lines] == [
        "gold 1100 -> 100  slot0: empty -> ogre_axe",
        "gold 100 -> 100  slot0: ogre_axe -> empty; slot3: empty -> ogre_axe",
        "gold 100 -> 100  slot1: empty -> mithril_hammer",
        "gold 100 -> 100  slot0: empty -> black_king_bar; slot1: mithril_hammer -> empty; "
        "slot3: ogre_axe -> empty",
        "gold 100 -> 2100  slot0: black_king_bar -> empty",
        "gold 2100 -> 2050  slot2: empty -> branches",
        "gold 2050 -> 2050  slot2: branches -> empty",
    ]


def test_check_file_holds_no_values_from_the_game(tmp_path, clock):
    path = record_game(tmp_path, clock, steady_game())
    answer(load_recording(path), "y", "n")
    saved = json.loads(path.with_name(path.name.replace(".jsonl.gz", ".check.json")).read_text())
    assert saved["moments"] == [{"clock": "0:30", "wrong": [], "enemies_shown": False}]
    assert saved["roshan_died"] is False
