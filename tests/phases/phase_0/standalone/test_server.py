"""The receiver, over real local connections."""

import gzip
import http.client
import json
import socket
import statistics
import threading
import time

import pytest
from capture_kit.fairplay import FairPlayFilter
from capture_kit.policy import load_policy
from capture_kit.recorder import MatchRecorder
from capture_kit.recordings import load_recording
from capture_kit.server import MAX_BODY, CaptureServer
from synthetic import SECRETS, message

TOKEN = "test-token"


@pytest.fixture
def server(tmp_path):
    said = []
    recorder = MatchRecorder(tmp_path, {"kind": "bot", "role": 1}, say=said.append)
    running = CaptureServer(0, TOKEN, FairPlayFilter(load_policy()), recorder, say=said.append)
    running.said = said
    thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    yield running
    running.shutdown()
    running.server_close()
    recorder.close()
    thread.join()


def post(server, body, headers=None, path="/gsi", method="POST"):
    port = server.server_address[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    if not isinstance(body, bytes):
        body = json.dumps(body).encode()
    try:
        connection.request(method, path, body, headers or {})
        return connection.getresponse().status
    finally:
        connection.close()


def test_listens_on_this_computer_only(server):
    assert server.server_address[0] == "127.0.0.1"


def test_valid_message_is_recorded_without_token_or_identity(server, tmp_path):
    assert post(server, message(match_id=SECRETS[3])) == 200
    server.recorder.close()
    files = list(tmp_path.iterdir())
    assert len(files) == 2
    for path in files:
        raw = path.read_bytes()
        text = (gzip.decompress(raw) if path.suffix == ".gz" else raw).decode()
        assert not [secret for secret in (*SECRETS, TOKEN) if secret in text]
        assert not [secret for secret in (*SECRETS, TOKEN) if secret in path.name]
    assert not [secret for secret in (*SECRETS, TOKEN) if secret in " ".join(server.said)]


@pytest.mark.parametrize("auth", [None, {}, {"token": "wrong"}, {"token": 5}, {"token": "é"}, "x"])
def test_wrong_token_is_refused(server, auth):
    assert post(server, message() | {"auth": auth}) == 401


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Host": "evil.example"}, 403),
        ({"Host": "localhost:{port}"}, 403),
        ({"Host": "127.0.0.1"}, 403),
        ({"Origin": "https://evil.example"}, 403),
        ({"Origin": "null"}, 403),
        ({"Content-Encoding": "gzip"}, 415),
        ({"Content-Length": "abc"}, 411),
        ({"Content-Length": "-5"}, 411),
        ({"Content-Length": "9" * 30}, 413),
    ],
)
def test_suspicious_requests_are_refused(server, headers, status):
    port = str(server.server_address[1])
    headers = {k: v.replace("{port}", port) for k, v in headers.items()}
    assert post(server, message(), headers) == status


@pytest.mark.parametrize(
    "body", [b"", b"{", b"[]", b"5", b"\xff\xfe", b'{"a": NaN}', b"[" * 100_000]
)
def test_broken_json_is_refused(server, body):
    assert post(server, body) == 400


def test_oversized_message_is_refused_without_reading_it(server):
    with socket.create_connection(server.server_address, timeout=5) as raw:
        host = f"127.0.0.1:{server.server_address[1]}"
        raw.sendall(
            f"POST /gsi HTTP/1.1\r\nHost: {host}\r\nContent-Length: {MAX_BODY + 1}\r\n\r\n".encode()
        )
        assert b" 413 " in raw.recv(200)


def test_other_paths_and_methods_are_refused(server):
    assert post(server, message(), path="/") == 404
    assert post(server, b"", method="GET") == 501


def test_service_survives_every_refusal(server):
    post(server, b"{")
    post(server, message() | {"auth": {"token": "wrong"}})
    post(server, message(), {"Host": "evil.example"})
    with socket.create_connection(server.server_address) as raw:
        raw.sendall(b"POST /gsi HTTP/1.1\r\n")
    assert post(server, message()) == 200
    assert server.counts["accepted"] == 1


def test_connection_is_reused_and_reply_is_fast(server):
    connection = http.client.HTTPConnection(*server.server_address, timeout=5)
    body = json.dumps(message()).encode()
    times = []
    for _ in range(100):
        started = time.perf_counter()
        connection.request("POST", "/gsi", body)
        response = connection.getresponse()
        response.read()
        times.append(time.perf_counter() - started)
        assert response.status == 200
    connection.close()
    assert statistics.median(times) < 0.020


def test_parallel_senders_lose_nothing(server, tmp_path):
    def send():
        for _ in range(20):
            assert post(server, message()) == 200

    threads = [threading.Thread(target=send) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    server.recorder.close()
    assert len(load_recording(server.recorder.finished[0]).snapshots) == 100


def test_disk_error_is_reported_and_not_fatal(server, monkeypatch):
    def fail(*_):
        raise OSError("disk full")

    monkeypatch.setattr(server.recorder, "add", fail)
    assert post(server, message()) == 500
    assert any("disk full" in line for line in server.said)


def test_second_capture_on_the_same_port_fails(server, tmp_path):
    with pytest.raises(OSError):
        CaptureServer(
            server.server_address[1], TOKEN, server.fairplay, MatchRecorder(tmp_path, {})
        ).server_close()
