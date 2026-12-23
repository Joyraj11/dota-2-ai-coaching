"""Command line for the capture kit."""

from __future__ import annotations

import argparse
import queue
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from capture_kit import __version__
from capture_kit.changes import ITEMS, hero_changes, source_status
from capture_kit.fairplay import FairPlayFilter
from capture_kit.frames import FramesError, compare
from capture_kit.gsi_config import (
    DEFAULT_PORT,
    RATES,
    SetupError,
    config_files,
    find_dota,
    kit_home,
    load_settings,
    remove,
    set_up,
)
from capture_kit.moments import describe, paused_moments, run_check
from capture_kit.policy import PolicyError, load_policy
from capture_kit.recorder import MatchRecorder
from capture_kit.recordings import (
    SUFFIX,
    LoadedRecording,
    RecordingError,
    load_recording,
)
from capture_kit.report import build_report, print_summary
from capture_kit.server import CaptureServer, LocalServer, SilenceServer

SHORTEST_SILENCE = 90


def recordings_folder() -> Path:
    return kit_home() / "recordings"


def command_setup(args: argparse.Namespace) -> int:
    dota = Path(args.dota) if args.dota else None
    if args.remove:
        remove(dota)
        return 0
    if dota is None:
        found = find_dota()
        if not found:
            raise SetupError(
                "Dota 2 was not found. In Steam, right-click Dota 2 > Manage > Browse local "
                'files, copy that folder and run:  .\\capture setup --dota "FOLDER"'
            )
        if len(found) > 1:
            listed = "\n".join(f"  {folder}" for folder in found)
            raise SetupError(
                f'More than one Dota 2 folder was found. Choose with --dota "FOLDER":\n{listed}'
            )
        dota = found[0]
        print(f"Found Dota 2 in {dota}")
    done = set_up(dota, port=args.port, rate=args.rate, minimap=args.investigate_minimap)
    return 0 if done else 1


def command_record(args: argparse.Namespace) -> int:
    settings = load_settings()
    if settings is None or not Path(settings.config_path).is_file():
        raise SetupError("The GSI config file is not in place. Run:  .\\capture setup")
    if args.investigate_minimap and not settings.minimap:
        raise SetupError(
            "Dota is not set to send the minimap. Run:  .\\capture setup --investigate-minimap\n"
            "Then restart Dota."
        )
    kind = args.kind or _choose_kind()
    role = args.role
    if kind == "bot" and role is None:
        role = _choose_role()
    if kind == "demo":
        role = None

    policy = load_policy()
    session = {
        "started": datetime.now().isoformat(timespec="seconds"),
        "player": "local-player",
        "kind": kind,
        "role": role,
        "rate": settings.rate,
        "minimap": args.investigate_minimap,
        "policy": policy.fingerprint,
        "policy_status": policy.status,
    }
    window = LiveWindow()
    recorder = MatchRecorder(recordings_folder(), session, window.say)
    try:
        server = CaptureServer(
            settings.port,
            settings.token,
            FairPlayFilter(policy, investigate_minimap=args.investigate_minimap),
            recorder,
            window.say,
        )
    except OSError as error:
        raise _port_in_use(settings.port, error) from error

    print("For hero demo and bot games only. Do not record games against people.")
    if settings.minimap and not args.investigate_minimap:
        print(
            "Dota still sends the minimap block. Its values are NOT stored.\n"
            "Run  .\\capture setup  and restart Dota to turn it off."
        )
    if args.investigate_minimap:
        print("MINIMAP INVESTIGATION IS ON: marker positions will be stored.")
    print("Waiting for Dota. Press Ctrl+C in this window to stop.")
    print("Changes to your own hero appear below.")
    try:
        _serve_until_ctrl_c(server)
    finally:
        recorder.close()
        window.close()
    _print_counts(server, recorder)
    return 0


class LiveWindow:
    """Prints from its own thread.

    Clicking into a PowerShell window freezes its output until a key is pressed.
    That must not hold up the recording.
    """

    def __init__(self) -> None:
        self._lines: queue.SimpleQueue[str | None] = queue.SimpleQueue()
        self._thread = threading.Thread(target=self._print, daemon=True)
        self._thread.start()

    def say(self, line: str) -> None:
        self._lines.put(line)

    def _print(self) -> None:
        while (line := self._lines.get()) is not None:
            print(line, flush=True)

    def close(self) -> None:
        self._lines.put(None)
        self._thread.join()


def _serve_until_ctrl_c(server: LocalServer) -> None:
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()


def _port_in_use(port: int, error: OSError) -> SetupError:
    return SetupError(f"Port {port} is in use. Is another capture window open? ({error})")


def command_verify_off(args: argparse.Namespace) -> int:
    if left := config_files():
        listed = "\n".join(f"  {path}" for path in left)
        raise SetupError(
            f"The config file is still there. Run  .\\capture setup --remove\n{listed}"
        )
    try:
        server = SilenceServer(args.port)
    except OSError as error:
        raise _port_in_use(args.port, error) from error
    print("The config file is gone. Listening for messages that should NOT come.")
    print("Restart Dota, play a hero demo for one minute, then press Ctrl+C here.")
    started = time.monotonic()
    _serve_until_ctrl_c(server)
    seconds = time.monotonic() - started
    if count := server.counts["still sending"]:
        print(f"FAILED: {count} messages arrived.")
        print("If Dota was still open from before the removal, close it and run this again.")
        return 1
    if seconds < SHORTEST_SILENCE:
        print(f"TOO SHORT: {seconds:.0f} s is not enough to start Dota and play a demo.")
        return 1
    print(
        f"No messages in {seconds:.0f} s. This passes if Dota was restarted after the removal\n"
        "and you were in a hero demo for at least one minute."
    )
    return 0


def _print_counts(server: CaptureServer, recorder: MatchRecorder) -> None:
    for what, count in sorted(server.counts.items()):
        print(f"  {what}: {count}")
    if not server.counts["accepted"]:
        print(
            "Dota sent nothing. Restart Dota, because it reads the config file only when it "
            "starts.\nIf that does not help, add  -gamestateintegration  to its launch options."
        )
    elif not recorder.finished:
        print("Messages arrived, but no match was running, so nothing was saved.")


def _choose_kind() -> str:
    while True:
        answer = input("What will you play?  1 = hero demo   2 = bot game: ").strip()
        if answer in ("1", "2"):
            return {"1": "demo", "2": "bot"}[answer]


def _choose_role() -> int:
    while True:
        answer = input("Which position will you play? 1 to 5: ").strip()
        if answer in ("1", "2", "3", "4", "5"):
            return int(answer)


def _load(names: list[str]) -> tuple[list[LoadedRecording], list[str]]:
    paths = [Path(n) for n in names] or sorted(recordings_folder().glob(f"*{SUFFIX}"))
    loaded, unreadable = [], []
    for path in paths:
        if not path.is_file():
            path = recordings_folder() / (path.name.removesuffix(SUFFIX) + SUFFIX)
        try:
            loaded.append(load_recording(path))
        except (RecordingError, OSError) as error:
            unreadable.append(str(error))
    return loaded, unreadable


def _load_or_stop(names: list[str]) -> list[LoadedRecording]:
    loaded, unreadable = _load(names)
    for problem in unreadable:
        print(problem, file=sys.stderr)
    if not loaded:
        raise RecordingError(f"No recording found in {recordings_folder()}")
    return loaded


def command_check(args: argparse.Namespace) -> int:
    for recording in _load_or_stop(args.recordings):
        if args.list:
            print(f"\n{recording.name}")
            for snapshot in paused_moments(recording):
                print("  " + " | ".join(f"{k} {v}" for k, v in describe(snapshot).items()))
        elif recording.checks and not args.recordings:
            print(f"{recording.name}: already compared. Name it to compare it again.")
        elif not paused_moments(recording) and not args.recordings:
            print(f"{recording.name}: no paused moments, skipped.")
        else:
            run_check(recording)
    return 0


def command_items(args: argparse.Namespace) -> int:
    for recording in _load_or_stop(args.recordings):
        print(f"\n{recording.name}")
        changes = [c for c in hero_changes(recording.own()) if c.kind == ITEMS]
        print("\n".join(c.line() for c in changes) or "  no item changes")
    return 0


def command_changes(args: argparse.Namespace) -> int:
    for recording in _load_or_stop(args.recordings):
        print(f"\n{recording.name}")
        lines = [c.line() for c in hero_changes(recording.own())]
        print("\n".join(lines) or "  no changes to your hero")
        print("\n  Where these come from:")
        if not recording.fields_found:
            print("  the .fields.json file is missing, so this cannot be shown")
            continue
        for what, path, status in source_status(recording.playing, recording.refused):
            print(f"  {what:<18}{path:<28}{status}")
    return 0


def command_report(args: argparse.Namespace) -> int:
    identity = []
    if args.check_identity:
        print("Your answers are used for this search only. They are not saved.")
        for label in ("Steam name", "17-digit Steam ID"):
            if answer := input(f"{label} (Enter to skip): ").strip():
                identity.append(answer)
                if answer.isdecimal() and len(answer) == 17:
                    identity.append(str(int(answer) - 76561197960265728))
    recordings, unreadable = _load(args.recordings)
    text, complete = build_report(recordings, load_policy(), unreadable, identity)
    target = Path(args.out) if args.out else kit_home() / "phase-0-report.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print_summary(recordings)
    print(
        "\nAll automatic checks are met. The report lists the tests that were relaxed."
        if complete
        else "\nStill open:"
    )
    for line in text.splitlines():
        if line.startswith("- [ ] "):
            print(f"  {line.removeprefix('- [ ] ')}")
    print(f"Full report: {target}")
    return 0 if complete else 1


def command_frames(args: argparse.Namespace) -> int:
    folder = Path(args.folder)
    paths = sorted(folder.glob("*.csv"))
    if not paths:
        raise FramesError(f"No .csv files in {folder}")
    print("\n".join(compare(paths, args.baseline)))
    return 0


def command_status(_: argparse.Namespace) -> int:
    settings = load_settings()
    if settings is None:
        print("Not set up. Run:  .\\capture setup")
    else:
        there = "in place" if Path(settings.config_path).is_file() else "MISSING"
        print(f"GSI config ({there}): {settings.config_path}")
        print(f"GSI rate: {settings.rate}   minimap: {'ON' if settings.minimap else 'off'}")
    print(f"Recordings: {recordings_folder()}")
    for path in sorted(recordings_folder().glob(f"*{SUFFIX}")):
        print(f"  {path.name.removesuffix(SUFFIX)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="capture",
        description="Records filtered GSI data from Dota 2 hero demo and bot games.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    setup = commands.add_parser("setup", help="add or remove Dota's GSI config file")
    setup.add_argument("--dota", metavar="FOLDER", help='the "dota 2 beta" folder')
    setup.add_argument("--rate", choices=RATES, default="0.5", help="buffer and throttle, seconds")
    setup.add_argument("--port", type=int, default=DEFAULT_PORT)
    setup.add_argument("--investigate-minimap", action="store_true", help="demo and bot games only")
    setup.add_argument("--remove", action="store_true", help="delete the config file")
    setup.set_defaults(run=command_setup)

    record = commands.add_parser("record", help="record a hero demo or a bot game")
    record.add_argument("--kind", choices=("demo", "bot"))
    record.add_argument("--role", type=int, choices=range(1, 6), help="your position")
    record.add_argument("--investigate-minimap", action="store_true", help="store minimap markers")
    record.set_defaults(run=command_record)

    for name, run, text in (
        ("check", command_check, "compare paused moments with your screenshots"),
        ("changes", command_changes, "list what happened to your hero"),
        ("items", command_items, "list item changes only"),
        ("report", command_report, "write the Phase 0 report"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("recordings", nargs="*", help="default: all of them")
        command.set_defaults(run=run)
        if name == "check":
            command.add_argument("--list", action="store_true", help="only show the moments")
        if name == "report":
            command.add_argument("--out", metavar="FILE")
            command.add_argument(
                "--check-identity",
                action="store_true",
                help="also search the recordings for your own name and Steam ID",
            )

    verify = commands.add_parser("verify-off", help="prove that Dota stopped sending")
    verify.add_argument("--port", type=int, default=DEFAULT_PORT)
    verify.set_defaults(run=command_verify_off)

    frames = commands.add_parser("frames", help="compare PresentMon frame-time files")
    frames.add_argument("folder")
    frames.add_argument("--baseline", default="borderless-gsi-off")
    frames.set_defaults(run=command_frames)

    commands.add_parser("status", help="show the current setup").set_defaults(run=command_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    # A redirected Windows console may not be able to print every character.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (SetupError, RecordingError, FramesError, PolicyError) as error:
        print(f"\n{error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130
