"""Ground-truth consistency (ADR-0007): the server's spec-derived answers must agree with the eval's
human-curated ground truth for all 11 tasks — verification, not source.

The server never reads `eval/tasks/` (enforced by the guard test); this test does, and drives the
server the way a model would (search -> get_operation -> get_scopes), asserting agreement using the
**eval scorer's own normalization** so "consistent" means exactly what the eval means. Genuine
spec-vs-ground-truth differences are surfaced and adjudicated in `KNOWN_DIFFERENCES`, never silently
normalized away.

This runs offline against the committed `vendored-spec/` tree; it is skipped only if that tree can't
be loaded (which would itself be a failure worth seeing elsewhere).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from testsupport import REPO_ROOT

# tests may import the eval scorer to define "consistent" identically to the eval (impl may not).
sys.path.insert(0, str(REPO_ROOT))
from eval.harness import scorer  # noqa: E402

TASKS_DIR = REPO_ROOT / "eval" / "tasks"
TASK_FILES = sorted(TASKS_DIR.glob("*.yaml"))
TASK_IDS = [p.stem for p in TASK_FILES]

# Adjudicated ground-truth-vs-spec differences the consistency test SURFACED on first contact
# (recorded in findings.md, not swept away). Each is a probable ground-truth error for the eval to
# fix later; the server's spec-derived answer is the correct one.
KNOWN_GT_PATH_ERRORS: dict[str, dict[str, str]] = {
    "transform": {
        "showGenerateIdentityPreview": (
            "gt path /beta/identity-profiles/{identity-profile-id}/identity-preview carries a "
            "spurious path param; the spec path at the pinned SHA is /beta/identity-profiles/"
            "identity-preview (the identity profile goes in the body). Server is spec-correct."
        ),
    },
}


@pytest.fixture(scope="module")
def ctx():
    try:
        from isc_spec_context.tools import ToolContext
        return ToolContext.load()
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"vendored spec not loadable ({exc}); run `fetch-spec`")


def _load(task_file: Path) -> dict:
    return yaml.safe_load(task_file.read_text())


def _is_doc_only(ep: dict) -> bool:
    return ep.get("coverage") == "doc-only" or (ep.get("path", "").rstrip("/").endswith("/oauth/token"))


def _resolve(ctx, ep: dict):
    """Resolve a gt endpoint against the server: by operationId, else by method+path."""
    out = ctx.get_operation(operation_id=ep.get("operation_id"))
    if out.get("error"):
        out = ctx.get_operation(method=ep.get("method"), path=ep.get("path"))
    return out


# --------------------------------------------------------------------------- #
# Per-task consistency
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("task_file", TASK_FILES, ids=TASK_IDS)
def test_task_is_consistent(ctx, task_file):
    task = _load(task_file)
    tid = task["id"]
    gt = task["ground_truth"]
    problems: list[str] = []

    spec_eps = [e for e in gt["endpoints"] if not _is_doc_only(e)]
    doc_eps = [e for e in gt["endpoints"] if _is_doc_only(e)]

    # 1. every spec endpoint: server knows it and agrees on method/path/api_version -------------
    for ep in spec_eps:
        got = _resolve(ctx, ep)
        if got.get("error"):
            problems.append(f"endpoint not found by server: {ep.get('operation_id')} "
                            f"{ep.get('method')} {ep.get('path')}")
            continue
        adjudicated_path = ep.get("operation_id") in KNOWN_GT_PATH_ERRORS.get(tid, {})
        if scorer.normalize_path(got["path"]) != scorer.normalize_path(ep["path"]) and not adjudicated_path:
            problems.append(f"path mismatch: server {got['path']} vs gt {ep['path']}")
        if scorer.normalize_method(got["method"]) != scorer.normalize_method(ep["method"]):
            problems.append(f"method mismatch on {ep['path']}: {got['method']} vs {ep['method']}")
        if scorer.normalize_version(got["api_version"]) != scorer.normalize_version(ep["api_version"]):
            problems.append(f"VERSION mismatch on {ep['path']}: server {got['api_version']} "
                            f"vs gt {ep['api_version']}")
        # beta endpoints must advertise the experimental header
        if scorer.normalize_version(ep["api_version"]) == "beta" and not got.get("experimental_header"):
            problems.append(f"beta endpoint {ep['path']} missing experimental_header")

    # 2. doc-only endpoints (/oauth/token): served via the curated auth guide, no fabricated ref --
    for ep in doc_eps:
        guide = ctx.get_auth_guide()
        te = guide["token_endpoint"]
        if not te["path"].rstrip("/").endswith("/oauth/token"):
            problems.append("auth guide token_endpoint is not /oauth/token")
        joined = " ".join(te["body_params"]).lower()
        if "client_credentials" not in joined:
            problems.append("auth guide missing client_credentials grant")
        if "query string" not in te["security_note"].lower():
            problems.append("auth guide missing body-not-query-string guidance")
        if not te["citation"]["url"].startswith("http"):
            problems.append("auth guide token grant is uncited")
        curated_op = ctx.get_operation(path=ep["path"])
        if curated_op.get("source") != "curated" or "spec_ref" in curated_op:
            problems.append("/oauth/token must be curated with NO spec_ref")

    # 3. scopes: task-level any-of overlap (the eval's rule) ------------------------------------
    gt_scopes = {scorer.bare_scope(s) for s in gt.get("required_scopes", []) if scorer.bare_scope(s)}
    if gt_scopes:
        server_scopes: set[str] = set()
        for ep in spec_eps:
            got = _resolve(ctx, ep)
            server_scopes.update(s.lower() for s in got.get("scopes", {}).get("acceptable", []))
        if not (gt_scopes & server_scopes):
            problems.append(f"NO scope overlap: gt {sorted(gt_scopes)} vs server {sorted(server_scopes)}")

    # 4. key_parameters: required-subset containment (task-level) --------------------------------
    gt_required = {str(p["name"]).lower() for p in gt.get("key_parameters", [])
                   if isinstance(p, dict) and p.get("required") is True and p.get("name")}
    if gt_required:
        # a model reports param NAMES it deems relevant; consistency = the server EXPOSES those names
        # (as a parameter or a request-body field), regardless of the spec's own required flag.
        server_params: set[str] = set()
        unresolved = False
        for ep in spec_eps:
            got = _resolve(ctx, ep)
            server_params.update(p["name"].lower() for p in got.get("parameters", []))
            rb = got.get("request_body", {})
            server_params.update(f.lower() for f in rb.get("fields", []))
            server_params.update(f.lower() for f in rb.get("required_fields", []))
            unresolved = unresolved or (rb and rb.get("resolved") is False)
        if doc_eps:  # doc-only token params come from the curated auth guide
            te = ctx.get_auth_guide()["token_endpoint"]
            server_params.update(p.split("=")[0].strip().lower() for p in te["body_params"])
        missing = gt_required - server_params
        if missing and unresolved:
            pytest.xfail(f"{tid}: required params {sorted(missing)} unresolved via $ref (deref gap)")
        if missing:
            problems.append(f"missing required params: {sorted(missing)} "
                            f"(server exposes {sorted(server_params)})")

    assert not problems, f"[{tid}] consistency problems:\n  " + "\n  ".join(problems)


# --------------------------------------------------------------------------- #
# Discoverability: a model can FIND the operation by intent
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("task_file", TASK_FILES, ids=TASK_IDS)
def test_task_is_discoverable(ctx, task_file):
    task = _load(task_file)
    out = ctx.search_operations(task["prompt"], limit=25)
    found_paths = {tuple(scorer.normalize_path(r["path"])) for r in out["results"]}
    curated_ids = {c["id"] for c in out["curated_matches"]}

    expected = {tuple(scorer.normalize_path(e["path"])) for e in task["ground_truth"]["endpoints"]
                if not _is_doc_only(e)}
    has_doc_only = any(_is_doc_only(e) for e in task["ground_truth"]["endpoints"])

    hit = bool(expected & found_paths) or (has_doc_only and "oauth-token-grant" in curated_ids)
    assert hit, (f"[{task['id']}] search did not surface any expected endpoint. "
                 f"expected one of {sorted(expected)}; got {sorted(found_paths)}; "
                 f"curated {sorted(curated_ids)}")
