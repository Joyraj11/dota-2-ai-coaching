"""Load win-condition templates. Templates are versioned data, never code constants."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from core.draft.pack import COMPOSITION_TAGS
from core.knowledge.pack import packs_root

TEMPLATES_SCHEMA = 1
TEMPLATE_IDS = (
    "deathball_push",
    "teamfight_combo",
    "pickoff_choke",
    "split_push",
    "protect_carry",
    "tempo_snowball",
    "roshan_control",
    "outscale_defend",
)
DERIVED_FEATURES = ("curve_early", "curve_mid", "curve_late", "carry_late", "control")
FEATURES = (*COMPOSITION_TAGS, *DERIVED_FEATURES)
WINDOWS = ("early", "mid", "late")


class TemplateError(ValueError):
    pass


def load_templates(*, root: Path | None = None) -> dict[str, Any]:
    path = (root or packs_root()) / "blueprint" / "templates.yaml"
    data = yaml.safe_load(path.read_text("utf-8"))
    validate_templates(data)
    return data


@lru_cache(maxsize=1)
def cached_templates() -> dict[str, Any]:
    return load_templates()


def validate_templates(data: Any) -> None:
    errors: list[str] = []
    if not isinstance(data, dict) or int(data.get("schema", 0)) != TEMPLATES_SCHEMA:
        raise TemplateError("templates.yaml: wrong or missing schema")
    templates = data.get("templates") or {}
    if set(templates) != set(TEMPLATE_IDS):
        errors.append(f"templates must be exactly {sorted(TEMPLATE_IDS)}")
    for key, row in templates.items():
        for part in ("required", "helpful"):
            for feature in (row.get(part) or {}):
                if feature not in FEATURES:
                    errors.append(f"{key}.{part}: unknown feature {feature}")
        if row.get("window") not in WINDOWS:
            errors.append(f"{key}: window must be one of {WINDOWS}")
        for part in ("roles", "needs", "spikes"):
            if set((row.get(part) or {}).keys()) != {1, 2, 3, 4, 5}:
                errors.append(f"{key}.{part}: needs positions 1 to 5")
        if set((row.get("phases") or {}).keys()) != set(WINDOWS):
            errors.append(f"{key}.phases: needs early, mid and late")
        for tag in row.get("breaks_on_enemy_tags") or []:
            if tag not in COMPOSITION_TAGS:
                errors.append(f"{key}.breaks_on_enemy_tags: unknown tag {tag}")
    for name, row in (data.get("situations") or {}).items():
        if isinstance(row, dict):
            for key in row:
                if key not in TEMPLATE_IDS:
                    errors.append(f"situations.{name}: unknown template {key}")
        elif not isinstance(row, int | float):
            errors.append(f"situations.{name}: must be a number or a template map")
    for tag in data.get("role_weights") or {}:
        if tag != "default" and tag not in COMPOSITION_TAGS:
            errors.append(f"role_weights: unknown tag {tag}")
    if errors:
        raise TemplateError("\n".join(errors))
