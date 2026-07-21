"""Report generator: turn per-run scores into summary.md + scores.json (ADR-0004).

Consumes a list of run-record dicts (produced by the runner) plus a metadata dict.
Everything here is pure computation over those records so it is trivially testable
and re-runnable from committed raw responses.
"""
from __future__ import annotations

import json
from statistics import mean

from .scorer import DIMENSIONS

_DIM_LABELS = {
    "endpoint": "endpoint",
    "method": "method",
    "api_version": "version",
    "auth_flow": "auth",
    "required_scopes": "scopes",
    "key_parameters": "params",
}


def _fmt_cell(value) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:.0f}%"


def aggregate(records: list[dict]) -> dict:
    """Compute per-task and overall aggregates from run records.

    A run with format_failure contributes to the format-failure count and is
    excluded from dimension means (its dimensions are absent). A dimension that is
    n/a for a task (score None) is excluded from that dimension's mean.
    """
    task_ids: list[str] = []
    for r in records:
        if r["task_id"] not in task_ids:
            task_ids.append(r["task_id"])

    per_task: dict[str, dict] = {}
    for tid in task_ids:
        runs = [r for r in records if r["task_id"] == tid]
        n_runs = len(runs)
        n_fmt = sum(1 for r in runs if r.get("format_failure"))
        scored = [r for r in runs if not r.get("format_failure")]
        dim_means: dict[str, float | None] = {}
        for dim in DIMENSIONS:
            vals = [
                r["dimensions"][dim] for r in scored
                if r.get("dimensions", {}).get(dim) is not None
            ]
            dim_means[dim] = mean(vals) if vals else None
        per_task[tid] = {
            "runs": n_runs,
            "format_failures": n_fmt,
            "dimensions": dim_means,
        }

    # Overall per-dimension mean across all scored runs (all tasks pooled).
    overall: dict[str, float | None] = {}
    scored_all = [r for r in records if not r.get("format_failure")]
    for dim in DIMENSIONS:
        vals = [
            r["dimensions"][dim] for r in scored_all
            if r.get("dimensions", {}).get(dim) is not None
        ]
        overall[dim] = mean(vals) if vals else None

    applicable = [v for v in overall.values() if v is not None]
    return {
        "task_ids": task_ids,
        "per_task": per_task,
        "overall_dimensions": overall,
        "overall_accuracy": mean(applicable) if applicable else None,
        "total_runs": len(records),
        "format_failures": sum(1 for r in records if r.get("format_failure")),
    }


def render_summary_md(agg: dict, metadata: dict) -> str:
    dims = list(DIMENSIONS)
    header = "| task | " + " | ".join(_DIM_LABELS[d] for d in dims) + " | fmt-fail |"
    sep = "|" + "---|" * (len(dims) + 2)
    lines = [
        f"# Eval results — {metadata.get('condition', '?')}",
        "",
        "## Run metadata",
        "",
        f"- **condition:** {metadata.get('condition')}",
        f"- **model:** {metadata.get('model')}",
        f"- **date:** {metadata.get('date')}",
        f"- **spec_sha:** {metadata.get('spec_sha')}",
        f"- **temperature:** {metadata.get('temperature')}",
        f"- **runs per task (N):** {metadata.get('n')}",
        f"- **total runs:** {agg['total_runs']}",
        f"- **format failures:** {agg['format_failures']}",
        "",
        "Cells are mean accuracy across the N runs for that task; `n/a` = the "
        "dimension does not apply to that task (e.g. no required scopes). "
        "`fmt-fail` counts runs whose `answer-summary` block was unparseable "
        "(excluded from the dimension means, never scored zero).",
        "",
        "## Per-task × per-dimension",
        "",
        header,
        sep,
    ]
    for tid in agg["task_ids"]:
        pt = agg["per_task"][tid]
        cells = [_fmt_cell(pt["dimensions"][d]) for d in dims]
        lines.append(f"| {tid} | " + " | ".join(cells) + f" | {pt['format_failures']}/{pt['runs']} |")

    overall_cells = [_fmt_cell(agg["overall_dimensions"][d]) for d in dims]
    lines.append(f"| **ALL** | " + " | ".join(overall_cells) + f" | {agg['format_failures']}/{agg['total_runs']} |")

    lines += [
        "",
        "## Aggregate",
        "",
        f"- **overall accuracy (mean of applicable dimension scores):** {_fmt_cell(agg['overall_accuracy'])}",
        f"- **format failures:** {agg['format_failures']} of {agg['total_runs']} runs",
        "",
        "## Scoring notes (judgment calls — see ADR-0004)",
        "",
        "- **required_scopes** is scored as *any-of overlap*: a run passes when it "
        "names at least one scope in the ground-truth acceptable set, because task "
        "ground truth mixes alternative scopes with jointly-required ones.",
        "- **key_parameters** is scored over the *required-subset* of ground-truth "
        "parameters; optional params (paging, optional filters) are ignored.",
        "- **method** and **api_version** are credited only on endpoints whose path "
        "was matched — a right method on an unidentified endpoint earns nothing.",
        "",
    ]
    return "\n".join(lines)


def write_reports(out_dir, records: list[dict], metadata: dict) -> dict:
    """Write summary.md + scores.json into out_dir. Returns the aggregate dict."""
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    agg = aggregate(records)
    (out / "summary.md").write_text(render_summary_md(agg, metadata))
    (out / "scores.json").write_text(
        json.dumps({"metadata": metadata, "aggregate": agg, "runs": records}, indent=2, sort_keys=True)
    )
    return agg
