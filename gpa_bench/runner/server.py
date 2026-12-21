"""Run a world on a local port (in a background thread) for a browser and the harness."""

from __future__ import annotations

import secrets
import socket
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from gpa_bench.session import HarnessClient
from gpa_bench.sites import REGISTRY
from gpa_bench.world import World, create_app


def free_port(host: str = "127.0.0.1") -> int:
    """An unused TCP port."""
    with socket.socket() as s:
        s.bind((host, 0))
        return s.getsockname()[1]


class WorldServer:
    """A world served over HTTP. The harness token is random and known only to the runner."""

    def __init__(self, run_dir: Path | None, host: str = "127.0.0.1", port: int = 0) -> None:
        self.host = host
        self.port = port or free_port(host)
        self.token = secrets.token_hex(16)
        self.world = World(REGISTRY, run_dir=run_dir, token=self.token)
        config = uvicorn.Config(
            create_app(self.world), host=host, port=self.port, log_level="warning", lifespan="off"
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._http: httpx.Client | None = None

    @property
    def base_url(self) -> str:
        """``http://host:port`` of the world."""
        return f"http://{self.host}:{self.port}"

    @property
    def harness(self) -> HarnessClient:
        """A harness client for this world."""
        assert self._http is not None, "start the server first"
        return HarnessClient(self._http, self.token)

    def __enter__(self) -> WorldServer:
        self._thread.start()
        deadline = time.monotonic() + 15
        while not self._server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("world server did not start")
            time.sleep(0.02)
        self._http = httpx.Client(base_url=self.base_url, timeout=30)
        return self

    def __exit__(self, *exc: object) -> None:
        if self._http:
            self._http.close()
        self._server.should_exit = True
        self._thread.join(timeout=10)
