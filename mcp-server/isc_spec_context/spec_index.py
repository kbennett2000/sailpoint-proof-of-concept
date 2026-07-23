"""Parse the vendored spec into an in-memory operation index (ADR-0007).

The index is built at startup from the two version roots and the modular path files they reference:

  root `idn/sailpoint-api.v3.yaml`  ── paths: { "/campaigns/{id}/activate": {$ref: ./v3/paths/campaign-activate.yaml} }
  path file `idn/v3/paths/campaign-activate.yaml` ── post: { operationId: startCampaign, security: [...], ... }

The path *string* lives in the root (the version prefix `/v3` comes from the root's `servers` block);
the operation detail lives in the path file. The loader indexes exactly the path files that are
present in the vendored tree, so vendoring/fetching more files grows the index with no code change.

High-value facts (method, path, version, scopes, user-levels) are inline and extracted robustly.
Parameter/requestBody detail may sit behind a `$ref`; that resolution is best-effort and fail-soft
(`resolved=False` when a ref can't be followed), never fatal.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import yaml

from .refs import RefResolver
from .spec_source import ROOT_FILES, SpecSource

_HTTP_METHODS = ("get", "post", "put", "delete", "patch")
_VERSION_SEG_RE = re.compile(r"^(v\d+|beta|oauth|v20\d\d)$", re.IGNORECASE)
_BRACE_SEG_RE = re.compile(r"^\{.*\}$")


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Parameter:
    name: str
    location: str            # "path" | "query" | "header" | "body"
    required: bool
    type: str | None = None
    description: str | None = None
    resolved: bool = True

    def as_dict(self) -> dict:
        return {"name": self.name, "in": self.location, "required": self.required,
                "type": self.type, "description": self.description}


@dataclass(frozen=True)
class Operation:
    operation_id: str
    method: str              # upper-case
    path: str                # full, version-prefixed: /v3/campaigns/{id}/activate
    api_version: str         # "v3" | "beta"
    file: str                # repo-relative spec file, e.g. idn/v3/paths/campaign-activate.yaml
    summary: str | None = None
    description: str | None = None
    parameters: tuple[Parameter, ...] = ()
    body_required: tuple[str, ...] = ()
    body_fields: tuple[str, ...] = ()          # all top-level request-body property names
    body_resolved: bool = True
    scopes_any_of: tuple[tuple[str, ...], ...] = ()   # OR over AND-groups
    user_levels: tuple[str, ...] = ()

    @property
    def acceptable_scopes(self) -> tuple[str, ...]:
        """Flat union of every scope mentioned — for the any-of overlap the eval scorer uses."""
        return tuple(sorted({s for group in self.scopes_any_of for s in group}))

    @property
    def required_params(self) -> tuple[str, ...]:
        names = [p.name for p in self.parameters if p.required]
        return tuple(names) + self.body_required

    @property
    def all_param_names(self) -> tuple[str, ...]:
        """Every parameter/body field a caller could send — required or not."""
        return tuple(p.name for p in self.parameters) + self.body_fields


# canonical-version preference on operationId/path collisions (ADR-0002): v3 wins over beta.
_VERSION_RANK = {"v3": 0, "beta": 1}


def _rank(api_version: str) -> int:
    return _VERSION_RANK.get(api_version, 9)


# --------------------------------------------------------------------------- #
# Index
# --------------------------------------------------------------------------- #

def normalize_path(path: str) -> tuple[str, ...]:
    """Version-stripped, brace-collapsed, lowercased segments — for method+path lookup.

    Mirrors the eval scorer's path normalization so an operation found here matches the same way the
    eval judges it (the consistency test additionally cross-checks against the scorer directly).
    """
    p = path.split("?", 1)[0].split("#", 1)[0]
    segs = [s for s in p.split("/") if s and not _VERSION_SEG_RE.match(s)]
    return tuple("{}" if _BRACE_SEG_RE.match(s) else s.lower() for s in segs)


class SpecIndex:
    def __init__(self, operations: list[Operation], sha: str):
        # Some operations are re-exposed across version roots (the beta root references v3 path files),
        # producing duplicate operationIds. Keep the canonical version (v3 over beta) — the server's
        # job is to say which era is canon, not to hand back both and let the model guess (ADR-0002).
        self.operations = _dedupe_canonical(operations)
        self.sha = sha
        self._by_id = {op.operation_id.lower(): op for op in self.operations}
        self._by_path: dict[tuple[str, tuple[str, ...]], Operation] = {}
        for op in self.operations:
            key = (op.method, normalize_path(op.path))
            if key not in self._by_path or _rank(op.api_version) < _rank(self._by_path[key].api_version):
                self._by_path[key] = op

    # lookups -------------------------------------------------------------- #

    def get(self, operation_id: str) -> Operation | None:
        return self._by_id.get((operation_id or "").lower())

    def find(self, method: str, path: str) -> Operation | None:
        return self._by_path.get(((method or "").upper(), normalize_path(path or "")))

    def search(self, query: str, limit: int = 20) -> list[tuple[Operation, float]]:
        tokens = _tokenize(query)
        scored = []
        for op in self.operations:
            hay = _tokenize(" ".join([op.operation_id, op.path, op.summary or "",
                                      op.description or "", " ".join(op.acceptable_scopes)]))
            hayset = set(hay)
            overlap = sum(1 for t in tokens if t in hayset)
            if not overlap:
                continue
            # light bonus for operationId / path token hits (intent usually names the resource)
            id_path = set(_tokenize(op.operation_id + " " + op.path))
            bonus = sum(0.5 for t in tokens if t in id_path)
            scored.append((op, overlap + bonus))
        scored.sort(key=lambda x: (-x[1], x[0].path, x[0].method))
        return scored[:limit]


# --------------------------------------------------------------------------- #
# Build
# --------------------------------------------------------------------------- #

def _dedupe_canonical(operations: list[Operation]) -> list[Operation]:
    """One operation per operationId, preferring the canonical (lowest-rank) version."""
    best: dict[str, Operation] = {}
    for op in operations:
        cur = best.get(op.operation_id)
        if cur is None or _rank(op.api_version) < _rank(cur.api_version):
            best[op.operation_id] = op
    # preserve a stable order: by path then method
    return sorted(best.values(), key=lambda o: (o.path, o.method))


def build_index(source: SpecSource) -> SpecIndex:
    resolver = RefResolver(source)
    operations: list[Operation] = []
    for version, root_rel in ROOT_FILES.items():
        root_text = source.read_text(root_rel)
        if root_text is None:
            continue
        root = yaml.safe_load(root_text) or {}
        for path_key, ref_node in (root.get("paths") or {}).items():
            ref = ref_node.get("$ref") if isinstance(ref_node, dict) else None
            if not ref:
                continue
            path_rel = RefResolver.target_rel(ref, root_rel)
            if not source.exists(path_rel):
                continue          # not vendored — skip; loader indexes what is present
            path_item = _safe_yaml(source.read_text(path_rel))
            if not isinstance(path_item, dict):
                continue
            shared_params = path_item.get("parameters", [])
            for method in _HTTP_METHODS:
                op_node = path_item.get(method)
                if not isinstance(op_node, dict) or "operationId" not in op_node:
                    continue
                operations.append(
                    _build_operation(version, path_key, path_rel, method, op_node,
                                     shared_params, resolver)
                )
    return SpecIndex(operations, source.pin.spec_sha)


def _build_operation(version, path_key, path_rel, method, op, shared_params, resolver) -> Operation:
    full_path = f"/{version}{path_key}"
    params = _extract_params(list(shared_params) + list(op.get("parameters", [])), path_rel, resolver)
    body_required, body_fields, body_resolved = _extract_body(op.get("requestBody"), path_rel, resolver)
    return Operation(
        operation_id=op["operationId"],
        method=method.upper(),
        path=full_path,
        api_version=version,
        file=path_rel,
        summary=op.get("summary"),
        description=_first_line(op.get("description")),
        parameters=tuple(params),
        body_required=tuple(sorted(body_required)),
        body_fields=tuple(sorted(body_fields)),
        body_resolved=body_resolved,
        scopes_any_of=_extract_scopes(op.get("security")),
        user_levels=tuple(op.get("x-sailpoint-userLevels", []) or ()),
    )


def _extract_scopes(security) -> tuple[tuple[str, ...], ...]:
    """OpenAPI `security` is a list of requirement objects (OR between them); each maps scheme ->
    scope list (AND within). Union the scopes inside each object into one AND-group."""
    groups: list[tuple[str, ...]] = []
    for req in security or []:
        if not isinstance(req, dict):
            continue
        scopes = sorted({s for scope_list in req.values() for s in (scope_list or [])})
        if scopes:
            groups.append(tuple(scopes))
    # de-dup identical groups (userAuth + applicationAuth often carry the same scopes)
    seen, out = set(), []
    for g in groups:
        if g not in seen:
            seen.add(g)
            out.append(g)
    return tuple(out)


def _extract_params(raw_params, base_rel, resolver) -> list[Parameter]:
    out = []
    for entry in raw_params:
        node, resolved = entry, True
        if isinstance(entry, dict) and "$ref" in entry:
            target = resolver.target_rel(entry["$ref"], base_rel)
            node = resolver.resolve(entry["$ref"], base_rel)
            base_for_type = target
            if node is None:
                out.append(Parameter(name=_ref_leaf(entry["$ref"]), location="unknown",
                                     required=False, resolved=False))
                continue
        else:
            base_for_type = base_rel
        if not isinstance(node, dict) or "name" not in node:
            continue
        schema = node.get("schema") or {}
        if isinstance(schema, dict) and "$ref" in schema:
            resolved_schema = resolver.resolve(schema["$ref"], base_for_type)
            schema = resolved_schema if isinstance(resolved_schema, dict) else {}
        out.append(Parameter(
            name=node["name"],
            location=node.get("in", "unknown"),
            required=bool(node.get("required", False)),
            type=schema.get("type") if isinstance(schema, dict) else None,
            description=_first_line(node.get("description")),
            resolved=resolved,
        ))
    return out


def _extract_body(request_body, base_rel, resolver) -> tuple[set[str], set[str], bool]:
    """Return (required field names, all top-level field names, resolved)."""
    if not isinstance(request_body, dict):
        return set(), set(), True
    node = request_body
    if "$ref" in node:
        target = resolver.target_rel(node["$ref"], base_rel)
        node = resolver.resolve(node["$ref"], base_rel)
        base_rel = target
        if not isinstance(node, dict):
            return set(), set(), False
    content = node.get("content") or {}
    media = content.get("application/json") or next(iter(content.values()), {}) if content else {}
    schema = media.get("schema") if isinstance(media, dict) else None
    if schema is None:
        return set(), set(), True          # no body schema => nothing to send
    return _collect_body(schema, base_rel, resolver)


def _collect_body(schema, base_rel, resolver, depth: int = 0) -> tuple[set[str], set[str], bool]:
    """Merge `required` and `properties` keys across `$ref` and `allOf`, fail-soft."""
    if depth > 8 or not isinstance(schema, dict):
        return set(), set(), True
    if "$ref" in schema and len(schema) == 1:
        target = resolver.target_rel(schema["$ref"], base_rel)
        node = resolver.resolve(schema["$ref"], base_rel)
        if not isinstance(node, dict):
            return set(), set(), False
        return _collect_body(node, target, resolver, depth + 1)
    required = set(schema.get("required", []) or [])
    fields = set((schema.get("properties") or {}).keys())
    resolved = True
    for member in schema.get("allOf", []) or []:
        r, f, ok = _collect_body(member, base_rel, resolver, depth + 1)
        required |= r
        fields |= f
        resolved = resolved and ok
    return required, fields, resolved


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _safe_yaml(text):
    try:
        return yaml.safe_load(text) if text is not None else None
    except yaml.YAMLError:
        return None


def _first_line(text):
    if not text:
        return None
    return str(text).strip().splitlines()[0].strip() or None


def _ref_leaf(ref: str) -> str:
    return ref.split("/")[-1].split("#")[-1].replace(".yaml", "")


def _tokenize(text: str) -> list[str]:
    out, cur = [], []
    for ch in (text or "").lower():
        if ch.isalnum():
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out
