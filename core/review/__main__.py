"""Review a finished match by its match ID.

    python -m core.review 1234567890 --hero sven [--decisions FILE] [--out DIR]
        [--replay FILE | --download-replay | --no-replay]

With the replay parser built (python tools/replay_parser/build.py, Java 21), the
review also reads the replay: the one Dota downloaded, a file you name, or one fetched
from Valve with --download-replay.

The match must be parsed on OpenDota. If it is not, pass --request-parse once,
wait a few minutes, and run again.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.knowledge.pack import load_pack
from core.review.extract import HeroKeys, MatchNotParsed, PlayerNotFound, is_parsed, player_summary
from core.review.findings import review
from core.review.reference import hero_keys, load_reference
from core.review.replay import (
    ReplayError,
    analyse,
    download_replay,
    find_local_replay,
    load_events,
    run_parser,
    unpack,
)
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


def _replay_findings(
    args: argparse.Namespace,
    match: dict,
    summary: dict,
    keys: HeroKeys,
    home: Path,
) -> dict | None:
    """Fight details from the replay file. The review still works without it."""
    folder = home / "replays"
    try:
        path = args.replay or find_local_replay(args.match_id)
        if path is None and args.download_replay:
            print("Downloading the replay from Valve (50 to 100 MB)...")
            path = download_replay(match, folder)
        if path is None:
            print(
                "No replay on this PC: fight details skipped. Download it in the Dota "
                "client (Watch > Replays) or add --download-replay."
            )
            return None
        folder.mkdir(parents=True, exist_ok=True)
        dem = unpack(Path(path), folder)
        print(f"Reading the replay {dem.name}...")
        events_file = run_parser(dem, folder / f"{args.match_id}.coach.jsonl")
        with events_file.open(encoding="utf-8") as handle:
            events = load_events(handle)
        hero = load_pack(args.patch).hero(keys.slug)
        return analyse(events, summary, keys, str(hero.get("name")))
    except ReplayError as error:
        print(f"Replay skipped: {error}")
        return None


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
    parser.add_argument(
        "--replay",
        type=Path,
        default=None,
        help="the match's .dem file; by default the one in Dota's replays folder, if any",
    )
    parser.add_argument(
        "--download-replay",
        action="store_true",
        help="fetch the replay from Valve's replay server when it is not on this PC",
    )
    parser.add_argument("--no-replay", action="store_true", help="skip the replay parser")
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
    out = args.out or (home / "reviews")
    out.mkdir(parents=True, exist_ok=True)
    replay = None if args.no_replay else _replay_findings(args, match, summary, keys, home)
    result = review(
        summary,
        keys,
        load_reference(args.hero),
        decisions=_read_decisions(args.decisions),
        replay=replay,
    )
    stem = f"{args.match_id}.{args.hero}.review"
    (out / f"{stem}.json").write_text(json.dumps(result, indent=2), "utf-8")
    text = to_markdown(result)
    (out / f"{stem}.md").write_text(text, "utf-8")
    print(text)
    print(f"Saved {out / stem}.md and .json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
