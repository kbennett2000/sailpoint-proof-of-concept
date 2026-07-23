"""isc_spec_context — a read-only MCP context layer for the SailPoint ISC API.

The server serves *knowledge about* the ISC API — operations, scopes, canonical version, and the
auth flow — derived from SailPoint's pinned OpenAPI spec (`sailpoint-oss/api-specs` at the SHA in
`eval/specs.yaml`) plus a small, explicitly-labeled curated supplement for what the spec omits.

Design (ADR-0007):
- **Read-only. Zero live API calls.** It never touches a tenant; advisory-by-design.
- **Derived from the spec, never from the eval's ground truth.** Nothing here imports or reads the
  eval's ground-truth task files; a test verifies the answers are *consistent* with that ground truth.
- **Everything traceable.** Every response carries a `spec_ref` (file + operationId at the pinned
  SHA) or a curated-source citation URL.

The pure core (everything except `server.py`) has no dependency on the MCP SDK, so the tools, the
CLI, and the whole test suite run with only the standard library + PyYAML.
"""
from __future__ import annotations

__version__ = "0.1.0"
