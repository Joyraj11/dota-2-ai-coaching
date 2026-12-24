"""Review a finished match by its match ID.

    python -m core.review 1234567890 --hero sven [--decisions FILE] [--out DIR]

The match must be parsed on OpenDota. If it is not, pass --request-parse once,
wait a few minutes, and run again.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.knowledge.pack import load_pack
from core.review.extract import MatchNotParsed, PlayerNotFound, is_parsed, player_summary
from core.review.findings import review
from core.review.reference import hero_keys, load_reference
from core.review.report import to_markdown
from core.stats.client import OpenDotaClient, OpenDotaError


def _home() -> Path:
    try:
        from capture_kit.gsi_config import kit_home

        return Path(kit_home())
    except Exception:  # noqa: BLE001 - the review must work without the capture kit
        return Path.home() / ".dota-coach"


def _read_decisions(path: Path | None) -> list[dict]:
    if path is None or not path.is_file():
        return []
    rows = []
    for line in path.read_text("utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Post-game review from an OpenDota match ID")
    parser.add_argument("match_id", type=int)
    parser.add_argument("--hero", required=True, help="hero slug, for example sven")
    parser.add_argument("--patch", default="7.42a")
    parser.add_argument(
        "--decisions",
        type=Path,
        default=None,
        help="the game's .decisions.jsonl, to check live messages",
    )
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--request-parse", action="store_true", help="ask OpenDota to parse the replay, then exit"
    )
    args = parser.parse_args(argv)

    home = _home()
    client = OpenDotaClient(home / "opendota-cache")
    if args.request_parse:
        reply = client.post(f"/request/{args.match_id}")
        print(f"Parse requested: {reply}. Run the review again in a few minutes.")
        return 0
    pack = load_pack(args.patch)
    keys = hero_keys(args.hero, pack)
    try:
        # Only a parsed match is cached: an unparsed one must be fetched again later.
        match = client.get(f"/matches/{args.match_id}", keep=is_parsed)
        summary = player_summary(match, keys)
    except MatchNotParsed:
        print(
            "OpenDota has not parsed this match yet. Run with --request-parse, "
            "wait a few minutes, then try again."
        )
        return 2
    except PlayerNotFound:
        print(f"{args.hero} is not in match {args.match_id}.")
        return 2
    except OpenDotaError as error:
        print(f"OpenDota error: {error}. Private or very new matches may not be available.")
        return 2
    result = review(
        summary, keys, load_reference(args.hero), decisions=_read_decisions(args.decisions)
    )
    out = args.out or (home / "reviews")
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{args.match_id}.{args.hero}.review"
    (out / f"{stem}.json").write_text(json.dumps(result, indent=2), "utf-8")
    text = to_markdown(result)
    (out / f"{stem}.md").write_text(text, "utf-8")
    print(text)
    print(f"Saved {out / stem}.md and .json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
