# 0008. The player's role is the Role choice

- **Date:** 23 December 2026
- **Status:** accepted
- **Code:** `core/items/roles.py`, `dashboard/src/App.tsx`

## Problem

Earthshaker is tagged Support, so the role guesser put a mid Earthshaker on position 5. The Role dropdown said Position 2, but the own slot and the item advice still used the guess.

## Decision

1. The player's own role is the Role choice, as an entered fact. It is never guessed.
2. Item advice uses that role. Other heroes are guessed around it, so two heroes on one team are not both given the same position.
3. If the lineup has not been saved, the dashboard says so. Advice without the enemy heroes is weak. Unknown lineup, mode and role before Save are expected.
