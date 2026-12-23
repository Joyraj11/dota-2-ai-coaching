import pytest
from capture_kit.frames import FramesError, compare, read_run

MODE = "Hardware: Independent Flip"


def write(folder, name, times, column="MsBetweenPresents", extra=()):
    lines = [f"Application,ProcessID,SwapChainAddress,PresentMode,{column}"]
    lines += [f"dota2.exe,1,0xA,{MODE},{t}" for t in times]
    path = folder / name
    path.write_text("\n".join([*lines, *extra]) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("column", ["MsBetweenPresents", "FrameTime", "msBetweenPresents"])
def test_average_and_slowest_one_percent(tmp_path, column):
    run = read_run(write(tmp_path, "borderless-gsi-off-1.csv", [10] * 99 + [50], column))
    assert run.average == pytest.approx(1000 / 10.4)
    assert run.low == pytest.approx(20)
    assert run.condition == "borderless-gsi-off"
    assert run.present_mode == MODE


def test_other_programs_other_windows_and_blanks_are_ignored(tmp_path):
    extra = ["chrome.exe,2,0xB,x,100", "dota2.exe,1,0xC,x,100", f"dota2.exe,1,0xA,{MODE},NA"]
    path = write(tmp_path, "a-1.csv", [10] * 50, extra=extra)
    assert read_run(path).average == pytest.approx(100)


def test_comparison_uses_the_median_run(tmp_path):
    paths = [write(tmp_path, f"base-{i}.csv", [t] * 30000) for i, t in enumerate((10, 10, 20), 1)]
    paths += [write(tmp_path, f"gsi-on-{i}.csv", [12.5] * 24000) for i in (1, 2, 3)]
    text = "\n".join(compare(paths, "base"))
    assert "| base | 3 | 100.0 | +0.0% |" in text
    assert "| gsi-on | 3 | 80.0 | -20.0% |" in text
    assert "base: its own runs differ" in text


def test_short_or_few_runs_give_a_warning(tmp_path):
    text = "\n".join(compare([write(tmp_path, "base-1.csv", [10] * 10)], "base"))
    assert "needs 3" in text
    assert "shorter than 5 minutes" in text


@pytest.mark.parametrize(
    ("name", "content"),
    [("noname.csv", "x"), ("a-1.csv", "x,y\n1,2\n"), ("a-1.csv", "Application,FrameTime\nb,1\n")],
)
def test_wrong_files_give_a_clear_error(tmp_path, name, content):
    (tmp_path / name).write_text(content)
    with pytest.raises(FramesError):
        read_run(tmp_path / name)


def test_missing_baseline(tmp_path):
    with pytest.raises(FramesError, match="baseline"):
        compare([write(tmp_path, "a-1.csv", [10])], "base")
