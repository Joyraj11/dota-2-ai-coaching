"""Draft knowledge pack: matchups, synergies and composition tags from the player's guide.

All of it is assumed knowledge with a named source. It shapes plans and confidence and
never triggers an urgent message alone.
"""

from core.draft.pack import (
    COMPOSITION_TAGS,
    DRAFT_PACK_SCHEMA,
    DraftPack,
    load_draft_pack,
)
from core.draft.validate import DraftPackError, validate_draft_pack

__all__ = [
    "COMPOSITION_TAGS",
    "DRAFT_PACK_SCHEMA",
    "DraftPack",
    "DraftPackError",
    "load_draft_pack",
    "validate_draft_pack",
]
