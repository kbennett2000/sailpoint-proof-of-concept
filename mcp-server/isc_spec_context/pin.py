"""The spec pin: which repo + commit the served knowledge is derived from (ADR-0007).

The single source of truth is `eval/specs.yaml` — the *same* pin the eval ground truth is anchored
to (ADR-0002), so the server and the ground truth trace to one identical commit. This module reads
`eval/specs.yaml` and nothing else under `eval/`; that pin file is deliberately distinct from the
eval's ground-truth task files, so the independence guard test never trips on it.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Pin:
    spec_repo: str          # "sailpoint-oss/api-specs"
    spec_sha: str           # pinned commit
    base_url: str           # GitHub blob base at the pinned SHA (ends with "/")

    def blob_url(self, spec_file: str) -> str:
        """The remote GitHub blob URL for a spec file at the pinned SHA — the evidence chain."""
        return self.base_url.rstrip("/") + "/" + spec_file.lstrip("/")


def _find_specs_yaml(start: Path | None = None) -> Path:
    """Walk up from this file (or `start`) until `eval/specs.yaml` is found."""
    here = (start or Path(__file__)).resolve()
    for parent in [here, *here.parents]:
        candidate = parent / "eval" / "specs.yaml"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("could not locate eval/specs.yaml walking up from " + str(here))


def load_pin(specs_yaml: Path | None = None) -> Pin:
    cfg = yaml.safe_load((specs_yaml or _find_specs_yaml()).read_text())
    return Pin(
        spec_repo=cfg["spec_repo"],
        spec_sha=cfg["spec_sha"],
        base_url=cfg["base_url"],
    )
