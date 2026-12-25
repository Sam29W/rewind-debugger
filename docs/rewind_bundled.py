"""
Bundled Rewind modules for Pyodide.
Generated from rewind/serialize.py, rewind/trace.py, rewind/recorder.py,
rewind/why.py. Relative imports resolved for single-file execution.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Set

MAX_DEPTH = 3
MAX_ITEMS = 50
MAX_STR = 200


def encode(value: Any, depth: int = 0, seen: Set[int] | None = None) -> Any:
    """Encode *value* into a JSON-safe representation.

    Returns a dict like {"type": "...", "value": ...} for containers so the
    consumer can tell encoded structure from plain scalars.
    """
    if seen is None:
        seen = set()

    # Scalars pass straight through.
    if value is None or isinstance(value, (bool, int, float, str)):
        return _scalar(value)

    # Functions, modules, classes, instances: never call user __repr__.
    if isinstance(value, type):
        return {"type": "class", "name": value.__name__}
    if callable(value):
        return {"type": "function", "name": getattr(value, "__name__", type(value).__name__)}
    return _object(value, depth, seen)


def _scalar(value: Any) -> Any:
    if isinstance(value, str):
        return value if len(value) <= MAX_STR else value[:MAX_STR] + "..."
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
    return value


def _object(value: Any, depth: int, seen: Set[int]) -> Any:
    marker = id(value)
    if marker in seen:
        return {"type": type(value).__name__, "name": "circular"}
    seen.add(marker)
    try:
        if depth >= MAX_DEPTH:
            return {"type": type(value).__name__, "name": "max_depth"}
        if isinstance(value, (list, tuple)):
            return _sequence(value, depth, seen)
        if isinstance(value, dict):
            return _mapping(value, depth, seen)
        if isinstance(value, set):
            return _set(value, depth, seen)
        return _generic_object(value, depth, seen)
    finally:
        seen.discard(marker)


def _sequence(value: Any, depth: int, seen: Set[int]) -> Any:
    kind = "list" if isinstance(value, list) else "tuple"
    items = [encode(v, depth + 1, seen) for v in value[:MAX_ITEMS]]
    truncated = len(value) > MAX_ITEMS
    result: Dict[str, Any] = {"type": kind, "items": items}
    if truncated:
        result["truncated"] = True
    return result


def _set(value: Any, depth: int, seen: Set[int]) -> Any:
    items = [encode(v, depth + 1, seen) for v in list(value)[:MAX_ITEMS]]
    truncated = len(value) > MAX_ITEMS
    result: Dict[str, Any] = {"type": "set", "items": items}
    if truncated:
        result["truncated"] = True
    return result


def _mapping(value: Any, depth: int, seen: Set[int]) -> Any:
    items: Dict[str, Any] = {}
    for key, val in list(value.items())[:MAX_ITEMS]:
        items[str(key)] = encode(val, depth + 1, seen)
    result: Dict[str, Any] = {"type": "dict", "items": items}
    if len(value) > MAX_ITEMS:
        result["truncated"] = True
    return result


def _generic_object(value: Any, depth: int, seen: Set[int]) -> Any:
    attrs: Dict[str, Any] = {}
    try:
        for name in dir(value):
            if name.startswith("__"):
                continue
            try:
                attr = getattr(value, name)
            except Exception:
                continue
            if callable(attr):
                continue
            attrs[name] = encode(attr, depth + 1, seen)
    except Exception:
        pass
    return {"type": type(value).__name__, "attrs": attrs}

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

import os
import runpy
import sys
from typing import Any, Dict, List, Optional

MAX_STEPS = 10_000


class Recorder:
    """Trace a script's execution with sys.settrace."""

    def __init__(self) -> None:
        self.steps: List[Dict[str, Any]] = []
        self.error: Optional[Dict[str, Any]] = None
        self.truncated = False
        self._step_count = 0
        # frame id -> {locals: snapshot, step_index: int}
        self._frames: Dict[int, Dict[str, Any]] = {}
        # id(frame object) -> frame id (only while frame is active)
        self._active: Dict[int, int] = {}
        self._next_frame_id = 1
        self._stdout_parts: List[str] = []
        self._target_file: Optional[str] = None

    # -- recording control -------------------------------------------------

    def record(self, script: str) -> Dict[str, Any]:
        """Run *script* as ``__main__`` and return the trace dict."""
        self._target_file = self._resolve(script)
        old_trace = sys.gettrace()
        old_out = sys.stdout
        sys.stdout = self  # capture writes via write()
        try:
            sys.settrace(self._trace)
            try:
                runpy.run_path(self._target_file, run_name="__main__")
            except BaseException as exc:  # noqa: BLE001 - capture any crash
                self.error = {
                    "type": type(exc).__name__,
                    "message": str(exc),
                }
            finally:
                sys.settrace(None)
        finally:
            sys.stdout = old_out
            sys.settrace(old_trace)
        return self.trace()

    def write(self, text: str) -> None:
        """Capture stdout writes so we can attribute them to steps."""
        self._stdout_parts.append(text)

    def _resolve(self, script: str) -> str:
        if script == "<string>" or not script:
            return "<string>"
        return os.path.abspath(script)

    # -- trace callback ----------------------------------------------------

    def _trace(self, frame: Any, event: str, arg: Any) -> Any:
        if self.truncated or self._step_count >= MAX_STEPS:
            return None
        if not self._matches_target(frame):
            return None

        oid = id(frame)

        # Seed argument changes for call steps so viewers can display arguments
        # as in-scope variables from the moment the frame begins.
        arg_changes: Dict[str, Any] = {}
        if event == "call":
            # Allocate a fresh frame id per call so two calls to the same
            # function get distinct ids (the interpreter reuses frame objects).
            fid = self._next_frame_id
            self._next_frame_id += 1
            self._active[oid] = fid
            

            arg_names = frame.f_code.co_varnames[:frame.f_code.co_argcount]
            for name in arg_names:
                if name in frame.f_locals:
                    try:
                        arg_changes[name] = {
                            "old": None,
                            "new": encode(frame.f_locals[name]),
                        }
                    except Exception:
                        arg_changes[name] = {
                            "old": None,
                            "new": {"type": type(frame.f_locals[name]).__name__},
                        }
        else:
            fid = self._active.get(oid)
            if fid is None:
                return None

        depth = self._depth(frame)

        step: Dict[str, Any] = {
            "i": self._step_count,
            "line": frame.f_lineno,
            "func": frame.f_code.co_name,
            "frame": fid,
            "depth": depth,
            "event": event,
            "changes": arg_changes if event == "call" else {},
            "stdout": "",
        }
        self._step_count += 1
        index = len(self.steps)
        self.steps.append(step)

        # Flush stdout captured so far into this step.
        captured = "".join(self._stdout_parts)
        self._stdout_parts = []
        self.steps[index]["stdout"] = captured

        # Attribute changes to the previous step of this frame. A change seen at
        # this event was caused by the previous line executed in this frame.
        # Skip when the previous step is a call: argument bindings were already
        # recorded on the call step, and the first line hasn't run yet so its
        # locals equal the call locals (diff would be empty anyway).
        prev = self._frames.get(fid)
        if prev is not None and prev["event"] != "call":
            changes = self._diff(prev["locals"], frame.f_locals)
            self.steps[prev["step_index"]]["changes"] = changes

        self._frames[fid] = {
            "locals": self._snapshot(frame.f_locals),
            "step_index": index,
            "event": event,
        }

        # Stop after MAX_STEPS total steps.
        if self._step_count >= MAX_STEPS:
            self.truncated = True
            return None
        return self._trace

    def _matches_target(self, frame: Any) -> bool:
        try:
            filename = frame.f_code.co_filename
        except Exception:
            return False
        if self._target_file and filename == self._target_file:
            return True
        return filename == "<string>"

    def _depth(self, frame: Any) -> int:
        d = 0
        cur = frame.f_back
        while cur is not None:
            if self._matches_target(cur):
                d += 1
            cur = cur.f_back
        return d

    def _snapshot(self, locals_map: Dict[str, Any]) -> Dict[str, Any]:
        

        out: Dict[str, Any] = {}
        for name, value in locals_map.items():
            try:
                out[name] = encode(value)
            except Exception:
                out[name] = {"type": type(value).__name__}
        return out

    def _diff(
        self, old: Dict[str, Any], new_locals: Dict[str, Any]
    ) -> Dict[str, Any]:
        

        changes: Dict[str, Any] = {}
        new_vals: Dict[str, Any] = {}
        for name, value in new_locals.items():
            try:
                new_vals[name] = encode(value)
            except Exception:
                new_vals[name] = {"type": type(value).__name__}
        for name, new_value in new_vals.items():
            if name not in old:
                changes[name] = {"old": None, "new": new_value}
            elif old[name] != new_value:
                changes[name] = {"old": old[name], "new": new_value}
        return changes

    # -- output ------------------------------------------------------------

    def trace(self) -> Dict[str, Any]:
        """Return the trace dict ready for serialization."""
        return {
            "version": 1,
            "script": self._target_file or "",
            "source": self._read_source(),
            "error": self.error,
            "truncated": self.truncated,
            "steps": self.steps,
        }

    def _read_source(self) -> List[str]:
        if not self._target_file:
            return []
        try:
            with open(self._target_file, "r", encoding="utf-8") as fh:
                return fh.read().splitlines()
        except OSError:
            return []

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
