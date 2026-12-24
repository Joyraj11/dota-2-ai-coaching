# 0013. Items are a decision domain

- **Date:** 24 December 2026
- **Status:** accepted
- **Code:** `core/decide/`, `core/decide/domains/items.py`, `core/dashboard.py`
- **Roadmap:** v3.1 sections 5.2 and 7.4, Appendix B item 1

## Decision

1. Item knowledge stays in `core/items/`. `core/decide/domains/items.py` wraps `recommend()` as a candidate source: the main pick, the next affordable component, and keep-gold-for-buyback are separate candidates.
2. Only `core/decide` turns candidates into a recommendation. `core/dashboard.py` no longer calls `recommend()`; the item panel reads the decision result's economy panel.
3. Economy candidates are tier 3 and live in the standing panel. They become tier 1 only when dead with gold and a component is affordable, when a purchase would drop below buyback after the buyback time, or when a key defensive item is affordable right before a known objective window.
4. The blueprint's `capability_needs` (enemy weaknesses from the draft pack, labelled assumed) feed the item engine's team needs. Golden scenarios pass no blueprint, so they are unchanged.
