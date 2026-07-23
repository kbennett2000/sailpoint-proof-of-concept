"""Fetch + cache the public-docs snapshot and populate the manifest (ADR-0005).

Reads the committed manifest (URLs + selection notes), downloads each page, extracts
text, writes it under the gitignored `eval/docs-cache/`, and records fetch_date +
content_hash (sha256 of the cached text) + byte_size back into the manifest. Re-running
and comparing hashes reveals drift. The page text itself is never committed.
"""
from __future__ import annotations

import datetime
import hashlib
import re
import urllib.request
from pathlib import Path

import yaml

from .html_text import html_to_text

EVAL_DIR = Path(__file__).resolve().parents[1]
MANIFEST_PATH = EVAL_DIR / "conditions" / "public-docs-manifest.yaml"
CACHE_DIR = EVAL_DIR / "docs-cache"

# Page roles, in priority order (highest first) for the context budget (ADR-0005).
ROLE_PRIORITY = ["api-reference", "topic-guide", "getting-started"]


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    return yaml.safe_load(path.read_text())


def slug_for(url: str) -> str:
    """A filesystem-safe slug from a URL's path (used as the cache filename)."""
    path = re.sub(r"^https?://", "", url).split("?", 1)[0].split("#", 1)[0]
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", path).strip("-").lower()
    return slug[-80:] or "page"


def cache_path_for(task_id: str, url: str) -> Path:
    return CACHE_DIR / task_id / f"{slug_for(url)}.txt"


def _fetch(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "sailpoint-poc-eval-docs"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        raw = resp.read()
    return raw.decode(charset, errors="replace")


def fetch_all(path: Path = MANIFEST_PATH, *, today: str | None = None) -> dict:
    """Fetch every page in the manifest, cache text, and update manifest entries in place.

    Returns a summary dict {task_id: [(url, byte_size, status)]}. Errors are recorded
    per page (status='error: ...') without aborting the rest.
    """
    manifest = load_manifest(path)
    today = today or datetime.date.today().isoformat()
    summary: dict[str, list] = {}
    for task_id, entry in (manifest.get("tasks") or {}).items():
        summary[task_id] = []
        for page in entry.get("pages", []):
            url = page["url"]
            dest = cache_path_for(task_id, url)
            try:
                html = _fetch(url)
                text = html_to_text(html)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(text)
                digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
                page["fetch_date"] = today
                page["content_hash"] = f"sha256:{digest}"
                page["byte_size"] = len(text.encode("utf-8"))
                page["cache_file"] = f"{CACHE_DIR.name}/{dest.relative_to(CACHE_DIR)}"
                summary[task_id].append((url, page["byte_size"], "ok"))
            except Exception as exc:  # network / decode errors — record, don't abort
                page["fetch_date"] = today
                page["content_hash"] = None
                page["byte_size"] = 0
                page["fetch_error"] = str(exc)[:200]
                summary[task_id].append((url, 0, f"error: {str(exc)[:80]}"))
    path.write_text(yaml.safe_dump(manifest, sort_keys=False, width=100, allow_unicode=True))
    return summary
