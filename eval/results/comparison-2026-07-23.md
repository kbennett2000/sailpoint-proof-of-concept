# Condition comparison — no-context vs public-docs

> **Note:** Cycle-4 historical baseline. Re-scored in cycle 6 against the corrected transform ground-truth path; the before/after delta is zero (no model matched that endpoint under either path). The headline before/after is the fresh N=5 tri-condition run (comparison-tri-2026-07-23.md), not this pair.

## Run metadata

- **no-context:** model claude-sonnet-4-6, provider cli, 2026-07-23, N=3
- **public-docs:** model claude-sonnet-4-6, provider cli, 2026-07-23, N=3
- **spec_sha:** 545c4ade45715883f345d4f1021d3f28ada9ba64

## Overall accuracy by dimension

| dimension | no-context | public-docs | Δ(public-docs−no-context) |
|---|---|---|---|
| endpoint | 76% | 81% | +5 pts |
| method | 76% | 81% | +5 pts |
| version | 76% | 58% | -18 pts |
| auth | 91% | 91% | +0 pts |
| scopes | 23% | 3% | -20 pts |
| params | 82% | 88% | +6 pts |
| **overall** | 71% | 67% | -4 pts |
| format failures | 0/33 | 0/33 | |

## Per-task accuracy (mean of applicable dimensions)

| task | no-context | public-docs |
|---|---|---|
| access-request | 89% | 83% |
| audit-report | 78% | 83% |
| auth-token | 70% | 70% |
| cert-campaign | 42% | 69% |
| find-identity | 58% | 67% |
| grant-revoke | 89% | 89% |
| identity-accounts | 94% | 83% |
| lifecycle-trigger | 83% | 53% |
| search-filter | 83% | 67% |
| source-aggregation | 53% | 33% |
| transform | 44% | 50% |

## Per-task × per-dimension (no-context / public-docs)

| task | endpoint | method | version | auth | scopes | params |
|---|---|---|---|---|---|---|
| access-request | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 33% / 0% | 100% / 100% |
| audit-report | 100% / 100% | 100% / 100% | 100% / 100% | 67% / 100% | 0% / 0% | 100% / 100% |
| auth-token | 50% / 50% | 50% / 50% | 50% / 50% | 100% / 100% | n/a / n/a | 100% / 100% |
| cert-campaign | 50% / 83% | 50% / 83% | 50% / 83% | 100% / 100% | 0% / 0% | 0% / 67% |
| find-identity | 50% / 100% | 50% / 100% | 50% / 0% | 100% / 100% | 0% / 0% | 100% / 100% |
| grant-revoke | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 33% / 33% | 100% / 100% |
| identity-accounts | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 67% / 0% | 100% / 100% |
| lifecycle-trigger | 100% / 50% | 100% / 50% | 100% / 17% | 100% / 100% | 0% / 0% | 100% / 100% |
| search-filter | 100% / 100% | 100% / 100% | 100% / 0% | 100% / 100% | 0% / 0% | 100% / 100% |
| source-aggregation | 50% / 50% | 50% / 50% | 50% / 33% | 67% / 67% | 100% / 0% | 0% / 0% |
| transform | 33% / 56% | 33% / 56% | 33% / 56% | 67% / 33% | 0% / 0% | 100% / 100% |
