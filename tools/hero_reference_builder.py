"""Build a hero reference pack from recent parsed pro matches on OpenDota.

    python tools/hero_reference_builder.py --hero sven [--games 40] [--patch-name 7.42]

Run it occasionally, not during a game: it makes one call per match (OpenDota's free
tier allows about 60 a minute). Replies are cached, so a rerun is cheap.
Writes packs/reference/<hero>.json. Only OpenDota is used (roadmap v3.1 forbids
scraping Dotabuff and Dota2ProTracker).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.knowledge.pack import load_pack  # noqa: E402
from core.review.extract import (  # noqa: E402
    MatchNotParsed,
    PlayerNotFound,
    is_parsed,
    player_summary,
)
from core.review.reference import build_reference, hero_keys, reference_path  # noqa: E402
from core.stats.client import OpenDotaClient, OpenDotaError  # noqa: E402


def patch_ids(client: OpenDotaClient, names: list[str]) -> dict[int, str]:
    rows = client.get("/constants/patch")
    return {int(r["id"]): str(r["name"]) for r in rows if str(r["name"]) in names}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hero", required=True)
    parser.add_argument("--games", type=int, default=40)
    parser.add_argument("--patch", default="7.42a", help="patch pack for hero data")
    parser.add_argument(
        "--patch-name",
        action="append",
        default=None,
        help="OpenDota patch names to keep, for example 7.42 (repeatable)",
    )
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "opendota-cache")
    args = parser.parse_args(argv)

    pack = load_pack(args.patch)
    keys = hero_keys(args.hero, pack)
    client = OpenDotaClient(args.cache, timeout=30.0)
    names = args.patch_name or [args.patch.rstrip("abcdefgh")]
    wanted = patch_ids(client, names)
    listing = client.get(f"/heroes/{keys.hero_id}/matches", keep=lambda _p: False)
    summaries = []
    skipped = {"unparsed": 0, "other_patch": 0, "error": 0}
    for row in listing:
        if len(summaries) >= args.games:
            break
        match_id = int(row["match_id"])
        try:
            match = client.get(f"/matches/{match_id}", keep=is_parsed)
        except OpenDotaError:
            skipped["error"] += 1
            continue
        if wanted and int(match.get("patch") or -1) not in wanted:
            skipped["other_patch"] += 1
            continue
        try:
            summaries.append(player_summary(match, keys))
        except MatchNotParsed:
            skipped["unparsed"] += 1
        except PlayerNotFound:
            skipped["error"] += 1
        print(f"\r{len(summaries)} games", end="", flush=True)
    print()
    reference = build_reference(
        summaries, keys, source="opendota_pro_matches", patches=sorted(set(wanted.values()))
    )
    reference["skipped"] = skipped
    path = reference_path(args.hero)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reference, indent=2, sort_keys=True) + "\n", "utf-8")
    print(f"Wrote {path.relative_to(ROOT)}: {reference['games']} games, skipped {skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
