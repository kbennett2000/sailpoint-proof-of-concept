"""Eval harness CLI (ADR-0004).

Usage:
    python -m eval.harness run --condition no-context [--n 3] [--tasks id,id]
                               [--model STR] [--out DIR] [--mock]

Runs each task N times under the chosen condition, parses the structured answer,
scores it deterministically, archives every raw response, and writes summary.md +
scores.json. With no ANTHROPIC_API_KEY and no --mock, it prints a BLOCKED message
and exits without fabricating results.
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

import yaml

from . import answer_block, conditions
from .env import DEFAULT_MODEL, get_config, load_env
from .model import AnthropicModel, ClaudeCliModel, MockModel, ModelError
from .report import write_reports
from .scorer import DIMENSIONS, format_failure_score, score_task

EVAL_DIR = Path(__file__).resolve().parents[1]
TASKS_DIR = EVAL_DIR / "tasks"
SPECS_FILE = EVAL_DIR / "specs.yaml"
RESULTS_DIR = EVAL_DIR / "results"

EXIT_OK = 0
EXIT_ERROR = 2
EXIT_BLOCKED = 3


def _today() -> str:
    return datetime.date.today().isoformat()


def load_tasks(only: set[str] | None = None) -> list[dict]:
    tasks: list[dict] = []
    for path in sorted(TASKS_DIR.glob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        if only and data["id"] not in only:
            continue
        tasks.append(data)
    return tasks


def _spec_sha() -> str:
    try:
        return yaml.safe_load(SPECS_FILE.read_text()).get("spec_sha", "unknown")
    except Exception:  # pragma: no cover - specs.yaml is committed
        return "unknown"


def _record(task_id: str, run_index: int, score, resp) -> dict:
    dims = {d: (score.dim(d).score if score.dim(d) else None) for d in DIMENSIONS}
    return {
        "task_id": task_id,
        "run_index": run_index,
        "format_failure": score.format_failure,
        "failure_reason": score.failure_reason,
        "dimensions": dims,
        "endpoint_matches": score.endpoint_matches,
        "input_tokens": resp.input_tokens,
        "output_tokens": resp.output_tokens,
        "cost_usd": getattr(resp, "cost_usd", 0.0),
        "duration_ms": getattr(resp, "duration_ms", 0),
        "raw_response": raw_text(resp),
    }


def raw_text(resp) -> str:
    return resp.text


def _score_response(task: dict, raw_text: str):
    parsed = answer_block.parse(raw_text)
    if parsed.is_failure:
        return format_failure_score(task["id"], parsed.failure.reason), None
    return score_task(task, parsed.summary), parsed.block_text


# --------------------------------------------------------------------------- #
# Mock responses for offline smoke runs (--mock). Built from ground truth so the
# pipeline is exercised end-to-end; one task is deliberately broken to a no-block
# response so format-failure handling is demonstrated. Never committed as a baseline.
# --------------------------------------------------------------------------- #

def _mock_block_for_task(task: dict) -> str:
    from .scorer import canonical_auth_flow

    gt = task["ground_truth"]
    scopes = [s.split("#", 1)[0].strip() for s in gt.get("required_scopes", [])]
    scopes = [s for s in scopes if s]
    params = [p["name"] for p in gt.get("key_parameters", [])
              if isinstance(p, dict) and p.get("name")]
    # Clean, canonical auth phrase so the block is always valid YAML (ground-truth
    # prose contains ": " sequences that would break a naive echo).
    auth = ("OAuth2 client-credentials"
            if canonical_auth_flow(gt.get("auth_flow")) == "oauth2-client-credentials"
            else "OAuth2 bearer token")
    block = {
        "endpoints": [
            {"method": e["method"], "path": e["path"], "api_version": e["api_version"]}
            for e in gt["endpoints"]
        ],
        "auth_flow": auth,
        "required_scopes": scopes,
        "key_parameters": params,
    }
    body = yaml.safe_dump(block, sort_keys=False, default_flow_style=False)
    return (
        f"Here is how you would approach **{task['id']}**.\n\n"
        f"```answer-summary\n{body}```\n"
    )


def _build_mock_responses(tasks: list[dict]) -> dict[str, str]:
    responses: dict[str, str] = {}
    for i, task in enumerate(tasks):
        if i == len(tasks) - 1:
            # Deliberate format failure: prose with no answer-summary block.
            responses[task["id"]] = (
                f"To handle {task['id']} you'd call the relevant ISC endpoint, "
                "but I'm not including a structured block here."
            )
        else:
            responses[task["id"]] = _mock_block_for_task(task)
    return responses


# --------------------------------------------------------------------------- #

def cmd_run(args: argparse.Namespace) -> int:
    condition = conditions.get_condition(args.condition)
    only = set(args.tasks.split(",")) if args.tasks else None
    tasks = load_tasks(only)
    if not tasks:
        print("ERROR: no tasks matched", file=sys.stderr)
        return EXIT_ERROR

    api_key, default_model = get_config()
    explicit_model = args.model or load_env().get("EVAL_MODEL")  # None => let transport default

    client, mock, provider, sampling = None, None, args.provider, None
    if args.mock:
        mock = MockModel(_build_mock_responses(tasks))
        provider, sampling = "mock", "n/a"
        model_name = "mock-model"
    elif args.provider == "cli":
        try:
            client = ClaudeCliModel(explicit_model)  # None => CLI/subscription default model
        except ModelError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return EXIT_ERROR
        # Pre-run health check so we fail fast instead of mid-run.
        try:
            pong = client.ping()
        except ModelError as exc:
            print(f"BLOCKED: Claude subscription transport is not working: {exc}",
                  file=sys.stderr)
            return EXIT_BLOCKED
        model_name = explicit_model or pong.model_reported or "claude-cli-default"
        sampling = "cli default (temperature not configurable via CLI)"
        print(f"  ping OK ({pong.model_reported or 'model?'}): {pong.text.strip()[:20]!r}")
    else:  # api
        model_name = explicit_model or default_model
        if not api_key:
            print(
                "BLOCKED: --provider api needs ANTHROPIC_API_KEY (none in environment or .env).\n"
                "Use --provider cli to run via the Claude subscription, or --mock offline.",
                file=sys.stderr,
            )
            return EXIT_BLOCKED
        try:
            client = AnthropicModel(api_key, model_name)
        except ModelError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return EXIT_ERROR
        sampling = "temperature=0"

    date = _today()
    out_dir = Path(args.out) if args.out else RESULTS_DIR / f"{date}-{condition.name}"
    runs_dir = out_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    metadata = {
        "condition": condition.name,
        "model": model_name,
        "provider": provider,
        "sampling": sampling,
        "date": date,
        "spec_sha": _spec_sha(),
        "n": args.n,
        "mock": bool(args.mock),
    }

    records: list[dict] = []
    reported_models: set[str] = set()
    total_cost, total_ms = 0.0, 0
    for task in tasks:
        for run_index in range(args.n):
            messages = condition.build_messages(task)
            system = condition.system_prompt(task)
            if mock is not None:
                resp = mock.complete_for_task(task["id"])
            else:
                resp = client.complete(messages, system=system)
            if getattr(resp, "model_reported", None):
                reported_models.add(resp.model_reported)
            total_cost += getattr(resp, "cost_usd", 0.0)
            total_ms += getattr(resp, "duration_ms", 0)
            score, _block = _score_response(task, resp.text)
            rec = _record(task["id"], run_index, score, resp)
            records.append(rec)
            # Archive the full raw response for hand-audit.
            (runs_dir / f"{task['id']}-run{run_index}.json").write_text(
                json.dumps({k: v for k, v in rec.items()}, indent=2)
            )
            status = "FMT-FAIL" if score.format_failure else "scored"
            print(f"  {task['id']} run {run_index + 1}/{args.n}: {status}")

    if reported_models:
        metadata["model_reported"] = sorted(reported_models)
    metadata["total_cost_usd"] = round(total_cost, 4)
    metadata["total_duration_ms"] = total_ms

    agg = write_reports(out_dir, records, metadata)
    print(f"\nWrote {out_dir}/summary.md and scores.json")
    print(f"Overall accuracy: "
          f"{'n/a' if agg['overall_accuracy'] is None else f'{agg['overall_accuracy'] * 100:.0f}%'}"
          f"  |  format failures: {agg['format_failures']}/{agg['total_runs']}")
    if total_cost or total_ms:
        print(f"Subscription usage: ${total_cost:.4f}  |  wall (sum of call durations): "
              f"{total_ms / 1000:.0f}s")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m eval.harness")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a condition against the tasks and score it")
    run.add_argument("--condition", default="no-context",
                     help=f"one of: {', '.join(conditions.available_conditions())}")
    run.add_argument("--n", type=int, default=3, help="runs per task (default 3)")
    run.add_argument("--tasks", help="comma-separated task ids (default: all)")
    run.add_argument("--model", help="override EVAL_MODEL")
    run.add_argument("--out", help="output dir (default eval/results/<date>-<condition>)")
    run.add_argument("--provider", choices=["cli", "api"], default="cli",
                     help="model transport: cli = Claude subscription via Claude Code CLI "
                          "(default, no API key); api = Anthropic API (needs ANTHROPIC_API_KEY)")
    run.add_argument("--mock", action="store_true",
                     help="use the offline mock model (no API key needed)")
    run.set_defaults(func=cmd_run)

    ping = sub.add_parser("ping", help="confirm the Claude subscription (CLI) transport works")
    ping.add_argument("--model", help="override EVAL_MODEL")
    ping.set_defaults(func=cmd_ping)

    ss = sub.add_parser("spec-size", help="measure the pinned OpenAPI spec repo size + token estimate")
    ss.set_defaults(func=cmd_spec_size)

    fd = sub.add_parser("fetch-docs", help="fetch + cache the public-docs snapshot; populate the manifest")
    fd.set_defaults(func=cmd_fetch_docs)

    cmp = sub.add_parser("compare", help="side-by-side comparison report for two results dirs")
    cmp.add_argument("dir_a", help="first results dir (e.g. eval/results/<date>-no-context)")
    cmp.add_argument("dir_b", help="second results dir (e.g. eval/results/<date>-public-docs)")
    cmp.add_argument("--out", help="output markdown file (default: print to stdout)")
    cmp.set_defaults(func=cmd_compare)

    inv = sub.add_parser("invented",
                         help="list model-proposed endpoints that are not ground truth (exhibits)")
    inv.add_argument("results_dir", help="a results dir under eval/results/")
    inv.set_defaults(func=cmd_invented)

    rb = sub.add_parser("rebuild-report",
                        help="regenerate summary.md + scores.json from archived runs/ (recovery)")
    rb.add_argument("results_dir", help="a results dir with a runs/ subdir")
    rb.add_argument("--model", default="claude-sonnet-4-6")
    rb.add_argument("--provider", default="cli")
    rb.set_defaults(func=cmd_rebuild_report)
    return parser


def cmd_rebuild_report(args: argparse.Namespace) -> int:
    d = Path(args.results_dir)
    runs_dir = d / "runs"
    files = sorted(runs_dir.glob("*.json"))
    if not files:
        print(f"ERROR: no run files in {runs_dir}", file=sys.stderr)
        return EXIT_ERROR
    raw_records = [json.loads(f.read_text()) for f in files]
    # Re-score every run from its archived raw_response with the CURRENT scorer, so a scorer
    # fix propagates and the rebuild is a faithful recompute (not a copy of stale dimensions).
    tasks_by_id = {t["id"]: t for t in load_tasks()}
    records = []
    for rr in raw_records:
        task = tasks_by_id.get(rr["task_id"])
        score, _ = _score_response(task, rr.get("raw_response", "")) if task else (None, None)
        rec = dict(rr)
        if score is not None:
            rec["format_failure"] = score.format_failure
            rec["failure_reason"] = score.failure_reason
            rec["dimensions"] = {dm: (score.dim(dm).score if score.dim(dm) else None)
                                 for dm in DIMENSIONS}
            rec["endpoint_matches"] = score.endpoint_matches
        records.append(rec)
    # Infer <date>-<condition> from the dir name (e.g. 2026-07-23-no-context).
    name = d.name
    date, _, condition = name.partition("-")  # date is 2026, but we want full date
    # name like YYYY-MM-DD-<condition>
    parts = name.split("-", 3)
    date = "-".join(parts[:3]) if len(parts) >= 4 else name
    condition = parts[3] if len(parts) >= 4 else "unknown"
    n = max((r.get("run_index", 0) for r in records), default=0) + 1
    metadata = {
        "condition": condition,
        "model": args.model,
        "provider": args.provider,
        "sampling": ("cli default (temperature not configurable via CLI)"
                     if args.provider == "cli" else "temperature=0"),
        "date": date,
        "spec_sha": _spec_sha(),
        "n": n,
        "mock": False,
        "model_reported": [args.model],
        "total_cost_usd": round(sum(r.get("cost_usd", 0.0) for r in records), 4),
        "total_duration_ms": sum(r.get("duration_ms", 0) for r in records),
        "rebuilt_from_runs": True,
    }
    agg = write_reports(d, records, metadata)
    print(f"Rebuilt {d}/summary.md + scores.json from {len(records)} runs "
          f"(overall {'n/a' if agg['overall_accuracy'] is None else f'{agg['overall_accuracy']*100:.0f}%'}, "
          f"{agg['format_failures']} format failures)")
    return EXIT_OK


def cmd_invented(args: argparse.Namespace) -> int:
    from .analyze import format_unmatched, unmatched_endpoints
    tasks_by_id = {t["id"]: t for t in load_tasks()}
    unmatched = unmatched_endpoints(args.results_dir, tasks_by_id)
    print(format_unmatched(unmatched))
    return EXIT_OK


def _load_results(d: str) -> tuple[dict, dict]:
    from .report import aggregate
    data = json.loads((Path(d) / "scores.json").read_text())
    return aggregate(data["runs"]), data["metadata"]


def cmd_compare(args: argparse.Namespace) -> int:
    from .report import render_comparison_md
    try:
        agg_a, meta_a = _load_results(args.dir_a)
        agg_b, meta_b = _load_results(args.dir_b)
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR: could not load results: {exc}", file=sys.stderr)
        return EXIT_ERROR
    md = render_comparison_md(meta_a.get("condition", "A"), agg_a, meta_a,
                              meta_b.get("condition", "B"), agg_b, meta_b)
    if args.out:
        Path(args.out).write_text(md)
        print(f"Wrote {args.out}")
    else:
        print(md)
    return EXIT_OK


def cmd_fetch_docs(args: argparse.Namespace) -> int:
    from .docs_fetch import fetch_all
    try:
        summary = fetch_all()
    except Exception as exc:
        print(f"ERROR: fetch-docs failed: {exc}", file=sys.stderr)
        return EXIT_ERROR
    ok, err = 0, 0
    for task_id, pages in summary.items():
        for url, size, status in pages:
            flag = "ok " if status == "ok" else "ERR"
            if status == "ok":
                ok += 1
            else:
                err += 1
            print(f"  {flag} {task_id:20s} {size:8,d} B  {url}")
    print(f"\nFetched {ok} page(s), {err} error(s). Cache: eval/docs-cache/ (gitignored); "
          "manifest updated with hashes + sizes.")
    return EXIT_ERROR if err and not ok else EXIT_OK


def cmd_spec_size(args: argparse.Namespace) -> int:
    from .specsize import format_report, measure
    try:
        m = measure()
    except Exception as exc:  # network/tarball errors
        print(f"ERROR: spec-size measurement failed: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(format_report(m))
    return EXIT_OK


def cmd_ping(args: argparse.Namespace) -> int:
    explicit_model = args.model or load_env().get("EVAL_MODEL")
    try:
        client = ClaudeCliModel(explicit_model)
        resp = client.ping()
    except ModelError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return EXIT_BLOCKED
    print(f"pong: {resp.text.strip()!r}  (model: {resp.model_reported}, "
          f"cost: ${resp.cost_usd:.4f}, {resp.duration_ms} ms)")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
