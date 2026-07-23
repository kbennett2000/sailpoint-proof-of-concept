# Eval — ISC API task definitions + ground truth

This directory defines the tasks the eval harness scores against. Each task is a common SailPoint
Identity Security Cloud (ISC) API job phrased the way a developer would ask, paired with
**ground truth** — the correct endpoints, method, API version, auth flow, parameters, and scopes —
derived entirely from SailPoint's official OpenAPI specs. Nothing here is hand-invented: every
claim traces back to a specific file + `operationId` in
[`sailpoint-oss/api-specs`](https://github.com/sailpoint-oss/api-specs) at a pinned commit.

> **What this is not (yet):** scoring is **correctness-against-spec, not runtime execution.** No
> live ISC tenant is available to this project, so the eval does not call the real API — it checks
> an AI tool's answer against ground truth. Runtime validation comes later. See
> [ADR-0002](../docs/adr/adr-0002-eval-methodology-and-task-format.md).

## Layout

```
eval/
  specs.yaml         # the pinned spec repo + commit SHA all ground truth resolves against
  tasks/*.yaml       # one task per file (11 tasks)
  validate.py        # schema/anchoring quality gate
  harness/           # the scoring harness (ADR-0004): run a model, score it deterministically
  conditions/        # public-docs-manifest.yaml — committed page list + hashes (ADR-0005)
  docs-cache/        # GITIGNORED public-docs snapshot text (never committed)
  tests/             # pytest suite for the parser + scorer (the auditable core)
  results/           # committed run output (summary.md, scores.json, raw responses)
  requirements.txt   # PyYAML + jsonschema + anthropic + pytest (ADR-0003, ADR-0004)
```

## How to read a task file

Each `tasks/<id>.yaml` has:

- **`id` / `category`** — identifier (matches the filename) and one of `foundational`,
  `daily-automation`, `multi-step`.
- **`prompt`** — the natural-language ask fed to an AI tool in the harness cycle.
- **`ground_truth`** — `endpoints` (each with `method`, `path`, `api_version`, `operation_id`, and
  an anchor), plus `auth_flow`, `required_scopes`, `key_parameters`, `success_shape`, and
  `common_failure_modes`.
- **`notes`** — version divergences, coverage gaps, and alternatives.

**Anchoring (the credibility guarantee):** every endpoint carries **either** a
`spec_ref: { file, operation_id }` (present in the spec at the pinned SHA) **or**, when the spec
doesn't cover it, `coverage: doc-only` + a `doc_ref` to the authoritative SailPoint doc. To verify
a `spec_ref`, append its `file` to the `base_url` in [`specs.yaml`](specs.yaml).

## Run the validator

The validator is the quality gate for every downstream cycle. It is offline (no network) and
checks the schema, the id/filename match, the full task set, and that every endpoint is anchored.

```bash
pip install -r eval/requirements.txt
python eval/validate.py        # add -v for a per-file summary
```

Exit `0` = all valid; `1` = one or more problems (printed per file); `2` = setup error.

## Run the harness

The harness (design in [ADR-0004](../docs/adr/adr-0004-eval-harness-and-scoring.md)) runs a model
against each task, extracts a structured `answer-summary` block from the response, and scores it
deterministically against ground truth — **no LLM judges another LLM**, so a skeptic can hand-audit
every score from the archived raw response.

**Transport (ADR-0006, ADR-0008).** All result-grade runs are driven through the **Claude
subscription via the Claude Code CLI** (`--provider cli`, the default — no API key or SDK needed);
the **Anthropic API** path (`--provider api`, temp 0) remains an optional round two. Tool
permissions are set **per condition** (ADR-0008): no-context/public-docs disallow every tool;
`mcp` allows only the SailPoint MCP server's tools. Each run is captured as a stream-json transcript
and **asserted for tool discipline** (zero tools, or only `mcp__sailpoint__*`); a violating run is
discarded and re-run. The CLI exposes no temperature control, so runs use default sampling
(recorded); **N=5** captures variance. Runs are **resumable** — an archived, discipline-passing run
is reused on restart.

```bash
python -m eval.harness ping                              # confirm the subscription transport works
python -m eval.harness run --condition no-context --n 5  # all 11 tasks (default --provider cli, resumable)
python -m eval.harness fetch-docs                         # cache the public-docs snapshot (network)
python -m eval.harness run --condition public-docs --n 5  # run the docs condition
python -m eval.harness run --condition mcp --n 5          # the fix — needs .mcp.json + the mcp SDK
python -m eval.harness compare <A> <B> <C> --out eval/results/comparison-tri.md   # 2+ dirs
python -m eval.harness invented eval/results/<dir>        # list proposed endpoints that aren't real
python -m eval.harness spec-size                          # spec-stuffing infeasibility numbers
```

Output lands in `eval/results/<date>-<condition>/` (`summary.md`, `scores.json`, and per-run raw
responses + transcripts + tool-use records under `runs/`). `--mock` smoke-tests the whole pipeline
offline. Tests run with `python -m pytest eval/tests`.

Unparseable answer blocks are recorded as **`format_failure`** — their own category, reported
separately and never silently scored zero or passed.

### Conditions: the floor vs. the headline

A **condition** decides what context the model gets besides the task prompt; the interface is
pluggable so conditions are added without touching the runner or scorer.

- **`no-context`** *(shipped)* — the model gets the task prompt and nothing else. This is the
  **floor reference**: what a developer gets typing a cold question into an AI tool. **It is not
  the headline number.**
- **`public-docs`** *(shipped)* — the model given SailPoint's own documentation as it exists today,
  injected as a cached snapshot (see below).
- **`mcp`** *(shipped)* — the model given this project's context layer: the SailPoint MCP server's
  four tools (`mcp-server/`) and nothing else, same prompt as `no-context`, no injected docs. This is
  the "after."

The product claim is the **`public-docs` vs. `mcp`** delta (the fresh N=5 tri-condition run, all
three conditions same model + transport). `no-context` calibrates the floor; `public-docs` is
"today, best effort with their docs." The tri-run comparison is
[`results/comparison-tri-2026-07-23.md`](results/comparison-tri-2026-07-23.md); ADR-0008 records the
transport, the per-condition lockdown, and the transcript auditing that make it defensible.

### The `public-docs` condition (ADR-0005)

For each task the harness injects a cached snapshot of the SailPoint documentation pages that
**their own navigation points a developer at** (getting-started/auth + topic guide + API-reference
page(s)). The page list, fetch dates, and content hashes are committed in
[`conditions/public-docs-manifest.yaml`](conditions/public-docs-manifest.yaml); the **page text
itself is never committed** (`eval/docs-cache/` is gitignored) because SailPoint's docs are their
copyrighted content — the manifest gives reproducibility (re-fetch and compare hashes) without
republishing their pages. Run `fetch-docs` to populate the cache before running the condition.

## Version note

Ground truth is pinned to **v3** for GA-covered tasks and **beta** only where beta alone covers a
capability (event triggers; account-aggregation `importAccounts`) — beta calls require the
`X-SailPoint-Experimental: true` header. Per SailPoint's
[versioning strategy](https://developer.sailpoint.com/docs/api/api-versioning-strategy), v3/beta/
yearly versions are deprecated (supported to ~Q2 2028) in favor of newer per-service semantic
versions; re-pinning the SHA and revisiting task versions is tracked future work. Full rationale
and the task-file schema are in [ADR-0002](../docs/adr/adr-0002-eval-methodology-and-task-format.md).
