# Dota 2 AI coach

A coach for Dota 2 that will explain what to buy, how to win and what to improve, from permitted information only. **Phase 1** is the core pipeline: receive GSI, filter it, record it, replay it, and reduce it to match state. There is no dashboard, item engine, blueprint or live coaching yet.

## What is here

| Path | Purpose |
|---|---|
| [`docs/phase-0-guide.md`](docs/phase-0-guide.md) | Phase 0 capture kit, still used to set up GSI |
| `capture.cmd` | Phase 0 set up, record, check, report |
| [`policy.yaml`](policy.yaml) | What may be stored, field by field |
| `core/` | Phase 1 receiver, filter, recorder, replayer, reducer, lifecycle |
| [`docs/decisions/`](docs/decisions/) | Why things are the way they are |
| [`docs/test-reports/`](docs/test-reports/) | Phase sign-off sheets |
| `python tools/test.py --through 1` | Phase 0 and Phase 1 automated tests |

## Run the pipeline

After `.\capture setup` and a Dota restart:

```text
python -m core
```

It listens on `127.0.0.1:47630`. `GET /api/health` and `GET /api/match/current` show the live state. Heroes, role and mode are entered with `POST /api/match/setup`, because the draft block is empty.

## Fair play

- The kit and the core read what Dota sends through Game State Integration. They never open the Dota process.
- Live state holds your own hero only. Red and unknown fields are dropped before state, logs or recordings. Steam IDs, player names and match IDs are not stored.
- Spectating turns live coaching off.
- Valve has not approved this project. Using it carries a ban risk that cannot be ruled out.

## Recordings

Real recordings are private and are not in this repository. Point the Phase 1 integration tests at a folder that holds the four Phase 0 files:

```text
set DOTA_COACH_RECORDINGS=C:\path\to\recordings
python tools/test.py --phase 1 --stage integration
```

## Development

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # Windows: .venv\Scripts\pip
.venv/bin/ruff check . && .venv/bin/ruff format --check .
python tools/test.py --through 1
```
