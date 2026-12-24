# Next steps on the gaming laptop

Instructions for the coding agent on the laptop that has Dota 2. Do one task at a time,
in order. Finish each task, report its result to the player, and wait for the player to
say "next" before starting the following task.

## Background

- Branch: `roadmap-v3.1`. It holds roadmap v3.1 Sprints 0 to 7 (draft pack, blueprint,
  decision engine, attention manager) and the post-game review (decision 0015).
- All of this was written on a laptop without Dota, fastapi or uvicorn. The Phase 0 to 2
  tests and the live app have **never run** on this code. Expect some fixes.
- Read `dota2_ai_coach_development_roadmap_v3.1.md` and `docs/decisions/0009` to `0015`
  before changing behaviour. The key rules:
  - Rules decide and the LLM never does.
  - Live decisions use only what the player's own client can observe.
  - At most one interruption per minute.
  - Replay-only code (`core/review`) is never imported by `core/decide`.
- Lint: `ruff check .` and `ruff format --check .` (line length 100).
- Do not close, merge or comment on pull requests, and do not push to `main`, without the
  player's explicit go-ahead. Commit fixes to `roadmap-v3.1` and push when the player
  agrees.

---

## Task 1: Set up and run the automated tests

```text
git fetch
git checkout roadmap-v3.1
git pull
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
cd dashboard && npm ci && npm run build && cd ..
.venv\Scripts\python tools/test.py --through 3
.venv\Scripts\ruff check . && .venv\Scripts\ruff format --check .
```

- If tests fail, find the cause and fix the code, not the test, unless the test
  checks old behaviour that roadmap v3.1 deliberately changed. Explain each fix to the
  player.
- Also confirm `python -c "import core.api.app"` works. It could not be checked before.

**Report:** pass and fail counts before and after fixes, and what was changed.

---

## Task 2: Bot game with the live coach

1. Start the coach: `.venv\Scripts\python -m core`. Open `http://127.0.0.1:47630/`.
2. The player starts a bot match as Sven and enters the heroes on the confirm screen.
3. Ask the player to check, and note their answers:
   - The **Match plan** panel fills in once the heroes are entered. It changes after
     something big: a tower falls, Roshan dies, a run of kills.
   - The **Now** line shows at most one message a minute. It stays quiet while the player
     is dead (except buy advice) and while the game is paused.
   - The **Next item** panel still works.
   - The **Useful** and **Not useful** buttons on the Now line work.
4. After the game, check the recordings folder. It should hold `<name>.blueprint.jsonl`
   and `<name>.decisions.jsonl` beside the recording.
5. Check the server console and the browser console for errors.

**Report:** what worked, what broke, any errors with their traceback, and anything the
player found annoying or confusing. Fix clear bugs; ask the player before changing
behaviour.

---

## Task 3: Real Sven game, then the post-game review

1. The player plays a real match as Sven with the coach running, then gives you the
   match ID.
2. Run:

   ```text
   .venv\Scripts\python -m core.review <match_id> --hero sven --decisions <path to the game's .decisions.jsonl>
   ```

3. If it says the match is not parsed, run it once with `--request-parse`, wait about 5
   minutes, and run step 2 again.
4. Show the player the review. It is printed and saved to `reviews/` in the kit folder.
   Ask, finding by finding: is it right, wrong, or useless?
5. These parts have never run on real data: `--request-parse`, and the `--decisions`
   comparison ("Coach said ... you bought ..."). Check both closely.

**Report:** the player's verdict on each finding, and every finding they called wrong or
useless with their reason. Save that list as `docs/test-reports/review-feedback-1.md`.

---

## Task 4: Decisions only the player can make

Ask the player each question and do only what they say:

1. **PR #12** (LLM in live decisions). Roadmap v3.1 and decision 0009 say to close it. Close
   it? (Use `gh pr close 12` if `gh` is installed and the player agrees.)
2. **PRs #10 and #11**: merge, close, or leave?
3. Two untracked files on the first laptop, `dota2_ai_coach_development_plan_v2.2.md` and
   `dota2_ai_coach_development_roadmap_v3.md`, were never committed. Does the player want
   them in the repository? (They are not on this laptop; note the answer for later.)

**Report:** what was decided and done.

---

## Task 5: Build the next piece

Ask the player which one, recommending (a):

- **(a) Local replay parser (Java 17, Clarity).** Reads the downloaded `.dem` replay and
  adds to the review what OpenDota cannot give:
  - which enemy Sven hit in each fight, and whether a better target was in range;
  - the moment Black King Bar went up, and against which disable;
  - Sven's health and position at the moment to leave a fight;
  - what the team could see (fog).

  See decision 0015, item 8. The parser's output must feed `core/review` only, never
  `core/decide`. Keep the build simple: a Maven or Gradle wrapper inside
  `tools/replay_parser/`.
- **(b) A "Review match" box on the dashboard:** enter a match ID, see the review. Wraps
  `core/review` behind a new API route.
- **(c) Tests:** for `core/review` (use a saved OpenDota match as a fixture), the decision
  engine golden scenarios, and a leak test proving `core/decide` never imports
  `core/review`.

Do (c) after Task 3's feedback shows which review findings are worth keeping.

**Report:** what was built, how it was checked, and what is left.
