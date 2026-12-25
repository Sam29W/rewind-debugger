"""Execution recorder using sys.settrace.

Records a Python script's execution step by step. Each step holds the line,
function, frame id, depth, event kind, stdout emitted during that step, and the
variable changes observed at that step.

sys.settrace fires a "line" event BEFORE the line runs, so a variable change seen
at one event was caused by the previous line executed in that same frame. We keep,
per frame id, the previous event's locals and back-fill the previous step's changes
when the next event for that frame arrives (diff of current vs previous locals).
"""

from __future__ import annotations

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
            from .serialize import encode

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
        from .serialize import encode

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
        from .serialize import encode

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
