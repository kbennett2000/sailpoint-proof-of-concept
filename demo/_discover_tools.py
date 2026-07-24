#!/usr/bin/env python3
"""Print the tool inventory this Claude Code CLI exposes, from its stream-json `init` event.

Reads a `claude -p --output-format stream-json --verbose` stream on stdin and, on the FIRST
`system/init` event, prints that event's `tools` array (one name per line) and exits 0 immediately.
Exiting closes the pipe, so the upstream `claude` probe dies on its next write (SIGPIPE) — we never
pay for a full turn, only the init handshake. This is the same event `_stream.py` renders as the ⚙
line, so the data is provably present in the stream the demo already consumes.

Emits nothing and exits 0 if the stream ends without an init event (caller treats empty as failure).
Stdlib only.
"""
import json
import sys


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("type") == "system" and obj.get("subtype") == "init":
            for name in obj.get("tools") or []:
                print(name)
            return


if __name__ == "__main__":
    main()
