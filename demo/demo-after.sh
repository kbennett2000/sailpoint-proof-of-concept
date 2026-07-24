#!/usr/bin/env bash
# demo-after.sh — the "after" shot.
#
# Identical prompt, identical pinned model, identical empty working dir. The ONLY thing that changes
# vs demo-before.sh is the reference layer: the SailPoint MCP server's four tools are available (and
# nothing else — every built-in denied except ToolSearch, the discovery plumbing that surfaces the
# deferred mcp__sailpoint__* tools). There is deliberately NO "use the tools" nudge — the model
# decides on its own, exactly as the eval measured.
#
# Two things worth knowing:
#   * We run from an empty temp dir (so no CLAUDE.md leaks in) and point --mcp-config at a config with
#     an ABSOLUTE --directory. The committed repo .mcp.json uses a RELATIVE --directory that only
#     resolves when claude is launched from the repo root; from anywhere else the server silently
#     FAILS to start and the model, seeing no tools, answers from memory. Absolute path avoids that.
#   * The init line below is the proof: "MCP servers: sailpoint" and, once discovered, the
#     mcp__sailpoint__* calls scroll by (🔧). If you ever see zero tool calls here, check that the
#     server didn't fail — that is the #1 way this demo goes wrong on camera.
#
# Watch the tool calls scroll by, then watch it cite the real endpoint.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$DIR/.." && pwd)"
ORIG_PWD="$PWD"   # where the operator launched us — used to print a copy/paste-ready path

MODEL="claude-sonnet-4-6"
PROMPT="I'm working with SailPoint Identity Security Cloud. Write me a curl command to test an identity transform before applying it — I want to preview what it does to an identity."

# Deny list generated at runtime from THIS CLI's own inventory (no hardcoded names), MINUS ToolSearch
# — kept so the deferred mcp__sailpoint__* tools can be discovered. See _discover.sh for the why.
source "$DIR/_discover.sh"

WORK="$(mktemp -d)"
trap 'cd /; rm -rf "$WORK"' EXIT

# Same server as the committed .mcp.json, but with an ABSOLUTE --directory so it starts from any cwd.
cat > "$WORK/sailpoint.mcp.json" <<JSON
{
  "mcpServers": {
    "sailpoint": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "--with", "mcp", "--with", "PyYAML",
               "--directory", "$REPO_ROOT/mcp-server",
               "python", "-m", "isc_spec_context.server"]
    }
  }
}
JSON

echo
echo "════════════════════════════════════════════════════════════════════"
echo "  AFTER — SailPoint MCP server available (eval condition: mcp)"
echo "════════════════════════════════════════════════════════════════════"
echo
echo "PROMPT (identical — no nudge added):"
echo "  $PROMPT"
echo
echo "COMMAND (only mcp__sailpoint__* + ToolSearch discovery; every other built-in denied):"
echo "  cd \$(mktemp -d)   # same empty working dir as BEFORE — only the server differs"
echo "  claude -p --output-format stream-json --verbose --model $MODEL \\"
echo "    --disallowedTools \"\$DENY_ALL\"   # every discovered tool except ToolSearch (runtime)"
echo "    --allowedTools 'mcp__sailpoint__*,ToolSearch' \\"
echo "    --mcp-config <sailpoint server, absolute dir> --strict-mcp-config --permission-mode bypassPermissions"
echo
echo "────────────────────────────────────────────────────────────────────"
echo

# Discover this CLI's deniable tools at runtime and deny every one EXCEPT ToolSearch → ⚙ = ToolSearch.
printf "\033[2m  … probing this CLI for its tool inventory …\033[0m\n" >&2
mapfile -t DENY_TOOLS < <(discover_deny_set "$MODEL" ToolSearch)
(( ${#DENY_TOOLS[@]} )) || { echo "ERROR: tool discovery failed — CLI reported no init inventory." >&2; exit 1; }
DENY_ALL="$(IFS=,; echo "${DENY_TOOLS[*]}")"
N_DENIED=${#DENY_TOOLS[@]}

printf "\033[2m▸ tool policy generated at runtime from this CLI's inventory (%s tools denied)\033[0m\n" "$N_DENIED"
cd "$WORK"
printf '%s' "$PROMPT" | claude -p --output-format stream-json --verbose --model "$MODEL" \
    --disallowedTools "$DENY_ALL" \
    --allowedTools 'mcp__sailpoint__*,ToolSearch' \
    --mcp-config "$WORK/sailpoint.mcp.json" --strict-mcp-config --permission-mode bypassPermissions \
  | python3 "$DIR/_stream.py"

# The correct answer is known and fixed, so no extraction is needed here — print the same
# big copy/paste footer so the operator never has to read the answer.
CHECK_CMD="./$(python3 -c 'import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' \
  "$DIR/check-endpoint.sh" "$ORIG_PWD")"

BOLD="\033[1m"; RESET="\033[0m"; NEXT_BG="\033[1;46;30m"
echo
echo -e "  ${NEXT_BG}                                                            ${RESET}"
echo -e "  ${NEXT_BG}   NEXT — copy/paste exactly this:                          ${RESET}"
echo -e "  ${NEXT_BG}                                                            ${RESET}"
echo
echo -e "      ${BOLD}${CHECK_CMD} POST /beta/identity-profiles/identity-preview${RESET}"
echo
