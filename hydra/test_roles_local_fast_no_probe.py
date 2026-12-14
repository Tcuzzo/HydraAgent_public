"""RED-first contract tests for local fast `hydra roles` without blocking probes (AUD-22)."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from hydra.__main__ import _build_parser
from hydra.cli import cmd_runtime
from hydra.llm import LlmError, OllamaClient

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_hydra_roles_makes_no_network_calls_by_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`hydra roles` is local routing display and must not open sockets by default."""
    opened: list[tuple] = []
    real_socket = socket.socket

    def blocked(*args, **kwargs):
        opened.append((args, kwargs))
        raise AssertionError("hydra roles opened a socket during default local listing")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)

    args = _build_parser().parse_args(["roles", "--env-dir", str(tmp_path)])
    try:
        rc = cmd_runtime.cmd_roles(args)
    finally:
        monkeypatch.setattr(socket, "socket", real_socket)

    assert rc == 0
    assert opened == []
    out = capsys.readouterr().out
    assert "model= " not in out
    for role in ("planner:", "doer:", "auditor:"):
        assert role in out


def test_local_list_models_stops_on_connection_refused_without_double_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When localhost refuses /api/tags, list_models must not stall a second time on /v1/models."""
    urls: list[str] = []

    def fail_conn(self: OllamaClient, url: str, *, timeout: float) -> dict:
        urls.append(url)
        raise LlmError("could not reach provider: connection refused", kind="connection")

    monkeypatch.setattr(OllamaClient, "_get_json", fail_conn)
    client = OllamaClient(endpoint="http://localhost:19999")
    with pytest.raises(LlmError):
        client.list_models(timeout=1.0)

    assert urls == ["http://localhost:19999/api/tags"], urls


def test_local_list_models_still_falls_back_on_http_404_for_openai_compat_servers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local OpenAI-compatible servers (vLLM/llama.cpp) that 404 /api/tags still resolve via /v1/models."""
    urls: list[str] = []

    def fake_get(self: OllamaClient, url: str, *, timeout: float) -> dict:
        urls.append(url)
        if url.endswith("/api/tags"):
            raise LlmError("HTTP 404: not found", kind="client")
        return {"data": [{"id": "local-vllm-model"}]}

    monkeypatch.setattr(OllamaClient, "_get_json", fake_get)
    client = OllamaClient(endpoint="http://localhost:19999")
    names = client.list_models(timeout=1.0)
    assert names == ["local-vllm-model"]
    assert urls == ["http://localhost:19999/api/tags", "http://localhost:19999/v1/models"]


def test_hydra_roles_subprocess_fast_with_closed_local_endpoint(tmp_path: Path) -> None:
    """Cold subprocess `hydra roles` stays fast even when no local Ollama server is listening."""
    env = dict(os.environ)
    env["HYDRA_ENV_DIR"] = str(tmp_path)
    env["OLLAMA_ENDPOINT"] = "http://localhost:19999"
    started = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "hydra", "roles", "--env-dir", str(tmp_path)],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    elapsed = time.perf_counter() - started
    assert proc.returncode == 0, proc.stderr
    assert elapsed < 10.0, f"hydra roles took {elapsed:.2f}s with closed local port"
    for role in ("planner:", "doer:", "auditor:"):
        assert role in proc.stdout
    assert "model= " not in proc.stdout
