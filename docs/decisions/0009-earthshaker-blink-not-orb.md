# 0009. Earthshaker buys Blink, never Orb of Corrosion

- **Date:** 24 December 2026
- **Status:** accepted
- **Code:** `packs/heroes/earthshaker.yaml`, `core/items/engine.py`

## Problem

A position 2 Earthshaker at 11:51 with Boots, Bottle, Soul Ring and Magic Wand was told to buy Orb of Corrosion. Earthshaker does not buy that item on any role. The next item in that state is Blink Dagger.

Earthshaker had no hero notes, so the engine used position 2 defaults and threat tags. Bane is tagged Durable, which the pack reads as high sustain. Orb of Corrosion is cheap heal reduction, so it beat Blink.

## Decision

1. Earthshaker notes veto Orb of Corrosion on every role.
2. Blink Dagger is Earthshaker's first big item. After 8 minutes, if Blink is not owned, Blink gets the same kind of boost position 3 already uses.
3. Other heroes keep their current advice. Heal-reduction items stay available for heroes that buy them.
