# Phase 0 sign-off

Filled in from the player's results on 23 December 2026.

```text
Phase: 0          Date: 23 December 2026    Dota patch: 7.42a     App commit: Phase 0 kit on main
```

## Tests

*Relaxed* and *postponed* are not passes of the plan's original test. [Decision 0003](../decisions/0003-shorter-phase-0.md) has the user's approval and the evidence.

| ID | Test | Guide | Passed? | Notes |
|---|---|---|---|---|
| P0-A1 | Messages arrive within 10 seconds | Step 3 | yes | Every recording received data |
| P0-A2 | With the config file removed and Dota restarted, nothing arrives | Step 6 | yes | `verify-off`: no messages in 203 s |
| P0-A3 | 20 paused moments match the screen | - | **Relaxed** to 2 | Both match: Juggernaut at 5:40 and Sniper at 12:27. Compared by the developer agent from the user's screenshots, not with `capture check` |
| P0-A4 | Buy, sell, move, combine and drop can be told apart | Step 3, then game 2 of step 5 | yes | Covered by the bot-game recordings |
| P0-A4b | Level, ability, lost health, death, respawn and buyback are listed | Step 3, respawn in game 3 of step 5 | yes | Includes a respawn without buyback |
| P0-A5 | Every signal is confirmed, absent or unreliable | Step 8 | yes | Enemy positions: *unreliable*, not proven. The feature stays off |
| P0-A6 | Every enemy field is classified in `policy.yaml` | Step 8, then with the developer | yes | Roshan and Aegis player numbers are Red |
| P0-A7 | Frame-rate loss is under 3% with GSI off, 0.5 and 0.1 compared | Step 7 | **Relaxed** to off and 0.1 | Under 3% at 0.1: yes. Off 118.3 fps, on at 0.1 118.8 fps. 0.5 was not measured |
| P0-A8 | WGC or DXcam chosen, with numbers | - | **Postponed** to Phase 8 | Not measured |
| - | Icon matching on the user's own screenshots (plan section 10, step 6) | - | **Postponed** to Phase 8 | Not tested |
| P0-B | All recordings open, have a continuous clock and hold no Steam ID | Step 8 | yes | Four recordings: one demo and three bot games |

## Launch option

- `-gamestateintegration` was in the command line of `dota2.exe` during step 3 (Task Manager): **not done**
- Messages arrived in that run: yes, without relying on the launch option. The config file turns the feed on ([decision 0002](../decisions/0002-the-config-file-turns-gsi-on.md))

## Numbers

All in Borderless Window.

| | Average fps | Slowest 1% fps |
|---|---|---|
| GSI off (baseline) | 118.3 | not recorded on this sheet |
| GSI 0.1, recorder on | 118.8 | not recorded on this sheet |
| GSI 0.5, recorder on (only if 0.1 loses 3% or more) | not measured | |

- Chosen GSI rate: 0.1
- Exclusive Fullscreen: not measured. **It must be compared with Borderless Window before an overlay is built.**

## Decisions only you can make

- Steam Subscriber Agreement, section 4, and recent Dota 2 news read on (date): 23 December 2026
- OpenDota terms read on (date): 23 December 2026
- My conclusion: build the live coach. Ban risk is low if the app only uses filtered GSI, and not zero
- I know that Valve has not approved apps like this one and that an account ban cannot be ruled out. I accept this risk: **yes**, on 23 December 2026
- Existing tools tried (plan section 2.4), and what is missing in them: DotaAssistant is no longer public. None of the remaining tools has role packs, a blueprint, a fair-play filter and a replayable core
- Build fresh or fork DotaAssistant: **build fresh**, reusing MIT-licensed parts of `damaso1123/dota-coach`

## Exit gate

- Hero, inventory, gold and clock are reliable: yes
- Frame-rate loss is acceptable: yes (118.8 against 118.3)
- Remaining risk accepted in writing: yes, 23 December 2026

If one of these is "no", build only the post-game coach.

```text
Decision:  proceed
```
