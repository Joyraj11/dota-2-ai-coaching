"""Fair-play filter. Reuses the Phase 0 kit so Red values never leave the door."""

from __future__ import annotations

from typing import Any

from capture_kit.fairplay import FairPlayFilter, Filtered, is_spectating
from capture_kit.policy import Policy, load_policy

__all__ = ["FairPlayFilter", "Filtered", "apply_filter", "is_spectating", "load_policy"]


def apply_filter(
    payload: dict[str, Any],
    policy: Policy | None = None,
    *,
    investigate_minimap: bool = False,
) -> Filtered:
    loaded = policy or load_policy()
    return FairPlayFilter(loaded, investigate_minimap=investigate_minimap).apply(payload)
