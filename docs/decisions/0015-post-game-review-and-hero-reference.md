# 0015. Post-game review by match ID, and a hero reference pack

- **Date:** 24 December 2026
- **Status:** accepted
- **Roadmap:** v3.1 section 9 (Phase 7), brought forward

## Problem

The live coach sees only the player's own hero, so it cannot judge fights: whom to hit,
when to use Black King Bar, when to leave. A replay contains all ten heroes. The player
also wants advice to learn from how strong players use the same hero.

## Decision

1. **Phases everywhere.** One split (`core/phases.py`): early before 15:00, mid before
   35:00, late after. Every live candidate and recommendation carries `game_phase`, and
   every review finding is grouped by phase.
2. **Review by match ID.** `python -m core.review <match_id> --hero sven` reads the
   OpenDota parsed match. Unparsed matches are not cached; `--request-parse` asks
   OpenDota to parse. The review writes Markdown and JSON to `<kit home>/reviews/`.
3. **Hero reference pack.** `tools/hero_reference_builder.py --hero sven` summarises
   recent parsed pro matches for the hero on the current patch into
   `packs/reference/<hero>.json`: item timing quartiles, last hits, net worth, deaths
   per phase, and fight habits, each with its sample size. Sven first.
4. **What pros did is not proof of what was right.** Reference numbers are assumed
   knowledge. Findings say "the reference range is", never "you were wrong".
5. **Could the player know?** Each finding says whether it rests on what the player
   could see (own items and cooldowns, the kill feed) or on vision we do not have.
6. **Results are context.** A won fight or game never marks a choice right.
7. **Strict separation.** `core/review` is replay-only and is never imported by
   `core/decide`, `core/attention` or the live pipeline.
8. **Local replay parser next, in Java.** OpenDota gives per-fight totals but not the
   order of events, targets per fight, positions or fog. A Clarity-based parser (Java 17)
   reading the downloaded `.dem` will add: target choice per fight, the moment Black
   King Bar went up against which disable, health and position when it was time to
   leave, and team vision. The player approved installing Java.

## Limits

- OpenDota's free tier allows about 60 calls a minute. The reference builder makes one
  call per match and caches parsed replies.
- Private or very new matches may not be available until parsed.
- Only OpenDota is used. Dotabuff and Dota2ProTracker stay forbidden.
