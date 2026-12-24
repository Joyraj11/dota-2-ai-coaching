"""Post-game review from OpenDota data: summary, findings by phase, report."""

from __future__ import annotations

import copy

import pytest

from core.review.extract import (
    MatchNotParsed,
    PlayerNotFound,
    is_parsed,
    player_summary,
)
from core.review.findings import FINDINGS_SCHEMA, review
from core.review.reference import build_reference, quartiles
from core.review.report import to_markdown


def kinds(result):
    return [f["kind"] for phase in result["phases"].values() for f in phase]


def test_summary_reads_the_player(summary):
    assert summary["hero"] == "sven"
    assert summary["radiant"] is False
    assert summary["won"] is False
    assert summary["last_hits"][10] == 42
    assert summary["first_purchases"]["mask_of_madness"] == 859
    assert [d["time"] for d in summary["deaths"]][:2] == [504, 653]
    assert len(summary["fights"]) == 8


def test_unparsed_and_missing_hero_are_refused(match, keys):
    unparsed = {**match, "version": None}
    assert not is_parsed(unparsed)
    with pytest.raises(MatchNotParsed):
        player_summary(unparsed, keys)
    other = copy.deepcopy(match)
    for player in other["players"]:
        if player["hero_id"] == keys.hero_id:
            player["hero_id"] = 1
    with pytest.raises(PlayerNotFound):
        player_summary(other, keys)


def test_ultimate_soon_after_the_last_one_may_be_on_cooldown(summary):
    first, second = summary["fights"][0], summary["fights"][1]
    assert first["used_ultimate"] is True
    assert second["ultimate_maybe_on_cooldown"] is True


def test_findings_are_grouped_by_phase_with_time_and_evidence(summary, keys, reference):
    result = review(summary, keys, reference)
    assert result["schema"] == FINDINGS_SCHEMA
    assert set(result["phases"]) == {"early", "mid", "late"}
    found = kinds(result)
    assert "farm_behind" in found
    assert "item_late" in found
    assert "late_bail" in found
    for phase, rows in result["phases"].items():
        for row in rows:
            assert row["phase"] == phase
            assert row["evidence"]
            assert row["could_know"] in {"yes", "no", "unknown"}
            assert row["confidence"] in {"low", "close call", "moderate", "strong"}


def test_no_ultimate_finding_when_it_may_be_on_cooldown(summary, keys, reference):
    result = review(summary, keys, reference)
    times = [f["time"] for f in result["phases"]["early"] if f["kind"] == "ultimate_unused"]
    assert summary["fights"][1]["start"] not in times


def test_reference_numbers_are_assumed_not_facts(summary, keys, reference):
    result = review(summary, keys, reference)
    for rows in result["phases"].values():
        for row in rows:
            for item in row["evidence"]:
                if item["ref"].startswith("reference:"):
                    assert item["fact"] == "assumed"


def test_review_without_a_reference_still_checks_fights(summary, keys):
    result = review(summary, keys, None)
    assert result["reference"] is None
    assert "farm_behind" not in kinds(result)
    assert "late_bail" in kinds(result)


def test_live_messages_are_checked_against_purchases(summary, keys):
    decisions = [
        {
            "game_time": 800,
            "attention": {"outcome": "shown"},
            "now": {
                "id": "a",
                "headline": "Mask of Madness next",
                "confidence": "moderate",
                "action": {"type": "buy_next", "item": "item_mask_of_madness"},
            },
        },
        {
            "game_time": 1300,
            "attention": {"outcome": "shown"},
            "now": {
                "id": "b",
                "headline": "Black King Bar next",
                "confidence": "moderate",
                "action": {"type": "buy_next", "item": "item_black_king_bar"},
            },
        },
        {
            "game_time": 1400,
            "attention": {"outcome": "suppressed"},
            "now": {"id": "c", "action": {"item": "item_blink"}},
        },
    ]
    result = review(summary, keys, None, decisions=decisions)
    found = kinds(result)
    assert found.count("live_followed") == 1
    assert found.count("live_not_followed") == 1


def test_report_has_a_section_per_phase_and_the_fights(summary, keys, reference):
    text = to_markdown(review(summary, keys, reference))
    assert "## Early game" in text and "## Mid game" in text
    assert "## Team fights" in text
    assert "Fight 8" in text
    assert "not proof" in text


def test_quartiles_and_reference_build(summary, keys):
    assert quartiles([]) is None
    assert quartiles([1, 2, 3, 4, 5]) == {"p25": 2.0, "median": 3.0, "p75": 4.0, "n": 5}
    built = build_reference([summary, summary], keys, source="test", patches=["7.42"])
    assert built["games"] == 2
    assert built["items"]["mask_of_madness"]["time"]["median"] == 859
    assert built["fights"]["present_per_game"]["median"] == 8
