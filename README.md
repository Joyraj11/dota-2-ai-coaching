# Dota 2 AI coach

A coach for Dota 2 that will explain what to buy, how to win and what to improve, from permitted information only. **Phase 3** adds the item engine, role guesses for all ten heroes, enemy item buttons, and a next-item recommendation on the dashboard. There is no real blueprint or live coaching yet.

## What is here

| Path | Purpose |
|---|---|
| [`docs/phase-0-guide.md`](docs/phase-0-guide.md) | Phase 0 capture kit, still used to set up GSI |
| [`docs/phase-2-guide.md`](docs/phase-2-guide.md) | How to try the dashboard in a bot game |
| [`docs/phase-3-guide.md`](docs/phase-3-guide.md) | How to try item advice in a bot game |
| [`docs/local-model-windows.md`](docs/local-model-windows.md) | Install Ollama and `qwen2.5:7b` on Windows |
| `capture.cmd` | Phase 0 set up, record, check, report |
| [`policy.yaml`](policy.yaml) | What may be stored, field by field |
| `core/` | Receiver, filter, recorder, replayer, reducer, knowledge, statistics, timers, item engine, API |
| `dashboard/` | Browser dashboard, served by the same process |
| `packs/patch/` | Patch packs. 7.42a is current. 7.41 is kept so two versions can load together |
| `packs/roles/` | Item weights and priorities for positions 1 to 5 |
| `packs/heroes/` | Detailed notes for Sven, Spectre, Phantom Assassin, Slark and Juggernaut |
| `packs/baselines/` | Bundled OpenDota hero item popularity, used when a live refresh is unavailable |
| [`docs/decisions/`](docs/decisions/) | Why things are the way they are |
| [`docs/test-reports/`](docs/test-reports/) | Phase sign-off sheets |
| `python tools/test.py --through 3` | Phase 0 to Phase 3 automated tests |

## Run the coach

Install the local model first: [`docs/local-model-windows.md`](docs/local-model-windows.md). After `.\capture setup` and a Dota restart:

```text
python -m core
```

It listens on `127.0.0.1:47630`. Open `http://127.0.0.1:47630/` for the dashboard. Heroes, role and mode are entered on the confirm screen, because the draft block is empty. Role guesses for the other heroes are shown there and can be corrected. The next item is picked by the local model. If that model is not installed, the dashboard says so and does not fall back to scoring rules. Phone access is off. `--phone` turns it on and prints a pairing code. The GSI route stays on localhost.

## Fair play

- The kit and the core read what Dota sends through Game State Integration. They never open the Dota process.
- Live state holds your own hero only. Red and unknown fields are dropped before state, logs or recordings. Steam IDs, player names and match IDs are not stored.
- Spectating turns live coaching off.
- Valve has not approved this project. Using it carries a ban risk that cannot be ruled out.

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
python tools/test.py --through 3
```

Rebuild the patch pack with `python tools/pack_builder.py`. The builder drops Javelin, Khanda and Helm of the Overlord using Valve's 7.42 notes, because OpenDota still lists them.
