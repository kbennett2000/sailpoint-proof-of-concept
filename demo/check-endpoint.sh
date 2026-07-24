#!/usr/bin/env bash
# check-endpoint.sh <METHOD> <PATH> — the on-camera receipt.
#
# Looks a method+path up in SailPoint's own vendored spec (pinned SHA 545c4ad) using the MCP server's
# OWN index — the exact same normalization the eval scorer and the server use. Prints a big green
# FOUND — <file>:<line> (with the resolved version-path, operationId, and scopes) or a big red
# NOT FOUND IN SPEC. This is how the audience checks, live, that the "before" endpoint is a fabrication
# and the "after" endpoint is real. Depends only on PyYAML (the pure core needs no MCP SDK).
#
#   ./check-endpoint.sh POST /beta/identity-profiles/identity-preview   # → green FOUND
#   ./check-endpoint.sh POST /v3/transforms/{id}/preview                # → red NOT FOUND
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$DIR/.." && pwd)"

BOLD="\033[1m"; RESET="\033[0m"
GREEN_BG="\033[1;42;30m"; RED_BG="\033[1;41;97m"
GREEN="\033[1;32m"; RED="\033[1;31m"; DIM="\033[2m"

if [[ $# -lt 2 ]]; then
  echo "usage: $(basename "$0") <METHOD> <PATH>" >&2
  echo "   e.g. $(basename "$0") POST /beta/identity-profiles/identity-preview" >&2
  exit 2
fi
METHOD="$1"; ENDPOINT_PATH="$2"

# Resolve against the server's own index. `python -` reads the script from the heredoc; the two args
# land in sys.argv[1:]. Only PyYAML is needed — no `mcp` SDK.
OUT="$(uv run --quiet --with PyYAML --directory "$REPO_ROOT/mcp-server" python - "$METHOD" "$ENDPOINT_PATH" <<'PY'
import sys
from isc_spec_context.tools import ToolContext
from isc_spec_context.spec_source import vendored_root

method, path = sys.argv[1], sys.argv[2]
ctx = ToolContext.load()
op = ctx.index.find(method, path)
if op is None:
    print(f"NOTFOUND\t{ctx.index.sha}")
    sys.exit(0)

# Locate the method line inside the operation's own path file for a file:line receipt.
line_no = 1
try:
    fp = vendored_root() / op.file
    for i, ln in enumerate(fp.read_text().splitlines(), start=1):
        if ln.strip().lower().startswith(method.lower() + ":"):
            line_no = i
            break
except OSError:
    pass

scopes = ", ".join(op.acceptable_scopes) or "(none in spec)"
print("\t".join([
    "FOUND",
    op.file,
    str(line_no),
    op.path,
    op.operation_id,
    op.api_version,
    scopes,
    ctx.index.sha,
]))
PY
)"

STATUS="$(printf '%s' "$OUT" | head -1 | cut -f1)"

echo
if [[ "$STATUS" == "FOUND" ]]; then
  IFS=$'\t' read -r _ FILE LINE VPATH OPID VER SCOPES SHA <<<"$(printf '%s' "$OUT" | head -1)"
  echo -e "  ${GREEN_BG}                                                            ${RESET}"
  echo -e "  ${GREEN_BG}   ✓  F O U N D   I N   S P E C                             ${RESET}"
  echo -e "  ${GREEN_BG}                                                            ${RESET}"
  echo
  echo -e "  ${GREEN}${BOLD}${METHOD} ${VPATH}${RESET}"
  echo -e "  ${BOLD}receipt:${RESET}  mcp-server/vendored-spec/${GREEN}${FILE}:${LINE}${RESET}"
  echo -e "  ${BOLD}operationId:${RESET}  ${OPID}   ${DIM}(${VER})${RESET}"
  echo -e "  ${BOLD}scopes:${RESET}  ${SCOPES}"
  echo -e "  ${DIM}pinned spec SHA ${SHA:0:7}${RESET}"
else
  SHA="$(printf '%s' "$OUT" | head -1 | cut -f2)"
  echo -e "  ${RED_BG}                                                            ${RESET}"
  echo -e "  ${RED_BG}   ✗  N O T   F O U N D   I N   S P E C                      ${RESET}"
  echo -e "  ${RED_BG}                                                            ${RESET}"
  echo
  echo -e "  ${RED}${BOLD}${METHOD} ${ENDPOINT_PATH}${RESET}"
  echo -e "  ${DIM}No such operation in SailPoint's own OpenAPI spec — this endpoint is invented.${RESET}"
  echo -e "  ${DIM}pinned spec SHA ${SHA:0:7}${RESET}"
fi
echo
