"""Finds Dota, and adds or removes the one GSI config file, with consent."""

from __future__ import annotations

import json
import os
import re
import secrets
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

DOTA_APP_ID = "570"
DOTA_FOLDER = Path("steamapps/common/dota 2 beta")
CONFIG_FOLDER = Path("game/dota/cfg/gamestate_integration")
CONFIG_NAME = "gamestate_integration_aicoach.cfg"
CONFIG_TITLE = '"AI Coach"'
DEFAULT_PORT = 47630
RATES = ("0.5", "0.1")
MINIMAP_CONFIRMATION = "BOTS ONLY"


class SetupError(RuntimeError):
    pass


@dataclass
class Settings:
    token: str
    config_path: str
    port: int = DEFAULT_PORT
    rate: str = "0.5"
    minimap: bool = False
    created_folder: bool = False


def kit_home() -> Path:
    if override := os.environ.get("DOTA_CAPTURE_HOME"):
        return Path(override)
    if local := os.environ.get("LOCALAPPDATA"):
        return Path(local) / "Dota2CoachCapture"
    return Path.home() / ".local" / "share" / "dota2-coach-capture"


def load_settings() -> Settings | None:
    try:
        return Settings(**json.loads((kit_home() / "settings.json").read_text("utf-8")))
    except FileNotFoundError:
        return None
    except (ValueError, TypeError) as error:
        raise SetupError(f"{kit_home() / 'settings.json'} is damaged. Run setup again.") from error


def save_settings(settings: Settings) -> None:
    kit_home().mkdir(parents=True, exist_ok=True)
    path = kit_home() / "settings.json"
    path.write_text(json.dumps(asdict(settings), indent=1), encoding="utf-8")
    if os.name != "nt":
        path.chmod(0o600)


def steam_folders() -> list[Path]:
    """Ask the registry where Steam is. Falls back to the usual folder."""
    found: list[Path] = []
    if sys.platform == "win32":
        import winreg

        for hive, key, name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    found.append(Path(winreg.QueryValueEx(handle, name)[0]))
            except OSError:
                continue
        if program_files := os.environ.get("PROGRAMFILES(X86)"):
            found.append(Path(program_files) / "Steam")
    return list(dict.fromkeys(found))


def library_folders(steam: Path) -> list[Path]:
    """Steam lists every library drive in libraryfolders.vdf."""
    libraries = [steam]
    try:
        text = (steam / "steamapps" / "libraryfolders.vdf").read_text("utf-8", errors="replace")
    except OSError:
        return libraries
    for value in re.findall(r'"(?:path|\d+)"\s+"((?:[^"\\]|\\.)*[\\/:](?:[^"\\]|\\.)*)"', text):
        libraries.append(Path(value.replace("\\\\", "\\")))
    return list(dict.fromkeys(libraries))


def is_dota_folder(folder: Path) -> bool:
    return (folder / "game" / "dota").is_dir()


def find_dota(steam: list[Path] | None = None) -> list[Path]:
    candidates = [
        library / DOTA_FOLDER
        for root in (steam_folders() if steam is None else steam)
        for library in library_folders(root)
    ]
    found: dict[str, Path] = {}
    for folder in candidates:
        if is_dota_folder(folder):
            found.setdefault(os.path.normcase(folder.resolve()), folder)
    return list(found.values())


def render_config(token: str, port: int, rate: str, minimap: bool) -> str:
    blocks = {
        "provider": 1,
        "map": 1,
        "player": 1,
        "hero": 1,
        "abilities": 1,
        "items": 1,
        "buildings": 1,
        "events": 1,
        "draft": 1,
        "minimap": int(minimap),
    }
    data = "\n".join(f'        "{name}"  "{on}"' for name, on in blocks.items())
    return f"""{CONFIG_TITLE}
{{
    "uri"        "http://127.0.0.1:{port}/gsi"
    "timeout"    "5.0"
    "buffer"     "{rate}"
    "throttle"   "{rate}"
    "heartbeat"  "10.0"
    "auth"
    {{
        "token"  "{token}"
    }}
    "data"
    {{
{data}
    }}
}}
"""


Ask = Callable[[str], str]
Say = Callable[[str], None]


def said_yes(answer: str) -> bool:
    return answer.strip().lower() in ("y", "yes")


def set_up(
    dota: Path,
    *,
    port: int = DEFAULT_PORT,
    rate: str = "0.5",
    minimap: bool = False,
    ask: Ask = input,
    say: Say = print,
) -> bool:
    if not is_dota_folder(dota):
        raise SetupError(f"{dota} does not look like a Dota 2 folder (no game\\dota inside).")
    if minimap:
        say(
            "The minimap block may contain enemy positions. Turn it on only to investigate it,\n"
            "and only in hero demo or bot games. Run setup again without --investigate-minimap\n"
            "before you play against people."
        )
        if ask(f"Type {MINIMAP_CONFIRMATION} to continue: ").strip() != MINIMAP_CONFIRMATION:
            say("Nothing was changed.")
            return False

    folder = dota / CONFIG_FOLDER
    target = folder / CONFIG_NAME
    try:
        previous = load_settings()
    except SetupError:
        previous = None
    token = previous.token if previous else secrets.token_urlsafe(32)
    text = render_config(token, port, rate, minimap)

    say(f"\nThis one file will be {'replaced' if target.exists() else 'created'}:\n  {target}\n")
    if target.exists():
        _refuse_foreign_file(target)
    if not folder.exists():
        say(f"The folder {CONFIG_FOLDER.name} does not exist yet and will be created.\n")
    say(text.replace(token, "<random token, hidden here>"))
    if not said_yes(ask("Write this file? [y/N] ")):
        say("Nothing was changed.")
        return False

    created_folder = not folder.exists() or bool(
        previous and previous.created_folder and previous.config_path == str(target)
    )
    # Settings first: if they cannot be saved, Dota's folder stays untouched.
    save_settings(Settings(token, str(target), port, rate, minimap, created_folder))
    try:
        folder.mkdir(exist_ok=True, parents=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    except OSError as error:
        raise SetupError(f"Could not write {target}: {error}") from error
    say(
        "Done. Now restart Dota. It reads this file only when it starts.\n"
        "The file is what turns the feed on. To turn it off, use  .\\capture setup --remove\n"
        "and restart Dota."
    )
    return True


def remove(dota: Path | None = None, *, ask: Ask = input, say: Say = print) -> bool:
    settings = load_settings()
    if dota:
        target = dota / CONFIG_FOLDER / CONFIG_NAME
    elif settings:
        target = Path(settings.config_path)
    else:
        found = [d / CONFIG_FOLDER / CONFIG_NAME for d in find_dota()]
        target = next((path for path in found if path.exists()), Path())
    if not target.is_file():
        say("No GSI config file from this kit was found. Nothing to remove.")
        return False
    _refuse_foreign_file(target)
    if not said_yes(ask(f"Delete this file?\n  {target}\n[y/N] ")):
        say("Nothing was changed.")
        return False
    target.unlink()
    port = settings.port if settings else DEFAULT_PORT
    other_port = f" --port {port}" if port != DEFAULT_PORT else ""
    created = settings and settings.created_folder and settings.config_path == str(target)
    # Another GSI tool may use the folder now, so only an empty one goes.
    if created and not any(target.parent.iterdir()):
        target.parent.rmdir()
    (kit_home() / "settings.json").unlink(missing_ok=True)
    say(
        "Removed. RESTART DOTA NOW: a running Dota keeps sending until it is closed.\n"
        f"Then prove that it stopped:  .\\capture verify-off{other_port}\n"
        f"Your recordings are kept in {kit_home() / 'recordings'}."
    )
    return True


def config_files() -> list[Path]:
    """Every config file of this kit that Dota could still read."""
    settings = load_settings()
    places = [Path(settings.config_path)] if settings else []
    places += [dota / CONFIG_FOLDER / CONFIG_NAME for dota in find_dota()]
    return [path for path in dict.fromkeys(places) if path.is_file()]


def _refuse_foreign_file(target: Path) -> None:
    if not target.read_text("utf-8", errors="replace").lstrip().startswith(CONFIG_TITLE):
        raise SetupError(f"{target} was not written by this kit, so it was left alone.")
