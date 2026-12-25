"""Trace loading and inspection.

Provides ``load_trace`` to read a trace file, ``state_at`` to reconstruct the
full variable state per frame after a given step, and ``variable_history`` to
list every change to a single variable.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List


def load_trace(path: str) -> Dict[str, Any]:
    """Load a trace JSON file from *path*."""
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def state_at(trace: Dict[str, Any], step_index: int) -> Dict[int, Dict[str, Any]]:
    """Reconstruct per-frame variable state after executing up to *step_index*.

    Changes are attributed to the line that caused them (see recorder), so
    accumulating ``steps[0..step_index]`` yields the state right after that
    step's line has run. Returns a mapping of frame id to variable -> value.
    """
    frames: Dict[int, Dict[str, Any]] = {}
    for step in trace.get("steps", []):
        if step["i"] > step_index:
            break
        fid = step["frame"]
        cur = frames.setdefault(fid, {})
        for name, change in step.get("changes", {}).items():
            if "new" in change:
                cur[name] = change["new"]
            else:
                cur.pop(name, None)
    return frames


def variable_history(trace: Dict[str, Any], name: str) -> List[Dict[str, Any]]:
    """Return every step where *name* changed, in step order."""
    history: List[Dict[str, Any]] = []
    for step in trace.get("steps", []):
        changes = step.get("changes", {})
        if name in changes:
            change = changes[name]
            history.append(
                {
                    "step": step["i"],
                    "line": step["line"],
                    "func": step["func"],
                    "frame": step["frame"],
                    "old": change.get("old"),
                    "new": change.get("new"),
                }
            )
    return history
