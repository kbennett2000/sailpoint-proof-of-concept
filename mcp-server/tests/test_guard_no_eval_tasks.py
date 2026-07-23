"""Guard: the server derives from the spec, NEVER from the eval's ground truth (ADR-0007).

The implementation package must not import or read `eval/tasks/`. This scans every source file and
fails on any reference. `eval/specs.yaml` (the pin) is explicitly allowed — it is the shared spec
pin, not ground truth, and its literal does not match the forbidden patterns.
"""
import re
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "isc_spec_context"

_FORBIDDEN = [
    re.compile(r"eval/tasks"),
    re.compile(r"eval\.tasks"),
    re.compile(r"^\s*from\s+eval\b", re.MULTILINE),
    re.compile(r"^\s*import\s+eval\b", re.MULTILINE),
]


def test_no_source_file_references_eval_tasks():
    sources = list(PKG.rglob("*.py"))
    assert sources, "no source files found — path wrong?"
    offenders = []
    for path in sources:
        text = path.read_text()
        for pat in _FORBIDDEN:
            if pat.search(text):
                offenders.append((path.name, pat.pattern))
    assert not offenders, f"implementation references ground truth: {offenders}"


def test_pin_read_of_specs_yaml_is_guard_clean():
    # pin.py locates eval/specs.yaml (the shared spec pin) — that must NOT trip the guard.
    pin_src = (PKG / "pin.py").read_text()
    assert "specs.yaml" in pin_src               # it really does read the pin
    assert not any(pat.search(pin_src) for pat in _FORBIDDEN)
