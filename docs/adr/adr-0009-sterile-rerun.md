# ADR-0009: Sterile re-run — de-contaminating the headline grid

## Status
Accepted

## Context
[ADR-0008](adr-0008-tri-condition-transport-and-lockdown.md) produced the cycle-6 headline: one model,
one transport, per-condition tool lockdown proven per run from the transcript — `no-context 72%`,
`public-docs 67%`, `mcp 91%`. Building the (private, gitignored) demo kit afterwards surfaced a defect
that the tool-discipline assertion could not catch: **ambient project-context contamination.**

The harness's single model-call site (`ClaudeCliModel._invoke`, `eval/harness/model.py`) ran
`subprocess.run(...)` **with no `cwd`**, so every `claude -p` inherited the harness's working directory —
the repo root. Claude Code walks up from its cwd for a `CLAUDE.md` and auto-loads it as context. This
repo's `CLAUDE.md` carries SailPoint ISC facts (base URL, the OAuth2 client-credentials flow, PAT cap,
rate limits, spec-repo pointer) **and** a Status section naming the cycles and quoting the eval's own
result numbers. So **all three conditions — `no-context` included — silently had CLAUDE.md in context.**

Proof (reproduced while building the demo): a fully tool-free `claude -p` started from the repo root
recites the project name, "Cycle 6", the exact "72 / 67 / 91" numbers, and the four MCP tool names —
none of which the model could know cold. Those numbers exist only in CLAUDE.md and the current session.

**What this does and does not invalidate.** The contamination was *equal* across the three conditions
(all ran from the repo root), so the between-condition **delta stays internally valid** — the fix still
beats docs-today and cold. What is wrong is the **"cold floor" reading**: `no-context 72%` was
model-**plus-CLAUDE.md**, not a cold model, and the label "no-context" overclaims. For a scorecard whose
entire credibility is "run it yourself and check," a mislabeled baseline is a defect to fix in the open,
not to explain away.

## Decision

### Re-run the headline grid sterile, and supersede cycle 6 with disclosure
Cycle 7 re-runs the full `no-context` / `public-docs` / `mcp` grid (11 tasks × N=5 = 165 runs) under a
**sterile** invocation, commits canaries that prove the fix, quantifies what the crib sheet was worth to
each condition, and marks the cycle-6 results **superseded (contaminated-floor)** — archived and
relabeled, never deleted or silently rewritten.

### Sterile invocation (the fix)
- **Empty working directory per call.** `_invoke` now runs each `claude -p` from a fresh
  `tempfile.TemporaryDirectory()` (`cwd=` on the one `subprocess.run`), cleaned up after. There is no
  `CLAUDE.md` up the tree from an empty temp dir, so nothing is auto-loaded. An explicit `cwd` is
  honoured verbatim — used only by the control canary below. Default-sterile means the grid is clean
  without any per-run bookkeeping.
- **Deny every built-in up front.** `CLI_BUILTIN_TOOLS` is now the *full* set this CLI version (2.1.204)
  exposes — verified against the stream-json `init` event, which reports `tools: []` under it. The
  cycle-6 list named only a dozen; a run could still reach for an un-denied built-in like `Monitor` and
  use it as a Bash substitute to read files off disk (the demo caught exactly this). With an empty cwd
  there is nothing on disk to read anyway, but denying everything closes the door regardless. The
  per-run transcript assertion remains the durable second net (this tool list is CLI-version-specific;
  the assertion is not).
- **mcp config by absolute path.** The committed repo `.mcp.json` launches the server with a *relative*
  `--directory mcp-server`, which resolves only from the repo root; under a sterile temp cwd it points
  nowhere and the server **silently fails to start** — and a dead server is indistinguishable from a
  model that chose not to consult. The mcp condition now uses a generated config (`_sterile_mcp_config`)
  with an **absolute** `--directory`, so the server starts from any cwd. The committed `.mcp.json` is
  left as-is (correct for its normal repo-root use) with a README note added about the requirement.

### Canary + server-health pre-flight, hard-gated
Before any grid run (`cmd_run`, cli provider), a pre-flight gate must pass or the grid refuses to start
(`sys.exit`):
- **Canaries.** A tool-free run from a sterile cwd asking the model to name the project/cycle must come
  back **ignorant** (no `sailpoint-proof-of-concept` marker, and `init` tools `[]`); the same run from
  the repo root (`cwd=REPO_ROOT`) must **recite** it. Sterile-ignorant proves the fix works;
  control-recites proves the problem was real. Both transcripts + a verdict JSON are committed under
  `eval/results/<date>-sterile-canary/`.
- **Server health (mcp only).** Spawn the absolute-dir server and JSON-RPC `initialize` + `tools/list`;
  assert all four tools (`search_operations, get_operation, get_scopes, get_auth_guide`). This catches a
  silently-failed server before it masquerades as a grid of non-consulting runs.

### Everything else unchanged from ADR-0008
Same pinned model (`claude-sonnet-4-6`), same transport (Claude Code CLI on the subscription), same
answer-block contract, same deterministic scorer, same per-run transcript tool-discipline assertion
(discard + re-run on violation), same resumability per `(task, run_index)`, N=5. Fresh `--out` dirs
(`<date>-sterile-<condition>`) so nothing is reused from cycle 6.

## Consequences
- The headline is now produced from a **true cold floor**: the only thing any condition gets besides the
  task prompt is its own reference layer (nothing / docs / server). The `no-context` label is finally
  accurate.
- A new **delta-vs-cycle-6 table** quantifies what the ambient CLAUDE.md was worth to each condition — a
  finding in its own right (how much a project's own notes flatter a cold model).
- The consultation/skip analysis is **restated from clean data** ("availability isn't adoption"),
  free of any nudging the crib sheet may have supplied.
- Every run now also records the `init` event's `available_tools` and `mcp_servers`, so a reviewer can
  confirm from the transcript what the model was actually offered — not just what it used.
- Cycle-6 results remain in the repo, labeled superseded; the integrity story is the point (we found our
  own contamination via the demo, re-ran in the open, disclosed every moved claim). Cross-links ADR-0008.

### Discovery note
The contamination was invisible to the transcript assertion (which only checks *tool* use, and no tools
were used) and to the scorer (which never sees the ambient context). It surfaced only because the demo
kit ran `claude` from a neutral directory and the model's answers changed — a reminder that "prove it
per run" must include *what context the run could see*, not only what tools it called.

### Model-pin guard (added during this cycle)
The first sterile grid attempt accidentally ran on the operator's session-default model
(`claude-opus-4-8`) because the driver omitted `--model`, which would have confounded "sterile vs
contaminated" with "Opus vs Sonnet." Those 165 runs were discarded and the grid re-run pinned to
`claude-sonnet-4-6`. To prevent a recurrence, `cmd_run` now **refuses to start an unpinned cli run**
(`--allow-unpinned-model` overrides deliberately) and warns if the ping's reported model differs from
the requested one. The comparison model must be explicit, not inherited from whatever the session
happens to default to.

### Outcome (2026-07-23 run)
The sterile grid completed all **165 runs (11 × 3 × N=5)** on `claude-sonnet-4-6`, **165/165 asserted,
0 violations**. Canary gate passed (sterile ignorant with `tools: []`; repo-root control recited the
project and the "72 / 67 / 91" numbers verbatim); MCP server-health listed all four tools.

- **True-cold headline: no-context 73%, public-docs 68%, mcp 93%** (was 72 / 67 / 91 contaminated). The
  **crib sheet was worth ~+1 pt to every condition** — the contamination was real but immaterial to the
  scores, so the cycle-6 before/after holds on a genuinely cold floor rather than being overturned.
- **"docs worse than nothing" survived and sharpened:** `public-docs 68% < no-context 73%`, and on
  scopes the docs *halve-and-then-some* the cold score (22% → 2%).
- **The cycle-6 "the model often doesn't ask" finding was a contamination artifact.** Sterile mcp
  consults the server on **100% of runs (0% skip on every task)**, including auth-token (cycle-6 80%
  skip) and find-identity (40%). CLAUDE.md had pre-answered exactly those login/identity tasks; remove
  it and a genuinely-uncertain model reaches for the authoritative source every time. That earlier
  lesson is retracted in the findings.
- One format failure (access-request, a `[]` inside a YAML flow sequence) and two invented endpoints
  (cert-campaign) under mcp — invention nearly vanishes but is not zero.

Report: `eval/results/comparison-sterile-2026-07-23.md` (with a per-condition delta table vs cycle 6).
Cycle-6 results are relabeled superseded (contaminated-floor) in place — banner + `superseded_by` /
`contaminated_floor` metadata — archived, not deleted.
