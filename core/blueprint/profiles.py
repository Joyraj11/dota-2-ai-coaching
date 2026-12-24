"""Team profiles (roadmap v3.1 section 6.2).

Input is a lineup: slot -> {"hero": npc name, "role": 1..5 or None, "role_kind": ...}.
Every value carries the heroes behind it so a plan can cite them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.draft.pack import COMPOSITION_TAGS, DraftPack
from core.knowledge.pack import PatchPack

WINDOWS = ("early", "mid", "late")
TAG_LEVEL = {1: 0.6, 2: 1.0}
# A position-1 late curve at or above this reads as a full late-game carry.
CARRY_LATE_FULL = 2.6


@dataclass
class TeamProfile:
    side: str
    heroes: dict[str, str] = field(default_factory=dict)  # slot -> hero
    roles: dict[str, int | None] = field(default_factory=dict)  # slot -> role
    features: dict[str, float] = field(default_factory=dict)
    contributors: dict[str, list[str]] = field(default_factory=dict)  # feature -> heroes
    curve: dict[str, float] = field(default_factory=dict)
    unknown_slots: list[str] = field(default_factory=list)

    def hero_list(self) -> list[str]:
        return [hero for _, hero in sorted(self.heroes.items())]

    def to_dict(self) -> dict[str, Any]:
        return {
            "side": self.side,
            "heroes": dict(self.heroes),
            "roles": dict(self.roles),
            "features": {k: round(v, 3) for k, v in sorted(self.features.items()) if v},
            "curve": {k: round(v, 3) for k, v in self.curve.items()},
            "unknown_slots": list(self.unknown_slots),
        }


def role_weight(tag: str, role: int | None, weights: dict[str, Any]) -> float:
    table = weights.get(tag) or weights.get("default") or {}
    if role in table:
        return float(table[role])
    # Unknown role: the mean over positions, so no position is assumed.
    values = [float(v) for v in table.values()] or [0.8]
    return sum(values) / len(values)


def hero_curve(hero: str, pack: PatchPack, draft: DraftPack | None) -> dict[str, float]:
    tags = pack.hero_tags.get(hero) or {}
    curve = {}
    for window in WINDOWS:
        values = [float(row.get(window, 2)) for row in tags.values() if isinstance(row, dict)]
        curve[window] = sum(values) / len(values) if values else 2.0
    scaling = draft.scaling(hero) if draft else None
    if scaling == "late":
        curve["late"] += 0.4
        curve["early"] -= 0.2
    elif scaling == "early":
        curve["early"] += 0.4
        curve["late"] -= 0.2
    return curve


def team_profile(
    side: str,
    lineup: dict[str, dict[str, Any]],
    pack: PatchPack,
    draft: DraftPack | None,
    role_weights: dict[str, Any],
) -> TeamProfile:
    profile = TeamProfile(side=side)
    features = {tag: 0.0 for tag in COMPOSITION_TAGS}
    contributors: dict[str, list[str]] = {}
    curves = []
    for index in range(1, 6):
        slot = f"{side}_{index}"
        row = lineup.get(slot) or {}
        hero = row.get("hero")
        if not hero or hero not in pack.heroes:
            profile.unknown_slots.append(slot)
            continue
        role = row.get("role") if row.get("role") in {1, 2, 3, 4, 5} else None
        profile.heroes[slot] = hero
        profile.roles[slot] = role
        tags = draft.tags(hero) if draft else {}
        for tag, level in tags.items():
            value = TAG_LEVEL.get(level, 1.0) * role_weight(tag, role, role_weights)
            features[tag] += value
            contributors.setdefault(tag, []).append(hero)
        threat = pack.hero_tags.get(hero) or {}
        if "chain_stun" in threat:
            features["control"] = features.get("control", 0.0) + 0.3
            contributors.setdefault("control", []).append(hero)
        curves.append(hero_curve(hero, pack, draft))
    features["control"] = features.get("control", 0.0) + features["catch"]
    if features["catch"]:
        contributors.setdefault("control", []).extend(contributors.get("catch", []))
    profile.curve = {
        window: (sum(c[window] for c in curves) / len(curves)) if curves else 2.0
        for window in WINDOWS
    }
    carry = _hero_at(profile, 1)
    if carry:
        late = hero_curve(carry, pack, draft)["late"]
        features["carry_late"] = max(0.0, min(1.0, (late - 1.0) / (CARRY_LATE_FULL - 1.0)))
        contributors["carry_late"] = [carry]
    else:
        features["carry_late"] = 0.0
    profile.features = features
    profile.contributors = {k: sorted(set(v)) for k, v in contributors.items()}
    return profile


def add_curve_features(ours: TeamProfile, theirs: TeamProfile) -> None:
    for window in WINDOWS:
        ours.features[f"curve_{window}"] = ours.curve[window] - theirs.curve[window]
        theirs.features[f"curve_{window}"] = theirs.curve[window] - ours.curve[window]


def _hero_at(profile: TeamProfile, role: int) -> str | None:
    for slot, value in sorted(profile.roles.items()):
        if value == role:
            return profile.heroes.get(slot)
    return None


def synergy_pairs(profile: TeamProfile, draft: DraftPack | None) -> list[dict[str, Any]]:
    if draft is None:
        return []
    heroes = profile.hero_list()
    pairs = []
    for i, first in enumerate(heroes):
        for second in heroes[i + 1 :]:
            found = draft.synergy(first, second)
            if found:
                pairs.append({"heroes": [first, second], **found})
    return pairs


def matchup_map(
    ours: TeamProfile, theirs: TeamProfile, draft: DraftPack | None
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Per hero on our side: enemies it is good against (targets) and bad against (threats)."""
    out: dict[str, dict[str, list[dict[str, Any]]]] = {}
    if draft is None:
        return out
    for hero in ours.hero_list():
        targets, threats = [], []
        for enemy in theirs.hero_list():
            found = draft.matchup(hero, enemy)
            if not found or found["result"] == "mixed":
                continue
            row = {"enemy": enemy, "reason": found.get("reason"), "from": found.get("from")}
            (targets if found["result"] == "favourable" else threats).append(row)
        out[hero] = {"targets": targets, "threats": threats}
    return out


def enemy_problems(
    ours: TeamProfile, theirs: TeamProfile, draft: DraftPack | None
) -> list[dict[str, Any]]:
    """Fast draft checks the enemy lineup triggers, and whether we have the answer."""
    if draft is None:
        return []
    found = []
    for rule in draft.checks:
        trigger = rule.get("trigger") or {}
        heroes = _triggering(theirs, trigger, draft)
        lacks = trigger.get("team_lacks_tags")
        if lacks:
            if not theirs.heroes or any(theirs.features.get(t, 0) >= 0.5 for t in lacks):
                continue
        elif len(heroes) < int(trigger.get("min_heroes", 1)):
            continue
        answer_tags = list(rule.get("answer_tags") or [])
        answer_value = sum(ours.features.get(tag, 0.0) for tag in answer_tags)
        answer_heroes = sorted(
            {h for tag in answer_tags for h in ours.contributors.get(tag, [])}
            | (set(ours.hero_list()) & set(rule.get("example_heroes") or []))
        )
        found.append(
            {
                "id": rule["id"],
                "problem": rule.get("problem"),
                "enemy_heroes": heroes,
                "answer_text": rule.get("answer_text"),
                "answered": answer_value >= 0.6 or bool(answer_heroes),
                "answer_heroes": answer_heroes,
            }
        )
    return found


def _triggering(theirs: TeamProfile, trigger: dict[str, Any], draft: DraftPack) -> list[str]:
    any_tags = set(trigger.get("any_tags") or [])
    without = set(trigger.get("without_tags") or [])
    roles = set(trigger.get("roles") or [])
    heroes = []
    for slot, hero in sorted(theirs.heroes.items()):
        tags = set(draft.tags(hero))
        if roles and theirs.roles.get(slot) not in roles:
            continue
        if any_tags and not (tags & any_tags):
            continue
        if without and (tags & without):
            continue
        if not any_tags and not without and not roles:
            continue
        heroes.append(hero)
    return heroes
