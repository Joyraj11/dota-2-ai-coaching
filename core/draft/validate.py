"""Draft pack validation (roadmap v3.1 section 6.1).

Hard problems (unknown heroes, missing entries, self-references) fail. Two kinds of
finding are reported for the player instead:

- mixed_matchups: a hero listed as both good and bad against the same enemy. The guide
  means the matchup is mixed, and it stays mixed: the lookup returns "mixed" and the
  blueprint never cites it as a target or a threat.
- ally_and_enemy: good with X as an ally and bad against X as an enemy. This is often
  true in Dota (Riki with or against Slardar), so it is listed, not rejected.

Asymmetries (A good against B, B not listing A) are informational.
"""

from __future__ import annotations

from typing import Any

from core.draft.pack import COMPOSITION_TAGS, SCALINGS, DraftPack
from core.knowledge.pack import PatchPack

HERO_LISTS = ("good_with", "good_against", "bad_against")


class DraftPackError(ValueError):
    pass


def validate_draft_pack(draft: DraftPack, pack: PatchPack) -> dict[str, Any]:
    """Raise DraftPackError on a hard problem. Return a report with informational rows."""
    errors: list[str] = []
    mixed: list[dict[str, str]] = []
    ally_and_enemy: list[dict[str, str]] = []
    if draft.patch != pack.patch:
        errors.append(f"draft pack is for {draft.patch}, patch pack is {pack.patch}")
    for key in pack.heroes:
        if key not in draft.heroes:
            errors.append(f"no draft entry for {key}")
    for key, entry in draft.heroes.items():
        if key not in pack.heroes:
            errors.append(f"draft entry {key} is not in the patch pack")
            continue
        for field in HERO_LISTS:
            for row in entry.get(field) or []:
                other = row.get("hero")
                if other not in pack.heroes:
                    errors.append(f"{key} {field}: {other} is not in the patch pack")
                if other == key:
                    errors.append(f"{key} lists itself in {field}")
        with_set = {row["hero"] for row in entry.get("good_with") or []}
        bad_set = {row["hero"] for row in entry.get("bad_against") or []}
        good_set = {row["hero"] for row in entry.get("good_against") or []}
        for other in sorted(with_set & bad_set):
            ally_and_enemy.append({"hero": key, "other": other})
        for other in sorted(good_set & bad_set):
            mixed.append({"hero": key, "other": other})
    for alias, target in draft.aliases.items():
        if target not in pack.heroes:
            errors.append(f"alias {alias!r} points at unknown hero {target}")
    for rule in draft.checks:
        for tag in rule.get("answer_tags") or []:
            if tag not in COMPOSITION_TAGS:
                errors.append(f"check {rule.get('id')} uses unknown tag {tag}")
        for hero in rule.get("example_heroes") or []:
            if hero not in pack.heroes:
                errors.append(f"check {rule.get('id')} names unknown hero {hero}")
    for key, row in draft.profiles.items():
        if key not in pack.heroes:
            errors.append(f"profile for unknown hero {key}")
            continue
        for tag in (row or {}).get("tags") or {}:
            if tag not in COMPOSITION_TAGS:
                errors.append(f"profile {key} has unknown tag {tag}")
        scaling = (row or {}).get("scaling")
        if scaling is not None and scaling not in SCALINGS:
            errors.append(f"profile {key} has unknown scaling {scaling}")
    if errors:
        raise DraftPackError("\n".join(errors))
    return {
        "heroes": len(draft.heroes),
        "checks": len(draft.checks),
        "profiles": len(draft.profiles),
        "profiles_status": draft.profiles_status,
        "mixed_matchups": mixed,
        "ally_and_enemy": ally_and_enemy,
        "asymmetries": asymmetries(draft),
        "untagged": sorted(k for k in pack.heroes if not draft.tags(k)),
    }


def asymmetries(draft: DraftPack) -> list[dict[str, str]]:
    rows = []
    for key in sorted(draft.heroes):
        for row in draft.good_against(key):
            if key not in {r["hero"] for r in draft.bad_against(row["hero"])}:
                rows.append({"hero": key, "good_against": row["hero"]})
        for row in draft.bad_against(key):
            if key not in {r["hero"] for r in draft.good_against(row["hero"])}:
                rows.append({"hero": key, "bad_against": row["hero"]})
    return rows
