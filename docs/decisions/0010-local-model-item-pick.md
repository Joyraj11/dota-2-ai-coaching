# 0010. Local model picks the next item

- **Date:** 24 December 2026
- **Status:** accepted
- **Code:** `core/items/picker.py`, `core/items/advisor.py`, `core/items/local_model.py`

## Problem

Hand-written item rules kept naming the wrong buy. OpenDota hero counts helped Earthshaker mid find Blink, then still named Tranquil Boots later. The player rejected explicit item rules.

## Decision

1. **A local model picks the next item.** Inputs are hero, role, clock, gold, inventory, saved lineup, enemy heroes, and entered enemy items. OpenDota popularity may be given as context.
2. **No hero-specific vetoes and no hand-written item orders** on this path. The model is not told, for example, that mid Earthshaker never buys Tranquil Boots, or that Sange comes after Kaya.
3. **Runtime is Ollama on the player's PC** with `qwen2.5:7b`. No online API and no API key. Install steps are in `docs/local-model-windows.md`.
4. **If the model is not installed, the dashboard says so.** The old scoring engine is not used as a silent fallback.
5. **The GSI reply path stays fast.** `/gsi` still only filters, records and reduces. The model runs on a worker thread. Dashboard reads return the last finished pick, a pending state, or the missing-model message.

## Fair play

The model sees the same permitted match facts as the dashboard. Enemy items remain manual entry. The call stays on localhost.
