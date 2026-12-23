# Phase 0 sign-off

Filled in by the player. Empty means not done.

```text
Phase: 0          Date:             Dota patch:        App commit:
```

## Tests

| ID | Test | Guide | Passed? | Notes |
|---|---|---|---|---|
| P0-A1 | Messages arrive within 10 seconds | Step 3 | | |
| P0-A2 | With the config file removed and Dota restarted, nothing arrives | Step 4 | | |
| P0-A3 | 20 paused moments match the screen | Step 6 | | |
| P0-A4 | Buy, sell, move, combine and drop can be told apart | Step 3, then game 1 of step 5 | | |
| P0-A4b | Level, ability, lost health, death, respawn and buyback are listed | Step 3, respawn in game 1 of step 5 | | |
| P0-A5 | Every signal is confirmed, absent or unreliable | Step 7 | | |
| P0-A6 | Every enemy field is classified in `policy.yaml` | Step 7, then with the developer | | |
| P0-A7 | Frame-rate loss is under 3% with the chosen GSI rate | Step 8 | | |
| P0-A8 | WGC or DXcam chosen, with numbers | Step 9 | | |
| P0-B | All recordings open, have a continuous clock and hold no Steam ID | Step 7 | | |

## Launch option

- `-gamestateintegration` was in the command line of `dota2.exe` during step 3 (Task Manager): yes / no
- Messages arrived in that run: yes / no

## Numbers

| | Average fps | Slowest 1% fps |
|---|---|---|
| Exclusive Fullscreen, GSI off | | |
| Borderless Window, GSI off (baseline) | | |
| Borderless Window, GSI 0.5, capture off | | |
| Borderless Window, GSI 0.5, capture on | | |
| Borderless Window, GSI 0.1, capture on | | |

- Chosen GSI rate:
- Chosen capture method:
- Is the cost of Borderless Window acceptable, so that an overlay stays possible? yes / no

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
