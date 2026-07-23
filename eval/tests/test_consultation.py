"""Tests for the mcp consultation/skip-rate analysis (eval/harness/analyze.py, ADR-0009)."""
import json

from eval.harness.analyze import consultation_rates, format_consultation


def _write_run(runs_dir, task_id, idx, tool_names):
    rec = {"task_id": task_id, "run_index": idx,
           "tool_uses": [{"name": n} for n in tool_names]}
    (runs_dir / f"{task_id}-run{idx}.json").write_text(json.dumps(rec))


def test_consultation_counts_sailpoint_calls(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    # auth-token: 1 consulted, 2 skipped (ToolSearch alone is not consultation)
    _write_run(runs, "auth-token", 0, ["ToolSearch", "mcp__sailpoint__get_auth_guide"])
    _write_run(runs, "auth-token", 1, [])
    _write_run(runs, "auth-token", 2, ["ToolSearch"])
    # transform: 2 consulted
    _write_run(runs, "transform", 0, ["ToolSearch", "mcp__sailpoint__search_operations"])
    _write_run(runs, "transform", 1, ["mcp__sailpoint__get_operation"])

    rates = consultation_rates(tmp_path)
    assert rates["auth-token"] == {"runs": 3, "consulted": 1, "skipped": 2, "skip_rate": 0.667}
    assert rates["transform"]["skipped"] == 0
    assert rates["_overall"]["runs"] == 5 and rates["_overall"]["consulted"] == 3
    out = format_consultation(rates)
    assert "auth-token" in out and "ALL" in out
