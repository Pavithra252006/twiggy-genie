"""Start one real server on a free port with a throwaway SQLite database."""
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    PORT = sock.getsockname()[1]
os.environ.update(PORT=str(PORT), ENFORCE_HOURS="0", SIM_STEP_SECONDS="3600",
                  DATABASE_URL=f"sqlite:///{tempfile.mkdtemp()}/test.db", MCP_URL="")


@pytest.fixture(scope="session")
def base_url():
    import uvicorn

    from app.main import app

    server = uvicorn.Server(uvicorn.Config(app, port=PORT, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{PORT}"
    server.should_exit = True
    thread.join(5)


@pytest.fixture
def new_token(base_url):
    def make(diet="nonveg", allergens=(), city="Bengaluru", budget=500):
        body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
        return httpx.post(f"{base_url}/api/eval/token", json=body).json()["token"]
    return make
