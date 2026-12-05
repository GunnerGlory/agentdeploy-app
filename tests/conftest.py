import socket
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agentdeploy.config import Settings  # noqa: E402
from agentdeploy.main import create_app  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ECHO_AGENT = ROOT / "examples" / "agents" / "echo_agent" / "agent.py"


@pytest.fixture()
def settings(tmp_path):
    # Pick a fresh free base port per test so tests never collide with each
    # other (or with anything else already listening on this machine).
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        base_port = sock.getsockname()[1]
    return Settings(
        data_dir=tmp_path / "data",
        runtime="process",
        api_key="",
        port=8080,
        base_port=base_port,
        reconcile_interval=0,  # tests drive reconcile explicitly
        health_timeout=1.0,
        log_format="text",
    )


@pytest.fixture()
def app(settings):
    return create_app(settings)


@pytest.fixture()
def echo_agent_body():
    return {
        "name": "echo-agent",
        "description": "test agent",
        "command": [sys.executable, str(ECHO_AGENT)],
        "port": 8000,
    }


def wait_until(predicate, timeout=20, interval=0.25):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()
