# Dota 2 AI coach

A coach for Dota 2 that explains what to buy, how to win and what to improve, from permitted information only. The work follows [`dota2_ai_coach_development_roadmap_v3.1.md`](dota2_ai_coach_development_roadmap_v3.1.md). Phases 0 to 3 are signed off. **Phase 4** (Match Blueprint with the draft knowledge pack) and **Phase 5** (Decision Intelligence Engine: items, readiness, objectives, a minimal attention manager) are built and waiting for tests and review.

## What is here

| Path | Purpose |
|---|---|
| [`docs/phase-0-guide.md`](docs/phase-0-guide.md) | Phase 0 capture kit, still used to set up GSI |
| [`docs/phase-2-guide.md`](docs/phase-2-guide.md) | How to try the dashboard in a bot game |
| [`docs/phase-3-guide.md`](docs/phase-3-guide.md) | How to try item advice in a bot game |
| `capture.cmd` | Phase 0 set up, record, check, report |
| [`policy.yaml`](policy.yaml) | What may be stored, field by field |
| `core/` | Receiver, filter, recorder, replayer, reducer, knowledge, statistics, timers, item engine, API |
| `dashboard/` | Browser dashboard, served by the same process |
| `packs/patch/` | Patch packs. 7.42a is current. 7.41 is kept so two versions can load together |
| `packs/roles/` | Item weights and priorities for positions 1 to 5 |
| `packs/heroes/` | Detailed notes for Sven, Spectre, Phantom Assassin, Slark and Juggernaut |
| `packs/draft/` | Draft knowledge pack built from `dota2_hero_draft_guide_7.42a.md`, its validation report and the composition tags to review |
| `packs/blueprint/` | The eight win-condition templates, role weights, situations and revision rules |
| `core/draft/`, `core/blueprint/` | Draft pack loader and validation; blueprint engine and live revision |
| `core/decide/`, `core/attention/` | One arbitration point for all advice; the interruption policy |
| `core/review/`, `packs/reference/` | Post-game review by match ID, and hero reference packs from pro matches (Sven first) |
| `tools/replay_parser/` | Java 21 replay parser (Clarity) for fight details in the review |
| [`docs/decisions/`](docs/decisions/) | Why things are the way they are |
| [`docs/test-reports/`](docs/test-reports/) | Phase sign-off sheets |
| `python tools/test.py --through 7` | Automated tests for Phases 0 to 7 (Phase 6 has none yet) |

## Run the coach

After `.\capture setup` and a Dota restart:

```text
python -m core
```

It listens on `127.0.0.1:47630`. Open `http://127.0.0.1:47630/` for the dashboard. Heroes, role and mode are entered on the confirm screen, because the draft block is empty. Role guesses for the other heroes are shown there and can be corrected. Phone access is off. `--phone` turns it on and prints a pairing code. The GSI route stays on localhost.

## Fair play

- The kit and the core read what Dota sends through Game State Integration. They never open the Dota process.
- Live state holds your own hero only. Red and unknown fields are dropped before state, logs or recordings. Steam IDs, player names and match IDs are not stored during play. A match ID you type into the post-game review is kept with that review.
- Spectating turns live coaching off.
- Valve has not approved this project. Using it carries a ban risk that cannot be ruled out.

## Review a finished match

After the game, find the match ID in the client (or on OpenDota) and run:

```text
python -m core.review 1234567890 --hero sven
python -m core.review 1234567890 --hero sven --decisions C:\path\to\recording.decisions.jsonl
```

The review is split into early (to 15:00), mid (to 35:00) and late game, then lists every team fight: whether you were in it, used God's Strength and Black King Bar, died, and whether two allies were already down when you died. Numbers are compared with `packs/reference/sven.json`, built from 40 recent pro Sven games on patch 7.42. Pro habits are a reference, not proof of what was right. The match must be parsed on OpenDota: if it is not, run with `--request-parse`, wait a few minutes and try again. Reviews are saved to `reviews/` in the kit folder. This is the one place a match ID is kept, because you entered it.

Rebuild the reference pack after a patch (about one OpenDota call per game, cached under `data/`):

```text
python tools/hero_reference_builder.py --hero sven --games 40
```

### Fight details from the replay

With Java 21 installed (`winget install Microsoft.OpenJDK.21`), build the replay parser once:

```text
python tools/replay_parser/build.py
```

The review then also reads the replay: the one the Dota client downloaded (Watch > Replays, found automatically), a file named with `--replay`, or one fetched from Valve with `--download-replay`. Per fight it adds whom you hit and whether a weaker enemy was in reach, every disable that landed and when BKB went up, your health and the heroes around you when the fight turned, and whether the hero who killed you was visible to your team (decision 0016). `--no-replay` skips it.

## Recordings

Real recordings are private and are not in this repository. Point the integration tests at a folder that holds the Phase 0 files and the live recording:

```text
set DOTA_COACH_RECORDINGS=C:\path\to\recordings
python tools/test.py --phase 3 --stage integration
```

## Development

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # Windows: .venv\Scripts\pip
cd dashboard && npm ci && npm run build && cd ..
.venv/bin/ruff check . && .venv/bin/ruff format --check .
python tools/test.py --through 7
```

Rebuild the draft pack with `python tools/draft_pack_builder.py`. Add `--propose-profiles` to write fresh keyword tags to `packs/draft/7.42a/profiles.proposed.yaml`; review them, set `status: reviewed`, and save the file as `profiles.yaml`. Until then plans say the tags are unreviewed and cap their confidence.

Rebuild the patch pack with `python tools/pack_builder.py`. The builder drops Javelin, Khanda and Helm of the Overlord using Valve's 7.42 notes, because OpenDota still lists them.
