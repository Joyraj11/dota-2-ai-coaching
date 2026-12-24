# 0011. The player is the reviewer

- **Date:** 24 December 2026
- **Status:** accepted
- **Roadmap:** v3.1 section 1 (change 5), Appendix B item 6

## Problem

Plans v2.2 and v3.0 ask for a human reviewer at each gate. No reviewer other than the player is available, so P3-B7 has stayed open.

## Decision

1. The player reviews, and every sign-off names the reviewer.
2. Because the draft pack also comes from the player, agreement is partly circular. Automated consistency and sensitivity tests run alongside each review so it is not the only gate.
3. Post-game review checks outcomes later, without treating a won fight or game as proof a decision was right.
