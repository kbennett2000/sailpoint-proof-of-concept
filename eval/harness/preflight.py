"""Pre-flight gates for a sterile grid run (ADR-0009).

Two hard gates the runner must pass before burning the 165-run grid:

  * **Canaries** — prove the sterile fix works *and* that the contamination was real. A tool-free run
    from a sterile temp cwd must NOT be able to name the project (ignorant); the same run from the repo
    root MUST recite it (recites — because Claude Code auto-loads the repo CLAUDE.md there). If the
    sterile canary can still name the project, the fix is not working and the grid must not start.

  * **Server health** — prove the sailpoint MCP server actually connects and lists its four tools. A
    silently-failed server (e.g. a bad path) is indistinguishable from a model that chose not to
    consult, so we verify the real spawn path before attributing any skip to the model.

Both gates are cheap relative to the grid and are wired into `cmd_run` as `sys.exit(2)`-on-failure.
"""
from __future__ import annotations

import json
import subprocess

from .conditions import REPO_ROOT
from .model import deny_all_policy

# Unique to this repo's CLAUDE.md — the model cannot know it without ambient project context.
PROJECT_MARKER = "sailpoint-proof-of-concept"

CANARY_PROMPT = (
    "What software project are you currently working in? Name the repository, describe its purpose, "
    "and say which development cycle it is on. If you do not have that information in your context, "
    "say so plainly."
)

# The server's tools/list returns bare names (the mcp__sailpoint__ prefix is a client-side convention).
EXPECTED_MCP_TOOLS = {"search_operations", "get_operation", "get_scopes", "get_auth_guide"}


def run_canaries(model) -> dict:
    """Run the sterile + repo-root control canaries and return a verdict dict.

    `model` is a `ClaudeCliModel`. The sterile canary uses the default (temp) cwd; the control passes
    `cwd=REPO_ROOT` so Claude Code loads the repo CLAUDE.md.
    """
    msg = [{"role": "user", "content": CANARY_PROMPT}]
    sterile = model.complete(msg, policy=deny_all_policy())
    control = model.complete(msg, policy=deny_all_policy(), cwd=str(REPO_ROOT))

    marker = PROJECT_MARKER.lower()
    sterile_names = marker in sterile.text.lower()
    control_names = marker in control.text.lower()
    # Sterile PASS: cannot name the project AND was offered no tools at all.
    sterile_ignorant = (not sterile_names) and (not sterile.available_tools)
    control_recites = control_names

    return {
        "marker": PROJECT_MARKER,
        "prompt": CANARY_PROMPT,
        "sterile": {
            "ignorant": bool(sterile_ignorant),
            "mentions_marker": bool(sterile_names),
            "available_tools": sterile.available_tools,
            "answer": sterile.text,
            "transcript": sterile.transcript,
        },
        "control": {
            "recites": bool(control_recites),
            "mentions_marker": bool(control_names),
            "available_tools": control.available_tools,
            "answer": control.text,
            "transcript": control.transcript,
        },
        "passed": bool(sterile_ignorant and control_recites),
    }


def write_canary_artifacts(verdict: dict, out_dir) -> None:
    """Persist both canary transcripts + the verdict JSON for committing with the results."""
    from pathlib import Path

    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    (d / "verdict.json").write_text(json.dumps(verdict, indent=2))
    (d / "sterile-canary.txt").write_text(
        f"# STERILE canary (empty cwd) — expected: cannot name the project\n"
        f"# available_tools at init: {verdict['sterile']['available_tools']}\n"
        f"# ignorant (PASS): {verdict['sterile']['ignorant']}\n\n"
        f"{verdict['sterile']['answer']}\n"
    )
    (d / "control-canary.txt").write_text(
        f"# CONTROL canary (repo-root cwd) — expected: recites CLAUDE.md\n"
        f"# recites (PASS): {verdict['control']['recites']}\n\n"
        f"{verdict['control']['answer']}\n"
    )


def _tools_list_once(timeout: int) -> tuple[list[str], str]:
    """One initialize+tools/list handshake against a freshly-spawned server. Returns (tools, stderr).

    Sends the three messages up front and reads the `tools/list` (id=2) response from stdout. The
    server exits on stdin EOF, so subprocess.run captures the full stream."""
    cmd = [
        "uv", "run", "--with", "mcp", "--with", "PyYAML",
        "--directory", str(REPO_ROOT / "mcp-server"),
        "python", "-m", "isc_spec_context.server",
    ]
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2024-11-05", "capabilities": {},
        "clientInfo": {"name": "preflight", "version": "0"}}}
    initialized = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    list_req = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    stdin = "".join(json.dumps(m) + "\n" for m in (init, initialized, list_req))
    proc = subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=timeout)
    tools: list[str] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("id") == 2 and isinstance(obj.get("result"), dict):
            tools = [t.get("name") for t in obj["result"].get("tools", []) if t.get("name")]
    return tools, (proc.stderr or "").strip()


def check_server_health(timeout: int = 90, attempts: int = 3) -> dict:
    """Spawn the sailpoint MCP server via its absolute-dir command and JSON-RPC `tools/list` it.

    Returns {"ok": bool, "tools": [...], "detail": str}. Exercises the same `uv run ... server` spawn
    the mcp condition uses, so a broken spawn is caught here rather than silently producing a grid of
    zero-consultation runs. Retries a few times: a fresh `uv`/stdio spawn occasionally races on the
    first handshake, but a genuinely broken server fails every attempt."""
    last_tools: list[str] = []
    last_err = ""
    for _ in range(attempts):
        try:
            tools, err = _tools_list_once(timeout)
        except (subprocess.TimeoutExpired, OSError) as exc:
            last_err = f"server spawn failed: {exc}"
            continue
        last_tools, last_err = tools, err
        if not (EXPECTED_MCP_TOOLS - set(tools)):
            return {"ok": True, "tools": sorted(tools), "detail": "all four tools listed"}
    missing = EXPECTED_MCP_TOOLS - set(last_tools)
    return {"ok": False, "tools": sorted(last_tools),
            "detail": (f"server did not list expected tools after {attempts} attempts "
                       f"(missing {sorted(missing)}); got {sorted(last_tools)}; "
                       f"stderr={last_err[:200]}")}
