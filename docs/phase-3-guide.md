# Phase 3 checks on your PC

Use the Phase 3 branch, or `main` after it is merged. Hero demo and bot games only. Do not use this in a game against people.

You need about 20 minutes. Use Borderless Window and Alt+Tab, as before.

## Before you start

Install the local model first. Follow [`docs/local-model-windows.md`](local-model-windows.md). The default model is `qwen2.5:7b`. If it is missing, the dashboard says **Local model is not installed** and does not fall back to the old scoring rules.

1. Download the ZIP of this branch and extract it, for example to `C:\dota-kit`. Open that folder in PowerShell.
2. Install the coach into the kit's Python:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
```

If `.venv` is missing, run `.\capture status` once, then the line above.

3. Close Dota. Run `.\capture setup --rate 0.1` and type `y`. Start Dota again.

Do not run `.\capture record` at the same time as the coach. Both use port 47630.

## Check 1. Bot game with item advice

1. In PowerShell, start the coach and leave that window open:

```powershell
.\.venv\Scripts\python.exe -m core
```

It prints `Dashboard: http://127.0.0.1:47630/`.

2. Open that address in the browser. Use `127.0.0.1`, not `localhost`.
3. Start a bot game. Alt+Tab to the dashboard.
4. On the confirm screen, check that your own hero is locked. Each hero should show a guessed role marked as a guess. Correct at least one wrong role, choose mode, and save.
5. Confirm that inventory slots read as Inventory 1, Backpack 1, Town Portal, and so on, not `slot0`.
6. Read the next-item recommendation and its reasons. It should say that the local model picked the item, and that no enemy items have been entered. If the headline is **Local model is not installed**, stop and finish the Ollama install.
7. Tap one enemy item button. The entry must show as entered, and the advice or its reasons should change. Undo it and check that the entry disappears.
8. Play about 8 to 10 minutes. Buy the recommended item when you can and check that the advice moves on.

Pass: role guesses are visible and a correction stays, item advice is readable, enemy item taps are marked entered, and unknown enemy items are stated until you enter them.

Earthshaker mid check: play Earthshaker, choose position 2. After Boots, Bottle, Blink, Soul Ring, Kaya and Magic Wand, around 15:28, against Drow, Dazzle, Axe, Zeus and Warlock, read the next item the local model names. The old coach said Tranquil Boots. Note what this model says. There is no hand-written rule that forces Sange, BKB, Aghs or Shiva's.

## Check 2. Phone stays off

With the coach running, do not pass `--phone`. A phone on the same Wi-Fi must not open the dashboard.

## After the game

Stop the coach with Ctrl+C. Leave the feed on only if you will test again soon. Otherwise run `.\capture setup --remove`.

## What to send back

- whether role guesses and your correction stayed
- the recommended item and whether buying it moved the advice on
- whether an enemy item tap was marked entered
- any crash or stale banner
