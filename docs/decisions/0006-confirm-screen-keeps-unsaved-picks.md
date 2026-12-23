# 0006. The confirm screen keeps unsaved picks

- **Date:** 23 December 2026
- **Status:** accepted
- **Code:** `dashboard/src/App.tsx`, `core/dashboard.py`

## Problem

The first bot-game try of the dashboard could not keep a hero choice. Live updates arrive about every second, and the confirm form copied the saved lineup back over the unsaved one. Empty slots then showed as unknown. Role started at position 1 and mode started at Normal, even when those were not the player's choices.

## Decision

1. Unsaved confirm-screen edits stay until Save. Live updates do not rewrite the form.
2. The player's own hero and side come from GSI, are shown on the confirm screen, and that slot is locked.
3. Role defaults to position 1, then remembers the last saved choice. Mode is an explicit choice, not a silent Normal, and also remembers the last saved choice.
4. Hero lists are alphabetical and searchable.
