# 0001. Discover fields without storing their values

- **Date:** 23 December 2026
- **Status:** accepted for Phase 0
- **Code:** `tools/capture_kit/fairplay.py`, `policy.yaml`

## Problem

Two parts of the plan pull in opposite directions.

- Section 3.3: unknown GSI fields are dropped by default, and Red fields are removed before logging, so that they never reach a recording.
- Section 10, Phase 0: write `policy.yaml` from the **real** field list, and name every enemy field that the screen does not show.

If unknown fields vanish without a trace, nobody can find out that they exist.

## Decision

For every field that is Red, private, Amber or unknown, the kit records **the path and the JSON type, and nothing else**.

```text
map.roshan_state          string
player.team#.player#.gold integer
hero.some_new_field       number
```

The list is kept in a separate file, `<recording>.fields.json`. It has no values, no times and no counts, because "first seen at 21:14" could itself reveal what an enemy did.

Details that follow from the same rule:

1. **Green values must also have the right type.** Each Green field states its type, and text must match a fixed form such as `npc_dota_hero_...`. A name in an unexpected place is refused. Numbers above 9,999,999 are refused, which stops match IDs, SteamID64 values and nearly all account IDs.
2. **Keys can be values too.** Digits in a key become `#`. A key with a long number, with unusual characters, or equal to the player's name or ID in the same message is written as `<hidden>`.
3. **The type of an event is a value.** An event is named only if `policy.yaml` already contains its name. All others are recorded as `events[unlisted]`. The same holds for the chat messages inside `generic_event`. The cost is that the kit can say that an unknown event exists, but not which one. To look for a specific event, add its name to `policy.yaml`, as Red if in doubt, and record again.
4. **The strictest tier wins** if a path matches more than one.
5. **Buildings depend on the side.** `{own}` and `{enemy}` are resolved from your team. If your team is unknown, nothing from the block is stored.
6. **`previously` and `added` are not looked at.** They repeat older values of the other blocks.

## The minimap exception

The minimap block is Amber. A path and a type cannot answer the Phase 0 question of whether it shows enemies that the player cannot see. Its values are therefore stored when all of these are true:

- setup was run with `--investigate-minimap`, and the player typed `BOTS ONLY`;
- the recording was started with `--investigate-minimap`;
- the game is a demo or bot game. The kit cannot verify this from GSI. It depends on the player.

The recording is marked as an investigation. If the comparison shows a hidden enemy, `minimap.**` becomes Red, and recordings made with the switch must be deleted.

## Identity

The Steam ID, account ID, player name and match ID are never written. The match ID is compared in memory to split games into files. It is left out because a public match ID leads to the players. Every recording says `local-player` instead. As a second barrier, the recorder refuses to write any line with the shape of a Steam ID, and the report scans all files again.

Phase 7 needs the match ID to find a replay. That needs its own decision, with the player's consent.

## Other choices in Phase 0

- **Recordings are not deleted automatically.** The plan's 30-day default is for normal use. These recordings are the test data `F-REC`, so the player deletes them by hand.
- **"Confirmed" means that the field arrived reliably.** Whether its value is right is shown in a separate column, which only the comparison with screenshots can fill.
- **`NOT TESTED` exists as a fourth status.** A signal that nobody looked for is not called absent. The report is not finished while one is left.
- **WGC is given a window handle.** `windows-capture` also offers a search by partial title, and a function that opens the process of a window. The benchmark uses neither.
