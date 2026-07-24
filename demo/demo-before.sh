#!/usr/bin/env bash
# demo-before.sh — the "before" shot.
#
# The AI coding tool a developer already uses (Claude Code), same pinned model as the eval, with
# NO reference layer of any kind. Two hardenings make this a genuinely cold run:
#
#   1. EVERY built-in tool is denied (not just the dozen the eval named). The eval enforced "zero
#      tools" with a post-hoc transcript assertion that discarded+re-ran any leaky run, so its
#      up-front deny list didn't have to be exhaustive (it omitted Monitor, BashOutput, Workflow…).
#      This demo has no re-run safety net, so it denies everything up front. The init line below
#      proves it: "tools available to the model: (none)".
#   2. It runs from an EMPTY working directory. Claude Code walks up the tree for a CLAUDE.md and
#      loads it as context; this repo's CLAUDE.md contains ISC facts AND the eval's own result
#      numbers, so a run started anywhere inside the repo is NOT context-free. Running from an empty
#      temp dir gives the model literally nothing. (This is the true cold floor — see README.md
#      here, and docs/adr/adr-0009-sterile-rerun.md on why the eval itself is run this way.)
#
# Watch it invent a transform-preview endpoint that does not exist.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"

MODEL="claude-sonnet-4-6"
PROMPT="I'm working with SailPoint Identity Security Cloud. Write me a curl command to test an identity transform before applying it — I want to preview what it does to an identity."

# Every built-in tool this CLI (v2.1.204) exposes — verified against the stream-json `init` event,
# which reports "tools: []" under this list.
DENY_ALL="Bash,BashOutput,KillShell,KillBash,Edit,Write,Read,Glob,Grep,NotebookEdit,WebFetch,WebSearch,TodoWrite,Task,TaskCreate,TaskGet,TaskList,TaskUpdate,Agent,Skill,ExitPlanMode,Monitor,ListMcpResources,ReadMcpResource,ToolSearch,Artifact,CronCreate,CronDelete,CronList,DesignSync,EnterWorktree,ExitWorktree,PushNotification,RemoteTrigger,ReportFindings,ScheduleWakeup,SendMessage,Workflow"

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
echo "    --disallowedTools \"\$DENY_ALL\"   # all built-ins, incl. Monitor/Bash/Read/Workflow"
echo "    --strict-mcp-config"
echo
echo "────────────────────────────────────────────────────────────────────"
echo

cd "$WORK"
printf '%s' "$PROMPT" | claude -p --output-format stream-json --verbose --model "$MODEL" \
    --disallowedTools "$DENY_ALL" \
    --strict-mcp-config \
  | python3 "$DIR/_stream.py"

echo
echo "Now verify the transform endpoint from Step 2 of its answer:"
echo "  ./check-endpoint.sh POST <path>"
