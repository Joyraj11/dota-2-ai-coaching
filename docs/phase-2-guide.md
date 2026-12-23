# Phase 2 checks on your PC

Use the Phase 2 branch, or `main` after it is merged. Hero demo and bot games only. Do not use this in a game against people.

You need about 20 minutes. Use Borderless Window and Alt+Tab, as before.

## Before you start

1. Download the ZIP of this branch and extract it, for example to `C:\dota-kit`. Open that folder in PowerShell.
2. Install the coach into the kit's Python:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
```

If `.venv` is missing, run `.\capture status` once, then the line above.

3. Close Dota. Run `.\capture setup --rate 0.1` and type `y`. Start Dota again.

Do not run `.\capture record` at the same time as the coach. Both use port 47630.

## Check 1. Bot game with the dashboard (P2-B6)

1. In PowerShell, start the coach and leave that window open:

```powershell
.\.venv\Scripts\python.exe -m core
```

It prints `Dashboard: http://127.0.0.1:47630/`.

2. Open that address in the browser. Use `127.0.0.1`, not `localhost`.
3. Start a bot game. Alt+Tab to the dashboard.
4. On the confirm screen, check that your own hero and side are filled in and locked. Choose your role and mode. Search for the other heroes, save, then correct one hero and save again. The correction must stay while the clock keeps updating.
5. Play about 8 to 10 minutes. Watch gold, items, clock and timers. Pause once and check that the timers stop.
6. Note hero, gold, items and clock at one paused moment, then compare them with the dashboard.

Pass: the dashboard stays usable, the correction is kept, pause freezes the timers, and the paused values match the screen.

Frame rate: Phase 0 already measured GSI at 0.1. If this game feels worse than those runs, stop and say so.

## Check 2. Phone stays off

With the coach running, do not pass `--phone`. A phone on the same Wi-Fi must not open the dashboard.

## After the game

Stop the coach with Ctrl+C. Leave the feed on only if you will test again soon. Otherwise run `.\capture setup --remove`.

## What to send back

- whether the dashboard stayed usable
- the paused clock, gold, items and hero, from the screen and from the dashboard
- whether the wrong-hero correction stayed
- whether timers stopped while paused
- any crash or stale banner
