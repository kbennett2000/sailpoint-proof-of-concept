# _discover.sh — runtime tool discovery, sourced by demo-before.sh / demo-after.sh.
#
# The demo denies built-in tools by name. A STATIC list can't work: tool names drift across Claude
# Code versions and silent CLI auto-updates (older builds expose TaskCreate/TaskGet/TaskList/
# TaskUpdate; newer ones TaskOutput/TaskStop; AskUserQuestion/EnterPlanMode appeared later still).
# Any pinned list denies the wrong names on some machine — leaking a tool, or warning "matches no
# known tool". So instead we ask THIS cli what it exposes and deny exactly that.
#
# One subtlety forces a loop rather than a single probe: the init event does NOT enumerate every
# deniable tool up front. Denying the primary file tools (Read/Edit/Write) UNMASKS fallback
# read-only tools (Glob/Grep) that weren't listed before. So a single "list then deny" leaks them.
# discover_deny_set therefore runs to a FIXPOINT: deny what's visible, re-probe, repeat until nothing
# new appears (empirically 2–3 rounds). Every name denied is one the CLI itself just reported, so
# there are zero "matches no known tool" warnings by construction.

# _probe_visible MODEL DENYCSV -> prints tool names visible to the model (one per line) when DENYCSV
# is applied. Mechanism: a throwaway `claude -p` whose stream-json `init` event lists `tools` (the
# same event _stream.py renders as the ⚙ line). _discover_tools.py reads that one event and exits,
# closing the pipe so the probe dies on its next write (SIGPIPE) — init handshake only, never a full
# turn. Built-ins only: --strict-mcp-config + empty cwd = no MCP tools, no CLAUDE.md.
_probe_visible() {
  local model="$1" deny="$2" dir probe
  dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  probe="$(mktemp -d)"
  local -a args=(-p --output-format stream-json --verbose --model "$model" --strict-mcp-config)
  [[ -n "$deny" ]] && args+=(--disallowedTools "$deny")
  # `|| true`: the probe is meant to die by SIGPIPE once _discover_tools.py has the init event;
  # under `set -o pipefail` that non-zero must not abort the caller.
  ( cd "$probe" && printf 'probe' | timeout 120 claude "${args[@]}" 2>/dev/null \
      | python3 "$dir/_discover_tools.py" ) || true
  rm -rf "$probe"
}

# discover_deny_set MODEL [KEEP...] -> prints the complete set of deniable tool names for THIS cli
# (one per line), EXCLUDING any KEEP names (e.g. ToolSearch, which the AFTER shot leaves available).
discover_deny_set() {
  local model="$1"; shift
  local keep=" $* "                       # space-padded for whole-word matching
  local deny="" round=0 visible added t
  while (( round < 8 )); do               # safety cap; converges in 2–3 in practice
    round=$(( round + 1 ))
    visible="$(_probe_visible "$model" "$deny")"
    added=""
    while IFS= read -r t; do
      [[ -n "$t" ]] || continue
      [[ "$keep" == *" $t "* ]] && continue          # never deny a KEEP tool
      [[ ",$deny," == *",$t,"* ]] && continue        # already in the deny set
      deny="${deny:+$deny,}$t"
      added="yes"
    done <<< "$visible"
    [[ -z "$added" ]] && break                        # nothing new visible → fixpoint reached
  done
  [[ -n "$deny" ]] && printf '%s\n' "$deny" | tr ',' '\n'
}
