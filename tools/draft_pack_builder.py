"""Build the draft knowledge pack from the player's draft guide.

    python tools/draft_pack_builder.py [--guide PATH] [--patch 7.42a] [--propose-profiles]

Reads `dota2_hero_draft_guide_<patch>.md` and writes `packs/draft/<patch>/draft.json`.
With `--propose-profiles` it also writes `profiles.proposed.yaml`: composition tags
found by a keyword pass, for the player to review and commit as `profiles.yaml`.

The guide is the player's own reference. Nothing is fetched from the web.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.knowledge.pack import PatchPack, UnknownRecord, load_pack  # noqa: E402

DRAFT_PACK_SCHEMA = 1
FIELDS = {
    "Strengths": "strengths",
    "Weaknesses": "weaknesses",
    "Good with": "good_with",
    "Good against": "good_against",
    "Bad against": "bad_against",
}
HERO_LIST_FIELDS = ("good_with", "good_against", "bad_against")

# Names the guide or a player might use that differ from the patch pack.
ALIASES = {
    "underlord": "npc_dota_hero_abyssal_underlord",
    "abyssal underlord": "npc_dota_hero_abyssal_underlord",
    "nature's prophet": "npc_dota_hero_furion",
    "natures prophet": "npc_dota_hero_furion",
    "furion": "npc_dota_hero_furion",
    "centaur warrunner": "npc_dota_hero_centaur",
    "centaur": "npc_dota_hero_centaur",
    "wraith king": "npc_dota_hero_skeleton_king",
    "clockwerk": "npc_dota_hero_rattletrap",
    "outworld destroyer": "npc_dota_hero_obsidian_destroyer",
    "outworld devourer": "npc_dota_hero_obsidian_destroyer",
    "lifestealer": "npc_dota_hero_life_stealer",
    "timbersaw": "npc_dota_hero_shredder",
    "treant protector": "npc_dota_hero_treant",
    "io": "npc_dota_hero_wisp",
    "magnus": "npc_dota_hero_magnataur",
    "necrophos": "npc_dota_hero_necrolyte",
    "queen of pain": "npc_dota_hero_queenofpain",
    "shadow fiend": "npc_dota_hero_nevermore",
    "windranger": "npc_dota_hero_windrunner",
    "zeus": "npc_dota_hero_zuus",
    "vengeful spirit": "npc_dota_hero_vengefulspirit",
    "anti-mage": "npc_dota_hero_antimage",
    "doom": "npc_dota_hero_doom_bringer",
}

# Composition tags proposed from a hero's Strengths text. Weaknesses are not scanned
# for capabilities: "vulnerable to silence" does not mean the hero has silence.
TAG_KEYWORDS: dict[str, tuple[str, ...]] = {
    "initiation": ("initiation", "initiate", "engage", "blink"),
    "catch": ("catch", "lockdown", "single-target disable", "hex", "reliable stun"),
    "save": ("save", "saves", "protect allies", "protective"),
    "wave_clear": ("wave clear", "wave-clear", "clears waves", "aoe"),
    "push": ("tower pressure", "push", "objective pressure", "siege", "objective"),
    "sustain": ("sustain", "healing", "heal", "regeneration", "lifesteal"),
    "teamfight": ("teamfight", "team fight", "team-wide", "aoe", "area"),
    "pickoff": ("pickoff", "pick-off", "pickoffs", "gank", "roaming", "isolate"),
    "split_push": ("split push", "split-push", "splitpush"),
    "global": ("global",),
    "frontline": ("frontline", "durable", "tank", "large health", "health pool"),
    "anti_heal": ("anti-heal", "anti heal", "healing reduction"),
    "break": ("break",),
    "silence": ("silence",),
    "dispel": ("dispel",),
    "illusions": ("illusion",),
    "summons": ("summon", "familiar", "spiderling", "wolves", "units"),
    "burst_magic": ("magic burst", "magic damage", "magical burst", "nuke", "spell burst"),
    "burst_physical": ("physical burst", "physical damage", "right-click", "crit", "cleave"),
    "channelled": ("channel",),
}
SCALING_KEYWORDS = {
    "early": ("early tempo", "early pressure", "dominant early", "lane dominance", "snowball"),
    "late": ("late-game", "late game", "scaling", "scales", "hard carry", "excess farm"),
}
# Pack knowledge that may add a tag on its own (curated or specific enough).
STANDALONE_SUPPORT = {
    "role:Initiator": "initiation",
    "role:Durable": "frontline",
    "role:Pusher": "push",
    "threat:save_ally": "save",
    "threat:heal_reduction": "anti_heal",
    "threat:illusions": "illusions",
}
# Pack knowledge that only strengthens a tag the keyword pass already found.
# Nuker and Disabler cover most of the roster, so they never add a tag alone.
CORROBORATE = {
    "role:Nuker": "burst_magic",
    "role:Disabler": "catch",
    "threat:magic_burst": "burst_magic",
    "threat:physical_burst": "burst_physical",
    "threat:chain_stun": "catch",
    "threat:high_sustain": "sustain",
    "threat:summons": "summons",
}

# The "Fast draft checks" table as rules. Keyed by the problem text in the guide.
CHECKS: dict[str, dict[str, Any]] = {
    "Illusion or summon overload": {
        "id": "illusions_summons",
        "trigger": {"any_tags": ["illusions", "summons"], "min_heroes": 1},
        "answer_tags": ["wave_clear", "teamfight"],
    },
    "High healing or regeneration": {
        "id": "high_sustain",
        "trigger": {"any_tags": ["sustain"], "min_heroes": 2},
        "answer_tags": ["anti_heal"],
    },
    "Mobile backline or split push": {
        "id": "mobile_split",
        "trigger": {"any_tags": ["split_push"], "min_heroes": 1},
        "answer_tags": ["global", "silence", "pickoff"],
    },
    "Channelled teamfight ultimates": {
        "id": "channelled_ults",
        "trigger": {"any_tags": ["channelled"], "min_heroes": 1},
        "answer_tags": ["catch", "silence"],
    },
    "Physical right-click carry": {
        "id": "physical_carry",
        "trigger": {"any_tags": ["burst_physical"], "min_heroes": 1, "roles": [1]},
        "answer_tags": ["save", "initiation"],
    },
    "Fragile supports": {
        "id": "fragile_supports",
        "trigger": {"roles": [4, 5], "without_tags": ["frontline"], "min_heroes": 2},
        "answer_tags": ["initiation", "pickoff"],
    },
    "Tanky strength frontliners": {
        "id": "tanky_frontline",
        "trigger": {"any_tags": ["frontline"], "min_heroes": 2},
        "answer_tags": ["anti_heal", "break"],
    },
    "Weak wave clear": {
        "id": "weak_wave_clear",
        "trigger": {"team_lacks_tags": ["wave_clear"]},
        "answer_tags": ["summons", "push", "split_push"],
    },
    "Heavy magic burst": {
        "id": "heavy_magic",
        "trigger": {"any_tags": ["burst_magic"], "min_heroes": 3},
        "answer_tags": ["save", "dispel"],
    },
    "Strong save supports": {
        "id": "strong_saves",
        "trigger": {"any_tags": ["save"], "min_heroes": 2},
        "answer_tags": ["silence", "catch"],
    },
}

BOLD = re.compile(r"\*\*([^*]+)\*\*")
COUNTER_WORDS = re.compile(r"\b(against|punish\w*|counter\w*)\b")


class DraftBuildError(ValueError):
    pass


def resolve_hero(name: str, pack: PatchPack) -> str | None:
    text = name.strip()
    alias = ALIASES.get(text.lower())
    if alias and alias in pack.heroes:
        return alias
    found = pack.hero(text)
    if isinstance(found, UnknownRecord):
        return None
    return str(found["name"])


def _split_entries(text: str) -> tuple[list[tuple[str, str | None]], str | None]:
    """Bold names with their own bracketed reason, plus a shared reason after a dash."""
    shared = None
    head = text
    for dash in (" — ", " - ", " – "):
        if dash in text:
            head, shared = text.split(dash, 1)
            shared = shared.strip().rstrip(".") or None
            break
    entries: list[tuple[str, str | None]] = []
    for match in BOLD.finditer(head):
        rest = head[match.end() :]
        reason = None
        bracket = re.match(r"\s*\(([^)]*)\)", rest)
        if bracket:
            reason = bracket.group(1).strip()
        entries.append((match.group(1).strip(), reason))
    return entries, shared


def parse_guide(text: str, pack: PatchPack) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    body, _, tail = text.partition("## Fast draft checks")
    heroes: dict[str, Any] = {}
    errors: list[str] = []
    sections = re.split(r"^### ", body, flags=re.M)[1:]
    for section in sections:
        lines = section.splitlines()
        title = lines[0].strip()
        key = resolve_hero(title, pack)
        if key is None:
            errors.append(f"unknown hero heading: {title}")
            continue
        if key in heroes:
            errors.append(f"duplicate hero heading: {title}")
            continue
        entry: dict[str, Any] = {"display": title}
        for line in lines[1:]:
            found = re.match(r"-\s*\*\*([^*]+):\*\*\s*(.*)$", line.strip())
            if not found or found.group(1) not in FIELDS:
                continue
            field = FIELDS[found.group(1)]
            value = found.group(2).strip()
            if field in HERO_LIST_FIELDS:
                named, shared = _split_entries(value)
                resolved = []
                for name, reason in named:
                    hero_key = resolve_hero(name, pack)
                    if hero_key is None:
                        errors.append(f"{title} {field}: unknown hero {name!r}")
                        continue
                    resolved.append({"hero": hero_key, "reason": reason or shared})
                entry[field] = resolved
                entry[f"{field}_text"] = BOLD.sub(r"\1", value)
            else:
                entry[field] = value
        missing = [f for f in FIELDS.values() if f not in entry]
        if missing:
            errors.append(f"{title}: missing {', '.join(missing)}")
        heroes[key] = entry
    if errors:
        raise DraftBuildError("\n".join(errors))
    return heroes, parse_checks(tail, pack)


def parse_checks(text: str, pack: PatchPack) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 3 or cells[0] in {"Enemy draft problem", ""} or set(cells[0]) <= {"-"}:
            continue
        problem, provide, examples = cells
        mapped = CHECKS.get(problem)
        if mapped is None:
            raise DraftBuildError(f"fast draft check has no rule mapping: {problem!r}")
        heroes = []
        for name in examples.split(","):
            key = resolve_hero(name, pack)
            if key is None:
                raise DraftBuildError(f"fast draft check {problem!r}: unknown hero {name!r}")
            heroes.append(key)
        rules.append(
            {
                "id": mapped["id"],
                "problem": problem,
                "answer_text": provide,
                "trigger": mapped["trigger"],
                "answer_tags": mapped["answer_tags"],
                "example_heroes": heroes,
            }
        )
        if len(rules) > len(CHECKS):
            break
    if len(rules) != len(CHECKS):
        found = {rule["problem"] for rule in rules}
        missing = sorted(set(CHECKS) - found)
        raise DraftBuildError(f"fast draft checks missing: {missing}")
    return rules


def propose_profiles(heroes: dict[str, Any], pack: PatchPack) -> dict[str, Any]:
    """Keyword pass. Output is a proposal for the player, never loaded as-is."""
    out: dict[str, Any] = {}
    for key in sorted(heroes):
        entry = heroes[key]
        # A clause about what the hero beats ("excellent against illusion armies")
        # describes the enemy, not this hero's toolkit.
        clauses = re.split(r"[;.]", str(entry.get("strengths", "")).lower())
        strengths = "; ".join(c for c in clauses if not COUNTER_WORDS.search(c))
        weaknesses = str(entry.get("weaknesses", "")).lower()
        known = {f"role:{r}" for r in (pack.heroes.get(key) or {}).get("roles") or []}
        known |= {f"threat:{t}" for t in pack.hero_tags.get(key) or {}}
        tags: dict[str, int] = {}
        for tag, words in TAG_KEYWORDS.items():
            if any(word in strengths for word in words):
                tags[tag] = 1
        for source, tag in STANDALONE_SUPPORT.items():
            if source in known:
                tags[tag] = min(2, tags.get(tag, 0) + 1)
        for source, tag in CORROBORATE.items():
            if source in known and tag in tags:
                tags[tag] = 2
        scaling = "mid"
        if any(word in strengths for word in SCALING_KEYWORDS["late"]):
            scaling = "late"
        elif any(word in strengths for word in SCALING_KEYWORDS["early"]):
            scaling = "early"
        if "needs farm" in weaknesses or "needs items" in weaknesses:
            scaling = "late" if scaling != "early" else scaling
        if "falls off" in weaknesses or "falls sharply" in weaknesses:
            scaling = "early"
        out[key] = {
            "display": entry["display"],
            "tags": dict(sorted(tags.items())),
            "scaling": scaling,
        }
    return out


def build(guide: Path, patch: str) -> dict[str, Any]:
    # Hash with LF line endings so the value is the same on every checkout.
    text = guide.read_bytes().decode("utf-8").replace("\r\n", "\n")
    raw = text.encode("utf-8")
    pack = load_pack(patch)
    heroes, checks = parse_guide(text, pack)
    snapshot = re.search(r"\*\*Roster snapshot:\*\*\s*([^\n]+)", text)
    return {
        "schema": DRAFT_PACK_SCHEMA,
        "patch": patch,
        "source": {
            "id": f"draft_guide@{patch}",
            "file": guide.name,
            "sha256_lf": hashlib.sha256(raw).hexdigest(),
            "date": snapshot.group(1).strip() if snapshot else None,
            "kind": "assumed",
        },
        "aliases": dict(sorted(ALIASES.items())),
        "heroes": dict(sorted(heroes.items())),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patch", default="7.42a")
    parser.add_argument("--guide", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--propose-profiles", action="store_true")
    args = parser.parse_args(argv)
    guide = args.guide or ROOT / f"dota2_hero_draft_guide_{args.patch}.md"
    out_dir = args.out or ROOT / "packs" / "draft" / args.patch
    try:
        data = build(guide, args.patch)
    except DraftBuildError as error:
        print(f"draft pack not built:\n{error}", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "draft.json").write_text(
        json.dumps(data, indent=1, ensure_ascii=False, sort_keys=False) + "\n", "utf-8"
    )
    if args.propose_profiles:
        pack = load_pack(args.patch)
        proposal = {
            "schema": 1,
            "patch": args.patch,
            "status": "proposed",
            "source": data["source"]["id"],
            "note": "Keyword proposal. Review, edit, set status: reviewed, save as profiles.yaml.",
            "heroes": propose_profiles(data["heroes"], pack),
        }
        path = out_dir / "profiles.proposed.yaml"
        path.write_text(yaml.safe_dump(proposal, sort_keys=False, allow_unicode=True), "utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return write_report(out_dir, args.patch)


def write_report(out_dir: Path, patch: str) -> int:
    from core.draft import DraftPackError, validate_draft_pack
    from core.draft.pack import load_draft_pack

    try:
        draft = load_draft_pack(patch, root=out_dir.parents[1])
        report = validate_draft_pack(draft, load_pack(patch))
    except DraftPackError as error:
        print(f"draft pack is invalid:\n{error}", file=sys.stderr)
        return 1
    (out_dir / "validation_report.json").write_text(json.dumps(report, indent=1) + "\n", "utf-8")
    print(
        f"{report['heroes']} heroes, {report['checks']} checks, "
        f"profiles {report['profiles_status']}; "
        f"{len(report['mixed_matchups'])} mixed matchups, "
        f"{len(report['ally_and_enemy'])} ally-and-enemy pairs, "
        f"{len(report['asymmetries'])} asymmetries (see validation_report.json)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
