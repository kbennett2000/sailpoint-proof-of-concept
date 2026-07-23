"""Tests for the side-by-side comparison report (eval/harness/report.py)."""
from eval.harness.report import aggregate, render_comparison_md
from eval.harness.scorer import DIMENSIONS


def _rec(task_id, endpoint, fmt=False):
    dims = {d: (1.0 if d == "endpoint" else None) for d in DIMENSIONS}
    dims["endpoint"] = endpoint
    return {"task_id": task_id, "format_failure": fmt,
            "dimensions": {} if fmt else dims}


def test_comparison_shows_deltas_and_rows():
    # condition A: endpoint 0.0 ; condition B: endpoint 1.0 -> +100 pts
    agg_a = aggregate([_rec("find-identity", 0.0), _rec("auth-token", 0.0)])
    agg_b = aggregate([_rec("find-identity", 1.0), _rec("auth-token", 1.0)])
    md = render_comparison_md("no-context", agg_a, {"condition": "no-context", "n": 3},
                              "public-docs", agg_b, {"condition": "public-docs", "n": 3})
    assert "no-context vs public-docs" in md
    assert "find-identity" in md and "auth-token" in md
    assert "+100 pts" in md  # endpoint dimension delta
    assert "## Per-task × per-dimension" in md


def test_comparison_counts_format_failures_per_condition():
    agg_a = aggregate([_rec("t", 1.0), _rec("t", None, fmt=True)])
    agg_b = aggregate([_rec("t", 1.0), _rec("t", 1.0)])
    md = render_comparison_md("A", agg_a, {"condition": "A"},
                              "B", agg_b, {"condition": "B"})
    assert "1/2" in md  # A had 1 format failure of 2 runs
    assert "0/2" in md  # B had none
