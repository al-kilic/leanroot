#!/usr/bin/env python3
"""PreToolUse hook: cap Claude in Chrome screenshots at scale 0.5 (zoom is left alone for detail).

Set LEANROOT_MAX_SCALE (0.1 to 1.0) in the environment to override the default 0.5 cap.
"""
from __future__ import annotations

import copy
import json
import os
import sys


def _max_scale() -> float:
    try:
        val = float(os.environ.get("LEANROOT_MAX_SCALE", "0.5"))
        return min(max(val, 0.1), 1.0)
    except ValueError:
        return 0.5


def _fix_action(inp: dict, cap: float) -> bool:
    if inp.get("action") == "screenshot":
        s = inp.get("scale")
        if not isinstance(s, (int, float)) or isinstance(s, bool) or s > cap:
            inp["scale"] = cap
            return True
    return False


def transform_event(event: dict, cap: float | None = None) -> dict | None:
    if not isinstance(event, dict):
        return None
    limit = _max_scale() if cap is None else cap
    name = str(event.get("tool_name") or "")
    raw_inp = event.get("tool_input")
    if not isinstance(raw_inp, dict):
        return None

    inp = copy.deepcopy(raw_inp)
    changed = False
    if name.endswith("__computer"):
        changed = _fix_action(inp, limit)
    elif name.endswith("__browser_batch"):
        for act in inp.get("actions") or []:
            if (
                isinstance(act, dict)
                and str(act.get("name") or "").endswith("computer")
                and isinstance(act.get("input"), dict)
            ):
                changed = _fix_action(act["input"], limit) or changed

    if not changed:
        return None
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
