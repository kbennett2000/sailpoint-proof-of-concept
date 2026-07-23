# Vendored spec — provenance & attribution

These files are **SailPoint's own OpenAPI spec**, copied **byte-for-byte** (unmodified) from:

- **Repo:** `sailpoint-oss/api-specs`
- **Commit (pinned SHA):** `545c4ade45715883f345d4f1021d3f28ada9ba64`
- **Pin source of truth:** [`eval/specs.yaml`](../../eval/specs.yaml) (the same pin the eval ground
  truth is anchored to — one pin for the whole project).

## Why these files are committed here

SailPoint publishes `api-specs` under the **MIT License** (see [`LICENSE`](LICENSE),
Copyright © 2022 SailPoint), which permits redistribution provided the copyright and license notice
travel with the copy. That condition is met **visibly**: `LICENSE` is committed alongside the specs.

Committing the slice the server reads at runtime lets the ground-truth consistency test run **fully
offline on a fresh clone** — no network, no `pip`, no "fetch first" step. The MIT grant is the legal
foundation this makes use of.

## What is vendored (and what is not)

This is the **transitive `$ref` closure of the 11 eval-relevant path files** (the editorial scope of
this proof-of-concept context layer) — the two version root files plus every `paths/`, `schemas/`,
`parameters/`, and `responses/` file they reference, resolved recursively. It is **not** the whole
`idn/` tree (~2,200 files); it is the ~270-file slice the server indexes.

The two root files (`idn/sailpoint-api.v3.yaml`, `idn/sailpoint-api.beta.yaml`) are SailPoint's
**complete, unmodified** path catalogs, so they list many paths whose path-files are *not* vendored.
That is intentional: the index loader indexes exactly the path-files that are present, so the same
loader scales to the full spec by vendoring (or fetching) more path-files — **zero code change**.

## Reproducing this vendored tree

`python -m isc_spec_context fetch-spec` re-downloads the tarball at the pinned SHA and re-writes this
tree from the same closure computation. A reviewer can run it and `git diff` to confirm these bytes
are unmodified SailPoint spec content at the pinned commit.

## Evidence chain is remote-by-SHA (unchanged)

Every `spec_ref` the server emits cites the **remote GitHub blob at the pinned SHA**
(`https://github.com/sailpoint-oss/api-specs/blob/545c4ade…/<file>`), exactly as the eval ground
truth does. This local vendored copy is a runtime-read convenience; it is **not** the evidence a
skeptic follows. The citation always points back to SailPoint's own repository.
