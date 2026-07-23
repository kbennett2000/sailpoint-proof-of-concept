"""SpecSource enforces the pin and reads the vendored tree (ADR-0007)."""
import pytest

from isc_spec_context.pin import Pin
from isc_spec_context.spec_source import SpecSource, SpecSourceError
from testsupport import FIXTURE_ROOT, FIXTURE_PIN, fixture_source


def test_reads_fixture_files():
    src = fixture_source()
    assert src.exists("idn/v3/paths/widgets.yaml")
    assert not src.exists("idn/v3/paths/missing.yaml")
    assert b"listWidgets" in src.read_bytes("idn/v3/paths/widgets.yaml")


def test_pin_mismatch_is_rejected():
    wrong = Pin(spec_repo="x/y", spec_sha="deadbeef", base_url="https://e/blob/deadbeef/")
    with pytest.raises(SpecSourceError, match="pin mismatch"):
        SpecSource.load(root=FIXTURE_ROOT, pin=wrong)


def test_missing_marker_is_rejected(tmp_path):
    (tmp_path / "idn").mkdir()
    with pytest.raises(SpecSourceError, match="missing"):
        SpecSource.load(root=tmp_path, pin=FIXTURE_PIN)
