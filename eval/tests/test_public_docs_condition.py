"""Tests for the public-docs condition (eval/harness/conditions.py).

Uses a temp cache + in-memory manifest; no network. Verifies context assembly,
the answer contract, budget truncation (priority order), and missing-cache errors.
"""
import pytest

from eval.harness import conditions
from eval.harness.conditions import PublicDocsCondition


@pytest.fixture
def cache(tmp_path, monkeypatch):
    """Redirect cache_path_for to a temp dir and return a writer."""
    files = {}

    def fake_cache_path_for(task_id, url):
        p = tmp_path / task_id / (url.rsplit("/", 1)[-1] + ".txt")
        files[(task_id, url)] = p
        return p

    monkeypatch.setattr(conditions, "cache_path_for", fake_cache_path_for)

    def write(task_id, url, text):
        p = fake_cache_path_for(task_id, url)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    return write


def _manifest(pages, budget=15000):
    return {"budget_tokens": budget, "tasks": {"t": {"pages": pages}}}


def _task():
    return {"id": "t", "prompt": "How do I do the thing?"}


def test_context_includes_labels_and_text(cache):
    cache("t", "https://d/api/authentication", "AUTH GUIDE TEXT")
    cache("t", "https://d/api/accounts", "ACCOUNTS REF TEXT")
    cond = PublicDocsCondition(_manifest([
        {"url": "https://d/api/authentication", "role": "getting-started"},
        {"url": "https://d/api/accounts", "role": "api-reference"},
    ]))
    ctx = cond.build_context("t")
    assert "AUTH GUIDE TEXT" in ctx
    assert "ACCOUNTS REF TEXT" in ctx
    assert "SailPoint docs: https://d/api/accounts" in ctx


def test_build_messages_appends_answer_contract(cache):
    cache("t", "https://d/api/authentication", "AUTH")
    cond = PublicDocsCondition(_manifest([
        {"url": "https://d/api/authentication", "role": "getting-started"},
    ]))
    msgs = cond.build_messages(_task())
    content = msgs[0]["content"]
    assert "answer-summary" in content          # the scoring contract
    assert "How do I do the thing?" in content   # the task prompt
    assert "AUTH" in content                      # the injected docs


def test_missing_cache_raises(cache):
    cond = PublicDocsCondition(_manifest([
        {"url": "https://d/api/authentication", "role": "getting-started"},
    ]))
    with pytest.raises(FileNotFoundError):
        cond.build_context("t")  # nothing written to cache


def test_budget_drops_lowest_priority_first(cache):
    # api-reference (highest priority) must survive; getting-started dropped when over budget
    cache("t", "https://d/api/authentication", "G" * 4000)   # getting-started
    cache("t", "https://d/api/accounts", "R" * 400)          # api-reference
    # budget ~120 tokens => ~480 chars: only the small api-reference fits (+ header)
    cond = PublicDocsCondition(_manifest([
        {"url": "https://d/api/authentication", "role": "getting-started"},
        {"url": "https://d/api/accounts", "role": "api-reference"},
    ], budget=120))
    ctx = cond.build_context("t")
    assert "RRRR" in ctx                     # api-reference kept
    assert "GGGG" not in ctx                 # getting-started dropped (lowest priority)


def test_budget_truncates_tail_of_last_page(cache):
    cache("t", "https://d/api/accounts", "R" * 100000)
    cond = PublicDocsCondition(_manifest([
        {"url": "https://d/api/accounts", "role": "api-reference"},
    ], budget=200))  # ~800 chars
    ctx = cond.build_context("t")
    assert "truncated to fit context budget" in ctx
    assert len(ctx) < 2000
