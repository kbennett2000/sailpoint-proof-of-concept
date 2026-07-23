# ADR-0006: Model transport via the Claude Code CLI (subscription)

## Status
Accepted

## Context
[ADR-0004](adr-0004-eval-harness-and-scoring.md) specified the model under test as the Anthropic
API (`ANTHROPIC_API_KEY` + the `anthropic` SDK), temperature 0. When cycle 4 came to produce the
first real numbers, the execution environment had **no API key, no `pip`, and no `anthropic` SDK**,
but it did have the **Claude Code CLI** installed and authenticated by the operator's Claude
subscription. The operator directed: use the subscription, not an API key.

This is a load-bearing decision (it changes how every model call is made and carries a sampling
caveat), so it gets its own ADR rather than being buried in the harness code.

## Decision
Add a second live transport, **`ClaudeCliModel`**, selected with `--provider cli` (now the
default). It invokes the model under test through the Claude Code CLI in headless mode:

```
claude -p --output-format json --model <EVAL_MODEL> \
  --disallowed-tools Bash Edit Write Read Grep Glob Task WebSearch WebFetch NotebookEdit TodoWrite \
  [--system-prompt <system>]
```

The task prompt is passed on **stdin** (task + public-docs context can be large; stdin avoids
argv limits). The JSON response is parsed for `result` (the answer text), `usage`
(input/output tokens), `total_cost_usd`, and `duration_ms`. The CLI reports no top-level model
field, so the **actual model** is derived from the `modelUsage` map (the entry with the most
output tokens — auxiliary CLI steps use a small helper model) and written to result metadata.

`--provider api` (the ADR-0004 `AnthropicModel`) remains available unchanged for whenever a key is
present. Nothing else changes: **same answer-block contract, same deterministic scorer, same
N=3.** Only the transport differs, and both conditions in a comparison use the same transport, so
the floor-vs-docs delta stays internally valid.

### Tools are disallowed (experimental validity)
Every context-providing and filesystem tool is disallowed. This is not cosmetic: if the CLI could
`WebSearch`/`WebFetch`, the **no-context** condition would no longer be no-context — the model
could retrieve the very docs the experiment is supposed to withhold. Disallowing tools guarantees
each answer comes only from the model's own knowledge (no-context) or the docs a condition
explicitly injects (public-docs). Headless `-p` also auto-denies any tool needing permission; the
explicit disallow-list is belt-and-suspenders and self-documenting.

### Honest caveats (recorded, not hidden)
- **No temperature control.** The CLI exposes no temperature flag, so runs use the model's default
  sampling, not ADR-0004's temperature 0. N=3 still surfaces run-to-run variance, and every result
  records `sampling: "cli default (temperature not configurable via CLI)"`. This is a deviation
  from ADR-0004 for the subscription transport specifically; the `api` transport still uses temp 0.
- **Transport overhead in token counts.** Claude Code carries its own system prompt/context, so the
  reported input-token counts include that baseline overhead. It does not affect scoring (which
  reads only the answer text), and it is identical across conditions.
- **Cost is subscription usage.** `total_cost_usd` is the CLI's reported figure; on a subscription
  it reflects usage accounting rather than a separate per-token bill. Reported for transparency.

## Consequences
- Cycle 4 produces real numbers with no API key or SDK — only the operator's Claude subscription.
- Results metadata now carries `provider`, `sampling`, `model_reported`, `total_cost_usd`, and
  `total_duration_ms`, so a reader sees exactly how a run was produced.
- The temperature deviation is explicit; a future API-key run can reproduce at temp 0 for
  comparison without any code change (`--provider api`).
- `python -m eval.harness ping` gives a cheap pre-run health check of the transport.
