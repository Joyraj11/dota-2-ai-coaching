# 0010. Live decisions use observable facts only

- **Date:** 24 December 2026
- **Status:** accepted
- **Roadmap:** v3.1 section 4, Appendix B item 3

## Problem

Roadmap v3.0 planned live "Fight or Farm" and "TP to help" decisions. Live state holds the player's own hero only. Teammate positions, enemy positions and "a fight is happening" are not sent.

## Decision

1. A live candidate may rest only on observed, entered or derived facts. Assumed facts change confidence and never trigger a T0 or T1 message alone.
2. The table in roadmap v3.1 section 4 is the list of usable signals.
3. Fight-or-Farm and TP-to-help move to post-game review (Phase 7), where the replay has all ten players, unless a future Amber decision adds a signal.
4. Live slices are Readiness and power spikes, and Objectives and defence.
