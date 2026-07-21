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

```bash
pip install -r eval/requirements.txt
cp .env.example .env        # set ANTHROPIC_API_KEY (and optionally EVAL_MODEL)
python -m eval.harness run --condition no-context        # N=3, all 11 tasks, temperature 0
```

Output lands in `eval/results/<date>-<condition>/` (`summary.md`, `scores.json`, and per-run raw
responses under `runs/`). Without a key it prints a BLOCKED message and exits without fabricating
results; `--mock` smoke-tests the whole pipeline offline. Tests run with `python -m pytest eval/tests`.

Unparseable answer blocks are recorded as **`format_failure`** — their own category, reported
separately and never silently scored zero or passed.

### Conditions: the floor vs. the headline

A **condition** decides what context the model gets besides the task prompt; the interface is
pluggable so conditions are added without touching the runner or scorer.

- **`no-context`** *(shipped)* — the model gets the task prompt and nothing else. This is the
  **floor reference**: what a developer gets typing a cold question into an AI tool. **It is not
  the headline number.**
- **`public-docs`** *(planned)* — the model pointed at SailPoint's docs as they exist today.
- **`mcp`** *(planned)* — the model given this project's context layer.

The product claim this project is building toward is the **`public-docs` vs. `mcp`** delta. The
floor exists to calibrate that comparison, not to stand in for it.

## Version note

Ground truth is pinned to **v3** for GA-covered tasks and **beta** only where beta alone covers a
capability (event triggers; account-aggregation `importAccounts`) — beta calls require the
`X-SailPoint-Experimental: true` header. Per SailPoint's
[versioning strategy](https://developer.sailpoint.com/docs/api/api-versioning-strategy), v3/beta/
yearly versions are deprecated (supported to ~Q2 2028) in favor of newer per-service semantic
versions; re-pinning the SHA and revisiting task versions is tracked future work. Full rationale
and the task-file schema are in [ADR-0002](../docs/adr/adr-0002-eval-methodology-and-task-format.md).
