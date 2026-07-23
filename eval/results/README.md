# Results — what is canonical, what is superseded

This directory holds every eval run and its raw transcripts. Multiple runs
exist because the headline was re-measured as the method was corrected in the
open. Read the labels before quoting a number: only one set is canonical.

Each run directory holds `summary.md` (human-readable per-task × per-dimension
table + aggregates + metadata), `scores.json` (machine-readable: metadata,
aggregate, and every per-run record), and `runs/<task>-run<n>.json` (the full
raw model response for each run, for hand-audit). Every score is a mechanical
comparison reproducible from the archived response — no model judges another
model ([ADR-0004](../../docs/adr/adr-0004-eval-harness-and-scoring.md)).

## Canonical (quote these)

**Cycle 7 — sterile.** One model (`claude-sonnet-4-6`), N=5, 11 tasks, three
conditions = 55 runs per condition (165 across the grid), each model call from a
fresh empty working directory so no ambient project context is loaded. Headline:
**no-context 73% / public-docs 68% / mcp 93%**.

- [`comparison-sterile-2026-07-23.md`](comparison-sterile-2026-07-23.md) — the
  headline report, with per-task and per-dimension tables and a delta table vs
  the superseded cycle-6 run.
- [`2026-07-23-sterile-no-context/`](2026-07-23-sterile-no-context/),
  [`2026-07-23-sterile-public-docs/`](2026-07-23-sterile-public-docs/),
  [`2026-07-23-sterile-mcp/`](2026-07-23-sterile-mcp/) — per-condition results.
- [`2026-07-23-sterile-canary/`](2026-07-23-sterile-canary/) — the pre-flight
  canaries that gate the sterile grid (sterile run = ignorant of the project;
  repo-root control = recites it). See [AUDIT.md](../../AUDIT.md) §3.

Rationale for the sterile method:
[ADR-0009](../../docs/adr/adr-0009-sterile-rerun.md).

## Superseded — do not quote

**Cycle 6 — tri-condition (contaminated floor).** The same grid, but every model
call inherited the repo root, so Claude Code auto-loaded this repo's `CLAUDE.md`
into all three conditions — the `no-context` floor was not actually cold.
Between-condition deltas stayed valid, but the absolute floor did not. Re-run
sterile in cycle 7. Headline was 72% / 67% / 91%.

- [`comparison-tri-2026-07-23.md`](comparison-tri-2026-07-23.md),
  [`2026-07-23-tri-no-context/`](2026-07-23-tri-no-context/),
  [`2026-07-23-tri-public-docs/`](2026-07-23-tri-public-docs/),
  [`2026-07-23-tri-mcp/`](2026-07-23-tri-mcp/).

Each carries a `⚠️ SUPERSEDED (contaminated-floor)` banner atop its `summary.md`,
and its `scores.json` metadata is flagged `"superseded_by": "cycle-07-sterile"`
and `"contaminated_floor": true`. Kept for the record — not deleted, not
rewritten. Why: [ADR-0009](../../docs/adr/adr-0009-sterile-rerun.md).

## Historical baselines

**Cycle 4 — first live baselines (N=3, two conditions).** The earliest
`no-context` / `public-docs` runs, before the `mcp` condition existed. Retained
for provenance; the cycle-7 sterile run is the current measurement.

- [`comparison-2026-07-23.md`](comparison-2026-07-23.md),
  [`2026-07-23-no-context/`](2026-07-23-no-context/),
  [`2026-07-23-public-docs/`](2026-07-23-public-docs/). These `scores.json`
  files carry a `rebuild_note` recording the cycle-6 answer-key transform-path
  correction (re-scored from spec; delta zero, disclosed —
  [ADR-0008](../../docs/adr/adr-0008-tri-condition-transport-and-lockdown.md)).

## Naming and metadata

- Directory names are `<date>-<condition>` for cycle 4, `<date>-tri-<condition>`
  for the superseded cycle-6 grid, and `<date>-sterile-<condition>` for the
  canonical cycle-7 grid. The `sterile` infix marks the canonical set.
- `scores.json` → `metadata` records the run's `model`, `condition`, `n`,
  `spec_sha`, cost/duration, the `cli_policy` (allowed/denied tools), and the
  `tool_discipline_summary` (runs asserted / violations). A superseded run
  additionally carries `superseded_by` and `contaminated_floor`; if those two
  keys are present, the numbers in that file are not canonical.
- All reports regenerate from the committed `runs/` transcripts with
  `python3 -m eval.harness rebuild-report <dir>` — see [AUDIT.md](../../AUDIT.md) §2.
