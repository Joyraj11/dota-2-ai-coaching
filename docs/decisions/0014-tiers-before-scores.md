# 0014. Tiers before scores

- **Date:** 24 December 2026
- **Status:** accepted
- **Code:** `core/decide/arbiter.py`, `core/decide/constraints.py`, `core/attention/`
- **Roadmap:** v3.1 sections 5.3 and 7.1, Appendix B item 5

## Decision

1. Every candidate has an urgency tier: T0 survive, T1 window, T2 strategic, T3 economy.
2. Hard constraints run first. A candidate names its preconditions (alive, afford, not owned, available this patch, TP ready, keeps buyback); a failing one rejects it with a reason, and no score overrides it. Expired candidates are rejected.
3. A T0 or T1 candidate whose evidence is all assumed is demoted to T2.
4. Ranking happens only within a tier: confidence first, then score, then id so ties are stable.
5. The Now line takes the top candidate of the highest non-empty tier from T0 to T2, or abstains if its confidence is below that tier's minimum. T3 stays in the standing panel.
6. The attention manager then decides whether it interrupts: one per minute of game time, no repeat without new evidence, expired advice dropped, silent while paused, stale, spectating, or dead when the action needs the hero alive. It uses game time, not wall time, so replay gives the same decisions.
