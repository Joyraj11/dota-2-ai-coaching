"""The whole kit as a separate program: set up, record, check, report, remove."""

import http.client
import io
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time

import pytest
from capture_kit import cli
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
            payload["hero"]["level"] = 5 + (number > 1)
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
    assert "0:02  hero level 5 -> 6" in output
    assert not [secret for secret in (*SECRETS, token) if secret in output]

    if not windows:
        assert "Recording saved" in output
        replies(monkeypatch, "y", "n")
        assert main(["check"]) == 0
        assert main(["items"]) == 0
        capsys.readouterr()
        assert main(["changes"]) == 0
        listed = capsys.readouterr().out
        assert "0:02  hero level 5 -> 6" in listed
        assert "hero.level                  sent and saved" in listed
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


@pytest.fixture
def no_dota_on_this_pc(monkeypatch):
    monkeypatch.setattr("capture_kit.gsi_config.find_dota", lambda: [])


def verify_off(monkeypatch, messages, seconds):
    """Run the command until "Ctrl+C", with the clock moved on by `seconds`."""
    port = free_port()
    now = iter([0.0, seconds])
    monkeypatch.setattr(cli.time, "monotonic", lambda: next(now))

    def serve(server):
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            assert all(send(port, payload) == 200 for payload in messages)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    monkeypatch.setattr(cli, "_serve_until_ctrl_c", serve)
    return main(["verify-off", "--port", str(port)])


def test_verify_off_passes_only_after_a_long_silence(home, no_dota_on_this_pc, monkeypatch, capsys):
    assert verify_off(monkeypatch, [], 200) == 0
    assert "No messages in 200 s" in capsys.readouterr().out
    assert verify_off(monkeypatch, [], 20) == 1
    assert "TOO SHORT" in capsys.readouterr().out


def test_verify_off_fails_on_a_message_and_saves_nothing(
    home, no_dota_on_this_pc, monkeypatch, capsys
):
    assert verify_off(monkeypatch, [message(1), message(2)], 200) == 1
    shown = capsys.readouterr().out
    assert "ARRIVED" in shown
    assert "FAILED: 2 messages" in shown
    assert not [secret for secret in SECRETS if secret in shown]
    assert not home.exists()


def test_verify_off_refuses_while_the_config_file_exists(
    dota, no_dota_on_this_pc, monkeypatch, capsys
):
    replies(monkeypatch, "y")
    main(["setup", "--dota", str(dota)])
    assert main(["verify-off"]) == 2
    assert "still there" in capsys.readouterr().err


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
