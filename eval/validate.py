#!/usr/bin/env python3
"""Validate every eval task file against the schema defined in ADR-0002.

This is the quality gate for all downstream eval cycles. It is intentionally
offline (no network) so it runs fast and deterministically in CI.

What it checks, per file in eval/tasks/*.yaml:
  1. Parses as YAML and has the required top-level fields.
  2. `id` equals the filename stem; ids are unique; the full expected task set is present.
  3. `category` is one of the allowed values.
  4. `ground_truth` has a non-empty `endpoints` list plus the required sibling fields.
  5. Every endpoint is anchored: it has a valid method/path/api_version/operation_id AND
     EITHER a `spec_ref{file, operation_id}` (file under idn/) OR `coverage: doc-only`
     with a `doc_ref{url}`.

Usage:
    python eval/validate.py            # validate all tasks
    python eval/validate.py -v         # also print a per-file summary

Exit code 0 = all valid; 1 = one or more failures; 2 = setup error.
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("ERROR: PyYAML is required. Run: pip install -r eval/requirements.txt", file=sys.stderr)
    sys.exit(2)

try:
    from jsonschema import Draft7Validator
except ImportError:  # pragma: no cover
    print("ERROR: jsonschema is required. Run: pip install -r eval/requirements.txt", file=sys.stderr)
    sys.exit(2)

EVAL_DIR = Path(__file__).resolve().parent
TASKS_DIR = EVAL_DIR / "tasks"

VALID_CATEGORIES = ["foundational", "daily-automation", "multi-step"]
VALID_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]

# The complete set of task ids this eval version is expected to define (ADR-0002).
EXPECTED_IDS = {
    "auth-token", "find-identity", "identity-accounts",
    "access-request", "grant-revoke", "search-filter", "audit-report",
    "source-aggregation", "transform", "cert-campaign", "lifecycle-trigger",
}

# An endpoint is anchored EITHER by a spec_ref OR by a documented coverage gap.
_ENDPOINT_ANCHOR = {
    "oneOf": [
        {
            "required": ["spec_ref"],
            "properties": {
                "spec_ref": {
                    "type": "object",
                    "required": ["file", "operation_id"],
                    "properties": {
                        "file": {"type": "string", "pattern": r"^idn/"},
                        "operation_id": {"type": "string", "minLength": 1},
                    },
                },
            },
        },
        {
            "required": ["coverage", "doc_ref"],
            "properties": {
                "coverage": {"const": "doc-only"},
                "doc_ref": {
                    "type": "object",
                    "required": ["url"],
                    "properties": {"url": {"type": "string", "pattern": r"^https?://"}},
                },
            },
        },
    ],
}

TASK_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["id", "category", "prompt", "ground_truth", "notes"],
    "properties": {
        "id": {"type": "string", "minLength": 1},
        "category": {"enum": VALID_CATEGORIES},
        "prompt": {"type": "string", "minLength": 1},
        "notes": {"type": "string", "minLength": 1},
        "ground_truth": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "endpoints", "auth_flow", "required_scopes",
                "key_parameters", "success_shape", "common_failure_modes",
            ],
            "properties": {
                "endpoints": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": ["method", "path", "api_version", "operation_id"],
                        "properties": {
                            "method": {"enum": VALID_METHODS},
                            "path": {"type": "string", "pattern": r"^/"},
                            "api_version": {"type": "string", "minLength": 1},
                            "operation_id": {"type": "string", "minLength": 1},
                            "spec_ref": {"type": "object"},
                            "coverage": {"type": "string"},
                            "doc_ref": {"type": "object"},
                        },
                        "allOf": [_ENDPOINT_ANCHOR],
                    },
                },
                "auth_flow": {"type": "string", "minLength": 1},
                "required_scopes": {"type": "array"},
                "key_parameters": {"type": "array", "minItems": 1},
                "success_shape": {"type": "string", "minLength": 1},
                "common_failure_modes": {"type": "array", "minItems": 1},
            },
        },
    },
}


def validate_file(path: Path) -> list[str]:
    """Return a list of human-readable error strings for one task file ([] if valid)."""
    errors: list[str] = []
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        return [f"YAML parse error: {exc}"]
    if not isinstance(data, dict):
        return ["top-level document is not a mapping"]

    for err in sorted(Draft7Validator(TASK_SCHEMA).iter_errors(data), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in err.path) or "(root)"
        errors.append(f"{loc}: {err.message}")

    # id must match filename stem (schema can't express this).
    if data.get("id") and data["id"] != path.stem:
        errors.append(f"id '{data['id']}' does not match filename stem '{path.stem}'")

    return errors


def main() -> int:
    verbose = "-v" in sys.argv or "--verbose" in sys.argv
    if not TASKS_DIR.is_dir():
        print(f"ERROR: {TASKS_DIR} not found", file=sys.stderr)
        return 2

    files = sorted(TASKS_DIR.glob("*.yaml"))
    if not files:
        print(f"ERROR: no task files found in {TASKS_DIR}", file=sys.stderr)
        return 2

    total_errors = 0
    seen_ids: dict[str, Path] = {}
    for path in files:
        errs = validate_file(path)
        try:
            tid = (yaml.safe_load(path.read_text()) or {}).get("id")
        except yaml.YAMLError:
            tid = None
        if tid:
            if tid in seen_ids:
                errs.append(f"duplicate id '{tid}' (also in {seen_ids[tid].name})")
            seen_ids[tid] = path

        if errs:
            total_errors += len(errs)
            print(f"FAIL  {path.name}")
            for e in errs:
                print(f"        - {e}")
        elif verbose:
            print(f"ok    {path.name}")

    # Whole-suite completeness: exactly the expected task set.
    missing = EXPECTED_IDS - seen_ids.keys()
    unexpected = seen_ids.keys() - EXPECTED_IDS
    if missing:
        total_errors += len(missing)
        print(f"FAIL  suite: missing expected tasks: {', '.join(sorted(missing))}")
    if unexpected:
        total_errors += len(unexpected)
        print(f"FAIL  suite: unexpected tasks: {', '.join(sorted(unexpected))}")

    print()
    if total_errors:
        print(f"✗ {total_errors} problem(s) across {len(files)} file(s)")
        return 1
    print(f"✓ all {len(files)} task file(s) valid; {len(seen_ids)} expected tasks present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
