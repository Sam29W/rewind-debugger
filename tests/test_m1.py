"""M1: Recorder tests."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

REWIND = [sys.executable, "-m", "rewind"]


def run_cli(*args):
    return subprocess.run(REWIND + list(args), capture_output=True, text=True)


def write_tmp(tmp_path, name, content):
    p = tmp_path / name
    p.write_text(content)
    return str(p)


def test_record_produces_valid_trace(tmp_path):
    script = write_tmp(
        tmp_path, "s.py", "x = 1\ny = x + 1\nprint(y)\n"
    )
    out = tmp_path / "trace.json"
    res = run_cli("record", script, "-o", str(out))
    assert res.returncode == 0, res.stderr
    trace = json.loads(out.read_text())
    assert trace["version"] == 1
    assert trace["script"] == script
    assert isinstance(trace["source"], list)
    assert trace["error"] is None
    assert trace["truncated"] is False
    assert len(trace["steps"]) > 0


def test_steps_have_required_fields(tmp_path):
    script = write_tmp(tmp_path, "s.py", "x = 1\n")
    out = tmp_path / "trace.json"
    run_cli("record", script, "-o", str(out))
    trace = json.loads(out.read_text())
    step = trace["steps"][0]
    for field in ("i", "line", "func", "frame", "depth", "event", "changes", "stdout"):
        assert field in step, field


def test_crashing_script_still_produces_trace(tmp_path):
    script = write_tmp(tmp_path, "s.py", "x = 1\n1/0\n")
    out = tmp_path / "trace.json"
    res = run_cli("record", script, "-o", str(out))
    assert res.returncode == 0, res.stderr
    trace = json.loads(out.read_text())
    assert trace["error"] is not None
    assert trace["error"]["type"] == "ZeroDivisionError"
    assert len(trace["steps"]) > 0


def test_tracing_only_target_file(tmp_path):
    script = write_tmp(tmp_path, "s.py", "x = 1\n")
    out = tmp_path / "trace.json"
    run_cli("record", script, "-o", str(out))
    trace = json.loads(out.read_text())
    # All steps should belong to the target script's frames.
    for step in trace["steps"]:
        assert step["func"] in ("<module>",)  # tiny script, no funcs


def test_unique_frame_ids_per_call(tmp_path):
    script = write_tmp(
        tmp_path, "s.py", "def f():\n    x = 1\nf()\nf()\n"
    )
    out = tmp_path / "trace.json"
    run_cli("record", script, "-o", str(out))
    trace = json.loads(out.read_text())
    frames = [s["frame"] for s in trace["steps"] if s["func"] == "f"]
    assert len(set(frames)) == 2, f"expected 2 distinct frame ids, got {frames}"


def test_depth_tracking(tmp_path):
    script = write_tmp(
        tmp_path, "s.py", "def a():\n    b()\ndef b():\n    x = 1\na()\n"
    )
    out = tmp_path / "trace.json"
    run_cli("record", script, "-o", str(out))
    trace = json.loads(out.read_text())
    depths = [s["depth"] for s in trace["steps"] if s["func"] in ("a", "b")]
    assert max(depths) >= 1
