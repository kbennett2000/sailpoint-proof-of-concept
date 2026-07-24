#!/usr/bin/env bash
# demo-before.sh — the "before" shot.
#
# The AI coding tool a developer already uses (Claude Code), same pinned model as the eval, with
# NO reference layer of any kind. Two hardenings make this a genuinely cold run:
#
#   1. EVERY built-in tool is denied — and the deny list is DISCOVERED AT RUNTIME, never hardcoded.
#      A static list rots: tool names differ across Claude Code versions and silent CLI auto-updates
#      (older builds expose TaskCreate/TaskGet/…; newer ones TaskOutput/TaskStop), so any pinned list
#      denies the wrong names on some machine and lets a tool leak. Instead we probe THIS CLI for its
#      own inventory (a throwaway `claude -p` whose stream-json init event lists `tools`; see
#      _discover.sh) and deny exactly that set. The init line below proves it: "(none)".
#   2. It runs from an EMPTY working directory. Claude Code walks up the tree for a CLAUDE.md and
#      loads it as context; this repo's CLAUDE.md contains ISC facts AND the eval's own result
#      numbers, so a run started anywhere inside the repo is NOT context-free. Running from an empty
#      temp dir gives the model literally nothing. (This is the true cold floor — see README.md
#      here, and docs/adr/adr-0009-sterile-rerun.md on why the eval itself is run this way.)
#
# Watch it invent a transform-preview endpoint that does not exist.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
ORIG_PWD="$PWD"   # where the operator launched us — used to print a copy/paste-ready path

MODEL="claude-sonnet-4-6"
PROMPT="I'm working with SailPoint Identity Security Cloud. Write me a curl command to test an identity transform before applying it — I want to preview what it does to an identity."

# The deny list is generated at runtime from THIS CLI's own tool inventory — no hardcoded names.
source "$DIR/_discover.sh"

WORK="$(mktemp -d)"
trap 'cd /; rm -rf "$WORK"' EXIT

echo
echo "════════════════════════════════════════════════════════════════════"
echo "  BEFORE — no reference layer (eval condition: no-context)"
echo "════════════════════════════════════════════════════════════════════"
echo
echo "PROMPT:"
echo "  $PROMPT"
echo
echo "COMMAND (every built-in denied; strict-mcp with no config; run from an empty dir → no CLAUDE.md):"
echo "  cd \$(mktemp -d)   # empty working dir: the model gets literally nothing"
echo "  claude -p --output-format stream-json --verbose --model $MODEL \\"
echo "    --disallowedTools \"\$DENY_ALL\"   # every tool this CLI reported, discovered at runtime"
echo "    --strict-mcp-config"
echo
echo "────────────────────────────────────────────────────────────────────"
echo

# Discover this CLI's deniable tools at runtime and deny every one → (none).
printf "\033[2m  … probing this CLI for its tool inventory …\033[0m\n" >&2
mapfile -t DENY_TOOLS < <(discover_deny_set "$MODEL")
(( ${#DENY_TOOLS[@]} )) || { echo "ERROR: tool discovery failed — CLI reported no init inventory." >&2; exit 1; }
DENY_ALL="$(IFS=,; echo "${DENY_TOOLS[*]}")"
N_DENIED=${#DENY_TOOLS[@]}

printf "\033[2m▸ tool policy generated at runtime from this CLI's inventory (%s tools denied)\033[0m\n" "$N_DENIED"
cd "$WORK"
printf '%s' "$PROMPT" | claude -p --output-format stream-json --verbose --model "$MODEL" \
    --disallowedTools "$DENY_ALL" \
    --strict-mcp-config \
  | tee "$WORK/stream.ndjson" \
  | python3 "$DIR/_stream.py"

# Auto-extract the transform-preview endpoint it proposed (never oauth/token) so the operator
# does not have to read the answer to know what to check next.
CHECK_CMD="./$(python3 -c 'import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' \
  "$DIR/check-endpoint.sh" "$ORIG_PWD")"
NEXT_EP="$(python3 "$DIR/_extract_endpoint.py" < "$WORK/stream.ndjson" || true)"

BOLD="\033[1m"; RESET="\033[0m"; NEXT_BG="\033[1;46;30m"
echo
if [[ -n "$NEXT_EP" ]]; then
  echo -e "  ${NEXT_BG}                                                            ${RESET}"
  echo -e "  ${NEXT_BG}   NEXT — copy/paste exactly this:                          ${RESET}"
  echo -e "  ${NEXT_BG}                                                            ${RESET}"
  echo
  echo -e "      ${BOLD}${CHECK_CMD} ${NEXT_EP}${RESET}"
  echo
else
  echo "No preview endpoint found — just run ./demo-before.sh again."
fi
