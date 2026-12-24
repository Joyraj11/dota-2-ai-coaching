# 0016. Local replay parser for fight review

- **Date:** 24 December 2026
- **Status:** accepted
- **Follows:** 0015 item 8

## Problem

OpenDota's parsed match gives each team fight's totals, not the order of events. The
player asked which hero to target, when to use Black King Bar and when to leave a fight.
Those need the replay itself.

## Decision

1. **Clarity 5.2.1 in Java 21** (`tools/replay_parser`). It reads a `.dem` file in about
   five seconds and writes JSON lines: hero-to-hero damage with the target's health and
   team visibility, modifiers one hero put on another (disables, Black King Bar), ability
   and item use, deaths, and every real hero's team, position and health once a second.
   Times are the match clock (pause-adjusted, minus the game start), checked against
   OpenDota's death times to the second.
2. **No build tool.** `python tools/replay_parser/build.py` downloads six pinned jars from
   Maven Central, checks each against its SHA-256, and compiles with `javac`. CI compiles
   it on every push.
3. **Where the replay comes from:** the file the Dota client downloaded
   (`game/dota/replays/<match_id>.dem`, found automatically), a path the player names, or,
   with `--download-replay`, Valve's replay server link from the OpenDota match. Valve
   now serves these zstd-compressed under a `.bz2` name; both formats are unpacked.
4. **What the review adds per fight** (`core/review/replay.py`):
   - whom you hit, and if a healthy hero took your first hits while an enemy at 35% or
     less was within 700 units;
   - every disable that landed, and whether Black King Bar went up after one (or not at
     all while it was ready);
   - the moment a lost fight turned (second ally death) with your health and the heroes
     within 1200 units, when you died after it;
   - whether the hero who killed you was visible to your team when their first damage
     landed, for fight deaths and pick-offs alike.
5. **Visibility is partial.** The combat log marks each event as visible to each team.
   That answers "could you see your killer". It does not show the whole map at the
   moment a choice was made, so the review says so instead of guessing.
6. **Replay-only.** The parser and `core/review/replay.py` never feed live decisions. A
   boundary test checks that no live module imports `core.review`.

## Limits

- Thresholds (700 and 1200 units, 35% health, two ally deaths) are first guesses, to be
  tuned from the player's feedback on real reviews.
- Neutral creeps and summons are left out of the disable list.
