# ADR-0003: Eval tooling stack

## Status
Accepted

## Context
The schema validator ([ADR-0002](adr-0002-eval-methodology-and-task-format.md)) is the first
piece of the project that requires running code, which forces the first language/tooling choice.
Per the project's working agreements, stack decisions are recorded as ADRs at the moment they
become load-bearing. This decision is scoped to **eval tooling only** — it does not bind the
later MCP server or the auth golden path, which will record their own stack ADRs when built.

## Decision
**Eval tooling is written in Python 3** (standard library plus `PyYAML` and `jsonschema`).

The validator runs as a single command with no build step:

```
python eval/validate.py
```

### Why Python
- **Zero build, minimal deps.** No compile/bundle step; `PyYAML` + `jsonschema` are ubiquitous,
  stable, and pip-installable. A skeptical engineer can read `eval/validate.py` top-to-bottom and
  see exactly what is checked.
- **The task is YAML-in, rules-out.** Parsing YAML and asserting structural rules is a natural
  fit for Python; nothing here needs a heavier runtime or a type-checked build.
- **Ecosystem alignment.** SailPoint ships an official `python-sdk`, so Python is a first-class
  language for ISC work and a reasonable lingua franca for eval scripts a reviewer will run.
- **CI-friendly.** The validator is network-free and fast, so it works as a pre-merge gate
  without external services.

### Alternatives considered
- **TypeScript/Node (js-yaml + ajv).** Powerful JSON-Schema validation, and it would align if the
  MCP server is later built in TS. Rejected here because it adds `package.json`/`node_modules` and
  a build/install step for what is a small, self-contained validator. The MCP server remains free
  to choose TS in its own ADR; eval tooling is intentionally isolated.
- **Go (yaml.v3 + a schema lib).** Single static binary, no runtime deps, but heavier to author
  and iterate for a small validator.

### Dependency handling
Dependencies are declared in `eval/requirements.txt`. The harness cycle may add a virtualenv or
lockfile; for now the two libraries are common enough to `pip install -r eval/requirements.txt`.

## Consequences
- Eval scripts (validator now; harness/scorer later) are Python by default.
- This choice is not binding on the MCP server or golden path.
- Contributors need Python 3 + two libraries to run the quality gate — a low bar.
