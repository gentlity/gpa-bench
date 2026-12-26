"""The suite itself must not read the Keychain or reach the network (see the autouse fixture in conftest.py)."""

from __future__ import annotations

import socket
import subprocess

import pytest

from gpa_bench.llm import OPENROUTER_KEYCHAIN, keychain_secret


def test_keychain_reads_are_blocked(monkeypatch):
    monkeypatch.setattr("sys.platform", "darwin")
    assert keychain_secret(OPENROUTER_KEYCHAIN) is None  # the real item, if any, is never read
    r = subprocess.run(
        ["security", "find-generic-password", "-s", "x", "-w"], capture_output=True, text=True
    )
    assert r.returncode == 44 and r.stdout == ""


@pytest.mark.parametrize("host", ["openrouter.ai", "api.anthropic.com", "93.184.216.34"])
def test_connections_to_other_hosts_fail(host):
    with pytest.raises(OSError, match="blocked in tests"):
        socket.create_connection((host, 443), timeout=1)


def test_loopback_is_allowed():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    c = socket.create_connection(srv.getsockname(), timeout=2)
    c.close()
    srv.close()
