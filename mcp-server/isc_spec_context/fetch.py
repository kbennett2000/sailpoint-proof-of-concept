"""Re-derive the vendored spec tree from the pinned SHA (ADR-0007) — reproducibility, not runtime.

The server reads the committed `vendored-spec/` tree; it never needs the network. This module exists
so a reviewer can *reproduce* that tree from the pin and `git diff` to confirm the vendored bytes are
unmodified SailPoint spec content at the pinned commit. It downloads the tarball (same pattern as the
eval's `specsize.py`), computes the transitive `$ref` closure of the seed path files, and writes the
closure + `LICENSE` + `.spec-sha` marker.

The seed list is the **editorial scope** of this context layer (a config constant here — it is *not*
read from the eval's ground truth). Enlarging it, or seeding from a whole version's `paths/`, scales
the served surface with no other change.
"""
from __future__ import annotations

import io
import posixpath
import re
import tarfile
import urllib.request
from pathlib import Path

from .pin import Pin, load_pin
from .spec_source import SHA_MARKER, vendored_root

# Editorial scope: the path files this POC context layer serves (the eval-relevant slice). NOT read
# from ground truth — a hand-maintained list of spec file names.
SEED_PATH_FILES = (
    [f"idn/v3/paths/{n}.yaml" for n in (
        "access-requests", "accounts", "campaign-activate", "campaign-reports",
        "campaign-run-report", "campaigns", "personal-access-tokens", "public-identities",
        "search-post", "sources", "transforms")]
    + [f"idn/beta/paths/{n}.yaml" for n in (
        "account-aggregation-status", "identity-profiles-identity-preview", "load-accounts",
        "trigger-subscriptions", "triggers")]
)
ROOT_SEEDS = ["idn/sailpoint-api.v3.yaml", "idn/sailpoint-api.beta.yaml"]

_REF_RE = re.compile(r"\$ref:\s*['\"]?([^'\"#\s]+)")


def _tarball_url(repo: str, sha: str) -> str:
    return f"https://codeload.github.com/{repo}/tar.gz/{sha}"


def _download(pin: Pin, *, timeout: int) -> dict[str, bytes]:
    req = urllib.request.Request(_tarball_url(pin.spec_repo, pin.spec_sha),
                                 headers={"User-Agent": "sailpoint-poc-mcp"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        for m in tar.getmembers():
            if m.isfile():
                files[m.name.split("/", 1)[-1]] = tar.extractfile(m).read()
    return files


def _closure(files: dict[str, bytes], seeds: list[str]) -> set[str]:
    keep, stack = set(ROOT_SEEDS), list(seeds)
    while stack:
        rel = stack.pop()
        if rel in keep or rel not in files:
            continue
        keep.add(rel)
        for ref in _REF_RE.findall(files[rel].decode("utf-8", "replace")):
            if ref.startswith("http"):
                continue
            stack.append(posixpath.normpath(posixpath.join(posixpath.dirname(rel), ref)))
    return {r for r in keep if r in files}


def fetch_and_vendor(pin: Pin | None = None, dest: Path | None = None, *,
                     timeout: int = 180, files: dict[str, bytes] | None = None) -> dict:
    """Download at the pinned SHA and (re)write the vendored tree. `files` may be injected (tests)."""
    pin = pin or load_pin()
    dest = dest or vendored_root()
    files = files if files is not None else _download(pin, timeout=timeout)
    closure = _closure(files, list(SEED_PATH_FILES))
    written = 0
    for rel in sorted(closure):
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(files[rel])
        written += 1
    if "LICENSE" in files:
        (dest / "LICENSE").write_bytes(files["LICENSE"])
    (dest / SHA_MARKER).write_text(pin.spec_sha + "\n")
    return {"spec_sha": pin.spec_sha, "files_written": written, "dest": str(dest)}
