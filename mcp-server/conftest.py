"""Put `mcp-server/` on sys.path so `import isc_spec_context` works with no build/install step.

The package dir is hyphenated (`mcp-server/`), which is not import-friendly, and the environment has
no `pip`. Inserting this directory on the path lets `python -m pytest mcp-server/` resolve the inner
`isc_spec_context` package directly. Mirrors the repo's zero-build, stdlib-first posture (ADR-0003).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
