# ADR-0005: The `public-docs` condition

## Status
Accepted

## Context
[ADR-0004](adr-0004-eval-harness-and-scoring.md) shipped the harness with one condition,
`no-context` (the floor), and named the eventual headline comparison as **`public-docs` vs
`mcp`**. This ADR records the design of `public-docs` — the "today" half: what an AI tool produces
when given SailPoint's public documentation as it exists now. `mcp` (the "after") comes later; the
two must be measured identically for the delta to mean anything.

## Decision

### Snapshot-injected context, not live browsing
For each task, the relevant official SailPoint documentation pages are fetched **once**, cached
locally under `eval/docs-cache/`, and the cached text is injected into the model prompt as context.
The model does not browse live (its tools are disallowed — see [ADR-0006](adr-0006-model-transport-claude-cli.md));
it answers from the snapshot. This makes runs reproducible and keeps the two conditions comparable
(only the injected context differs).

### The cache is gitignored; a manifest is committed
`eval/docs-cache/` is **never committed**. Reproducibility comes from a committed manifest,
`eval/conditions/public-docs-manifest.yaml`, which records per task:

- the page **URLs** used,
- a one-line **selection note** per page (why it's there),
- `fetch_date`, `content_hash` (sha256 of the cached injected text), and `byte_size`.

Anyone can run `python -m eval.harness fetch-docs` to re-fetch the same URLs and compare hashes to
detect drift, without the repo ever republishing SailPoint's pages.

**Why no committed page text.** SailPoint's documentation is their copyrighted content; wholesale
copies do not belong in a public repository. The manifest gives full reproducibility (URLs +
hashes + dates) without redistributing their docs. This is a deliberate, stated policy, not an
oversight.

### Page-selection rule (skeptic-proof)
The pages injected for a task are the ones **SailPoint's own information architecture points a
developer at** for that task's topic:

1. the getting-started / authentication page (every task needs auth),
2. the topic guide for the task's area (e.g. accounts, access requests, transforms), and
3. the relevant **API reference** page(s) for the endpoint(s).

The rule is "what their navigation offers a developer," **never** "what makes the baseline look
bad." If a page would obviously help the model, it goes in. Any judgment call is noted in one line
in the manifest, so a reviewer can audit selection page by page.

### Context budget and truncation
Injected docs per task are capped at **~15,000 tokens** (estimated as characters / 4). When a
task's pages exceed the budget, pages are kept in priority order and lower-priority pages are
dropped whole before any truncation:

1. task-topic **API reference** (most task-specific),
2. **topic guide**,
3. **getting-started / auth** (most generic).

If the last kept page still overflows, its **tail** is truncated (a marker is inserted). The cap
and this policy are fixed and identical across tasks so no task gets a hand-tuned advantage.

### Same contract everywhere
The answer-block instruction suffix, the deterministic scorer, and N=3 are **unchanged** from
`no-context`. The only difference between conditions is the injected context. That is the entire
point: any score delta is attributable to the docs, not to a scoring change.

### Extraction is lossy — and that is itself measurable
Cached text is extracted from fetched HTML with a small stdlib parser (`html_text`). Two honest
limitations, both surfaced rather than worked around:

- Extraction drops layout/markup and may include some navigation chrome.
- JS-rendered pages (some API-reference views) can yield **sparse** text to a browser-less fetch.

The manifest records the actual `byte_size` per page, so a near-empty fetch is visible. A docs
page that a developer's tools can't actually read is a developer-experience **finding**, recorded
in `docs/private/findings.md`, not silently patched.

## Consequences
- `public-docs` is reproducible from a committed manifest without republishing SailPoint's docs.
- Page selection is auditable per task and defensible as "their own navigation," insulating the
  result from "you rigged the inputs."
- The budget/truncation policy is fixed and uniform, so cross-task comparison is fair.
- Because only the injected context changes, the `no-context` → `public-docs` → `mcp` deltas are
  clean measurements of context quality.
