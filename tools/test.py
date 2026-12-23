"""Run phase tests: standalone, integration, or everything through a phase."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def paths_for(phase: int, stage: str) -> list[str]:
    found: list[str] = []
    phases = range(0, phase + 1) if stage == "through" else [phase]
    stages = {
        "standalone": ["standalone"],
        "integration": ["integration"],
        "regression": ["regression"],
        "through": ["standalone", "integration", "regression"],
    }[stage]
    for number in phases:
        for name in stages:
            folder = ROOT / "tests" / "phases" / f"phase_{number}" / name
            if folder.is_dir():
                found.append(str(folder))
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", type=int)
    parser.add_argument("--stage", choices=("standalone", "integration", "regression"))
    parser.add_argument("--through", type=int)
    args, extra = parser.parse_known_args()
    if args.through is not None:
        targets = paths_for(args.through, "through")
    elif args.phase is not None and args.stage:
        targets = paths_for(args.phase, args.stage)
        if args.stage == "regression":
            targets = paths_for(args.phase, "through")
    else:
        parser.error("use --phase N --stage ... or --through N")
    if not targets:
        print("no tests found", file=sys.stderr)
        return 1
    return pytest.main(["-q", *targets, *extra])


if __name__ == "__main__":
    raise SystemExit(main())
