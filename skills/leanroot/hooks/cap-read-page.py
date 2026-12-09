#!/usr/bin/env python3
"""Optional PreToolUse hook: cap full-page accessibility tree reads (`read_page`) at depth 5.

Leaves targeted `ref_id` subtree reads and `filter: "interactive"` calls alone when depth is already small,
preventing accidental 50,000-token full-DOM accessibility dumps.
Set LEANROOT_MAX_TREE_DEPTH in the environment to override the default 5 depth cap.
"""
from __future__ import annotations

import copy
import json
import os
import sys


def _max_depth() -> int:
    try:
        return max(int(os.environ.get("LEANROOT_MAX_TREE_DEPTH", "5")), 1)
    except ValueError:
        return 5


def transform_event(event: dict, max_depth: int | None = None) -> dict | None:
    if not isinstance(event, dict):
        return None
    limit = _max_depth() if max_depth is None else max_depth
    name = str(event.get("tool_name") or "")
    raw_inp = event.get("tool_input")
    if not isinstance(raw_inp, dict):
        return None

    if not name.endswith("__read_page"):
        return None
    if raw_inp.get("ref_id"):
        return None

    depth = raw_inp.get("depth")
    if isinstance(depth, int) and not isinstance(depth, bool) and depth <= limit:
        return None

    inp = copy.deepcopy(raw_inp)
    inp["depth"] = limit
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": inp}}


def main() -> None:
    try:
        data = json.load(sys.stdin)
        out = transform_event(data)
        if out is not None:
            print(json.dumps(out))
    except Exception:
        pass


if __name__ == "__main__":
    main()
