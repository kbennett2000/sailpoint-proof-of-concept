"""The four tools, as pure functions over a loaded index (ADR-0007). No MCP dependency.

Each returns a compact structured dict — model *context*, not documentation prose — and every payload
is traceable: a spec-derived fact carries a `spec_ref` (file + operationId + the remote GitHub blob
URL at the pinned SHA); a curated fact carries `source: "curated"` + a citation URL. The FastMCP
wrapper (`server.py`) and the CLI (`__main__.py`) both call a single `ToolContext`.

Tool surface:
- search_operations(query)         find operations by keyword/intent (+ curated matches)
- get_operation(id | method+path)  full detail incl. canonical version + migration note
- get_scopes(operation)            required scopes as any-of alternatives (worst eval failure)
- get_auth_guide()                 end-to-end token flow (largely curated; the grant is spec-absent)
"""
from __future__ import annotations

from dataclasses import dataclass

from . import curated
from .pin import Pin, load_pin
from .spec_index import Operation, SpecIndex, build_index
from .spec_source import SpecSource
from .versioning import canonical_block


@dataclass
class ToolContext:
    index: SpecIndex
    pin: Pin

    @classmethod
    def load(cls, root=None, pin: Pin | None = None) -> "ToolContext":
        pin = pin or load_pin()
        source = SpecSource.load(root=root, pin=pin)
        return cls(index=build_index(source), pin=pin)

    # --- traceability helper --------------------------------------------- #

    def _spec_ref(self, op: Operation) -> dict:
        return {
            "file": op.file,
            "operation_id": op.operation_id,
            "sha": self.pin.spec_sha,
            "url": self.pin.blob_url(op.file),
        }

    # --- tools ------------------------------------------------------------ #

    def search_operations(self, query: str, limit: int = 20) -> dict:
        results = [
            {
                "operation_id": op.operation_id,
                "method": op.method,
                "path": op.path,
                "api_version": op.api_version,
                "summary": op.summary,
                "spec_ref": self._spec_ref(op),
            }
            for op, _score in self.index.search(query, limit=limit)
        ]
        curated_matches = curated.search_curated(query)
        return {
            "query": query,
            "count": len(results),
            "results": results,
            "curated_matches": curated_matches,
            "note": ("Results are spec-derived (each has a spec_ref). curated_matches are gaps the "
                     "spec omits (e.g. the /oauth/token grant) — see get_auth_guide."),
        }

    def get_operation(self, operation_id: str | None = None,
                      method: str | None = None, path: str | None = None) -> dict:
        # doc-only front door: never fabricate a spec_ref for the token grant
        if _is_oauth_token(operation_id, path):
            entry = curated.CURATED_BY_ID["oauth-token-grant"]
            return {**entry.as_dict(), "see": "get_auth_guide",
                    "note": "The token grant is absent from the OpenAPI spec; use get_auth_guide()."}

        op = self._resolve(operation_id, method, path)
        if op is None:
            return _not_found(operation_id, method, path)

        return {
            "operation_id": op.operation_id,
            "method": op.method,
            "path": op.path,
            "api_version": op.api_version,
            "summary": op.summary,
            "description": op.description,
            "canonical_version": canonical_block(op.api_version),
            "experimental_header": ("X-SailPoint-Experimental: true"
                                    if op.api_version == "beta" else None),
            "parameters": [p.as_dict() for p in op.parameters],
            "request_body": {
                "fields": list(op.body_fields),
                "required_fields": list(op.body_required),
                "resolved": op.body_resolved,
            },
            "scopes": self._scopes_payload(op),
            "user_levels": list(op.user_levels),
            "source": "spec",
            "spec_ref": self._spec_ref(op),
        }

    def get_scopes(self, operation: str | dict) -> dict:
        if _is_oauth_token(operation if isinstance(operation, str) else None,
                           operation.get("path") if isinstance(operation, dict) else None):
            entry = curated.CURATED_BY_ID["oauth-token-grant"]
            return {"operation": "POST /oauth/token", "scopes": {"any_of": []}, "acceptable": [],
                    "source": "curated", "citation": entry.citation.as_dict(),
                    "note": "The token grant takes client credentials, not a scoped bearer token — "
                            "no OAuth scope applies."}
        op = _resolve_from_operation_arg(self.index, operation)
        if op is None:
            if isinstance(operation, dict):
                return _not_found(operation.get("operation_id"),
                                  operation.get("method"), operation.get("path"))
            return _not_found(operation, None, None)
        payload = self._scopes_payload(op)
        payload["operation_id"] = op.operation_id
        return payload

    def get_auth_guide(self) -> dict:
        guide = curated.auth_guide()
        # fill the one spec-backed step (PAT creation) with a live spec_ref
        pat = self.index.get("createPersonalAccessToken")
        for step in guide["steps"]:
            if step.get("operation_id") == "createPersonalAccessToken" and pat is not None:
                step["spec_ref"] = self._spec_ref(pat)
        return guide

    # --- internals -------------------------------------------------------- #

    def _resolve(self, operation_id, method, path) -> Operation | None:
        if operation_id:
            op = self.index.get(operation_id)
            if op:
                return op
        if method and path:
            return self.index.find(method, path)
        return None

    def _scopes_payload(self, op: Operation) -> dict:
        entries = [
            {"scope": s, "source": "spec", "spec_ref": self._spec_ref(op)}
            for s in op.acceptable_scopes
        ]
        return {
            "scopes": {"any_of": [list(g) for g in op.scopes_any_of]},
            "acceptable": list(op.acceptable_scopes),
            "user_levels": list(op.user_levels),
            "entries": entries,
            "source": "spec",
            "note": ("any_of groups are alternatives: a token needs all scopes in ANY one group. "
                     "acceptable is the flat union."
                     + ("" if op.acceptable_scopes
                        else " This operation declares no OAuth scope in the spec.")),
        }


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _is_oauth_token(operation_id: str | None, path: str | None) -> bool:
    if operation_id and operation_id.strip().lower() in {"createtoken", "oauth-token-grant"}:
        return True
    if path and path.strip().lower().rstrip("/").endswith("/oauth/token"):
        return True
    if path and path.strip().lower().rstrip("/") == "/oauth/token":
        return True
    return False


def _resolve_from_operation_arg(index: SpecIndex, operation: str | dict) -> Operation | None:
    if isinstance(operation, dict):
        if operation.get("operation_id"):
            op = index.get(operation["operation_id"])
            if op:
                return op
        return index.find(operation.get("method"), operation.get("path"))
    text = (operation or "").strip()
    if " " in text:                       # "POST /v3/access-requests"
        method, _, path = text.partition(" ")
        op = index.find(method, path)
        if op:
            return op
    return index.get(text)


def _not_found(operation_id, method, path) -> dict:
    return {
        "error": "not_found",
        "requested": {"operation_id": operation_id, "method": method, "path": path},
        "note": "No matching operation in the indexed spec surface. Try search_operations first.",
    }
