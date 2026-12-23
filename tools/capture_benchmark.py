"""Compares Windows Graphics Capture (WGC) with DXcam on the Dota window.

Only a small crop is copied out of each frame, and it is thrown away at once.
Nothing in this script can save an image.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

DOTA_TITLE = "Dota 2"
# Bottom centre, about the size of a unit's item bar and portrait. As fractions
# of the window: left, top, width, height.
CROP = (0.40, 0.82, 0.25, 0.16)
METHODS = ("wgc", "dxcam")

Region = tuple[int, int, int, int]


class BenchmarkError(RuntimeError):
    pass


@dataclass
class Samples:
    ages: list[float] = field(default_factory=list)
    """Seconds from Windows showing a frame to its crop being in our memory."""
    copies: list[float] = field(default_factory=list)
    """Seconds spent copying the crop, where that can be measured separately."""
    notes: list[str] = field(default_factory=list)


def percentile(values: list[float], share: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(share * (len(ordered) - 1)))]


def summarise(
    method: str, samples: Samples, wall: float, cpu: float, asked_fps: int
) -> dict[str, object]:
    def milliseconds(values: list[float], share: float) -> float | None:
        value = percentile(values, share)
        return None if value is None else round(value * 1000, 2)

    return {
        "method": method,
        "seconds": round(wall, 1),
        "asked_fps": asked_fps,
        "frames": len(samples.ages),
        "real_fps": round(len(samples.ages) / wall, 1),
        "frame_age_ms_median": milliseconds(samples.ages, 0.5),
        "frame_age_ms_p95": milliseconds(samples.ages, 0.95),
        "crop_copy_ms_median": milliseconds(samples.copies, 0.5),
        # 100 means one logical processor fully busy.
        "cpu_percent_of_one_core": round(100 * cpu / wall, 1),
        "notes": samples.notes,
    }


def crop_region(width: int, height: int) -> Region:
    left, top = int(width * CROP[0]), int(height * CROP[1])
    return left, top, left + int(width * CROP[2]), top + int(height * CROP[3])


def find_window(title: str) -> tuple[int, Region]:
    """Look a window up by its exact title. The game process is never opened."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.IsIconic.argtypes = [wintypes.HWND]

    handle = user32.FindWindowW(None, title)
    if not handle:
        raise BenchmarkError(f'No window called "{title}" was found. Start Dota first.')
    rect = wintypes.RECT()
    if user32.IsIconic(handle) or not user32.GetWindowRect(handle, ctypes.byref(rect)):
        raise BenchmarkError(f'"{title}" is minimised. Use Borderless Window and keep it open.')
    return handle, (rect.left, rect.top, rect.right, rect.bottom)


def run_wgc(handle: int, _: Region, seconds: float, fps: int) -> Samples:
    from windows_capture import WindowsCapture

    def attempt(interval: int | None) -> Samples:
        samples = Samples()
        next_due = 0.0

        # Passing the handle matters: a search by name inside the library would
        # go through every open window and match on part of the title.
        capture = WindowsCapture(
            cursor_capture=None, minimum_update_interval=interval, window_hwnd=handle
        )

        @capture.event
        def on_frame_arrived(frame, control):  # noqa: ANN001
            nonlocal next_due
            started = time.perf_counter()
            if started < next_due:
                return
            next_due = max(next_due + 1 / fps, started + 0.5 / fps)
            left, top, right, bottom = crop_region(frame.width, frame.height)
            crop = frame.frame_buffer[top:bottom, left:right].copy()
            finished = time.perf_counter()
            del crop
            samples.copies.append(finished - started)
            # Windows stamps the frame in 100 ns units on the same clock.
            samples.ages.append(finished - frame.timespan / 10_000_000)

        @capture.event
        def on_closed():
            samples.notes.append("the window was closed")

        control = capture.start_free_threaded()
        deadline = time.perf_counter() + seconds
        while time.perf_counter() < deadline and not control.is_finished():
            time.sleep(0.05)
        control.stop()
        return samples

    try:
        return attempt(round(1000 / fps))
    except Exception as error:
        samples = attempt(None)
        samples.notes.append(
            f"this Windows version cannot limit the WGC rate ({type(error).__name__}), so "
            "every frame was delivered and the extra ones were skipped"
        )
        return samples


def run_dxcam(_: int, window: Region, seconds: float, fps: int) -> Samples:
    import dxcam

    samples = Samples(notes=["captures the main monitor, including anything over Dota"])
    camera = dxcam.create(output_idx=0, output_color="BGRA")
    if camera is None:
        raise BenchmarkError("DXcam could not open the main monitor.")
    left, top, right, bottom = crop_region(window[2] - window[0], window[3] - window[1])
    region = (left + window[0], top + window[1], right + window[0], bottom + window[1])
    if region[0] < 0 or region[1] < 0 or region[2] > camera.width or region[3] > camera.height:
        raise BenchmarkError("Dota is not fully on the main monitor.")
    camera.start(region=region, target_fps=fps)
    # get_latest_frame() waits for ever if the screen stops changing.
    timer = threading.Timer(seconds, camera.stop)
    timer.start()
    try:
        while (latest := camera.get_latest_frame(with_timestamp=True)) is not None:
            _crop, shown_at = latest
            samples.ages.append(time.perf_counter() - shown_at)
    finally:
        timer.join()
        camera.release()
    return samples


RUNNERS: dict[str, Callable[[int, Region, float, int], Samples]] = {
    "wgc": run_wgc,
    "dxcam": run_dxcam,
}


def measure(method: str, title: str, seconds: float, fps: int) -> dict[str, object]:
    handle, window = find_window(title)
    wall, cpu = time.perf_counter(), time.process_time()
    samples = RUNNERS[method](handle, window, seconds, fps)
    return summarise(method, samples, time.perf_counter() - wall, time.process_time() - cpu, fps)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=(*METHODS, "both"), default="both")
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--fps", type=int, default=10, choices=range(1, 61), metavar="1-60")
    parser.add_argument(
        "--delay", type=float, default=15, help="seconds to switch back to Dota before it starts"
    )
    parser.add_argument("--out", type=Path, help="also save the numbers as a JSON file")
    parser.add_argument("--window", default=DOTA_TITLE, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        print("This benchmark runs only on Windows.", file=sys.stderr)
        return 2

    print(f"Switch to Dota now. Measuring starts in {args.delay:.0f} seconds.")
    time.sleep(args.delay)
    results = []
    failed = False
    for method in METHODS if args.method == "both" else (args.method,):
        try:
            results.append(measure(method, args.window, args.seconds, args.fps))
        except Exception as error:
            failed = True
            results.append({"method": method, "error": f"{type(error).__name__}: {error}"})
        print(json.dumps(results[-1], indent=1), flush=True)
    if args.out:
        args.out.write_text(json.dumps(results, indent=1), encoding="utf-8")
        print(f"Saved the numbers to {args.out}. No image was saved.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
