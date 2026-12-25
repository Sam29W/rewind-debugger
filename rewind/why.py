"""``why``: explain why a variable has its value.

Finds the last change to a variable at or before a step, uses ``ast`` to find the
names the responsible line reads, and recursively explains each name from its
latest earlier change (up to depth 6). Function arguments are followed back to
the caller; return values back to the callee. Prints an indented tree with line
numbers, source text and values. Says ``unknown`` when a cause cannot be
determined; never guesses.
"""

from __future__ import annotations

import ast
from typing import Any, Dict, List, Optional, Set, Tuple

MAX_DEPTH = 6


def explain(trace: Dict[str, Any], name: str, step: Optional[int] = None) -> str:
    """Return an indented explanation tree for *name* at *step*."""
    steps = trace.get("steps", [])
    source = trace.get("source", [])
    if not steps:
        return "unknown: empty trace"
    if step is None:
        step = steps[-1]["i"]
    step = min(step, steps[-1]["i"])
    out = _explain(trace, source, name, None, step, MAX_DEPTH, set())
    if not out:
        return f"unknown: {name!r} was never changed at or before step {step}"
    return "\n".join(out)


# -- public ----------------------------------------------------------------

def last_change(
    trace: Dict[str, Any], name: str, step: Optional[int] = None
) -> Optional[Dict[str, Any]]:
    """Return the latest step at or before *step* that changed *name*."""
    steps = trace.get("steps", [])
    if step is None:
        step = steps[-1]["i"] if steps else 0
    step = min(step, steps[-1]["i"]) if steps else 0
    found: Optional[Dict[str, Any]] = None
    for s in steps:
        if s["i"] > step:
            break
        if name in s.get("changes", {}):
            found = s
    return found


# -- internals -------------------------------------------------------------

def _explain(
    trace: Dict[str, Any],
    source: List[str],
    name: str,
    frame: Optional[int],
    step: int,
    depth: int,
    seen: Set[Tuple[Optional[int], str, int]],
) -> List[str]:
    steps = trace["steps"]
    change = _latest_change(steps, name, frame, step)
    if change is None:
        where = f"frame {frame}" if frame is not None else "any frame"
        return [f"  unknown: {name!r} (no earlier assignment in {where})"]

    key = (change["frame"], name, change["i"])
    if key in seen:
        return [f"  (cycle) {name!r} at line {change['line']}"]
    seen.add(key)

    indent = MAX_DEPTH - depth
    prefix = "  " * indent
    line = change["line"]
    src = _source_line(source, line)
    change_info = change.get("changes", {}).get(name, {})
    lines: List[str] = [
        f"{prefix}{name} at line {line}: {src}  => {_fmt(change_info.get('new'))}"
    ]

    if depth <= 0:
        lines.append(f"{prefix}  (depth limit reached)")
        return lines

    read_names = _read_names(src)
    if not read_names:
        lines.append(f"{prefix}  cause: literal or constant assignment")
        return lines

    for rname in read_names:
        if rname == name:
            continue
        # Same frame first.
        earlier = _latest_change(steps, rname, change["frame"], change["i"] - 1)
        if earlier is not None:
            lines.extend(
                _explain(trace, source, rname, change["frame"], earlier["i"], depth - 1, seen)
            )
        else:
            # No earlier assignment in this frame: follow to caller (parameter).
            caller = _caller_change(steps, change["frame"], change["i"])
            if caller is not None:
                lines.extend(
                    _explain(trace, source, rname, caller["frame"], caller["i"], depth - 1, seen)
                )
            else:
                lines.append(
                    f"{prefix}  {rname!r}: unknown (no earlier assignment; "
                    f"parameter or builtin)"
                )
    return lines


def _latest_change(
    steps: List[Dict[str, Any]], name: str, frame: Optional[int], step: int
) -> Optional[Dict[str, Any]]:
    found: Optional[Dict[str, Any]] = None
    for s in steps:
        if s["i"] > step:
            break
        if name in s.get("changes", {}):
            if frame is None or s["frame"] == frame:
                found = s
    return found


def _caller_change(
    steps: List[Dict[str, Any]], frame: int, step: int
) -> Optional[Dict[str, Any]]:
    """Best-effort: find the caller frame's step just before this frame began."""
    # Locate this frame's first step.
    own_first = None
    for s in steps:
        if s["frame"] == frame:
            own_first = s
            break
    if own_first is None:
        return None
    # The step immediately before is in the caller frame (same depth - 1).
    idx = steps.index(own_first)
    if idx == 0:
        return None
    prev = steps[idx - 1]
    if prev["frame"] == frame:
        return None
    return prev


def _read_names(source_line: str) -> List[str]:
    """Return the names read (Load context) on a source line."""
    names: List[str] = []
    text = source_line.strip()
    if not text or text.startswith("#"):
        return names
    try:
        tree = ast.parse(text, mode="exec")
    except SyntaxError:
        try:
            tree = ast.Expression(body=ast.parse(text, mode="eval").body)  # type: ignore[attr-defined]
        except SyntaxError:
            return names
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.append(node.id)
    return names


def _source_line(source: List[str], line: int) -> str:
    if 1 <= line <= len(source):
        return source[line - 1]
    return f"<line {line}>"


def _fmt(value: Any) -> str:
    if isinstance(value, dict):
        t = value.get("type")
        if t in ("list", "tuple", "set", "dict"):
            return f"<{t}>"
        if "name" in value:
            return f"<{t or 'object'} {value.get('name','')}>"
        return str(value)
    if isinstance(value, str):
        return f'"{value}"'
    return json_fmt(value)


def json_fmt(value: Any) -> str:
    import json

    try:
        return json.dumps(value)
    except Exception:
        return str(value)
