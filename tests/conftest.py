"""Shared pytest fixtures: sample data and a live Flask test server."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import pytest
from werkzeug.serving import make_server

logging.getLogger("werkzeug").setLevel(logging.WARNING)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture()
def sample_js_text() -> str:
    return (FIXTURES / "sample.js").read_text(encoding="utf-8")


@pytest.fixture()
def live_app() -> str:
    """Run the controlled Flask test app on an ephemeral localhost port."""
    from test_app.app import app

    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join(timeout=5)
