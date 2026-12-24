# 0009. Hero item baseline from OpenDota

- **Date:** 24 December 2026
- **Status:** accepted
- **Code:** `core/stats/baseline.py`, `core/items/engine.py`, `packs/baselines/`

## Problem

The item engine scored role packs, team needs and enemy counters. It did not start from what the hero being played usually buys. Earthshaker mid could be told to buy Orb of Corrosion, which that hero does not buy.

## Decision

1. **Use the public OpenDota API.** `GET https://api.opendota.com/api/heroes/{hero_id}/itemPopularity` returns purchase counts for start, early, mid and late game. The coach page `https://www.opendota.com/heroes/7/items` is the same data. The coach does not scrape that page.
2. **The next-item engine starts from that hero baseline**, then adjusts for role, team needs, enemy heroes, inventory and clock. Advice says when the pick follows the baseline and when the live game changed it.
3. **Refresh.** The running coach fetches the current hero on demand, caches the reply under the kit folder, and refreshes after 24 hours. If a refresh fails, the last cache is kept. If there is no cache, the bundled snapshot in `packs/baselines/opendota-item-popularity.json` is used.
4. **Limits, recorded with every baseline:**
   - Counts come from professional games.
   - The endpoint has no patch or role filter. A `patch` query is ignored.
   - Counts are purchases, not win rates, and the reply has no match sample size.
   - Finished items and components share the same lists. The engine ranks finished items for the usual buy.
   - OpenDota's latest named patch can lag the coach pack. This work is checked against pack 7.42a.

## Fair play

The fetch is a public statistics request. It does not read the Dota process, enemy inventories, or Red fields.
