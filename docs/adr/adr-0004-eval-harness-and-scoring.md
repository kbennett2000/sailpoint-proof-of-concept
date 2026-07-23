# ADR-0004: Eval harness and deterministic scoring

## Status
Accepted

## Context
[ADR-0002](adr-0002-eval-methodology-and-task-format.md) fixed what the eval measures and the
task-file format; [ADR-0003](adr-0003-eval-tooling-stack.md) fixed the Python tooling stack and
the 11 tasks now carry spec-traceable ground truth. This cycle builds the **harness**: run an AI
model against each task prompt, extract a structured answer, and **score it against ground truth**
along the ADR-0002 dimensions.

The whole point of the project is a credible before/after number, so the harness has one
overriding design constraint: **a skeptical SailPoint engineer must be able to audit any score by
hand.** That rules out an LLM judge and forces a deterministic, readable scorer over a structured
answer block. This ADR records the harness architecture, the answer contract, and the exact
normalization rules the scorer applies — including the judgment calls the real ground-truth data
forced.

## Decision

### Model under test
The model is called through the **Anthropic API**. Configuration comes from `.env` (never
committed, never logged):

- `EVAL_MODEL` — the model string (default `claude-sonnet-4-6`).
- `ANTHROPIC_API_KEY` — the API key.

Calls use **temperature 0** and **N=3 runs per task per condition** so run-to-run variance is
visible rather than hidden behind a single sample. Every result records metadata: `model`,
`date`, the pinned `spec_sha` (read from [`eval/specs.yaml`](../../eval/specs.yaml)), `condition`,
`temperature`, and `n`. If `ANTHROPIC_API_KEY` is absent the harness does not fabricate output: it
prints a clear BLOCKED message and exits cleanly (see Consequences).

### Conditions are pluggable; this cycle ships one
A **condition** decides what context the model gets besides the task prompt. It is an interface
(`build_messages(task) -> messages`) with a name-keyed registry, so later cycles add conditions
without touching the runner or scorer.

This cycle ships exactly one: **`no-context`** — the model receives the task prompt and nothing
else (no docs, no tools). This is the **floor reference**: what a developer gets typing a cold
question into an AI tool. It is **not the headline**. The headline comparison this project is
building toward is the later **`public-docs`** condition (model pointed at SailPoint's docs as
they exist today) versus the **`mcp`** condition (model given our context layer). The floor exists
to calibrate that delta, not to stand in for it. `eval/README.md` states this in the same terms so
nobody mistakes the floor for the product claim.

### Structured answer block + deterministic scorer (no LLM judge)
The harness appends a **fixed instruction suffix** to every task prompt. The model answers
normally (code + explanation) and then ends its response with a single fenced block:

````
```answer-summary
endpoints:
  - method: GET
    path: /v3/accounts        # {brace} placeholders for path params; no host, no query string
    api_version: v3
auth_flow: OAuth2 bearer token
required_scopes: [idn:accounts:read]
key_parameters: [filters]
```
````

The scorer parses **only** this block and compares it to ground truth. No model ever judges
another model's output — every dimension is a mechanical string comparison a human can re-check.
The **full raw response is archived** next to the parsed block and the score, so the audit trail
is complete.

### Unparseable answers are a distinct outcome
If the answer block is missing, is not valid YAML, or lacks the required keys, the run is recorded
as **`format_failure`** — reported as its own category, never silently scored zero and never
silently passed. A format failure means "the model did not answer in the contract," which is a
different fact from "the model answered wrongly," and the report keeps them separate.

### Scoring dimensions and normalization
Per endpoint, the six ADR-0002 dimensions are scored. All comparisons are normalized so that
cosmetically-different-but-equivalent answers match:

- **path** — strip scheme/host/tenant and any query string; strip a leading version segment
  (`/v3`, `/beta`, `/oauth`, `/v2024|25|26`, `/<service>/v1`) from **both** sides; compare the
  remaining segments **case-insensitively**. A ground-truth `{param}` segment matches **any**
  braced placeholder segment (`{id}`, `{sourceId}`, `{whatever}`) regardless of the name inside.
- **method** — uppercase exact match.
- **api_version** — scored from the `api_version` field (lowercased, de-slashed), **not** re-read
  from the path. `oauth`/`v3`/`beta` compare literally.
- **auth_flow** — matched by **concept containment**, separator-insensitive (`client credentials`,
  `client-credentials`, `client_credentials` are one concept; `bearer` another). Ground-truth prose
  can mention both (the grant task describes obtaining a *bearer* token via *client-credentials*),
  so the scorer takes the more specific present concept as the requirement — `client-credentials`
  for the token-grant task, `bearer` for the per-call tasks — and the answer matches if it names
  that concept. An answer that additionally names the other concept (e.g. "client credentials
  bearer token") still matches. *(Refined in cycle 4: the original single-label enum with
  precedence mis-scored correct answers phrased "client credentials bearer token" and answers
  using a space instead of a hyphen; found by the required hand-check of the first live run.)* The
  `X-SailPoint-Experimental` header requirement is a separate fact captured in task notes, not
  folded into this dimension.
- **required_scopes** — each ground-truth scope string is reduced to its bare token by splitting
  on `#` and trimming (task ground truth carries inline `# comments` on scopes). See the judgment
  call below for the match rule.
- **key_parameters** — the answer lists parameter **names**; ground truth lists
  `{name, in, required, note}` maps. See the judgment call below.

### Multi-endpoint tasks
Each ground-truth endpoint is greedily matched to the answer's best endpoint by
method + normalized path. **Endpoint-set coverage** = (ground-truth endpoints matched) / (total
ground-truth endpoints); the per-endpoint dimension scores are computed on the matched pairs. The
per-endpoint match detail is written to the report, so when a task lists a secondary/context
endpoint (e.g. `auth-token` also lists `createPersonalAccessToken`) and the model omits it, the
report shows exactly which endpoint was missed rather than hiding it in an aggregate.

### Judgment calls the ground-truth data forced
Two ADR-0002 dimensions say "containment — all ground-truth-required entries present." The real
task files made the literal reading unfair, so the scorer refines it and records why:

- **required_scopes → any-of overlap, not strict AND.** Several tasks list scopes that are
  *alternatives*, not joint requirements: `identity-accounts` lists `idn:accounts:read` with
  `idn:accounts:manage # also accepted`; `grant-revoke` lists an admin scope *or* a self-service
  scope; `find-identity` lists one scope per candidate endpoint. Requiring all listed scopes at
  once would fail a model that correctly named one valid scope. A deterministic scorer cannot
  reliably tell "also accepted" alternatives from jointly-required scopes via inline comments, so
  the scope dimension **passes when the answer names at least one scope in the ground-truth set**,
  and the report shows which matched. Empty ground-truth scope list (e.g. `auth-token`) is
  trivially satisfied.
- **key_parameters → required-subset containment.** Ground-truth `key_parameters` include optional
  fields (paging `limit`/`offset`, a `filters` query param). The dimension scores **containment
  over the `required: true` subset** of ground-truth parameter names (case-insensitive); optional
  params and answer extras are ignored; a task with no required params is trivially satisfied. A
  model should not lose points for omitting an optional page-size hint.

Both deviations are surfaced in the generated report and in this ADR precisely because they are
judgment calls a reviewer is entitled to disagree with — the alternative (silently applying an
unfair rule) is worse.

### Results are committed
Raw responses, per-run scores, and a generated `summary.md` + machine-readable `scores.json` live
in `eval/results/<date>-<condition>/`. Open methodology is the credibility; the numbers ship with
the repo. Fabricated numbers never ship — a mocked runner exists for tests and offline smoke
runs, and its output is never committed as a baseline.

### One command
```
python -m eval.harness run --condition no-context
```
Flags: `--n` (default 3), `--tasks id,id` (default all 11), `--model` (override `EVAL_MODEL`),
`--out` (results dir), `--mock` (use the mocked runner, no API key needed). Tests run with
`python -m pytest eval/tests`.

### Dependency additions
This extends ADR-0003's stack with two libraries in [`eval/requirements.txt`](../../eval/requirements.txt):
`anthropic` (the official SDK for the model-under-test call) and `pytest` (the scorer/parser test
runner). Still no build step. `.env` parsing is done by a tiny in-repo reader — no `python-dotenv`
dependency — to keep the footprint minimal and auditable.

## Consequences
- Every score is a mechanical comparison a skeptic can reproduce by hand from the archived raw
  response; there is no model-judges-model step to trust.
- `format_failure` is a first-class outcome, so "didn't follow the format" is never confused with
  "got the API wrong."
- The two scoring judgment calls (any-of scopes; required-subset params) are documented here and
  echoed in the report; a reviewer can tighten either rule and re-score without touching ground
  truth.
- The `no-context` floor is explicitly labelled as not the headline, protecting against the number
  being quoted out of context.
- With no `ANTHROPIC_API_KEY` in the environment, the live baseline is **BLOCKED**: the harness,
  scorer, tests, and report generator are complete and proven on the mocked runner, and an
  operator produces the real baseline by supplying a key and running the one command above.
- The condition interface means `public-docs` and `mcp` (the headline pair) are added in later
  cycles without reworking the runner or scorer.
