"""Conditions: what context the model gets besides the task prompt (ADR-0004, ADR-0005).

A condition is pluggable behind a small interface and a name-keyed registry, so later
cycles add conditions without touching the runner or scorer. Shipped: `no-context` (the
floor, task prompt only) and `public-docs` (SailPoint's own docs injected as context).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from .docs_fetch import ROLE_PRIORITY, cache_path_for, load_manifest
from .prompt import build_prompt

_CHARS_PER_TOKEN = 4  # keep in step with scorer/specsize token estimates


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


class PublicDocsCondition(Condition):
    """Inject SailPoint's own documentation (cached snapshot) as context (ADR-0005).

    Loads the per-task pages from the committed manifest + the gitignored cache, orders them
    by role priority, enforces the token budget (dropping lowest-priority pages first, then
    truncating the tail of the last kept page), and prepends the labelled context to the task.
    """

    name = "public-docs"

    def __init__(self, manifest: dict | None = None):
        self._manifest_override = manifest  # loaded lazily so import/registration is cheap

    @property
    def _manifest(self) -> dict:
        if self._manifest_override is not None:
            return self._manifest_override
        return load_manifest()

    @property
    def _budget(self) -> int:
        return int(self._manifest.get("budget_tokens", 15000))

    def _role_rank(self, role: str) -> int:
        return ROLE_PRIORITY.index(role) if role in ROLE_PRIORITY else len(ROLE_PRIORITY)

    def _pages_for(self, task_id: str) -> list[dict]:
        entry = (self._manifest.get("tasks") or {}).get(task_id)
        if not entry:
            raise KeyError(f"public-docs manifest has no entry for task '{task_id}'")
        return sorted(entry.get("pages", []), key=lambda p: self._role_rank(p.get("role", "")))

    def _load_text(self, task_id: str, page: dict) -> str:
        path = cache_path_for(task_id, page["url"])
        if not path.exists():
            raise FileNotFoundError(
                f"no cached doc for {task_id} <- {page['url']}. Run "
                "`python -m eval.harness fetch-docs` first."
            )
        return path.read_text()

    def build_context(self, task_id: str) -> str:
        """Assemble the labelled, budget-limited docs context block for a task."""
        budget_chars = self._budget * _CHARS_PER_TOKEN
        used = 0
        blocks: list[str] = []
        for page in self._pages_for(task_id):
            text = self._load_text(task_id, page).strip()
            if not text:
                continue
            header = f"\n===== SailPoint docs: {page['url']} =====\n"
            remaining = budget_chars - used - len(header)
            if remaining <= 0:
                break
            if len(text) > remaining:
                text = text[:remaining].rstrip() + "\n[... truncated to fit context budget ...]"
            blocks.append(header + text)
            used += len(header) + len(text)
        joined = "\n".join(blocks)
        return (
            "You have been given excerpts from SailPoint's official documentation below. "
            "Use them to answer accurately.\n" + joined
        )

    def build_messages(self, task: dict) -> list[dict]:
        context = self.build_context(task["id"])
        content = context + "\n\n" + build_prompt(task["prompt"])
        return [{"role": "user", "content": content}]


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
register(PublicDocsCondition())
