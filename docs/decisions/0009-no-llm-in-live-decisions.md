# 0009. No LLM in live decisions

- **Date:** 24 December 2026
- **Status:** accepted
- **Roadmap:** v3.1 section 1 (changes 2 and 3), Appendix B item 2

## Problem

PR #12 (`local-model-item-pick`) let a local Ollama model (`qwen2.5:7b`) choose the next item. Roadmap v3.0 allowed an LLM to rank item candidates.

## Decision

1. PR #12 is closed without merging. The Phase 3 scoring engine is the item domain.
2. No model output chooses, ranks or vetoes a live action. Rules decide.
3. An LLM may only reword a finished recommendation and its evidence (Phase 8), outside the live path, with a deterministic template as fallback.
4. No local model runs on the gaming GPU during a match.

## Why

- Replay must be deterministic: the same recording gives the same decisions.
- A 7B model competes with Dota for the GPU (plan v2.2 section 9.1).
- The app must be fully useful with every LLM off.
