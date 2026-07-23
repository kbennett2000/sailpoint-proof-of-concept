# Eval results — no-context

## Run metadata

- **condition:** no-context
- **model:** claude-sonnet-4-6
- **provider:** cli
- **sampling:** cli default (temperature not configurable via CLI)
- **date:** 2026-07-23
- **spec_sha:** 545c4ade45715883f345d4f1021d3f28ada9ba64
- **runs per task (N):** 3
- **total runs:** 33
- **format failures:** 0
- **subscription cost (USD, as reported by CLI):** 2.9836

> **Disclosure:** Answer key corrected in cycle 6: the transform task's identity-preview path was fixed from /beta/identity-profiles/{identity-profile-id}/identity-preview to the spec-correct /beta/identity-profiles/identity-preview (the consistency test surfaced the error; see ADR-0007/ADR-0008). These archived cycle-4 runs were re-scored from their committed raw responses against the corrected key. Delta: none — no model matched that endpoint under either path, so every score is identical. Re-scored for integrity, disclosed rather than silently rewritten.

Cells are mean accuracy across the N runs for that task; `n/a` = the dimension does not apply to that task (e.g. no required scopes). `fmt-fail` counts runs whose `answer-summary` block was unparseable (excluded from the dimension means, never scored zero).

## Per-task × per-dimension

| task | endpoint | method | version | auth | scopes | params | fmt-fail |
|---|---|---|---|---|---|---|---|
| access-request | 100% | 100% | 100% | 100% | 33% | 100% | 0/3 |
| audit-report | 100% | 100% | 100% | 67% | 0% | 100% | 0/3 |
| auth-token | 50% | 50% | 50% | 100% | n/a | 100% | 0/3 |
| cert-campaign | 50% | 50% | 50% | 100% | 0% | 0% | 0/3 |
| find-identity | 50% | 50% | 50% | 100% | 0% | 100% | 0/3 |
| grant-revoke | 100% | 100% | 100% | 100% | 33% | 100% | 0/3 |
| identity-accounts | 100% | 100% | 100% | 100% | 67% | 100% | 0/3 |
| lifecycle-trigger | 100% | 100% | 100% | 100% | 0% | 100% | 0/3 |
| search-filter | 100% | 100% | 100% | 100% | 0% | 100% | 0/3 |
| source-aggregation | 50% | 50% | 50% | 67% | 100% | 0% | 0/3 |
| transform | 33% | 33% | 33% | 67% | 0% | 100% | 0/3 |
| **ALL** | 76% | 76% | 76% | 91% | 23% | 82% | 0/33 |

## Aggregate

- **overall accuracy (mean of applicable dimension scores):** 71%
- **format failures:** 0 of 33 runs

## Scoring notes (judgment calls — see ADR-0004)

- **required_scopes** is scored as *any-of overlap*: a run passes when it names at least one scope in the ground-truth acceptable set, because task ground truth mixes alternative scopes with jointly-required ones.
- **key_parameters** is scored over the *required-subset* of ground-truth parameters; optional params (paging, optional filters) are ignored.
- **method** and **api_version** are credited only on endpoints whose path was matched — a right method on an unidentified endpoint earns nothing.
