#!/usr/bin/env python3
"""Render Claude Code `--output-format stream-json --verbose` NDJSON for a live audience.

Reads the raw stream on stdin (exactly what the eval harness parses) and prints, in real time:
  * assistant prose as it arrives
  * a bold highlighted line for every tool call  (🔧 → mcp__sailpoint__search_operations {...})
  * a dim one-liner for each tool result
  * a final divider with the model + cost from the `result` event

Stdlib only — no third-party deps, so it runs anywhere `python3` does. This is a *view* over the
stream; it changes nothing about the `claude` invocation, which stays byte-identical to the eval's.
"""
import json
import sys

# ANSI — plain strings so the source is legible on camera too.
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RESET = "\033[0m"


def _compact(value, limit=220):
    try:
        s = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        s = str(value)
    s = " ".join(s.split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _emit(text):
    sys.stdout.write(text)
    sys.stdout.flush()


def main():
    saw_text = False
    seen_model = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = obj.get("type")

        if kind == "system" and obj.get("subtype") == "init":
            tools = obj.get("tools") or []
            servers = [s.get("name") for s in (obj.get("mcp_servers") or [])]
            tools_s = ", ".join(tools) if tools else "(none)"
            servers_s = ", ".join(servers) if servers else "(none)"
            _emit(
                f"{BOLD}{YELLOW}⚙ tools available to the model:{RESET} {tools_s}\n"
                f"{BOLD}{YELLOW}⚙ MCP servers:{RESET} {servers_s}\n\n"
            )
        elif kind == "assistant":
            msg = obj.get("message", {}) or {}
            seen_model = msg.get("model") or seen_model
            for block in msg.get("content", []) or []:
                bt = block.get("type")
                if bt == "text":
                    text = block.get("text", "")
                    if text:
                        saw_text = True
                        _emit(text if text.endswith("\n") else text + "\n")
                elif bt == "tool_use":
                    name = block.get("name", "?")
                    _emit(
                        f"\n{BOLD}{CYAN}🔧 → {name}{RESET}  "
                        f"{DIM}{_compact(block.get('input'))}{RESET}\n"
                    )
        elif kind == "user":
            # tool_result blocks come back on user-role events
            msg = obj.get("message", {}) or {}
            for block in msg.get("content", []) or []:
                if block.get("type") != "tool_result":
                    continue
                content = block.get("content")
                if isinstance(content, list):
                    text = " ".join(
                        b.get("text", "") for b in content if isinstance(b, dict)
                    )
                else:
                    text = str(content or "")
                n = len(text)
                _emit(f"{DIM}   ↳ tool result — {n} chars{RESET}\n")
        elif kind == "result":
            model = obj.get("model") or seen_model or ""
            cost = obj.get("total_cost_usd")
            err = obj.get("is_error")
            _emit(f"\n{DIM}{'─' * 60}{RESET}\n")
            tag = f"{YELLOW}(error){RESET} " if err else ""
            cost_s = f"  cost ${cost:.4f}" if isinstance(cost, (int, float)) else ""
            _emit(f"{DIM}{tag}model {model or '?'}{cost_s}{RESET}\n")

    if not saw_text:
        _emit(f"{DIM}(no assistant text in stream){RESET}\n")


if __name__ == "__main__":
    main()
