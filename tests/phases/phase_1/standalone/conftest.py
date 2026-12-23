import socket
import threading
import time

import pytest
import uvicorn

from core.api.app import create_app
from core.pipeline import Pipeline

TOKEN = "test-token"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def pipeline(tmp_path):
    pipe = Pipeline(tmp_path / "recordings", token=TOKEN, say=lambda _: None)
    yield pipe
    pipe.close()


@pytest.fixture
def live_server(pipeline):
    port = free_port()
    app = create_app(pipeline, TOKEN, port=port)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while not server.started and time.time() < deadline:
        time.sleep(0.01)
    if not server.started:
        raise RuntimeError("server did not start")
    server.port = port  # type: ignore[attr-defined]
    yield server
    server.should_exit = True
    thread.join(timeout=5)
