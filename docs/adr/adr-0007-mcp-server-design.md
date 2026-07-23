# ADR-0007: MCP server design (the context layer)

## Status
Accepted

## Context
Cycles 2–4 measured the problem. The eval showed a cold model gets ISC endpoints mostly right but
names the correct OAuth scope only ~23% of the time, invents endpoints that don't exist, and — the
surprise — gets *worse* overall (71% → 67%) when handed SailPoint's own docs, because the docs steer
it to the wrong API version (v3 vs the newer per-service scheme) and the scope-bearing API reference
is a JavaScript-only page a tool can't read. [ADR-0004](adr-0004-eval-harness-and-scoring.md) built
the measurement; [ADR-0005](adr-0005-public-docs-condition.md) built the "docs" comparison.

This cycle builds **the fix**: a read-only MCP server that serves ISC API knowledge — operations,
scopes, canonical version, and the auth flow — as compact structured context, so the model is *told*
what it otherwise guesses. This ADR records its design. (The `mcp` eval condition that measures the
fix is a later cycle; nothing here calls a model.)

## Decision

### Language and SDK
The server is **Python** using the **official MCP Python SDK** (the high-level `FastMCP` API). Python
keeps the repo single-language ([ADR-0003](adr-0003-eval-tooling-stack.md) left the MCP stack open for
its own ADR — this is it), matches SailPoint's own Python SDK, and fits the "boring is auditable"
posture. Dependencies: `PyYAML` (already in the stack) and `mcp`.

### Read-only, zero live API calls
The server serves *knowledge about* the API; it **never touches a tenant** and makes **no live API
calls**. For an identity-security audience this is the governance story: advisory-by-design means the
context layer can never take an action, leak a secret, or mutate an identity. It is stated in the
README and enforced by construction (there is no HTTP client to a tenant anywhere in the code).

### Derived from the pinned spec, never from the eval's ground truth
Hard rule: **implementation code does not import or read the eval's ground-truth task files.** The
server derives every answer from SailPoint's OpenAPI spec at the pinned SHA (`sailpoint-oss/api-specs`
@ `545c4ade…`, read from [`eval/specs.yaml`](../../eval/specs.yaml) — the *same* pin the ground truth
uses) plus the curated layer below. A test then verifies the server's answers are **consistent** with
the ground truth. This keeps the causal story clean against the obvious skeptic question ("didn't you
just build the answer key into the server?"): the server derives independently from SailPoint's own
spec and gets the same answers because both trace to the same source. A guard test scans every
implementation source file and fails on any `eval/tasks` / `from eval` / `import eval` reference;
reading `eval/specs.yaml` (the shared pin, not ground truth) is explicitly allowed.

### How the spec is loaded, indexed, and pinned
The spec is **modular**: two version root files (`idn/sailpoint-api.v3.yaml`,
`idn/sailpoint-api.beta.yaml`) map each **path string** to a `$ref` at a single-path file
(`idn/v3/paths/campaigns.yaml`), whose operations are keyed by HTTP method with an inline
`operationId`, `security` (scopes), and `x-sailpoint-userLevels`. The version prefix (`/v3`, `/beta`)
comes from the root's `servers` block. At startup the index reads each root's `paths` map and indexes
exactly the path files that are present, so enlarging the served surface is purely a matter of
vendoring/fetching more path files — **no code change**.

- **Spec source — license-gated vendoring.** SailPoint publishes `api-specs` under the **MIT License**
  (verified in the tarball at the pinned SHA), which permits redistribution with attribution. So the
  server **vendors** the slice it reads — the transitive `$ref` closure of the served path files
  (~270 files, ~0.6 MB) — byte-for-byte under `mcp-server/vendored-spec/`, with SailPoint's `LICENSE`
  and a `PROVENANCE.md` attribution note committed alongside. This lets the ground-truth consistency
  test run **fully offline on a fresh clone** (no network, no `pip`). The giant bundled
  `idn/sailpoint-api.yaml` (~894k tokens) and the `dereferenced/`/`postman/` trees are excluded.
- **Pin enforcement.** `vendored-spec/.spec-sha` records the SHA the tree was vendored at; loading
  refuses to proceed unless it equals `eval/specs.yaml`'s `spec_sha`. `python -m isc_spec_context
  fetch-spec` re-derives the tree from the pin (same closure computation), so a reviewer can reproduce
  it and `git diff` to confirm the vendored bytes are unmodified — and the two can never silently drift.
- **Evidence chain stays remote-by-SHA.** Every `spec_ref` the server emits cites the **remote GitHub
  blob at the pinned SHA**, exactly as the eval ground truth does (the cycle-2 decision). Vendoring is
  a runtime-read convenience; it is not the evidence a skeptic follows. No flip-flop.

### Canonical version, stated explicitly
Every operation response carries a `canonical_version` block per [ADR-0002](adr-0002-eval-methodology-and-task-format.md):
**v3 is canonical for GA-covered capabilities; beta is used only where beta alone covers the
capability** and then advertises `X-SailPoint-Experimental: true`. A migration note records that the
per-service `/<service>/v1/` scheme is the (deferred) deprecation target. When the same operation is
re-exposed across version roots (the beta root references v3 path files), the index keeps the
**canonical (v3)** version and does not hand back both — the server's job is to say which era is canon,
which is precisely the failure the docs condition induced.

### Curated layer, explicitly labeled
The spec omits things the eval proved essential — above all the **`/oauth/token` client-credentials
grant**, which lives only in prose docs. The server carries a small curated supplement (the token
grant, the 10-PAT cap, the rate limit, the experimental header). **Every curated claim is labeled
`source: "curated"` and carries a citation URL** to the official doc page; a test enforces that every
entry is cited. Curation is the point — a context layer is editorial judgment over raw spec — and the
labels keep it honest.

### Everything traceable
Every response is traceable: a spec-derived fact carries a `spec_ref` (`file` + `operationId` + the
remote blob URL at the pinned SHA); a curated fact carries `source: "curated"` + a citation URL. No
payload is untagged.

### Tool surface (stdio transport)
Four tools, returning compact structured dicts (model context, not documentation prose):

- **`search_operations(query)`** — find operations by keyword/intent; returns candidates
  (method, path, version, summary, `spec_ref`) plus `curated_matches` so a search for "authenticate"
  surfaces the doc-only grant.
- **`get_operation(operation_id | method+path)`** — full detail: canonical version + migration note,
  parameters, request-body fields (best-effort via `$ref`, with a `resolved` flag), scopes,
  user-levels, experimental header, `spec_ref`. `/oauth/token` returns a curated redirect, never a
  fabricated `spec_ref`.
- **`get_scopes(operation)`** — required scopes as **any-of** alternatives plus a flat `acceptable`
  union, each cited. Exists because scopes were the worst eval failure.
- **`get_auth_guide()`** — the end-to-end token flow (PAT → client-credentials POST **body, never
  query string** → bearer token; TTL, rate limit, 10-PAT cap, experimental header), largely curated,
  every claim cited.

### Decoupled core (SDK-optional)
The pure core (spec loading, indexing, curated layer, the four tool functions) has **no MCP
dependency** — only the transport wrapper (`server.py`) imports the SDK. The tools, the CLI, and the
entire test suite therefore run with only the standard library + PyYAML, even where `mcp` cannot be
installed (as in this project's build environment). `$ref` resolution for parameters/body fields is
**fail-soft**: an unresolvable ref yields `resolved: false`, never a crash.

## Consequences
- The server fixes the measured failures at the source: it states the canonical version, serves real
  scopes, and serves the spec-absent `/oauth/token` grant.
- The independence guard + the consistency test together answer the "you built in the answer key"
  objection: the implementation provably never reads ground truth, yet agrees with it.
- On first contact the consistency test **surfaced genuine ground-truth-vs-spec differences** (a
  probable path error in the transform task; several params the eval marks required that the spec marks
  optional) — recorded as findings, not silently normalized. Verification cutting both ways is the
  point.
- Vendoring under MIT gives a clone-and-run offline consistency test; the evidence chain stays remote.
- Because only the transport imports `mcp`, a no-pip environment can still build, test, and exercise
  the server via the CLI; running the actual stdio server is the one step that needs the SDK.
- The `mcp` eval condition (the "after" number) is added in a later cycle without touching this server.
