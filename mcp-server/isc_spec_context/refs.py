"""A light, local, fail-soft `$ref` resolver (ADR-0007).

SailPoint's modular path files keep the high-value facts inline on each operation — method, path (via
the root), `operationId`, `security` (scopes), `x-sailpoint-userLevels`. Those need **no** deref and
are extracted robustly. Only two things require following a `$ref` into a sibling file: a `$ref`'d
**parameter** and a **requestBody schema** (for its `required:` field list).

This resolver handles exactly what those need — relative file refs (`../schemas/X.yaml`) with an
optional JSON-pointer fragment (`file#/components/foo`) — resolved against the referencing file's
directory within the vendored tree. It is **cycle-guarded, depth-capped, and fail-soft**: anything it
cannot resolve returns `None`, and the caller emits the field with `resolved: False` rather than
crashing. Best-effort `allOf` merging of `required` lists is done by the caller.
"""
from __future__ import annotations

import posixpath

import yaml

MAX_DEPTH = 8


class RefResolver:
    def __init__(self, source):
        self._source = source
        self._cache: dict[str, object] = {}

    @staticmethod
    def target_rel(ref: str, base_rel: str) -> str:
        """The repo-relative path a file-ref points at, resolved against `base_rel`'s directory."""
        file_part = ref.partition("#")[0]
        if not file_part:
            return base_rel
        return posixpath.normpath(posixpath.join(posixpath.dirname(base_rel), file_part))

    def _load(self, rel: str):
        if rel not in self._cache:
            text = self._source.read_text(rel)
            try:
                self._cache[rel] = yaml.safe_load(text) if text is not None else None
            except yaml.YAMLError:
                self._cache[rel] = None
        return self._cache[rel]

    def resolve(self, ref: str, base_rel: str, _depth: int = 0, _seen: frozenset | None = None):
        """Resolve a `$ref` string relative to `base_rel`. Returns the target node or None.

        `base_rel` is the repo-relative path of the file the ref appears in (so `../schemas/X.yaml`
        resolves correctly). Fail-soft on every error path.
        """
        if _depth > MAX_DEPTH or not ref or ref.startswith("http"):
            return None
        seen = _seen or frozenset()
        file_part, _, pointer = ref.partition("#")
        target_rel = (
            posixpath.normpath(posixpath.join(posixpath.dirname(base_rel), file_part))
            if file_part else base_rel
        )
        key = f"{target_rel}#{pointer}"
        if key in seen:
            return None
        doc = self._load(target_rel)
        if doc is None:
            return None
        node = _walk_pointer(doc, pointer) if pointer else doc
        if isinstance(node, dict) and "$ref" in node and len(node) == 1:
            return self.resolve(node["$ref"], target_rel, _depth + 1, seen | {key})
        return node


def _walk_pointer(doc, pointer: str):
    """Follow an RFC-6901 JSON pointer (`/a/b/0`) into a parsed document; None if it dead-ends."""
    node = doc
    for raw in pointer.split("/"):
        if raw == "":
            continue
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and token.isdigit() and int(token) < len(node):
            node = node[int(token)]
        else:
            return None
    return node
