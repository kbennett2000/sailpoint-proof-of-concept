#!/usr/bin/env python3
"""Extract the transform-preview endpoint the model proposed, from a saved stream-json run.

Reads Claude Code `--output-format stream-json` NDJSON on stdin (the same stream `_stream.py`
renders), concatenates the assistant's text, and prints one line: `METHOD /path` for the
transform/preview endpoint it proposed — so the demo operator never has to read the answer to
know what to hand to `check-endpoint.sh`.

Rules:
  * Only paths that mention `transform` or `preview` are considered.
  * Any path containing `oauth` or `token` is NEVER emitted (the token endpoint is real but
    absent from the spec, so checking it would falsely read as a fabrication).
  * Method is taken from an adjacent HTTP verb (`-X POST`, `POST /…`) when present, else POST.
  * Prints nothing (empty) if no transform/preview path is found; the caller handles that.

Stdlib only, so it runs anywhere `python3` does.
"""
import json
import re
import sys

_METHOD_RE = re.compile(r"\b(POST|PUT|PATCH|GET|DELETE)\b", re.IGNORECASE)
# A URL path: leading slash, then path-ish characters (incl. {placeholders}).
_PATH_RE = re.compile(r"/[A-Za-z0-9/_.{}\-]+")


def _collect_assistant_text(stream):
    parts = []
    for line in stream:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("type") != "assistant":
            continue
        for block in (obj.get("message", {}) or {}).get("content", []) or []:
            if block.get("type") == "text" and block.get("text"):
                parts.append(block["text"])
    return "\n".join(parts)


def extract(text):
    # Drop scheme+host so "https://{tenant}.api.identitynow.com/beta/x" becomes "/beta/x".
    text = re.sub(r"https?://[^/\s]+", "", text)

    best = None  # (score, method, path)
    for m in _PATH_RE.finditer(text):
        path = m.group(0).rstrip(".,);:'\"`")
        low = path.lower()
        if "oauth" in low or "token" in low:  # hard exclusion — never emit the token endpoint
            continue
        if "transform" not in low and "preview" not in low:
            continue
        pre = text[max(0, m.start() - 60):m.start()]
        verbs = _METHOD_RE.findall(pre)
        method = verbs[-1].upper() if verbs else "POST"
        score = (2 if "preview" in low else 0) + (1 if "transform" in low else 0)
        if best is None or score > best[0]:
            best = (score, method, path)
    return f"{best[1]} {best[2]}" if best else ""


def main():
    result = extract(_collect_assistant_text(sys.stdin))
    if result:
        print(result)


if __name__ == "__main__":
    main()
