"""Compares PresentMon frame-time files, using the method in plan section 11.5."""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean, median

# The name of this column has changed between PresentMon versions.
FRAME_TIME = ("msbetweenpresents", "frametime", "msbetweenappstart")
NAME = re.compile(r"(?P<condition>.+)-(?P<run>\d+)\.csv", re.IGNORECASE)
GAME = "dota2.exe"
SHORTEST_RUN = 240.0
NEEDED_RUNS = 3


class FramesError(ValueError):
    pass


@dataclass(frozen=True)
class Run:
    condition: str
    average: float
    low: float
    seconds: float
    present_mode: str


def read_run(path: Path) -> Run:
    match = NAME.fullmatch(path.name)
    if not match:
        raise FramesError(f"{path.name}: name the file like borderless-gsi-off-1.csv")
    chains: dict[str, list[float]] = defaultdict(list)
    modes: Counter[str] = Counter()
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        columns = {name.strip().lower(): name for name in reader.fieldnames or []}
        time_column = next((columns[c] for c in FRAME_TIME if c in columns), None)
        if time_column is None:
            raise FramesError(f"{path.name}: no frame-time column. Is this a PresentMon file?")
        for row in reader:
            if row.get(columns.get("application", ""), GAME).lower() != GAME:
                continue
            try:
                milliseconds = float(row[time_column])
            except (TypeError, ValueError):
                continue  # PresentMon writes NA for the first frame.
            if milliseconds > 0:
                chains[row.get(columns.get("swapchainaddress", ""), "")].append(milliseconds)
                modes[row.get(columns.get("presentmode", ""), "") or "unknown"] += 1
    if not chains:
        raise FramesError(f"{path.name}: contains no {GAME} frames")
    # Dota draws the game on one swap chain. Any other belongs to a small window.
    times = max(chains.values(), key=len)
    slowest = sorted(times, reverse=True)[: max(1, len(times) // 100)]
    return Run(
        condition=match["condition"],
        average=1000 / fmean(times),
        low=1000 / fmean(slowest),
        seconds=sum(times) / 1000,
        present_mode=modes.most_common(1)[0][0],
    )


def compare(paths: list[Path], baseline: str) -> list[str]:
    groups: dict[str, list[Run]] = defaultdict(list)
    for path in sorted(paths):
        run = read_run(path)
        groups[run.condition].append(run)
    if baseline not in groups:
        raise FramesError(f"no files for the baseline: {baseline}-1.csv and so on")

    base_average = median(r.average for r in groups[baseline])
    base_low = median(r.low for r in groups[baseline])
    lines = [
        f"Baseline: {baseline}. A plus sign means faster than the baseline.",
        "",
        "| Condition | Runs | Average fps | Change | Slowest 1% fps | Change | Present mode |",
        "|---|---|---|---|---|---|---|",
    ]
    warnings = []
    for condition, runs in sorted(groups.items(), key=lambda g: (g[0] != baseline, g[0])):
        average = median(r.average for r in runs)
        low = median(r.low for r in runs)
        modes = ", ".join(sorted({r.present_mode for r in runs}))
        lines.append(
            f"| {condition} | {len(runs)} | {average:.1f} | {average / base_average - 1:+.1%} "
            f"| {low:.1f} | {low / base_low - 1:+.1%} | {modes} |"
        )
        if len(runs) < NEEDED_RUNS:
            warnings.append(f"{condition}: {len(runs)} runs, the method needs {NEEDED_RUNS}.")
        if any(r.seconds < SHORTEST_RUN for r in runs):
            warnings.append(f"{condition}: a run is much shorter than 5 minutes.")
        spread = (max(r.average for r in runs) - min(r.average for r in runs)) / average
        if spread > 0.03:
            warnings.append(
                f"{condition}: its own runs differ by {spread:.1%}, so a smaller change "
                "from the baseline means little."
            )
    if warnings:
        lines += ["", "Be careful with these numbers:", *(f"- {w}" for w in warnings)]
    return lines
