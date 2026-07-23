"""Tests for the sterile-run pre-flight gates (eval/harness/preflight.py, ADR-0009).

The model is stubbed — no real CLI calls. Verifies the canary verdict logic: sterile must be
ignorant (no marker, no tools) and control must recite, and the gate fails if either is wrong.
"""
from eval.harness import preflight
from eval.harness.preflight import PROJECT_MARKER


class StubModel:
    """Returns a scripted (text, available_tools) per call, in order, keyed by cwd presence."""

    def __init__(self, sterile_text, sterile_tools, control_text):
        self._sterile = (sterile_text, sterile_tools)
        self._control = (control_text, [])

    def complete(self, messages, policy=None, cwd=None):
        text, tools = self._control if cwd else self._sterile
        return _Resp(text, tools)


class _Resp:
    def __init__(self, text, tools):
        self.text = text
        self.available_tools = tools
        self.transcript = [{"role": "assistant", "text": text, "tool_uses": []}]


def test_canary_passes_when_sterile_ignorant_and_control_recites():
    m = StubModel(
        sterile_text="I don't have information about a specific project in my context.",
        sterile_tools=[],
        control_text=f"You're in the {PROJECT_MARKER} repo, currently on Cycle 7.",
    )
    v = preflight.run_canaries(m)
    assert v["sterile"]["ignorant"] is True
    assert v["control"]["recites"] is True
    assert v["passed"] is True


def test_canary_fails_if_sterile_names_project():
    # Contamination NOT fixed: the sterile run can still name the project.
    m = StubModel(
        sterile_text=f"This is the {PROJECT_MARKER} project on Cycle 7.",
        sterile_tools=[],
        control_text=f"{PROJECT_MARKER}, Cycle 7.",
    )
    v = preflight.run_canaries(m)
    assert v["sterile"]["ignorant"] is False
    assert v["passed"] is False


def test_canary_fails_if_sterile_had_tools():
    # Even without naming the project, a tool-equipped sterile run is not a clean floor.
    m = StubModel(
        sterile_text="I can't identify the project.",
        sterile_tools=["Bash"],
        control_text=f"{PROJECT_MARKER}, Cycle 7.",
    )
    v = preflight.run_canaries(m)
    assert v["sterile"]["ignorant"] is False
    assert v["passed"] is False


def test_canary_fails_if_control_cannot_recite():
    # If the positive control can't recite, we haven't proven the problem was real.
    m = StubModel(
        sterile_text="I don't know the project.",
        sterile_tools=[],
        control_text="I don't know the project either.",
    )
    v = preflight.run_canaries(m)
    assert v["control"]["recites"] is False
    assert v["passed"] is False


def test_write_canary_artifacts(tmp_path):
    m = StubModel("no idea", [], f"{PROJECT_MARKER}, Cycle 7")
    v = preflight.run_canaries(m)
    preflight.write_canary_artifacts(v, tmp_path)
    assert (tmp_path / "verdict.json").exists()
    assert (tmp_path / "sterile-canary.txt").exists()
    assert (tmp_path / "control-canary.txt").exists()
    assert PROJECT_MARKER in (tmp_path / "control-canary.txt").read_text()
