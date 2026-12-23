# 0004. Phase 1 pipeline choices from the real recordings

- **Date:** 23 December 2026
- **Status:** accepted for Phase 1
- **Code:** `core/`

## Problem

The plan's Phase 1 tests assume a few things that Phase 0 recordings contradicted.

## Decision

1. **A pause is not stale.** P1-A8 treats 15 s without a message as stale. Bot game 1 paused and then sent nothing for 15.03 s, although the heartbeat is 10 s. While `map.paused` is true, the feed is stale only after three missed heartbeats (30 s). The pause flag and the heartbeat are both used.
2. **Updates arrive about every 1.1 s** at the 0.1 setting. The reducer does not assume a 0.1 s interval.
3. **Courier delay.** A purchase away from base lowers gold at once. The item appears only on delivery. That gold drop is `item_pending_delivery`, and the later arrival is `item_delivered`, not a sale.
4. **Heroes are entered facts.** The draft block was empty in every recording. Lineup, role and mode are entered, not observed.
5. **Own Ancient health is not always sent.** Missing health stays unknown. It is never read as zero.
6. **The config file enables the feed.** The launch option is not required. See decision 0002.
7. **The Phase 0 kit stays.** The core reuses its filter, policy, recorder and recording reader. Recordings stay out of Git.

## Fair play

Live state holds the player's own hero only. Red and unknown values are dropped before state, logs or recordings. Spectating turns live coaching off.
