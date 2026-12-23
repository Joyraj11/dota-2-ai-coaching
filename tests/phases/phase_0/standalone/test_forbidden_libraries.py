"""No input-simulation or process-memory library, direct or indirect."""

import ast
import re
import tomllib
from importlib.metadata import distributions
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]

FORBIDDEN_PACKAGES = {
    # Keyboard, mouse and controller input
    "ahk", "autoit", "autopy", "directkeys", "evdev", "interception-python", "keyboard",
    "mouse", "pyautogui", "pyautoit", "pydirectinput", "pydirectinput-rgx", "pyinput", "pynput",
    "pyuserinput", "pywinauto", "uinput", "vgamepad", "vjoy",
    # Process memory, injection and hooks
    "frida", "frida-tools", "memprocfs", "minhook", "ptrace", "pyinjector", "pymem",
    "pymemoryeditor", "python-ptrace", "readwritememory", "winappdbg",
    # Network packets
    "pydivert", "pyshark", "scapy",
}  # fmt: skip
FORBIDDEN_CALLS = re.compile(
    r"SendInput|keybd_event|mouse_event|SetCursorPos|PostMessage|SendMessage|"
    r"OpenProcess|ReadProcessMemory|WriteProcessMemory|VirtualAllocEx|CreateRemoteThread|"
    r"SetWindowsHookEx|MiniDumpWriteDump"
)


def normal(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def sources():
    skipped = {".venv", "build", "node_modules"}
    return [
        p
        for p in ROOT.rglob("*.py")
        if not skipped & set(p.relative_to(ROOT).parts) and p != Path(__file__)
    ]


def test_declared_dependencies():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    declared = project["dependencies"] + sum(project["optional-dependencies"].values(), [])
    names = {normal(re.match(r"[\w.-]+", d)[0]) for d in declared}
    assert not names & FORBIDDEN_PACKAGES


def test_installed_packages():
    """Also covers what the dependencies pull in."""
    names = {normal(d.metadata["Name"]) for d in distributions() if d.metadata["Name"]}
    assert not names & FORBIDDEN_PACKAGES


@pytest.mark.parametrize("path", sources(), ids=lambda p: str(p.relative_to(ROOT)))
def test_imports_and_system_calls(path):
    text = path.read_text("utf-8")
    modules = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            modules |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split(".")[0])
    assert not {normal(m) for m in modules} & FORBIDDEN_PACKAGES
    assert not FORBIDDEN_CALLS.search(text)
