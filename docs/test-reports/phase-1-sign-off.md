# Phase 1 sign-off

Automated stages. Manual P1-B5 needs a live bot game on the player's PC.

```text
Phase: 1          Date: 23 December 2026    Dota patch: 7.42a     App commit: this branch
Stage A:  passed 30 / 30      Stage B:  passed 9 / 9      Stage C:  Phase 0 automated tests passed
Manual tests done by: not yet. P1-B5 is a live bot game.
Exit gate met (section 10): pending the live bot game
Policy check, no Red data: yes, in automated tests
```

## What the user still needs to test on the PC

1. Start the pipeline with `python -m core` after `.\capture setup`, play a bot game, and confirm a recording is written.
2. Replay that live recording and check that the final hero, items, K/D/A and last hits match the end of the game.
3. Spectate a bot game and confirm coaching stays off.
4. Pause for longer than 15 seconds and confirm the state does not go stale.
