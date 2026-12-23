# 0003. A shorter Phase 0

- **Date:** 23 December 2026
- **Status:** approved by the user
- **Code:** `tools/capture_kit/report.py` (`RELAXATIONS`), `docs/phase-0-guide.md`

## Problem

The plan (sections 10 and 11) asks for more manual testing than the user wants to do for a tool on one PC. A test that is skipped in silence would look like a pass later.

## Decision

The user approved these changes. **None of them is a pass of the original test.** The sign-off sheet records them as relaxed or postponed.

| Test | The plan asks | Approved instead | What stays unproven |
|---|---|---|---|
| P0-A3 | 20 paused moments match the screen | 2 moments, both done | Situations that neither moment shows, such as being dead, holding the Aegis or a late game |
| P0-A7 | Frame rate with GSI off, on at 0.5 and on at 0.1 | GSI off and 0.1 only. 0.5 only if 0.1 loses 3% or more | The cost of 0.5, and the cost of GSI without the recorder running |
| P0-A8 | WGC and DXcam measured, one chosen | Postponed to Phase 8 | Everything about screen capture on this PC. [Instructions](../capture-methods-phase-8.md) |
| Icon matching (plan section 10, Phase 0, step 6; no test number) | Tested on the user's own bot-game screenshots | Postponed to Phase 8 | Whether item icons can be recognised at all at this resolution |

The method for P0-A7 is otherwise the plan's: the same scene, 5 minutes per run, three runs per condition in alternating order, 3% as the limit.

The guide also changed where the plan sets no number: three bot games of about 10 minutes instead of four of at least 20. The plan's three heroes, three roles and both sides still apply.

## Evidence for P0-A3

The developer agent compared the user's screenshots with the recordings. The user did not run `capture check`, so the automatic report does not count these moments.

| Recording | Clock | Compared with the screenshot | Result |
|---|---|---|---|
| `20261223-144146-bot-1`, Juggernaut, Dire | 5:40 | Clock, day or night, score, hero, level, health, mana, gold, last hits, denies, K/D/A, all inventory slots, teleport scroll, neutral item, ability levels | All match |
| `20261223-153654-bot-1`, Sniper, Radiant | 12:27 | The same values, plus stash, ability charges and living enemy heroes on the minimap | All match |

Net worth is on the screen but Dota does not send it. The recordings and screenshots are not in this repository.

## Required before an overlay is built

**Measure the frame rate in Exclusive Fullscreen against Borderless Window first.** An overlay needs Borderless Window (Phase 6), and nobody has measured what that mode costs on this PC. An earlier guide had this comparison. The short frame-rate test leaves it out, because all its runs are in Borderless Window.

## Not relaxed: enemy positions

The Sniper recording suggests that Dota sends an enemy only while the player can see it. At 12:27, two living enemies were missing from both the minimap and the data. But an enemy may stay in the data for one or two seconds after it disappears, and no screenshot shows that moment. So this stays **not proven**, the report says so, and the feature stays off (`minimap_enemy_markers: false` in `policy.yaml`). [Decision 0001](0001-discover-fields-without-storing-values.md) says what happens if a hidden enemy is ever found.
