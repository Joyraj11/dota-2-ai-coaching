"""Boundaries: replay-only code never reaches live decisions; domains never publish."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
LIVE = (
    "core/decide",
    "core/attention",
    "core/items",
    "core/blueprint",
    "core/state",
    "core/pipeline.py",
    "core/dashboard.py",
    "core/api",
)


def imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text("utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def files(entry: str) -> list[Path]:
    target = ROOT / entry
    return [target] if target.is_file() else sorted(target.rglob("*.py"))


def test_live_code_never_imports_the_review():
    leaks = [
        f"{path.relative_to(ROOT)} imports {name}"
        for entry in LIVE
        for path in files(entry)
        for name in imports(path)
        if name == "core.review" or name.startswith("core.review.")
    ]
    assert leaks == []


def test_decision_domains_do_not_publish():
    leaks = [
        f"{path.relative_to(ROOT)} imports {name}"
        for path in files("core/decide/domains")
        for name in imports(path)
        if name.startswith(("core.api", "fastapi", "uvicorn", "websockets"))
    ]
    assert leaks == []


def test_no_llm_client_in_live_decisions():
    banned = ("anthropic", "openai", "ollama", "llama_cpp", "transformers")
    leaks = [
        f"{path.relative_to(ROOT)} imports {name}"
        for entry in LIVE
        for path in files(entry)
        for name in imports(path)
        if name.split(".")[0] in banned
    ]
    assert leaks == []
