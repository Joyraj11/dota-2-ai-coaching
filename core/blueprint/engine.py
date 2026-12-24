"""Match Blueprint v1 (roadmap v3.1 section 6). Pure: same lineup and time, same blueprint.

All draft knowledge is assumed, with its source. The plan shapes advice and confidence;
it never triggers an urgent message alone.
"""

from __future__ import annotations

from typing import Any

from core.blueprint.hero import hero_guide
from core.blueprint.profiles import (
    TeamProfile,
    add_curve_features,
    enemy_problems,
    matchup_map,
    synergy_pairs,
    team_profile,
)
from core.blueprint.templates import cached_templates
from core.draft.pack import DraftPack
from core.knowledge.pack import PatchPack
from core.phases import game_phase
from core.state.models import ASSUMED, DERIVED, ENTERED

BLUEPRINT_SCHEMA = 2
# Score parts. Required features carry most of the weight.
REQUIRED_WEIGHT, HELPFUL_WEIGHT, CURVE_WEIGHT = 0.5, 0.3, 0.2
MISSING_REQUIRED_FACTOR = 0.6
# Words in an enemy's weaknesses (and bad-against reasons) that name an item capability.
WEAKNESS_NEEDS = (
    (("anti-heal", "anti heal", "healing reduction"), "heal_reduction"),
    (("break",), "break"),
    (("true strike", "accuracy"), "accuracy"),
    (("detection", "dust", "gem of true sight"), "detection"),
    (("dispel",), "basic_dispel"),
    (("magic resistance",), "magic_barrier"),
    (("debuff immunity", "spell immunity"), "spell_immunity"),
    (("aoe", "wave clear", "cleave"), "wave_clear"),
)
WEAKNESS_WEIGHT, WEAKNESS_CAP = 0.8, 2.4


def score_template(template: dict[str, Any], profile: TeamProfile) -> dict[str, Any]:
    features = profile.features
    required = template.get("required") or {}
    ratios = {}
    for feature, threshold in required.items():
        value = features.get(feature, 0.0)
        ratios[feature] = 1.0 if threshold <= 0 else max(0.0, min(1.0, value / threshold))
    required_score = sum(ratios.values()) / len(ratios) if ratios else 1.0
    helpful = template.get("helpful") or {}
    total = sum(float(w) for w in helpful.values()) or 1.0
    helpful_score = (
        sum(float(w) * max(0.0, min(1.0, features.get(f, 0.0))) for f, w in helpful.items()) / total
    )
    window = template.get("window", "mid")
    curve_score = max(0.0, min(1.0, 0.5 + features.get(f"curve_{window}", 0.0)))
    score = (
        REQUIRED_WEIGHT * required_score
        + HELPFUL_WEIGHT * helpful_score
        + CURVE_WEIGHT * curve_score
    )
    missing = [f for f, ratio in ratios.items() if ratio < 0.5]
    if missing:
        score *= MISSING_REQUIRED_FACTOR
    return {
        "score": round(score, 4),
        "required": {k: round(v, 3) for k, v in ratios.items()},
        "missing": missing,
        "helpful": round(helpful_score, 3),
        "curve": round(curve_score, 3),
    }


MIRROR = {
    "ahead": "behind",
    "behind": "ahead",
    "aegis_ours": "aegis_theirs",
    "aegis_theirs": "aegis_ours",
}


def situation_deltas(
    templates: dict[str, Any], situation: dict[str, Any] | None, *, mirror: bool = False
) -> dict[str, list[tuple[str, float]]]:
    """Score changes from the live situation, per template, each with its reason."""
    out: dict[str, list[tuple[str, float]]] = {key: [] for key in templates["templates"]}
    if not situation:
        return out
    table = templates.get("situations") or {}
    for flag in situation.get("flags") or []:
        name = MIRROR.get(flag, flag) if mirror else flag
        if mirror and flag == "towers_lost":
            continue  # Their towers are not observed.
        for key, delta in (table.get(name) or {}).items():
            if key in out:
                out[key].append((name, float(delta)))
    phase = situation.get("phase")
    for key, template in templates["templates"].items():
        if phase and template.get("window") == phase:
            out[key].append(("window_now", float(table.get("window_now", 0.0))))
        if phase == "late" and template.get("window") == "early":
            out[key].append(("window_past", float(table.get("window_past", 0.0))))
        if not mirror:
            breaking = set(template.get("breaking_items") or [])
            hits = [i for i in situation.get("enemy_items") or [] if i in breaking][:2]
            for item in hits:
                out[key].append((f"enemy_item:{item}", float(table.get("breaking_item", 0.0))))
    return out


def rank_templates(
    profile: TeamProfile,
    templates: dict[str, Any],
    deltas: dict[str, list[tuple[str, float]]] | None = None,
) -> list[dict[str, Any]]:
    rows = []
    for key, template in templates["templates"].items():
        row = {"plan": key, **score_template(template, profile)}
        changes = (deltas or {}).get(key) or []
        if changes:
            row["base_score"] = row["score"]
            row["score"] = round(max(0.0, row["score"] + sum(d for _, d in changes)), 4)
            row["situation"] = [{"why": why, "delta": d} for why, d in changes]
        rows.append(row)
    # Ties break by name so the order never depends on dict order.
    rows.sort(key=lambda row: (-row["score"], row["plan"]))
    return rows


def lineup_from_state(
    state: dict[str, Any], pack: PatchPack, roles: dict[str, Any] | None = None
) -> dict[str, dict[str, Any]]:
    """Entered heroes plus the observed own hero, with roles assigned by the caller."""
    heroes = dict(state.get("entered_heroes") or {})
    own = own_slot(state)
    if own and state.get("hero_name"):
        heroes[own] = state["hero_name"]
    lineup: dict[str, dict[str, Any]] = {}
    for slot, raw in heroes.items():
        found = pack.hero(raw)
        name = found["name"] if isinstance(found, dict) else None
        row = (roles or {}).get(slot) or {}
        role = row.get("role") if isinstance(row, dict) else row
        kind = row.get("kind") if isinstance(row, dict) else None
        if slot == own and state.get("entered_role") in {1, 2, 3, 4, 5}:
            role, kind = state["entered_role"], ENTERED
        lineup[slot] = {"hero": name, "raw": raw, "role": role, "role_kind": kind}
    return lineup


def own_slot(state: dict[str, Any]) -> str | None:
    team = state.get("team")
    slot = state.get("team_slot")
    if team not in {"radiant", "dire"} or not isinstance(slot, int) or not 0 <= slot <= 4:
        return None
    return f"{team}_{slot + 1}"


def build_blueprint(
    state: dict[str, Any],
    pack: PatchPack,
    draft: DraftPack | None,
    *,
    roles: dict[str, Any] | None = None,
    templates: dict[str, Any] | None = None,
    version: int = 1,
    previous: dict[str, Any] | None = None,
    changed_because: dict[str, Any] | None = None,
    keep_plan: str | None = None,
    situation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a blueprint. `keep_plan` holds the primary plan (stability rule) when given."""
    templates = templates or cached_templates()
    team = state.get("team") if state.get("team") in {"radiant", "dire"} else None
    game_time = state.get("clock_time")
    phase = game_phase(game_time)
    lineup = lineup_from_state(state, pack, roles)
    role = state.get("entered_role") if state.get("entered_role") in {1, 2, 3, 4, 5} else None
    hero = state.get("hero_name")
    guide = hero_guide(state, pack)
    assumptions: list[str] = []
    if team is None:
        assumptions.append("Your side is unknown, so both teams are unknown.")
    if draft is None:
        assumptions.append("The draft pack is missing. Plans use patch tags only.")
    elif not draft.profiles_reviewed:
        assumptions.append("Composition tags are a keyword proposal, not yet reviewed.")
    if role is None:
        assumptions.append("Your role is unknown. Position 1 advice is shown.")

    our_side = team or "radiant"
    their_side = "dire" if our_side == "radiant" else "radiant"
    weights = templates.get("role_weights") or {}
    ours = team_profile(our_side, lineup, pack, draft, weights)
    theirs = team_profile(their_side, lineup, pack, draft, weights)
    add_curve_features(ours, theirs)
    unknown = [*ours.unknown_slots, *theirs.unknown_slots]
    guessed = sorted(
        slot for slot, row in lineup.items() if row.get("role") and row.get("role_kind") == ASSUMED
    )
    if guessed:
        assumptions.append("Some roles are guesses and may be wrong.")

    live = {**(situation or {}), "phase": phase}
    our_rank = rank_templates(ours, templates, situation_deltas(templates, live))
    their_rank = rank_templates(theirs, templates, situation_deltas(templates, live, mirror=True))
    primary = our_rank[0]
    if keep_plan and keep_plan != primary["plan"]:
        held = next((row for row in our_rank if row["plan"] == keep_plan), None)
        if held is not None:
            primary = held
    backup = next(row for row in our_rank if row["plan"] != primary["plan"])
    close = abs(primary["score"] - backup["score"]) < float(
        (templates.get("revision") or {}).get("close_call", 0.05)
    )
    their_plan = their_rank[0]
    tpl = templates["templates"]
    plan_row = tpl[primary["plan"]]
    their_row = tpl[their_plan["plan"]]
    job_role = role or 1

    matchups = matchup_map(ours, theirs, draft)
    problems = enemy_problems(ours, theirs, draft)
    synergies = synergy_pairs(ours, draft)
    evidence = _plan_evidence(primary, plan_row, ours, pack, draft)
    evidence += _their_evidence(their_plan, their_row, theirs, pack, draft)
    do_not, do_not_evidence = _do_not(hero, matchups, pack, draft)
    evidence += do_not_evidence
    for problem in problems:
        names = ", ".join(pack.display_hero(h) for h in problem["enemy_heroes"]) or "their draft"
        answer = (
            f"answered by {', '.join(pack.display_hero(h) for h in problem['answer_heroes'])}"
            if problem["answered"]
            else "we have no clear answer"
        )
        evidence.append(
            _evidence(
                f"Enemy draft problem: {problem['problem']} ({names}); {answer}.",
                ASSUMED,
                f"draft.checks.{problem['id']}",
                draft,
            )
        )

    capability_needs = _weakness_needs(theirs, pack, draft)
    for row in capability_needs:
        ref = f"draft.weakness.{row['need']}"
        evidence.append(_evidence(row["text"] + ".", ASSUMED, ref, draft))
    confidence = _confidence(primary, backup, close, unknown, draft, team)
    needs = list((plan_row.get("needs") or {}).get(job_role) or [])
    deny_text = str(their_row.get("deny") or "")
    return {
        "schema": BLUEPRINT_SCHEMA,
        "version": version,
        "stub": False,
        "game_time": game_time,
        "phase": phase,
        "patch": pack.patch,
        "draft_source": draft.source_id if draft else None,
        "templates_version": templates.get("version"),
        "you": {"hero": hero, "role": role, "slot": own_slot(state)},
        "we_win_by": {
            "plan": primary["plan"],
            "name": plan_row["name"],
            "text": plan_row["text"],
            "phase_text": plan_row["phases"][phase],
            "score": primary["score"],
            "needs": needs,
            "missing": primary["missing"],
        },
        "they_win_by": {
            "plan": their_plan["plan"],
            "name": their_row["name"],
            "text": their_row["text"],
            "score": their_plan["score"],
            "deny": deny_text,
        },
        # The hero's own job for this phase leads; the plan's role job is the team part.
        "your_job_now": (guide or {}).get("job") or str(plan_row["roles"][job_role]),
        "team_job": str(plan_row["roles"][job_role]),
        "power_spike": (guide or {}).get("next_spike_text") or str(plan_row["spikes"][job_role]),
        "next_item": (guide or {}).get("next_item_text"),
        "hero_guide": guide,
        "next_window": _next_window(plan_row, game_time, pack),
        "objectives": list(plan_row.get("objectives") or []),
        "do_not": do_not,
        "backup": {
            "plan": backup["plan"],
            "name": tpl[backup["plan"]]["name"],
            "text": tpl[backup["plan"]]["text"],
            "score": backup["score"],
        },
        "close_call": close,
        "confidence": confidence,
        "would_change_plan": list(plan_row.get("failing_signs") or []),
        "changed_because": changed_because,
        "previous_plan": (previous or {}).get("we_win_by", {}).get("plan") if previous else None,
        "assumptions": assumptions,
        "unknown_heroes": unknown,
        "guessed_roles": guessed,
        "needs": needs,
        "capability_needs": capability_needs,
        "synergies": synergies,
        "matchups": matchups,
        "enemy_problems": problems,
        "profiles": {"ours": ours.to_dict(), "theirs": theirs.to_dict()},
        "ranking": {"ours": our_rank, "theirs": their_rank},
        "situation": live,
        "evidence": evidence,
    }


def _weakness_needs(
    theirs: TeamProfile, pack: PatchPack, draft: DraftPack | None
) -> list[dict[str, Any]]:
    """Enemy weaknesses that an item answers, summed over enemy heroes, as assumed needs."""
    if draft is None:
        return []
    found: dict[str, list[str]] = {}
    for hero in theirs.hero_list():
        text = draft.weaknesses_text(hero)
        for words, need in WEAKNESS_NEEDS:
            if any(word in text for word in words):
                found.setdefault(need, []).append(hero)
    rows = []
    for need, heroes in sorted(found.items()):
        names = ", ".join(pack.display_hero(h) for h in heroes)
        rows.append(
            {
                "need": need,
                "weight": round(min(WEAKNESS_CAP, WEAKNESS_WEIGHT * len(heroes)), 2),
                "heroes": heroes,
                "text": f"{names} {'is' if len(heroes) == 1 else 'are'} weak to "
                f"{need.replace('_', ' ')}",
                "fact": ASSUMED,
                "source": draft.source_id,
            }
        )
    return rows


def _evidence(text: str, kind: str, ref: str, draft: DraftPack | None) -> dict[str, Any]:
    source = draft.source_id if draft and kind == ASSUMED else None
    return {"text": text, "fact": kind, "ref": ref, "source": source}


def _feature_text(feature: str) -> str:
    return feature.replace("_", " ")


def _plan_evidence(
    row: dict[str, Any],
    template: dict[str, Any],
    profile: TeamProfile,
    pack: PatchPack,
    draft: DraftPack | None,
) -> list[dict[str, Any]]:
    out = []
    for feature, ratio in row["required"].items():
        heroes = profile.contributors.get(feature) or []
        names = ", ".join(pack.display_hero(h) for h in heroes)
        status = "enough" if ratio >= 1.0 else ("some" if ratio >= 0.5 else "too little")
        text = f"{template['name']} needs {_feature_text(feature)}: we have {status}"
        if feature.startswith("curve_"):
            text = f"{template['name']} needs a {feature[6:]} game edge: we have {status}"
        elif names:
            text += f" ({names})"
        out.append(_evidence(text + ".", ASSUMED, f"blueprint.profile.{feature}", draft))
    return out


def _their_evidence(
    row: dict[str, Any],
    template: dict[str, Any],
    profile: TeamProfile,
    pack: PatchPack,
    draft: DraftPack | None,
) -> list[dict[str, Any]]:
    heroes = sorted(
        {h for feature in row["required"] for h in profile.contributors.get(feature, [])}
    )
    if not heroes:
        return []
    names = ", ".join(pack.display_hero(h) for h in heroes)
    return [
        _evidence(
            f"They likely win by {template['name'].lower()} ({names}).",
            ASSUMED,
            "blueprint.profile.theirs",
            draft,
        )
    ]


def _do_not(
    hero: str | None,
    matchups: dict[str, dict[str, list[dict[str, Any]]]],
    pack: PatchPack,
    draft: DraftPack | None,
) -> tuple[list[str], list[dict[str, Any]]]:
    if not hero or hero not in matchups:
        return [], []
    lines, evidence = [], []
    for row in matchups[hero]["threats"]:
        enemy = pack.display_hero(row["enemy"])
        reason = row.get("reason")
        text = f"Do not take a fight against {enemy} alone"
        if reason:
            text = f"Respect {enemy}: {reason}"
        lines.append(text)
        evidence.append(
            _evidence(
                f"{pack.display_hero(hero)} is listed as weak against {enemy}.",
                ASSUMED,
                f"draft.matchup.{hero}.{row['enemy']}",
                draft,
            )
        )
    return lines, evidence


def _confidence(
    primary: dict[str, Any],
    backup: dict[str, Any],
    close: bool,
    unknown: list[str],
    draft: DraftPack | None,
    team: str | None,
) -> str:
    if team is None or len(unknown) >= 5:
        return "low"
    if close:
        return "close call"
    margin = primary["score"] - backup["score"]
    level = "strong" if primary["score"] >= 0.65 and margin >= 0.1 else "moderate"
    if primary["missing"] or primary["score"] < 0.45:
        level = "low"
    # Unreviewed tags or missing heroes cap the plan at moderate.
    if level == "strong" and (len(unknown) >= 2 or draft is None or not draft.profiles_reviewed):
        level = "moderate"
    return level


def _next_window(
    template: dict[str, Any], game_time: int | None, pack: PatchPack
) -> dict[str, Any] | None:
    timings = pack.timings
    now = game_time if isinstance(game_time, int) else 0
    options = []
    for objective in template.get("objectives") or []:
        if objective == "tormentor":
            first = int(timings.get("tormentor_first", 900))
            if now < first:
                options.append((first, "Tormentor", objective))
        elif objective in {"roshan", "roshan_late"}:
            start = 900 if objective == "roshan" else 1800
            if now < start:
                options.append((start, "Roshan", objective))
        elif objective == "towers":
            options.append((now, "Push the next tower", objective))
        elif objective == "defend":
            options.append((now, "Defend towers", objective))
    tiers = [int(t) for t in timings.get("neutral_tiers") or [] if int(t) > now]
    if tiers:
        options.append((tiers[0], "Neutral items tier up", "neutral_tier"))
    if not options:
        return None
    at, text, objective = min(options, key=lambda row: row[0])
    return {
        "objective": objective,
        "text": text,
        "at_game_time": at if at > now else None,
        "fact": DERIVED,
    }
