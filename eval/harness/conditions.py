"""Conditions: what context the model gets besides the task prompt (ADR-0004, ADR-0005).

A condition is pluggable behind a small interface and a name-keyed registry, so later
cycles add conditions without touching the runner or scorer. Shipped: `no-context` (the
floor, task prompt only) and `public-docs` (SailPoint's own docs injected as context).
"""
from __future__ import annotations

import json
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path

from .docs_fetch import ROLE_PRIORITY, cache_path_for, load_manifest
from .model import CliPolicy, deny_all_policy
from .prompt import build_prompt

_CHARS_PER_TOKEN = 4  # keep in step with scorer/specsize token estimates

# The MCP server's tool namespace (server named "sailpoint" in .mcp.json) and the discovery
# meta-tool Claude Code uses to surface deferred MCP tools. Both are legitimate "using the context
# layer"; everything else is a discipline violation in the mcp condition.
MCP_TOOL_PREFIX = "mcp__sailpoint__"
MCP_DISCOVERY_TOOL = "ToolSearch"
REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_CONFIG_PATH = str(REPO_ROOT / ".mcp.json")

_STERILE_MCP_CONFIG: str | None = None


def _sterile_mcp_config() -> str:
    """Path to an MCP config that starts the sailpoint server with an ABSOLUTE `--directory`.

    The committed repo `.mcp.json` uses a *relative* `--directory mcp-server`, which resolves only
    when `claude` is launched from the repo root. Sterile runs (ADR-0009) launch from an empty temp
    cwd, so that relative path would point nowhere and the server would silently FAIL to start — a
    dead server is indistinguishable from a model that chose not to consult. This writes an equivalent
    config with an absolute `--directory` (once per process, cached) so the server starts from any cwd.
    """
    global _STERILE_MCP_CONFIG
    if _STERILE_MCP_CONFIG is None:
        cfg = {
            "mcpServers": {
                "sailpoint": {
                    "type": "stdio",
                    "command": "uv",
                    "args": [
                        "run", "--with", "mcp", "--with", "PyYAML",
                        "--directory", str(REPO_ROOT / "mcp-server"),
                        "python", "-m", "isc_spec_context.server",
                    ],
                }
            }
        }
        fd, path = tempfile.mkstemp(prefix="sailpoint-abs-", suffix=".mcp.json")
        with open(fd, "w") as fh:
            json.dump(cfg, fh)
        _STERILE_MCP_CONFIG = path
    return _STERILE_MCP_CONFIG


class Condition(ABC):
    """Builds the messages sent to the model for a given task, and its CLI tool policy."""

    name: str

    @abstractmethod
    def build_messages(self, task: dict) -> list[dict]:
        """Return an Anthropic-style messages list for this task."""
        raise NotImplementedError

    def system_prompt(self, task: dict) -> str | None:
        """Optional system prompt. None for conditions that need none."""
        return None

    def cli_policy(self) -> CliPolicy:
        """The Claude Code CLI tool policy for this condition (ADR-0008). Default: no tools."""
        return deny_all_policy()

    def check_tools(self, tool_uses: list[dict]) -> tuple[bool, str]:
        """Assert per-run tool discipline from the transcript. Default: zero tools allowed."""
        names = [t.get("name") for t in tool_uses]
        offenders = [n for n in names if n]
        if offenders:
            return False, f"used tools in a tool-free condition: {sorted(set(offenders))}"
        return True, "no tools used (as required)"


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


class McpCondition(Condition):
    """The fix: the model gets the task prompt (same as no-context) plus the SailPoint MCP server's
    four tools — and nothing else (ADR-0007, ADR-0008).

    Deliberately no injected docs and no "use the tools" nudge: the tools are advertised by the CLI
    exactly as they are for a developer who has the server installed, and the model decides whether
    to consult them. If it under-uses them, that is a first-class finding, not something we engineer
    away. The tool policy allows only `mcp__sailpoint__*` (+ the ToolSearch discovery meta-tool);
    everything else is denied and asserted against per run.
    """

    name = "mcp"

    def __init__(self, mcp_config: str | None = None):
        # Default to the absolute-directory config so the server starts under a sterile temp cwd.
        self._mcp_config = mcp_config or _sterile_mcp_config()

    def build_messages(self, task: dict) -> list[dict]:
        return [{"role": "user", "content": build_prompt(task["prompt"])}]

    def cli_policy(self) -> CliPolicy:
        # Deny every built-in tool EXCEPT ToolSearch (needed to discover the deferred MCP tools);
        # allow the sailpoint MCP tools; strict-mcp so no other MCP server can leak in; bypass the
        # first-use trust prompt that would otherwise silently drop the server in headless mode.
        from .model import CLI_BUILTIN_TOOLS
        disallowed = [t for t in CLI_BUILTIN_TOOLS if t != MCP_DISCOVERY_TOOL]
        return CliPolicy(
            disallowed_tools=disallowed,
            allowed_tools=[f"{MCP_TOOL_PREFIX}*", MCP_DISCOVERY_TOOL],
            mcp_config=self._mcp_config,
            strict_mcp=True,
            permission_mode="bypassPermissions",
        )

    def check_tools(self, tool_uses: list[dict]) -> tuple[bool, str]:
        names = [t.get("name") for t in tool_uses if t.get("name")]
        bad = [n for n in names if not (n.startswith(MCP_TOOL_PREFIX) or n == MCP_DISCOVERY_TOOL)]
        if bad:
            return False, f"used non-sailpoint tools: {sorted(set(bad))}"
        sailpoint_calls = [n for n in names if n.startswith(MCP_TOOL_PREFIX)]
        # zero sailpoint calls is allowed (the model chose not to consult the server — a finding),
        # but note it so the report can surface how often that happened.
        note = (f"only sailpoint tools ({len(sailpoint_calls)} call(s))"
                if sailpoint_calls else "no sailpoint tools used (model answered from memory)")
        return True, note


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
register(McpCondition())
