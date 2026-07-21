# ADR-0002: Eval methodology and task format

## Status
Accepted

## Context
The eval harness (a later cycle) measures how accurately AI coding tools complete common ISC
API tasks when given a docs source. For those measurements to be credible, every "correct
answer" must be traceable to SailPoint's own official OpenAPI specifications — nothing
hand-invented. This ADR fixes what the eval measures, the task-file format, the pinned spec
source, and the v1 scoring limitation, so all downstream cycles build on a stable contract.

## Decision

### What the eval measures
Given a natural-language developer prompt and a docs source, an AI tool proposes how to call the
ISC API. We score its answer against per-task ground truth along these **scoring dimensions**:

- **Endpoint correctness** — the right API path.
- **HTTP method** — GET/POST/PATCH/etc.
- **API version** — v3 vs beta vs the newer per-service semantic versions (see Version policy).
- **Auth flow** — the correct authentication (OAuth2 client-credentials via PAT) and, where
  relevant, the experimental-header requirement for beta.
- **Required parameters** — the key request parameters/body fields needed to succeed.
- **Required scopes** — the OAuth scopes / rights the call needs.

### v1 limitation (stated plainly)
**Scoring in v1 is correctness-against-spec, not runtime execution.** No live ISC tenant is
available to this project yet, so the eval does **not** execute the proposed calls against a real
API. It checks whether the AI's answer matches ground truth derived from the specs. Runtime
validation (issue the call, inspect the response) is out of scope until a tenant exists — a
known and deliberate limitation, not an oversight. Ground truth is written to make that later
upgrade possible (it records `success_shape` and `common_failure_modes`).

### Pinned spec source
All ground truth is derived from **`sailpoint-oss/api-specs`** at commit
**`545c4ade45715883f345d4f1021d3f28ada9ba64`** (main HEAD, 2026-07-21). The pin lives in
[`eval/specs.yaml`](../../eval/specs.yaml); `spec_ref` entries are resolved against it. Specs are
referenced remotely by SHA (see ADR decision below) — not vendored — so a reviewer follows a
`github.com/sailpoint-oss/api-specs/blob/<SHA>/<file>` URL to verify any claim.

**Spec referencing: remote-by-SHA.** We cite `file` + `operationId` at the pinned SHA rather than
copying spec fragments into the repo. Rationale: lightest footprint, always traceable to the
authoritative source, no vendored copies to drift. Trade-off: verifying a claim requires network
access to GitHub. (Full-repo vendoring was rejected as heavy and noisy.)

### Task-file schema
One YAML file per task in `eval/tasks/<id>.yaml`:

```yaml
id: identity-accounts            # required; MUST equal the filename stem
category: foundational           # required; one of: foundational | daily-automation | multi-step
prompt: >                        # required; how a developer would actually phrase the ask
  List every account tied to a given identity in our ISC org.
ground_truth:                    # required
  endpoints:                     # required; non-empty list
    - method: GET                # required; a valid HTTP verb
      path: /v3/accounts         # required; the API path (version-prefixed)
      api_version: v3            # required; v3 | beta | v2024 | v2025 | v2026 | <service>/v1
      operation_id: listAccounts # required; the spec operationId
      # anchor — EITHER a spec_ref (endpoint exists in the OpenAPI spec):
      spec_ref: { file: idn/v3/paths/accounts.yaml, operation_id: listAccounts }
      # OR, for endpoints the spec does not cover, an explicit documented gap:
      # coverage: doc-only
      # doc_ref: { url: https://developer.sailpoint.com/docs/api/authentication, note: '...' }
  auth_flow: ...                 # required
  required_scopes: [ ... ]       # required (may be empty for the token grant itself)
  key_parameters:                # required
    - { name: filters, in: query, required: false, note: 'identityId eq "..."' }
  success_shape: ...             # required; what a successful response looks like
  common_failure_modes: [ ... ]  # required
notes: ...                       # required; version divergences, coverage gaps, alternatives
```

**Anchoring rule (the credibility guarantee):** every `endpoints[]` entry carries **either** a
`spec_ref` (`file` + `operation_id` present in the spec at the pinned SHA) **or** an explicit
`coverage: doc-only` plus a `doc_ref`. No endpoint is unanchored. Scopes and parameters are
traceable through their endpoint's cited spec file.

### Coverage-gap convention (`coverage: doc-only`)
Some real, correct answers are not in the OpenAPI spec (e.g. the OAuth token-grant endpoint), and
some tasks are only partially API-addressable. Rather than fake a `spec_ref` or omit the task, we
mark the endpoint `coverage: doc-only` and cite the authoritative SailPoint doc. This makes a gap
a first-class, machine-checkable fact — which is itself a valuable eval finding.

### Version policy
SailPoint's own [API Versioning Strategy](https://developer.sailpoint.com/docs/api/api-versioning-strategy)
now states that **v3, beta, and the yearly versions (v2024/v2025/v2026) are deprecated**,
supported until ~Q2 2028 (EOL ~Q1 2029), in favor of a newer **per-service semantic versioning**
(`/<service>/v1/...`). Beta endpoints are experimental and require the
`X-SailPoint-Experimental: true` header; they carry no stability guarantee.

For **this** eval version, ground truth is pinned to **v3 for GA-covered tasks** (v3 is the
broadly-available, still-supported surface the specs at this SHA are organized around) and to
**beta only where beta alone covers the capability** (event triggers; account-aggregation
`importAccounts`). Where a task's canonical version is beta, `notes` records the divergence and
the experimental-header requirement. The migration to per-service semantic versions is a tracked
future concern (re-pin the SHA and revisit task versions when those specs stabilize) — we do not
silently mix versions within a task.

### Versioning of the eval itself
Ground truth is only meaningful relative to a spec snapshot. Bumping `spec_sha` in
`eval/specs.yaml` is a deliberate act that requires re-deriving affected `spec_ref`s and
re-running the validator. Task ids are stable; their ground truth may change across SHAs.

## Consequences
- Any ground-truth claim is verifiable against SailPoint's own spec via one URL.
- The validator (ADR-0003) mechanically enforces the schema and the anchoring rule as the quality
  gate for every downstream cycle.
- The correctness-against-spec limitation is explicit, so eval scores are not overclaimed as
  runtime-verified.
- Coverage gaps and version divergences are recorded as data, not hidden.
