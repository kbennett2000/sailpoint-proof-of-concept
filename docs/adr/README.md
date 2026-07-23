# Architecture Decision Records

Every load-bearing decision in this project is recorded here, numbered in the
order it was made. Read in sequence, they are the project's decision story: how
to frame the question, how to measure it fairly, how to run the model, how to
build the fix, and how to keep the whole thing honest. All are **Accepted**.

| # | Decision | In one line |
|---|---|---|
| [0001](adr-0001-repo-purpose-and-structure.md) | Repository purpose and structure | Three artifacts built in order — eval harness, auth golden path, MCP server — with an ADR-first, vertical-slice working agreement. |
| [0002](adr-0002-eval-methodology-and-task-format.md) | Eval methodology and task format | What the eval measures: a model proposes how to call the API from a docs source, scored against spec-traceable ground truth in a fixed task format. |
| [0003](adr-0003-eval-tooling-stack.md) | Eval tooling stack | Python 3 with only `PyYAML` and `jsonschema`; validator runs as a single command with no build step. |
| [0004](adr-0004-eval-harness-and-scoring.md) | Eval harness and deterministic scoring | Answers are parsed from a structured block and scored by exact comparison — no model judges another model. (The API transport it first assumed was later replaced by 0006/0008.) |
| [0005](adr-0005-public-docs-condition.md) | The `public-docs` condition | Inject a cached, hashed snapshot of SailPoint's own docs per task — measuring today's documentation as a context source, not live browsing. |
| [0006](adr-0006-model-transport-claude-cli.md) | Model transport via the Claude Code CLI | Run the model through `claude -p` on the subscription (`--provider cli`), removing the API-key requirement. |
| [0007](adr-0007-mcp-server-design.md) | MCP server design (the context layer) | A read-only, zero-live-call MCP server built from the pinned spec plus a small labeled curated layer, serving operations, scopes, version, and the auth flow. |
| [0008](adr-0008-tri-condition-transport-and-lockdown.md) | Tri-condition transport, tool lockdown, transcript auditing | One model, one transport across all three conditions; tool policy locked per condition and proven per run from the transcript. Includes the disclosed answer-key correction. |
| [0009](adr-0009-sterile-rerun.md) | Sterile re-run — de-contaminating the headline | Re-run the grid from a fresh empty working directory so no ambient `CLAUDE.md` loads; supersede the contaminated cycle-6 floor with full disclosure; add a model-pin guard. |

New decisions get the next number in sequence; superseded ones are marked, not
deleted.
