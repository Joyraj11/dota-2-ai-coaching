import json
import sys
from pathlib import Path

import capture_benchmark as benchmark
import pytest


def test_summary_numbers():
    samples = benchmark.Samples(ages=[0.010] * 95 + [0.050] * 5, copies=[0.001] * 100)
    result = benchmark.summarise("wgc", samples, wall=10, cpu=0.5, asked_fps=10)
    assert result["real_fps"] == 10
    assert result["frame_age_ms_median"] == 10
    assert result["crop_copy_ms_median"] == 1
    assert result["cpu_percent_of_one_core"] == 5


def test_summary_without_frames():
    result = benchmark.summarise("wgc", benchmark.Samples(), wall=10, cpu=0, asked_fps=10)
    assert result["frames"] == 0
    assert result["frame_age_ms_median"] is None


def test_crop_is_a_small_part_of_the_frame():
    left, top, right, bottom = benchmark.crop_region(1920, 1080)
    assert 0 <= left < right <= 1920
    assert 0 <= top < bottom <= 1080
    assert (right - left) * (bottom - top) < 0.05 * 1920 * 1080


def test_one_failing_method_does_not_stop_the_other(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(benchmark, "find_window", lambda _: (1, (0, 0, 100, 100)))

    def broken(*_):
        raise RuntimeError("no capture here")

    fine = benchmark.Samples(ages=[0.01], copies=[0.001])
    monkeypatch.setattr(benchmark, "RUNNERS", {"wgc": broken, "dxcam": lambda *_: fine})
    out = tmp_path / "numbers.json"
    assert benchmark.main(["--delay", "0", "--out", str(out)]) == 1
    first, second = json.loads(out.read_text())
    assert "no capture here" in first["error"]
    assert second["frames"] == 1
    assert [p.name for p in tmp_path.iterdir()] == ["numbers.json"]


def test_script_has_no_way_to_save_an_image():
    source = Path(benchmark.__file__).read_text("utf-8")
    for word in ("save_as_image", "imwrite", "tofile", "np.save", "Image"):
        assert word not in source


@pytest.mark.skipif(sys.platform == "win32", reason="only for other systems")
def test_refuses_to_run_outside_windows():
    assert benchmark.main([]) == 2
