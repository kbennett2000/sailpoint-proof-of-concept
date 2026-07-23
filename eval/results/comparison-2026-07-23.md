# Condition comparison — no-context vs public-docs

## Run metadata

- **A = no-context:** model claude-sonnet-4-6, provider cli, 2026-07-23, N=3
- **B = public-docs:** model claude-sonnet-4-6, provider cli, 2026-07-23, N=3
- **spec_sha:** 545c4ade45715883f345d4f1021d3f28ada9ba64

## Overall accuracy by dimension

| dimension | no-context | public-docs | delta |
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

| task | no-context | public-docs | delta |
|---|---|---|---|
| access-request | 89% | 83% | -6 pts |
| audit-report | 78% | 83% | +6 pts |
| auth-token | 70% | 70% | +0 pts |
| cert-campaign | 42% | 69% | +28 pts |
| find-identity | 58% | 67% | +8 pts |
| grant-revoke | 89% | 89% | +0 pts |
| identity-accounts | 94% | 83% | -11 pts |
| lifecycle-trigger | 83% | 53% | -31 pts |
| search-filter | 83% | 67% | -17 pts |
| source-aggregation | 53% | 33% | -19 pts |
| transform | 44% | 50% | +6 pts |

## Per-task × per-dimension (A / B)

| task | endpoint | method | version | auth | scopes | params | fmt A/B |
|---|---|---|---|---|---|---|---|
| access-request | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 33% / 0% | 100% / 100% | 0/0 |
| audit-report | 100% / 100% | 100% / 100% | 100% / 100% | 67% / 100% | 0% / 0% | 100% / 100% | 0/0 |
| auth-token | 50% / 50% | 50% / 50% | 50% / 50% | 100% / 100% | n/a / n/a | 100% / 100% | 0/0 |
| cert-campaign | 50% / 83% | 50% / 83% | 50% / 83% | 100% / 100% | 0% / 0% | 0% / 67% | 0/0 |
| find-identity | 50% / 100% | 50% / 100% | 50% / 0% | 100% / 100% | 0% / 0% | 100% / 100% | 0/0 |
| grant-revoke | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 33% / 33% | 100% / 100% | 0/0 |
| identity-accounts | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 67% / 0% | 100% / 100% | 0/0 |
| lifecycle-trigger | 100% / 50% | 100% / 50% | 100% / 17% | 100% / 100% | 0% / 0% | 100% / 100% | 0/0 |
| search-filter | 100% / 100% | 100% / 100% | 100% / 0% | 100% / 100% | 0% / 0% | 100% / 100% | 0/0 |
| source-aggregation | 50% / 50% | 50% / 50% | 50% / 33% | 67% / 67% | 100% / 0% | 0% / 0% | 0/0 |
| transform | 33% / 56% | 33% / 56% | 33% / 56% | 67% / 33% | 0% / 0% | 100% / 100% | 0/0 |
