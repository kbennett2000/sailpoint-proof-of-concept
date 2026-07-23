"""Shared test helpers (top-level module, uniquely named to avoid any `tests` package collision).

`conftest.py` puts `mcp-server/` on sys.path, so tests import this as `from testsupport import ...`.
Builds a ToolContext over the synthetic fixture spec — offline, no network, no real SailPoint content.
"""
from __future__ import annotations

from pathlib import Path

from isc_spec_context.pin import Pin
from isc_spec_context.spec_index import build_index
from isc_spec_context.spec_source import SpecSource
from isc_spec_context.tools import ToolContext

FIXTURE_ROOT = Path(__file__).resolve().parent / "tests" / "fixtures" / "spec"
FIXTURE_SHA = "testsha0000000000000000000000000000000000"
FIXTURE_PIN = Pin(
    spec_repo="acme/fixture-specs",
    spec_sha=FIXTURE_SHA,
    base_url=f"https://example.test/acme/fixture-specs/blob/{FIXTURE_SHA}/",
)

# The real vendored tree (for the consistency test and a couple of real-spec smoke checks).
REPO_ROOT = Path(__file__).resolve().parents[1]
VENDORED_ROOT = Path(__file__).resolve().parent / "vendored-spec"


def fixture_source() -> SpecSource:
    return SpecSource.load(root=FIXTURE_ROOT, pin=FIXTURE_PIN)


def fixture_index():
    return build_index(fixture_source())


def fixture_context() -> ToolContext:
    return ToolContext(index=fixture_index(), pin=FIXTURE_PIN)
