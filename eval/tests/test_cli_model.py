"""Tests for the Claude-CLI transport parsing (eval/harness/model.py).

The subprocess is mocked — no real CLI calls. Verifies JSON parsing, primary-model
extraction from modelUsage, and error handling.
"""
import json
import subprocess

import pytest

from eval.harness import model as model_mod
from eval.harness.model import ClaudeCliModel, ModelError


def _fake_run(payload):
    def run(cmd, input=None, capture_output=True, text=True, timeout=None):
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")
    return run


@pytest.fixture(autouse=True)
def _on_path(monkeypatch):
    # pretend the CLI exists regardless of the test host
    monkeypatch.setattr(model_mod.shutil, "which", lambda name: "/usr/bin/claude")


def test_parses_result_usage_and_primary_model(monkeypatch):
    payload = {
        "is_error": False,
        "result": "the answer",
        "total_cost_usd": 0.0321,
        "duration_ms": 4200,
        "usage": {"input_tokens": 100, "output_tokens": 50},
        "modelUsage": {
            "claude-haiku-4-5-20251001": {"outputTokens": 3},
            "claude-sonnet-4-6": {"outputTokens": 55},
        },
    }
    monkeypatch.setattr(model_mod.subprocess, "run", _fake_run(payload))
    m = ClaudeCliModel("claude-sonnet-4-6")
    resp = m.complete([{"role": "user", "content": "hi"}])
    assert resp.text == "the answer"
    assert resp.input_tokens == 100 and resp.output_tokens == 50
    assert resp.cost_usd == 0.0321
    assert resp.model_reported == "claude-sonnet-4-6"  # picked over the tiny haiku usage


def test_is_error_raises(monkeypatch):
    payload = {"is_error": True, "result": "quota exceeded"}
    monkeypatch.setattr(model_mod.subprocess, "run", _fake_run(payload))
    m = ClaudeCliModel(max_retries=1)
    with pytest.raises(ModelError):
        m.complete([{"role": "user", "content": "hi"}])


def test_nonzero_exit_raises(monkeypatch):
    def run(cmd, input=None, capture_output=True, text=True, timeout=None):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="boom")
    monkeypatch.setattr(model_mod.subprocess, "run", run)
    m = ClaudeCliModel(max_retries=1)
    with pytest.raises(ModelError):
        m.complete([{"role": "user", "content": "hi"}])


def test_disallowed_tools_in_command(monkeypatch):
    captured = {}

    def run(cmd, input=None, capture_output=True, text=True, timeout=None):
        captured["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0,
            stdout=json.dumps({"result": "ok", "modelUsage": {}}), stderr="")

    monkeypatch.setattr(model_mod.subprocess, "run", run)
    ClaudeCliModel("m").complete([{"role": "user", "content": "hi"}])
    assert "--disallowed-tools" in captured["cmd"]
    assert "WebSearch" in captured["cmd"] and "WebFetch" in captured["cmd"]
