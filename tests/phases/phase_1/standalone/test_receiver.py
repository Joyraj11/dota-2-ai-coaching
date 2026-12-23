"""P1-A1 and P1-A2: the receiver accepts a valid message and rejects bad ones."""

import http.client
import json
import socket
import statistics
import time

import pytest
from synthetic import message

TOKEN = "test-token"


def post(server, body, headers=None, path="/gsi"):
    port = server.port
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    if not isinstance(body, bytes):
        body = json.dumps(body).encode()
    try:
        connection.request("POST", path, body, headers or {})
        response = connection.getresponse()
        response.read()
        return response.status
    finally:
        connection.close()


def test_p1_a1_valid_message_is_accepted_quickly(live_server):
    body = json.dumps(message()).encode()
    connection = http.client.HTTPConnection("127.0.0.1", live_server.port, timeout=5)
    times = []
    for _ in range(30):
        started = time.perf_counter()
        connection.request("POST", "/gsi", body)
        response = connection.getresponse()
        response.read()
        times.append(time.perf_counter() - started)
        assert response.status == 200
    connection.close()
    assert statistics.median(times) < 0.020


@pytest.mark.parametrize("auth", [None, {}, {"token": "wrong"}, {"token": 5}])
def test_p1_a2_wrong_token_is_rejected(live_server, auth):
    payload = message()
    if auth is None:
        payload.pop("auth")
    else:
        payload["auth"] = auth
    assert post(live_server, payload) == 401
    assert post(live_server, message()) == 200


def test_p1_a2_wrong_host_broken_json_and_oversize(live_server):
    assert post(live_server, message(), {"Host": "evil.example"}) == 403
    assert post(live_server, b"{") == 400
    with socket.create_connection(("127.0.0.1", live_server.port), timeout=5) as raw:
        host = f"127.0.0.1:{live_server.port}"
        raw.sendall(
            (
                f"POST /gsi HTTP/1.1\r\nHost: {host}\r\nContent-Length: {1024 * 1024 + 1}\r\n\r\n"
            ).encode()
        )
        assert b" 413 " in raw.recv(200)
    assert post(live_server, message()) == 200
