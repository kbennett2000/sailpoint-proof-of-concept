"""Model-under-test client: Anthropic API, Claude-CLI (subscription), and a MockModel.

Two live transports (ADR-0006):
  * `AnthropicModel` — the Anthropic Messages API (needs ANTHROPIC_API_KEY + the SDK).
  * `ClaudeCliModel` — the Claude Code CLI in headless mode (`claude -p`), authenticated
    by the operator's Claude subscription; no API key or SDK required.
Both return a `ModelResponse`; the scorer and runner are transport-agnostic. Retries use
simple exponential backoff. Secrets are never logged.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from dataclasses import dataclass


@dataclass
class ModelResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    duration_ms: int = 0
    model_reported: str | None = None


class ModelError(RuntimeError):
    """Raised when a model call ultimately fails (after retries)."""


# Tools disallowed for the CLI transport so a completion cannot pull external context
# (which would contaminate the no-context condition) or touch the filesystem. The model
# answers only from its own knowledge or the docs the condition explicitly injects.
CLI_DISALLOWED_TOOLS = [
    "Bash", "Edit", "Write", "Read", "Grep", "Glob", "Task",
    "WebSearch", "WebFetch", "NotebookEdit", "TodoWrite",
]


class AnthropicModel:
    """Calls the model under test through the Anthropic Messages API."""

    def __init__(self, api_key: str, model: str, *, temperature: float = 0.0,
                 max_tokens: int = 4096, max_retries: int = 4):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_retries = max_retries
        try:
            import anthropic  # imported lazily; not needed for tests/--mock
        except ImportError as exc:  # pragma: no cover - exercised only on live path
            raise ModelError(
                "the 'anthropic' package is required for live runs; "
                "install it with: pip install -r eval/requirements.txt"
            ) from exc
        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=api_key)

    def complete(self, messages: list[dict], system: str | None = None) -> ModelResponse:
        anthropic = self._anthropic
        transient = (
            getattr(anthropic, "APIStatusError", Exception),
            getattr(anthropic, "APIConnectionError", Exception),
            getattr(anthropic, "RateLimitError", Exception),
        )
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                kwargs = dict(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    messages=messages,
                )
                if system:
                    kwargs["system"] = system
                resp = self._client.messages.create(**kwargs)
                text = "".join(
                    block.text for block in resp.content
                    if getattr(block, "type", None) == "text"
                )
                usage = getattr(resp, "usage", None)
                return ModelResponse(
                    text=text,
                    input_tokens=getattr(usage, "input_tokens", 0) or 0,
                    output_tokens=getattr(usage, "output_tokens", 0) or 0,
                )
            except transient as exc:  # pragma: no cover - live-path retry
                last_exc = exc
                if attempt == self.max_retries - 1:
                    break
                # exponential backoff: 1s, 2s, 4s, ...
                time.sleep(2 ** attempt)
        raise ModelError(f"model call failed after {self.max_retries} attempts: {last_exc}")


def _primary_model(payload: dict) -> str | None:
    """The CLI reports no top-level model; derive the primary answering model from
    `modelUsage` (the one with the most output tokens — auxiliary steps use a small
    helper model like haiku)."""
    usage_by_model = payload.get("modelUsage") or {}
    if not usage_by_model:
        return None
    return max(
        usage_by_model.items(),
        key=lambda kv: (kv[1] or {}).get("outputTokens", (kv[1] or {}).get("output_tokens", 0)) or 0,
    )[0]


def _messages_to_prompt(messages: list[dict]) -> str:
    """Flatten an Anthropic-style messages list to a single prompt string for the CLI."""
    parts = []
    for m in messages:
        if m.get("role") == "user":
            content = m.get("content", "")
            if isinstance(content, list):  # content blocks
                content = "\n".join(
                    b.get("text", "") for b in content if isinstance(b, dict)
                )
            parts.append(str(content))
    return "\n\n".join(parts)


class ClaudeCliModel:
    """Model-under-test via the Claude Code CLI (`claude -p`), using the Claude subscription.

    No API key or SDK required. Tools are disallowed so the completion is a pure single-shot
    answer with no external retrieval or filesystem access (ADR-0006). The CLI does not expose
    a temperature control, so runs use the model's default sampling.
    """

    def __init__(self, model: str | None = None, *, timeout: int = 300, max_retries: int = 3,
                 cli_path: str = "claude"):
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.cli_path = shutil.which(cli_path) or cli_path
        if not shutil.which(cli_path):
            raise ModelError(
                f"the Claude CLI ('{cli_path}') was not found on PATH; the subscription "
                "transport needs Claude Code installed."
            )

    def _build_cmd(self, system: str | None) -> list[str]:
        cmd = [self.cli_path, "-p", "--output-format", "json",
               "--disallowed-tools", *CLI_DISALLOWED_TOOLS]
        if self.model:
            cmd += ["--model", self.model]
        if system:
            cmd += ["--system-prompt", system]
        return cmd

    def _invoke(self, prompt: str, system: str | None) -> ModelResponse:
        cmd = self._build_cmd(system)
        proc = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True, timeout=self.timeout
        )
        if proc.returncode != 0:
            raise ModelError(
                f"claude CLI exited {proc.returncode}: {(proc.stderr or '').strip()[:300]}"
            )
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise ModelError(f"claude CLI did not return JSON: {exc}") from exc
        if payload.get("is_error"):
            raise ModelError(f"claude CLI reported an error: {str(payload.get('result'))[:300]}")
        text = payload.get("result") or ""
        usage = payload.get("usage") or {}
        return ModelResponse(
            text=text,
            input_tokens=int(usage.get("input_tokens", 0) or 0),
            output_tokens=int(usage.get("output_tokens", 0) or 0),
            cost_usd=float(payload.get("total_cost_usd", 0.0) or 0.0),
            duration_ms=int(payload.get("duration_ms", 0) or 0),
            model_reported=_primary_model(payload) or self.model,
        )

    def complete(self, messages: list[dict], system: str | None = None) -> ModelResponse:
        prompt = _messages_to_prompt(messages)
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                resp = self._invoke(prompt, system)
                if not resp.text.strip():
                    raise ModelError("claude CLI returned an empty result")
                return resp
            except (ModelError, subprocess.TimeoutExpired) as exc:
                last_exc = exc
                if attempt == self.max_retries - 1:
                    break
                time.sleep(2 ** attempt)  # 1s, 2s, 4s
        raise ModelError(f"claude CLI call failed after {self.max_retries} attempts: {last_exc}")

    def ping(self) -> ModelResponse:
        """Cheap health check: confirm the subscription transport answers before a full run."""
        return self._invoke("Reply with exactly the word: pong", None)


class MockModel:
    """Deterministic stand-in for tests and offline smoke runs.

    `responses` maps a task id to the canned response text. Unknown ids get
    `default`. No network, no key, no SDK.
    """

    def __init__(self, responses: dict[str, str] | None = None, default: str = ""):
        self.responses = responses or {}
        self.default = default
        self.model = "mock-model"
        self.calls: list[str] = []

    def complete_for_task(self, task_id: str) -> ModelResponse:
        self.calls.append(task_id)
        return ModelResponse(text=self.responses.get(task_id, self.default))
