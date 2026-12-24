# Next steps on the gaming laptop

Instructions for the coding agent on the laptop that has Dota 2. Do one task at a time,
in order. Finish each task, report its result to the player, and wait for the player to
say "next" before starting the following task.

## Background

- Branch: `roadmap-v3.1`.
- Round 1 (done by the player): tests passed, and a bot game found three problems. Next
  item said Wraith Band for Sven at 6:53. The Now line said to farm for Power Treads, which
  were already owned. The match plan was vague. All three are fixed in this round; see
  the commit "Fix the bot-game issues".
- New this round:
  - Sven's build order and a job per game phase (`packs/heroes/sven.yaml`);
  - the Java replay parser for fight details (decision 0016);
  - tests for Phases 4, 5 and 7.
- Read `docs/decisions/0009` to `0016` (and the roadmap v3.1, if the player has copied it
  to this laptop; it is no longer in the repository)
  before changing behaviour. The key rules:
  - Rules decide and the LLM never does.
  - Live decisions use only what the player's own client can observe.
  - At most one interruption per minute.
  - Replay-only code (`core/review`) is never imported by live code.
- Lint: `ruff check .` and `ruff format --check .` (line length 100).
- Do not close, merge or comment on pull requests, and do not push to `main`, without the
  player's explicit go-ahead. Commit fixes to `roadmap-v3.1` and push when the player
  agrees.
- **Never commit plan or roadmap documents.** The player keeps them out of the
  repository.

---

## Task 1: Update and run the tests

```text
git pull
.venv\Scripts\pip install -e ".[dev]"
cd dashboard && npm ci && npm run build && cd ..
.venv\Scripts\python tools/test.py --through 7
.venv\Scripts\ruff check . && .venv\Scripts\ruff format --check .
```

`pip install` brings in `zstandard`, a new dependency. If tests fail, fix the code, not
the test, unless the test checks behaviour this round deliberately changed. Explain each
fix to the player.

**Report:** pass and fail counts, and any fixes.

---

## Task 2: Install Java 21 and build the replay parser

```text
winget install Microsoft.OpenJDK.21
```

Open a new terminal so `java` is on PATH, then check it with `java -version`. It must
say 21 or newer. Then build:

```text
.venv\Scripts\python tools/replay_parser/build.py
```

It downloads six jars from Maven Central, checks their SHA-256, and compiles. The jars go
to `tools/replay_parser/lib/` and the classes to `tools/replay_parser/build/`. Both folders
are git-ignored.

**Report:** the Java version and whether the build succeeded.

---

## Task 3: Bot game again, checking the fixes

Start the coach (`.venv\Scripts\python -m core`) and open `http://127.0.0.1:47630/`. The
player starts a bot match as Sven, position 1. Ask the player to check:

1. **Confirm screen:** Mode now defaults to Normal. Enter the heroes and press save. The
   "Lineup not saved" warning must disappear.
2. **Match plan:** it shows:
   - "My job now (early game)" with Sven's laning job (last hit, take nearby camps when
     the wave is pushed);
   - "In this team plan", the role's part in the team plan;
   - "Next core item" (Mask of Madness, with the pro timing);
   - "Next power spike".

   The job should change at 15:00 (mid game) and at 35:00 (late game).
3. **Next item:**
   - Boots first, then Mask of Madness from about 5:00. Never Wraith Band.
   - After Mask of Madness: Echo Sabre, then Blink, then BKB.
   - A real counter can still come first, for example BKB against heavy disables in mid
     game.
4. **Now line:**
   - A farming message names Mask of Madness, Blink or BKB, never Power Treads.
   - It reads as plain advice ("…: N gold to go, about N min. Keep farming lanes and
     camps until you have it").
   - It disappears as soon as the item is bought.
   - It hides while the game is paused.

**Report:** what the player saw for each point. Note anything still wrong or confusing in
their words. Fix clear bugs; ask before changing behaviour.

---

## Task 4: Real Sven game, then the review with the replay

1. The player plays a real match as Sven with the coach running, then gives the match ID.
2. In the Dota client, the player downloads the replay: Watch > Replays, or the match in
   their history > Download Replay.
3. Run:

   ```text
   .venv\Scripts\python -m core.review <match_id> --hero sven --decisions <path to the game's .decisions.jsonl>
   ```

   - It finds the downloaded replay in Dota's `replays` folder by itself.
   - If it says the replay is not on this PC, add `--download-replay`.
   - If OpenDota has not parsed the match, run once with `--request-parse`, wait about 5
     minutes, and run again.
4. Show the player the review. It is printed and saved to `reviews/` in the kit folder.
   Each fight now lists whom Sven hit, the disables he took, when BKB and God's Strength
   went up, and when he died. Ask, finding by finding: right, wrong, or useless?
5. Check these closely, because they have never run on the player's own data:
   - `--decisions` (the "Coach said …" lines);
   - finding the local replay;
   - the "when to leave" finding (`bail_moment`);
   - the "weaker target in reach" finding (`target_choice`).

**Report:** the player's verdict on each finding, and every finding they called wrong or
useless with their reason. Save that list as `docs/test-reports/review-feedback-1.md`.
The thresholds in `core/review/replay.py` will be tuned from it: 700 and 1200 units, 35%
health, two ally deaths.

---

## Task 5: Ask the player what is next

Options to offer:

- **Tune the review** from the Task 4 feedback.
- **A "Review match" box on the dashboard,** wrapping `core/review` behind an API route.
- **More heroes:** build a reference pack (`tools/hero_reference_builder.py --hero <slug>`)
  and add `build_path`, `spikes` and `phases` to that hero's yaml.

Build only what the player chooses.
