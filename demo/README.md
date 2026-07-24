# Demo — the before/after on one task

The eval measures the whole task set in aggregate (see [`eval/results/`](../eval/results/)
and [AUDIT.md](../AUDIT.md)). This directory shows the same effect happening live on a
single task: the same AI coding tool (Claude Code), the same pinned model
(`claude-sonnet-4-6`), and the same per-condition tool lockdown the eval used. The only
thing that changes between the two runs is the reference layer — nothing / the SailPoint
MCP server.

These are the exact scripts shown in the demo video.

## Requirements

- The `claude` CLI, logged in to a Claude subscription (no API key needed).
- [`uv`](https://docs.astral.sh/uv/) and `python3`.

Run everything from the repository root.

## The scripts

- **`demo-before.sh`** — Claude Code with no reference layer (the eval's `no-context`
  condition). Every built-in tool is denied up front and the call runs from a fresh empty
  temp directory, so the model gets nothing but the prompt — not even this repo's
  `CLAUDE.md`. It answers from memory.
- **`demo-after.sh`** — the identical prompt and model, with the SailPoint MCP server's
  four tools available and nothing else (every built-in denied except `ToolSearch`, the
  discovery plumbing that surfaces the deferred `mcp__sailpoint__*` tools). There is no
  "use the tools" nudge — the model decides on its own. It generates its MCP config at
  runtime with an absolute `--directory` pointed at this clone's `mcp-server/`, so it runs
  identically on any fresh checkout.
- **`check-endpoint.sh <METHOD> <PATH>`** — the independent receipt. Looks a method + path
  up in SailPoint's own vendored spec (at the pinned SHA) through the server's own index,
  and prints a green **FOUND — file:line** (with the resolved version path, operationId,
  and scopes) or a red **NOT FOUND IN SPEC**. Depends only on PyYAML.
- **`_stream.py`** — renders Claude Code's `stream-json` output for a live audience
  (assistant prose, a line per tool call, the model + cost). It is a view over the stream
  and changes nothing about the `claude` invocation.
- **`_extract_endpoint.py`** — reads the saved stream and pulls out the transform/preview
  endpoint the model proposed, so `demo-before.sh` can print the exact `check-endpoint.sh`
  command for that run. It never emits an `oauth`/`token` path (see the Step 1 note below).

## Run it

You never have to read the model's answer to know what to check next: each demo script prints
a **`NEXT — copy/paste exactly this`** line at the bottom with the exact `check-endpoint.sh`
command (method + path) for that run. Run a script, copy the line it prints, run it.

```bash
# 1. No reference layer — watch it invent a transform-preview endpoint,
#    then copy the "NEXT" line it prints (expect red NOT FOUND).
./demo/demo-before.sh

# 2. Same prompt + model, SailPoint MCP server available — watch the mcp__sailpoint__*
#    calls scroll by, then copy the "NEXT" line it prints (expect green FOUND — file:line).
./demo/demo-after.sh
```

The printed line always targets the transform endpoint (Step 2 of each answer), never the
`/oauth/token` call in Step 1: `/oauth/token` is a real endpoint but is absent from the
OpenAPI spec, so `check-endpoint.sh` reports it NOT FOUND even though it exists (see the
coverage-gap note in [`eval/tasks/auth-token.yaml`](../eval/tasks/auth-token.yaml)). The
extractor excludes it for that reason.

## Expected outcomes

- **`demo-before.sh` fabricates.** With no spec to consult, the model produces a
  plausible-looking transform-preview endpoint that does not exist in SailPoint's API — a
  *different* invented path from run to run. `check-endpoint.sh` on it prints red **NOT
  FOUND IN SPEC**.
- **`demo-after.sh` consults, then cites.** The model calls the server on its own
  (`ToolSearch → search_operations → …`, no nudge) and answers with the real endpoint,
  `POST /beta/identity-profiles/identity-preview`. Because that is a `/beta` operation, the
  correct curl also carries the `X-SailPoint-Experimental: true` header. `check-endpoint.sh`
  on it prints green **FOUND**, with the operationId, version, and scope from the spec.
- The `⚙ tools available to the model` line printed at the top of each run shows the
  lockdown live: `(none)` for before, `ToolSearch` + the `sailpoint` server for after. If
  `demo-after.sh` ever shows zero tool calls, the MCP server did not start — check that
  line before reading anything into the result.

## The systematic version

One task is an illustration, not evidence. The full measurement — 11 tasks, N=5, three
conditions, every raw transcript — is under [`eval/results/`](../eval/results/), and
[AUDIT.md](../AUDIT.md) reproduces every published number from committed artifacts.
