# Dota 2 AI coach

A coach for Dota 2 that will explain what to buy, how to win and what to improve, from permitted information only. It is at **Phase 0**: finding out what the game really sends. There is no coaching yet.

## What is here

| Path | Purpose |
|---|---|
| [`docs/phase-0-guide.md`](docs/phase-0-guide.md) | **Start here to run Phase 0 on your PC** |
| `capture.cmd` | Set up, record, show what happened to your hero, check, report, compare frame rates |
| `benchmark.cmd` | Compare Windows Graphics Capture with DXcam |
| [`policy.yaml`](policy.yaml) | What may be stored, field by field. Provisional until real recordings exist |
| [`docs/decisions/`](docs/decisions/) | Why things are the way they are |
| [`docs/test-reports/phase-0-sign-off.md`](docs/test-reports/phase-0-sign-off.md) | Results and the go or no-go decision |

## Fair play

- For Phase 0, hero demo and bot games only.
- The kit reads what Dota sends through Game State Integration. It never opens the Dota process, and CI fails if an input-simulation or memory-reading library appears.
- Red and unknown fields are recorded as a path and a type, [never as a value](docs/decisions/0001-discover-fields-without-storing-values.md). Steam IDs, player names and match IDs are not stored.
- Valve has not approved this project. Using it carries a ban risk that cannot be ruled out.

## Tested so far

Automated tests use synthetic GSI messages, written from public notes. One real recording exists so far: a hero demo with Juggernaut, two and a half minutes long. It holds no Steam ID, name or match ID, and it shows level-ups, abilities levelled, lost health, a death and a buyback. It has no respawn without a buyback, no change of gold when buying or selling, and no paused moment. **No bot game, frame-rate test or gaming-PC capture test has been done yet.** The real field list, the paused-moment checks, frame rates and capture times come from running the guide.

## Development

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # Windows: .venv\Scripts\pip
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest
```
