# Eval results

Committed harness output. Open methodology is the credibility, so the numbers ship with the repo
(ADR-0004). Each run of the harness writes one directory here:

```
eval/results/<date>-<condition>/
  summary.md            # human-readable per-task × per-dimension table + aggregates + metadata
  scores.json           # machine-readable: metadata, aggregate, and every per-run record
  runs/<task>-run<n>.json   # the full raw model response for each run, for hand-audit
```

Every score is a mechanical comparison a reviewer can reproduce from the archived raw response —
there is no LLM judging another LLM. `format_failure` runs (an unparseable `answer-summary` block)
are counted as their own category and excluded from the dimension means, never silently zeroed.

## Baseline status: BLOCKED (no API key)

The first baseline is the `no-context` **floor** condition (model gets the task prompt and nothing
else — see the floor-vs-headline note in [../README.md](../README.md)). It has **not** been run
yet: this working tree has no `ANTHROPIC_API_KEY`, so the harness cannot make live calls. The
harness, scorer, report generator, and tests are complete and pass; only the live call is blocked.

To produce the baseline, an operator supplies a key and runs one command:

```bash
cp .env.example .env          # then set ANTHROPIC_API_KEY (and optionally EVAL_MODEL)
pip install -r eval/requirements.txt
python -m eval.harness run --condition no-context      # N=3, all 11 tasks, temperature 0
```

The results land in `eval/results/<date>-no-context/` and get committed. No fabricated numbers are
committed in the meantime — the mock runner (`--mock`) exists only to smoke-test the pipeline
offline and its output is never checked in as a baseline.
