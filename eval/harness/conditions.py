"""Conditions: what context the model gets besides the task prompt (ADR-0004).

A condition is pluggable behind a small interface and a name-keyed registry, so
later cycles add `public-docs` and `mcp` without touching the runner or scorer.
This cycle ships one: `no-context` — the floor reference (task prompt only).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from .prompt import build_prompt


class Condition(ABC):
    """Builds the messages sent to the model for a given task."""

    name: str

    @abstractmethod
    def build_messages(self, task: dict) -> list[dict]:
        """Return an Anthropic-style messages list for this task."""
        raise NotImplementedError

    def system_prompt(self, task: dict) -> str | None:
        """Optional system prompt. None for conditions that need none."""
        return None


class NoContextCondition(Condition):
    """Floor reference: the model gets the task prompt (+ answer contract) and nothing else."""

    name = "no-context"

    def build_messages(self, task: dict) -> list[dict]:
        return [{"role": "user", "content": build_prompt(task["prompt"])}]


_REGISTRY: dict[str, Condition] = {}


def register(condition: Condition) -> None:
    _REGISTRY[condition.name] = condition


def get_condition(name: str) -> Condition:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY)) or "(none)"
        raise KeyError(f"unknown condition '{name}'; available: {available}")
    return _REGISTRY[name]


def available_conditions() -> list[str]:
    return sorted(_REGISTRY)


register(NoContextCondition())
