# Dota 2 AI coach

A coach for Dota 2 that will explain what to buy, how to win and what to improve, from permitted information only. It is at **Phase 0**: finding out what the game really sends. There is no coaching yet.

## What is here

| Path | Purpose |
|---|---|
| [`docs/phase-0-guide.md`](docs/phase-0-guide.md) | **Start here to run Phase 0 on your PC** |
| `capture.cmd` | Set up, record, show what happened to your hero, check, report, compare frame rates |
| `benchmark.cmd` | Compare Windows Graphics Capture with DXcam. [Postponed to Phase 8](docs/capture-methods-phase-8.md) |
| [`policy.yaml`](policy.yaml) | What may be stored, field by field. Provisional until real recordings exist |
| [`docs/decisions/`](docs/decisions/) | Why things are the way they are |
| [`docs/test-reports/phase-0-sign-off.md`](docs/test-reports/phase-0-sign-off.md) | Results and the go or no-go decision |

## Fair play

- For Phase 0, hero demo and bot games only.
- The kit reads what Dota sends through Game State Integration. It never opens the Dota process, and CI fails if an input-simulation or memory-reading library appears.
- Red and unknown fields are recorded as a path and a type, [never as a value](docs/decisions/0001-discover-fields-without-storing-values.md). Steam IDs, player names and match IDs are not stored.
- Valve has not approved this project. Using it carries a ban risk that cannot be ruled out.

## Tested so far

Automated tests use synthetic GSI messages. Four real recordings exist, and none holds a Steam ID, name or match ID:

- a hero demo with Juggernaut;
- a bot game with Juggernaut, position 1, Dire;
- a bot game with Sniper, position 2, Radiant;
- a bot game with Ursa, position 3, Radiant, with a respawn without buyback, Roshan and the Aegis.

One screenshot from each of the first two bot games was compared with its recording, and both match. **Not done yet:** proof that the feed turns off, and the frame-rate test. Whether enemy positions are sent only while visible is not proven. The user approved a [shorter Phase 0](docs/decisions/0003-shorter-phase-0.md) than the plan describes.

## Development

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # Windows: .venv\Scripts\pip
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest
```
