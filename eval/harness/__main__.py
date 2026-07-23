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
from .env import get_config
from .model import AnthropicModel, MockModel, ModelError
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


def _record(task_id: str, run_index: int, score, raw: str, usage: tuple[int, int]) -> dict:
    dims = {d: (score.dim(d).score if score.dim(d) else None) for d in DIMENSIONS}
    return {
        "task_id": task_id,
        "run_index": run_index,
        "format_failure": score.format_failure,
        "failure_reason": score.failure_reason,
        "dimensions": dims,
        "endpoint_matches": score.endpoint_matches,
        "input_tokens": usage[0],
        "output_tokens": usage[1],
        "raw_response": raw,
    }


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

    api_key, model_name = get_config()
    model_name = args.model or model_name

    mock = None
    if args.mock:
        mock = MockModel(_build_mock_responses(tasks))
        model_name = "mock-model"
        client = None
    else:
        if not api_key:
            print(
                "BLOCKED: no ANTHROPIC_API_KEY found in environment or .env.\n"
                "The harness, scorer, and report generator are complete and tested; a live\n"
                "baseline needs a key. Set ANTHROPIC_API_KEY in .env (see .env.example) and\n"
                "re-run, or use --mock to smoke-test the pipeline offline.",
                file=sys.stderr,
            )
            return EXIT_BLOCKED
        try:
            client = AnthropicModel(api_key, model_name)
        except ModelError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return EXIT_ERROR

    date = _today()
    out_dir = Path(args.out) if args.out else RESULTS_DIR / f"{date}-{condition.name}"
    runs_dir = out_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    metadata = {
        "condition": condition.name,
        "model": model_name,
        "date": date,
        "spec_sha": _spec_sha(),
        "temperature": 0.0,
        "n": args.n,
        "mock": bool(args.mock),
    }

    records: list[dict] = []
    for task in tasks:
        for run_index in range(args.n):
            messages = condition.build_messages(task)
            system = condition.system_prompt(task)
            if mock is not None:
                resp = mock.complete_for_task(task["id"])
            else:
                resp = client.complete(messages, system=system)
            score, _block = _score_response(task, resp.text)
            rec = _record(task["id"], run_index, score, resp.text,
                          (resp.input_tokens, resp.output_tokens))
            records.append(rec)
            # Archive the full raw response for hand-audit.
            (runs_dir / f"{task['id']}-run{run_index}.json").write_text(
                json.dumps({k: v for k, v in rec.items()}, indent=2)
            )
            status = "FMT-FAIL" if score.format_failure else "scored"
            print(f"  {task['id']} run {run_index + 1}/{args.n}: {status}")

    agg = write_reports(out_dir, records, metadata)
    print(f"\nWrote {out_dir}/summary.md and scores.json")
    print(f"Overall accuracy: "
          f"{'n/a' if agg['overall_accuracy'] is None else f'{agg['overall_accuracy'] * 100:.0f}%'}"
          f"  |  format failures: {agg['format_failures']}/{agg['total_runs']}")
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
    run.add_argument("--mock", action="store_true",
                     help="use the offline mock model (no API key needed)")
    run.set_defaults(func=cmd_run)
    return parser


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
