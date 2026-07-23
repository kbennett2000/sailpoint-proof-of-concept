"""Where the spec bytes come from, and pin enforcement (ADR-0007).

Primary source is the **vendored tree** committed under `mcp-server/vendored-spec/` — SailPoint's own
MIT-licensed spec, byte-for-byte at the pinned SHA (see `vendored-spec/PROVENANCE.md`). Reading from
the vendored tree means the whole test suite, including the ground-truth consistency test, runs
offline on a fresh clone with no network and no `pip`.

Pin enforcement: `vendored-spec/.spec-sha` records the SHA the tree was vendored at; loading refuses
to proceed unless it equals `eval/specs.yaml`'s `spec_sha`. `fetch.py` re-derives the tree from the
pin, so the two can never silently drift.
"""
from __future__ import annotations

from pathlib import Path

from .pin import Pin, load_pin

# Path files live under these version roots; the version prefix (/v3, /beta) comes from the root's
# `servers` block, so it is applied when constructing the full operation path in spec_index.
ROOT_FILES = {
    "v3": "idn/sailpoint-api.v3.yaml",
    "beta": "idn/sailpoint-api.beta.yaml",
}
SHA_MARKER = ".spec-sha"


class SpecSourceError(RuntimeError):
    pass


def vendored_root(start: Path | None = None) -> Path:
    """Locate `mcp-server/vendored-spec/` by walking up from this file."""
    here = (start or Path(__file__)).resolve()
    for parent in [here, *here.parents]:
        candidate = parent / "vendored-spec"
        if (candidate / "idn").is_dir():
            return candidate
    raise SpecSourceError("could not locate mcp-server/vendored-spec/ (run `fetch-spec`?)")


class SpecSource:
    """A read-only view over the vendored spec tree, keyed by repo-relative path (e.g.
    `idn/v3/paths/campaigns.yaml`)."""

    def __init__(self, root: Path, pin: Pin):
        self.root = root
        self.pin = pin

    @classmethod
    def load(cls, root: Path | None = None, pin: Pin | None = None) -> "SpecSource":
        pin = pin or load_pin()
        root = root or vendored_root()
        marker = root / SHA_MARKER
        if not marker.is_file():
            raise SpecSourceError(
                f"missing {SHA_MARKER} in {root}; re-run `python -m isc_spec_context fetch-spec`"
            )
        vendored_sha = marker.read_text().strip()
        if vendored_sha != pin.spec_sha:
            raise SpecSourceError(
                f"pin mismatch: vendored spec is at {vendored_sha[:12]} but eval/specs.yaml pins "
                f"{pin.spec_sha[:12]}; re-run `fetch-spec` to re-vendor at the pinned SHA"
            )
        return cls(root, pin)

    # --- raw access ------------------------------------------------------- #

    def exists(self, rel: str) -> bool:
        return (self.root / rel).is_file()

    def read_bytes(self, rel: str) -> bytes | None:
        p = self.root / rel
        return p.read_bytes() if p.is_file() else None

    def read_text(self, rel: str) -> str | None:
        b = self.read_bytes(rel)
        return b.decode("utf-8", "replace") if b is not None else None
