# Phase 0 sign-off

Filled in by the player. Empty means not done.

```text
Phase: 0          Date:             Dota patch:        App commit:
```

## Tests

*Relaxed* and *postponed* are not passes of the plan's original test. [Decision 0003](../decisions/0003-shorter-phase-0.md) has the user's approval and the evidence.

| ID | Test | Guide | Passed? | Notes |
|---|---|---|---|---|
| P0-A1 | Messages arrive within 10 seconds | Step 3 | | |
| P0-A2 | With the config file removed and Dota restarted, nothing arrives | Step 6 | | |
| P0-A3 | 20 paused moments match the screen | - | **Relaxed** to 2 | Both match: Juggernaut at 5:40 and Sniper at 12:27. Compared by the developer agent from the user's screenshots, not with `capture check` |
| P0-A4 | Buy, sell, move, combine and drop can be told apart | Step 3, then game 2 of step 5 | | |
| P0-A4b | Level, ability, lost health, death, respawn and buyback are listed | Step 3, respawn in game 3 of step 5 | | |
| P0-A5 | Every signal is confirmed, absent or unreliable | Step 8 | | Enemy positions: *unreliable*, not proven. The feature stays off |
| P0-A6 | Every enemy field is classified in `policy.yaml` | Step 8, then with the developer | | |
| P0-A7 | Frame-rate loss is under 3% with GSI off, 0.5 and 0.1 compared | Step 7 | **Relaxed** to off and 0.1 | Under 3% at 0.1: yes / no. If no, 0.5 was measured: |
| P0-A8 | WGC or DXcam chosen, with numbers | - | **Postponed** to Phase 8 | Not measured |
| - | Icon matching on the user's own screenshots (plan section 10, step 6) | - | **Postponed** to Phase 8 | Not tested |
| P0-B | All recordings open, have a continuous clock and hold no Steam ID | Step 8 | | |

## Launch option

- `-gamestateintegration` was in the command line of `dota2.exe` during step 3 (Task Manager): yes / no
- Messages arrived in that run: yes / no

## Numbers

All in Borderless Window.

| | Average fps | Slowest 1% fps |
|---|---|---|
| GSI off (baseline) | | |
| GSI 0.1, recorder on | | |
| GSI 0.5, recorder on (only if 0.1 loses 3% or more) | | |

- Chosen GSI rate:
- Exclusive Fullscreen: not measured. **It must be compared with Borderless Window before an overlay is built.**

## Decisions only you can make

- Steam Subscriber Agreement, section 4, and recent Dota 2 news read on (date):
- OpenDota terms read on (date):
- My conclusion:
- I know that Valve has not approved apps like this one and that an account ban cannot be ruled out. I accept this risk: yes / no
- Existing tools tried (plan section 2.4), and what is missing in them:
- Build fresh or fork DotaAssistant:

## Exit gate

- Hero, inventory, gold and clock are reliable: yes / no
- Frame-rate loss is acceptable: yes / no
- Remaining risk accepted in writing: yes / no

If one of these is "no", build only the post-game coach.

```text
Decision:  proceed / fix first / stop
```
