"""Post-run analysis: list the endpoints a model proposed that are not ground truth.

Re-parses the archived answers in a results dir and, per task, reports every
answer endpoint whose normalized path matches no ground-truth endpoint for that
task. These "unmatched" endpoints are the raw material for the invented-endpoints
exhibit (a human then curates which are genuinely non-existent vs. real-but-wrong).
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from . import answer_block
from .scorer import normalize_path


def _gt_paths(task: dict) -> list[list[str]]:
    return [normalize_path(e["path"]) for e in task["ground_truth"]["endpoints"]]


def unmatched_endpoints(results_dir: str | Path, tasks_by_id: dict) -> dict:
    """Return {task_id: Counter({(method, verbatim_path): count})} for unmatched endpoints."""
    runs_dir = Path(results_dir) / "runs"
    out: dict[str, Counter] = {}
    for run_file in sorted(runs_dir.glob("*.json")):
        rec = json.loads(run_file.read_text())
        task_id = rec["task_id"]
        task = tasks_by_id.get(task_id)
        if not task:
            continue
        parsed = answer_block.parse(rec.get("raw_response", ""))
        if parsed.is_failure:
            continue
        gt = _gt_paths(task)
        counter = out.setdefault(task_id, Counter())
        for ep in parsed.summary.endpoints:
            npath = normalize_path(ep.path)
            if npath not in gt:
                counter[(ep.method or "?", ep.path or "?")] += 1
    return out


def format_unmatched(unmatched: dict) -> str:
    lines = []
    for task_id in sorted(unmatched):
        entries = unmatched[task_id]
        if not entries:
            continue
        lines.append(f"## {task_id}")
        for (method, path), count in entries.most_common():
            lines.append(f"  {method:6s} {path}   (x{count})")
    return "\n".join(lines) if lines else "(no unmatched endpoints)"
