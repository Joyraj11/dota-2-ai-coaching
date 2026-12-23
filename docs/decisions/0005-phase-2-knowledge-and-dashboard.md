# 0005. Phase 2 knowledge, statistics and dashboard

- **Date:** 23 December 2026
- **Status:** accepted for Phase 2
- **Code:** `core/knowledge/`, `core/stats/`, `core/timers.py`, `dashboard/`

## Problem

OpenDota constants still list Javelin, Khanda (`angels_demise`) and Helm of the Overlord after patch 7.42. Valve's own item feed still returns them too. The draft block in GSI is empty, so the lineup cannot be filled from the game. The player uses one screen and wants an overlay later.

## Decision

1. **The pack builder starts from OpenDota, then applies Valve's notes.** Removed items are dropped by the names in the 7.42 notes. Recipes that changed in 7.42 are rewritten. Each record carries the patch it was checked against.
2. **Two packs stay loadable together.** `7.41` still has Javelin and the old Monkey King Bar recipe. `7.42a` does not.
3. **Unknown stays unknown.** A hero, item or ability that is not in the pack is shown as `unknown` and does not crash.
4. **Timers use public rules.** Tormentor at 15:00, Glyph with two charges, Roshan respawn shortened by one minute per kill down to five. Roshan state from GSI stays Red, so a kill is taken from the announced `roshan_killed` event or from a tap. Pause freezes the clock the timers read.
5. **The dashboard is served by the same process.** Phone access is off by default. The GSI route stays on localhost. The dashboard payload includes an `overlay_ready` object so a later overlay can reuse it. No overlay is built in this phase.
6. **Eternal Shroud recipe cost is reconciled.** Valve lists the item at 3900 gold. OpenDota parts plus the dumped recipe add to 3800. The pack keeps the shop total and sets the recipe so the parts add up.

## Fair play

Live state still holds the player's own hero only. Enemy items stay a manual entry for Phase 3. No overlay, no screen capture, no Red fields.
