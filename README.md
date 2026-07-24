# sailpoint-proof-of-concept

A measurement of how accurately AI coding tools complete common SailPoint
Identity Security Cloud (ISC) API tasks — cold, with today's public docs, and
with a spec-derived MCP context layer — and a working build of that context layer.

## The finding

One model (`claude-sonnet-4-6`), one transport, 11 ISC API tasks scored
deterministically against spec-derived ground truth, N=5 per task = 55 runs per
condition (165 across the three). Adding a read-only, spec-derived MCP context
layer raised overall task accuracy from **73% to 93%**. Giving the model today's
public documentation instead moved it the other way, to **68%** — below the cold
baseline. The largest single driver is scopes: getting the correct OAuth
**scopes** right went from 22% cold to 100% with the server, and *down* to 2%
with the docs.

| dimension | no-context | public-docs | mcp |
|---|---|---|---|
| endpoint | 76% | 81% | 86% |
| method | 76% | 81% | 86% |
| version | 76% | 59% | 86% |
| auth | 98% | 100% | 98% |
| scopes | 22% | 2% | 100% |
| params | 87% | 87% | 98% |
| **overall** | **73%** | **68%** | **93%** |

Auth stays near-ceiling in every condition: the OAuth2 client-credentials flow
is common knowledge the model already has, so the context layer adds little
there. The movement is elsewhere.

Canonical results, with the full per-task breakdown and every raw transcript:
[`eval/results/comparison-sterile-2026-07-23.md`](eval/results/comparison-sterile-2026-07-23.md).
This is the cycle-7 *sterile* run; see [Method & integrity](#method--integrity)
for why "sterile," and [`eval/results/README.md`](eval/results/README.md) for
which numbers are canonical versus superseded.

## Why it happens

Four mechanisms, each traceable to a task definition, a decision record, or a
measurement:

- **Version incoherence.** Several operations exist only under `/beta` and are
  rejected without an `X-SailPoint-Experimental: true` header; a model that
  reaches for the `/v3` base or omits the header fails. This is the `version`
  row above (76 / 59 / 86). See
  [`eval/tasks/lifecycle-trigger.yaml`](eval/tasks/lifecycle-trigger.yaml) and
  [`eval/tasks/source-aggregation.yaml`](eval/tasks/source-aggregation.yaml).
- **Browser-only reference.** The public documentation is written to be read in
  a browser, not injected into a model. On this task set it left the model
  *worse* than nothing on scopes (22% → 2%) and on version (76% → 59%). Design
  and caveats of that condition:
  [ADR-0005](docs/adr/adr-0005-public-docs-condition.md).
- **Spec-absent auth grant.** The token endpoint (`/oauth/token`) is not in the
  OpenAPI spec at the pinned SHA — it is documentation-only — so a spec-derived
  tool must carry it as a small, labeled curated fact. See the coverage-gap note
  in [`eval/tasks/auth-token.yaml`](eval/tasks/auth-token.yaml) and the
  curated-layer policy in [ADR-0007](docs/adr/adr-0007-mcp-server-design.md).
- **Spec-versus-context-window arithmetic.** The full spec is far larger than a
  model context window, so "just paste the spec" is not an option and a
  retrieval layer is required. `python3 -m eval.harness spec-size` measures the
  `idn/` tree at the pinned SHA — roughly 5M tokens, about 25× a 200k-token
  window. Run it to reproduce; the estimate is bytes / 4.

## What's in this repo

- **Eval harness + task ground truth** —
  [`eval/`](eval/). The 11 task definitions with spec-traceable ground truth,
  the deterministic scorer, and the runner.
- **MCP context server** — [`mcp-server/`](mcp-server/). A read-only,
  zero-live-call server that serves ISC operations, scopes, the canonical
  version, and the auth flow, derived from the pinned OpenAPI spec.
- **Results with full transcripts** — [`eval/results/`](eval/results/). Every
  run's raw model output, per-run scores, and the comparison reports.

## Verify it yourself

Every published number is reproducible from committed artifacts. See
[AUDIT.md](AUDIT.md) for copy-pasteable commands and their expected outcomes.

## Run the server

From the repo root:

```bash
uv run --with mcp --with PyYAML --directory mcp-server python -m isc_spec_context.server
```

The repo ships a ready [`.mcp.json`](.mcp.json) that registers the server as
`sailpoint` (tools appear as `mcp__sailpoint__<tool>`). Note that `.mcp.json`
uses a *relative* `--directory mcp-server`, so a client must be launched **from
the repo root**; from any other directory the server fails to start silently.
Full details, including the absolute-path form, are in
[`mcp-server/README.md`](mcp-server/README.md).

## Method & integrity

- **Pinned spec.** All ground truth derives from `sailpoint-oss/api-specs` at
  SHA `545c4ade45715883f345d4f1021d3f28ada9ba64`, vendored byte-for-byte under
  [`mcp-server/vendored-spec/`](mcp-server/vendored-spec/) and reproducible with
  `python3 -m isc_spec_context fetch-spec` (see [AUDIT.md](AUDIT.md) §4).
- **Deterministic scoring.** Answers are parsed from a structured block and
  scored by exact comparison against ground truth — no model judges another
  model's output ([ADR-0004](docs/adr/adr-0004-eval-harness-and-scoring.md)).
- **Sterile invocation.** Each model call runs from a fresh empty working
  directory so no ambient project context is auto-loaded, and every run's tool
  use is asserted from its transcript. The reason the headline was re-run this
  way is itself a disclosed flaw, below
  ([ADR-0009](docs/adr/adr-0009-sterile-rerun.md)).
- **Flaws found and disclosed, not buried.** Four were caught during the build
  and corrected in the open: an answer-key transform-path error, later
  re-scored with the delta disclosed
  ([ADR-0008](docs/adr/adr-0008-tri-condition-transport-and-lockdown.md)); an
  ambient `.mcp.json` that auto-loaded the MCP server's tools into the tool-free
  conditions, caught in a pilot (the model called
  `mcp__sailpoint__search_operations` under public-docs) and fixed — the
  affected runs discarded before the headline grid
  ([ADR-0008](docs/adr/adr-0008-tri-condition-transport-and-lockdown.md)); an
  ambient-context contamination that made the earlier "cold" floor not actually
  cold ([ADR-0009](docs/adr/adr-0009-sterile-rerun.md)); and a model-pin
  confound on a first sterile attempt, after which the harness was changed to
  refuse an unpinned run ([ADR-0009](docs/adr/adr-0009-sterile-rerun.md)).
  Superseded results are retained and labeled, never deleted.
- **Licensing.** This repository's own code and documentation are MIT-licensed
  ([LICENSE](LICENSE)). The vendored spec under
  [`mcp-server/vendored-spec/`](mcp-server/vendored-spec/) remains SailPoint's
  content under SailPoint's own MIT license and
  [PROVENANCE](mcp-server/vendored-spec/PROVENANCE.md).

## Status

Assessment complete (v1). The eval story — measure cold, measure with today's
docs, build the context layer, re-run sterile — is finished and internally
consistent. Superseded results are retained and labeled. The decision record is
in [`docs/adr/`](docs/adr/) ([index](docs/adr/README.md)). A planned auth golden
path remains blocked on a live ISC tenant and is not scheduled.
