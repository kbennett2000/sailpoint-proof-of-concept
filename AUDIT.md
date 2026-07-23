# AUDIT.md — reproduce every published number

This repository's claims are meant to be checked, not taken on trust. Every
number in the [README](README.md) and the results reports comes from committed
artifacts, and the commands below regenerate or verify them from scratch. Each
step lists its expected outcome; if a step does not reproduce, that is a defect
in this repo, not in your setup — please open it.

All commands are run from the repository root unless stated otherwise.

**Interpreter note.** The commands use `python3` and were verified with Python
3.14 and `pytest` 9. If your `python` already resolves to a 3.10+ interpreter,
`python` works too; the older docs under `eval/` use the bare `python` form. The
model transport and the server are reached through the `claude` CLI and `uv`
respectively, not through your Python at all.

## 0. Clone and install

```bash
git clone https://github.com/kbennett2000/sailpoint-proof-of-concept
cd sailpoint-proof-of-concept
```

The test suites and the validator need only `pytest`, `PyYAML`, and
`jsonschema`. The MCP server pulls its one runtime dependency on demand through
[`uv`](https://docs.astral.sh/uv/) (`--with mcp`), so nothing is installed
globally. Install `uv` if you do not have it.

## 1. Run the test suites and the validator

```bash
python3 -m pytest eval/tests      # expected: 82 passed
python3 -m pytest mcp-server       # expected: 64 passed
python3 eval/validate.py           # expected: "✓ all 11 task file(s) valid"; exit 0
```

The `eval/tests` suite includes a ground-truth consistency check that scores
every task's answer key against the vendored spec, and a guard proving the MCP
server never reads the eval task files. `validate.py` schema-gates all 11 task
definitions offline (no network). Its exit codes: `0` all valid, `1` a
validation failure, `2` a setup error.

## 2. Rebuild the reports from committed transcripts

Each results directory stores every raw model response under `runs/`. The
harness can re-score and re-render the summary and comparison tables from those
transcripts alone — no model call, no network:

```bash
python3 -m eval.harness rebuild-report eval/results/2026-07-23-sterile-no-context
python3 -m eval.harness rebuild-report eval/results/2026-07-23-sterile-public-docs
python3 -m eval.harness rebuild-report eval/results/2026-07-23-sterile-mcp
git diff -- '*/summary.md' '*/scores.json'
```

**Expected:** the scores are reproduced exactly — the overall (73% / 68% / 93%)
and every per-task and per-dimension cell are unchanged. The only differences
`git diff` shows are run-provenance fields that live outside the transcripts and
so cannot be reconstructed by a re-score: the `cli_policy` block, the
`tool_discipline_summary` aggregate, and `reused_runs` (which becomes
`rebuilt_from_runs: true`), plus the matching one-line tool-discipline note in
`summary.md`. No accuracy figure moves. Restore with
`git checkout -- eval/results` when done.

If you want a scores-only comparison that ignores metadata, diff just the
tables: the `## Overall accuracy by dimension` and per-task sections of each
regenerated `summary.md` are byte-identical to the committed ones.

## 3. Inspect the canary transcripts

The sterile invocation is what makes the "cold" baseline actually cold. Two
committed canary transcripts prove both halves of that claim:

```bash
cat eval/results/2026-07-23-sterile-canary/sterile-canary.txt   # ignorant
cat eval/results/2026-07-23-sterile-canary/control-canary.txt   # recites
cat eval/results/2026-07-23-sterile-canary/verdict.json
```

- **`sterile-canary.txt`** — a tool-free model run from a fresh empty working
  directory, asked to name this project. It cannot: it reports an empty temp
  directory and says it lacks the information. Header shows
  `available_tools at init: []`. This proves a run in the grid sees no ambient
  project context.
- **`control-canary.txt`** — the identical prompt run from the repo root. It
  recites this repo's `CLAUDE.md` (project name, purpose, current cycle). This
  proves the contamination the sterile run removes was real.
- **`verdict.json`** — records `"passed": true` with `sterile.ignorant` and
  `control.recites` both asserted. The grid is hard-gated on this verdict; it
  refuses to run if either canary fails.

Background: [ADR-0009](docs/adr/adr-0009-sterile-rerun.md).

## 4. Verify the spec pin

All ground truth derives from `sailpoint-oss/api-specs` at one pinned commit.
The relevant subset is vendored byte-for-byte and can be re-derived from
GitHub:

```bash
cat mcp-server/vendored-spec/.spec-sha
# expected: 545c4ade45715883f345d4f1021d3f28ada9ba64

cd mcp-server
python3 -m isc_spec_context fetch-spec      # downloads the tarball at that SHA, rewrites vendored-spec/
cd ..
git diff --stat mcp-server/vendored-spec/   # expected: no changes (byte-for-byte match)
```

**Expected:** `fetch-spec` reports the files written and `git diff` is empty —
the committed vendored bytes equal the pinned upstream spec. (This step needs
network access to reach GitHub; every other step is offline.) See
[`mcp-server/vendored-spec/PROVENANCE.md`](mcp-server/vendored-spec/PROVENANCE.md).

Spot-check a ground-truth claim end to end: `eval/tasks/lifecycle-trigger.yaml`
anchors its first endpoint to
`spec_ref: { file: idn/beta/paths/triggers.yaml, operation_id: listTriggers }`.
Open [`mcp-server/vendored-spec/idn/beta/paths/triggers.yaml`](mcp-server/vendored-spec/idn/beta/paths/triggers.yaml)
(or the same path in SailPoint's repo at the SHA above) and confirm
`operationId: listTriggers` and the `/beta` version. Every task's `spec_ref`s
resolve the same way; the `eval/tests` consistency check enforces it in bulk.

## 5. How the tool-discipline assertions work

Each condition allows a fixed set of tools and proves per run, from the
stream-json transcript, that nothing outside that set was used (no tools in
`no-context`/`public-docs`; only `mcp__sailpoint__*` in `mcp`). A violating run
is discarded and re-run. The evidence is committed:

```bash
python3 - <<'PY'
import json
for c in ("no-context","public-docs","mcp"):
    m = json.load(open(f"eval/results/2026-07-23-sterile-{c}/scores.json"))["metadata"]
    s = m["tool_discipline_summary"]
    print(c, "->", s["runs_asserted"], "asserted,", s["violations_logged"], "violations")
PY
# expected: each condition -> 55 asserted, 0 violations
```

Per-run detail lives in each record under `runs/` (`tool_discipline` and the
raw `tool_uses` list), so you can re-derive the aggregate yourself. Design:
[ADR-0008](docs/adr/adr-0008-tri-condition-transport-and-lockdown.md).

## 6. Optional — re-run the grid live

Reproducing the model runs themselves (rather than re-scoring the committed
transcripts) requires a Claude Code subscription reachable through the `claude`
CLI; there is no API key path in the default flow
([ADR-0006](docs/adr/adr-0006-model-transport-claude-cli.md),
[ADR-0008](docs/adr/adr-0008-tri-condition-transport-and-lockdown.md)).

```bash
python3 -m eval.harness ping --model claude-sonnet-4-6      # confirm the transport
python3 -m eval.harness canary --model claude-sonnet-4-6 --check-server
python3 -m eval.harness run --condition mcp --n 5 \
    --model claude-sonnet-4-6 --out eval/results/<your-dir>
```

From our committed run metadata (`scores.json`), one condition of 55 runs took
roughly 23–34 minutes of wall time and reported roughly \$3.5–\$6.9 of
subscription usage; the full three-condition grid was about \$16 and 1.4 hours.
Your numbers will vary. The run is resumable per `(task, run_index)`, so an
interrupted grid continues rather than re-burning completed runs.

Note the **model-pin guard**: a `cli` run refuses to start without an explicit
`--model`, so it cannot silently inherit your session-default model (the
confound that ADR-0009 records). `--allow-unpinned-model` overrides it
deliberately.
