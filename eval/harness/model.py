"""Model-under-test client: a thin Anthropic wrapper plus a MockModel.

The `anthropic` SDK is imported lazily inside the real client so that tests and
`--mock` runs work with no SDK and no API key installed (ADR-0004). Retries use
simple exponential backoff on transient API errors. Secrets are never logged.
"""
from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class ModelResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class ModelError(RuntimeError):
    """Raised when a model call ultimately fails (after retries)."""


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
