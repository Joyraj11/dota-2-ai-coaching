# 0007. Phase 3 item engine and guessed roles

- **Date:** 23 December 2026
- **Status:** accepted for Phase 3
- **Code:** `core/items/`, `packs/roles/`, `packs/heroes/`, dashboard confirm and item panels

## Problem

Enemy items are not in GSI. Roles for the other nine heroes are also unknown. Item advice that treats a guess as a fact would overstate certainty. Phase 4 has not built a real blueprint yet.

## Decision

1. **The item engine follows plan section 6.** Rule out, measure needs, subtract coverage, score, estimate finish time, compare with keeping buyback gold, then explain. Strength is a band: strong, moderate or close call. No percentages.
2. **Every hero gets a role.** The coach guesses from the hero and the likely lane, shows the guess on the confirm screen, and lets the player correct it. A correction is entered. An uncorrected guess stays assumed and is damped in threat scoring.
3. **Enemy items are one-tap entries.** Each enemy portrait has 6 to 8 decision-changing item buttons. Entries are marked entered and can be undone. If none are entered, advice says so.
4. **Phase 3 uses a fixed blueprint stub.** Plan alignment uses the stub job for the player's role. The real blueprint arrives in Phase 4.
5. **Role packs hold the item weights** for positions 1 to 5. Detailed hero notes start with Sven, Spectre, Phantom Assassin, Slark and Juggernaut. Any other hero uses role defaults plus tags. Decision 0009 adds an OpenDota hero baseline in front of those adjustments.
6. **P3-B7 stays pending.** There is no expert reviewer yet, so the 50-recommendation rating is not marked passed.

## Fair play

Enemy items remain manual entry. Guessed roles are labelled guesses. No Red fields, overlay, or screen capture.
