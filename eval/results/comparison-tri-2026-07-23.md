# Condition comparison — no-context vs public-docs vs mcp

> **⚠️ SUPERSEDED (contaminated-floor).** These cycle-6 results were produced by a harness that launched every `claude -p` from the repo root, so Claude Code auto-loaded this repo's `CLAUDE.md` into **all three conditions — `no-context` included** (base URL, the OAuth2 flow, rate limits, spec-repo pointer, and even these result numbers). The between-condition *delta* stays valid (all conditions were equally affected), but the `no-context` floor here is model-**plus-CLAUDE.md**, not a cold model. Discovered via the demo-kit dry runs; re-run sterile in **cycle 7** (`comparison-sterile-2026-07-23.md`, ADR-0009). Kept for the record — not deleted, not rewritten.


> **Note:** Tri-condition headline run (ADR-0008). All three conditions: same model (claude-sonnet-4-6), same Claude Code CLI subscription transport, same answer-block contract and deterministic scorer, N=5 (fresh runs — no cycle-4 archive reused). The only variable is the context layer, enforced per run by CLI tool-permission lockdown and proven per run from the stream-json transcript (tool-discipline assertion; 0 violations across all 165 runs). CLI cannot pin temperature, so runs use default sampling; N=5 + archived transcripts expose variance. Ground truth reflects the cycle-6 answer-key correction to the transform identity-preview path (corrected from spec, re-scored from archives; disclosed in the cycle-4 comparison).

## Run metadata

- **no-context:** model claude-sonnet-4-6, provider cli, 2026-07-23, N=5 — tool discipline: 0 violation(s) / 55 asserted, all-ok=True
- **public-docs:** model claude-sonnet-4-6, provider cli, 2026-07-23, N=5 — tool discipline: 0 violation(s) / 55 asserted, all-ok=True
- **mcp:** model claude-sonnet-4-6, provider cli, 2026-07-23, N=5 — tool discipline: 0 violation(s) / 55 asserted, all-ok=True
- **spec_sha:** 545c4ade45715883f345d4f1021d3f28ada9ba64

## Overall accuracy by dimension

| dimension | no-context | public-docs | mcp | Δ(mcp−no-context) | Δ(mcp−public-docs) |
|---|---|---|---|---|---|
| endpoint | 76% | 79% | 87% | +11 pts | +8 pts |
| method | 76% | 79% | 87% | +11 pts | +8 pts |
| version | 74% | 57% | 87% | +13 pts | +30 pts |
| auth | 96% | 96% | 98% | +2 pts | +2 pts |
| scopes | 26% | 10% | 88% | +62 pts | +78 pts |
| params | 84% | 82% | 100% | +16 pts | +18 pts |
| **overall** | 72% | 67% | 91% | +19 pts | +24 pts |
| format failures | 0/55 | 0/55 | 0/55 | | |

## Per-task accuracy (mean of applicable dimensions)

| task | no-context | public-docs | mcp |
|---|---|---|---|
| access-request | 83% | 83% | 97% |
| audit-report | 83% | 83% | 100% |
| auth-token | 70% | 70% | 70% |
| cert-campaign | 52% | 61% | 95% |
| find-identity | 58% | 67% | 73% |
| grant-revoke | 90% | 83% | 97% |
| identity-accounts | 97% | 93% | 100% |
| lifecycle-trigger | 80% | 58% | 100% |
| search-filter | 83% | 67% | 93% |
| source-aggregation | 58% | 40% | 88% |
| transform | 43% | 43% | 87% |

## Per-task × per-dimension (no-context / public-docs / mcp)

| task | endpoint | method | version | auth | scopes | params |
|---|---|---|---|---|---|---|
| access-request | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% | 0% / 0% / 80% | 100% / 100% / 100% |
| audit-report | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% | 0% / 0% / 100% | 100% / 100% / 100% |
| auth-token | 50% / 50% / 50% | 50% / 50% / 50% | 50% / 50% / 50% | 100% / 100% / 100% | n/a / n/a / n/a | 100% / 100% / 100% |
| cert-campaign | 50% / 75% / 90% | 50% / 75% / 90% | 50% / 75% / 90% | 100% / 100% / 100% | 40% / 40% / 100% | 20% / 0% / 100% |
| find-identity | 50% / 100% / 60% | 50% / 100% / 60% | 50% / 0% / 60% | 100% / 100% / 100% | 0% / 0% / 60% | 100% / 100% / 100% |
| grant-revoke | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% | 40% / 0% / 80% | 100% / 100% / 100% |
| identity-accounts | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% | 80% / 60% / 100% | 100% / 100% / 100% |
| lifecycle-trigger | 100% / 60% / 100% | 100% / 60% / 100% | 80% / 30% / 100% | 100% / 100% / 100% | 0% / 0% / 100% | 100% / 100% / 100% |
| search-filter | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 0% / 100% | 100% / 100% / 100% | 0% / 0% / 60% | 100% / 100% / 100% |
| source-aggregation | 50% / 50% / 75% | 50% / 50% / 75% | 50% / 40% / 75% | 100% / 100% / 100% | 100% / 0% / 100% | 0% / 0% / 100% |
| transform | 33% / 33% / 80% | 33% / 33% / 80% | 33% / 33% / 80% | 60% / 60% / 80% | 0% / 0% / 100% | 100% / 100% / 100% |
