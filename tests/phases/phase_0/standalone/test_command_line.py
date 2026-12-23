"""The whole kit as a separate program: set up, record, check, report, remove."""

import http.client
import io
import json
import os
import signal
import socket
import subprocess
import sys
import time

import pytest
from capture_kit.cli import main
from capture_kit.gsi_config import DOTA_FOLDER, load_settings
from synthetic import SECRETS, message


@pytest.fixture
def dota(tmp_path, home):
    folder = tmp_path / DOTA_FOLDER
    (folder / "game" / "dota" / "cfg").mkdir(parents=True)
    return folder


def replies(monkeypatch, *answers):
    monkeypatch.setattr("sys.stdin", io.StringIO("".join(f"{a}\n" for a in answers)))


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_whole_journey(dota, home, monkeypatch, capsys):
    port = free_port()
    replies(monkeypatch, "y")
    assert main(["setup", "--dota", str(dota), "--port", str(port)]) == 0

    windows = sys.platform == "win32"
    process = subprocess.Popen(
        [sys.executable, "-m", "capture_kit", "record", "--kind", "bot", "--role", "1"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=os.environ | {"PYTHONUNBUFFERED": "1", "PYTHONPATH": os.pathsep.join(sys.path)},
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0,
    )
    try:
        token = load_settings().token
        statuses = []
        for number in range(6):
            payload = message(number, paused=number == 3) | {"auth": {"token": token}}
            statuses.append(send(port, payload))
            time.sleep(0.05)
        assert statuses == [200] * 6
    finally:
        # Windows has no SIGINT for another process group. Ctrl+Break kills the
        # program outright there, which also tests a closed window.
        process.send_signal(signal.CTRL_BREAK_EVENT if windows else signal.SIGINT)
        output, _ = process.communicate(timeout=20)
    assert "First message from Dota received." in output
    assert "Paused moment saved at 0:03" in output
    assert not [secret for secret in (*SECRETS, token) if secret in output]

    if not windows:
        assert "Recording saved" in output
        replies(monkeypatch, "y", "n")
        assert main(["check"]) == 0
        assert main(["items"]) == 0
    assert main(["report"]) == 1
    report = (home / "phase-0-report.md").read_text("utf-8")
    assert "Not finished" in report
    if not windows:
        assert "| Your items | confirmed | 1 of 1 |" in report
    assert "none found" in report
    for path in home.rglob("*"):
        assert not [secret for secret in SECRETS if secret in path.name]

    capsys.readouterr()
    replies(monkeypatch, "y")
    assert main(["setup", "--remove"]) == 0
    assert "recordings are kept" in capsys.readouterr().out


def send(port, payload):
    body = json.dumps(payload).encode()
    for _ in range(100):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            connection.request("POST", "/gsi", body)
            return connection.getresponse().status
        except ConnectionError:
            time.sleep(0.1)
        finally:
            connection.close()
    raise AssertionError("the capture program did not start")


def test_record_needs_setup(home, capsys):
    assert main(["record", "--kind", "demo"]) == 2
    assert "setup" in capsys.readouterr().err


def test_minimap_recording_needs_minimap_setup(dota, monkeypatch, capsys):
    replies(monkeypatch, "y")
    main(["setup", "--dota", str(dota)])
    assert main(["record", "--kind", "bot", "--role", "1", "--investigate-minimap"]) == 2
    assert "not set to send the minimap" in capsys.readouterr().err


def test_report_without_recordings(home, capsys):
    assert main(["report"]) == 1
    assert "NOT TESTED" in capsys.readouterr().out


def test_status_without_setup(home, capsys):
    assert main(["status"]) == 0
    assert "Not set up" in capsys.readouterr().out
