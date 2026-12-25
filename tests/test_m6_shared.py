"""M6 extra: shared_list_bug mutable default argument test."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

REWIND = [sys.executable, "-m", "rewind"]
SHARED = "examples/shared_list_bug.py"


def test_why_explains_mutable_default_arg(tmp_path):
    trace_file = tmp_path / "trace.json"
    res = subprocess.run(REWIND + ["record", SHARED, "-o", str(trace_file)],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    why = subprocess.run(REWIND + ["why", str(trace_file), "second"],
                         capture_output=True, text=True)
    assert why.returncode == 0, why.stderr
    text = why.stdout
    # why must reach the assignment line and the function definition.
    assert "add_to_cart(\"banana\")" in text, text
    assert "items=[]" in text, text


def test_shared_list_leaks_across_calls(tmp_path):
    trace_file = tmp_path / "trace.json"
    res = subprocess.run(REWIND + ["record", SHARED, "-o", str(trace_file)],
                         capture_output=True, text=True)
    assert res.returncode == 0
    trace = json.loads(trace_file.read_text())
    assert trace["error"] is None
    # first and second both end up as ['apple', 'banana'] due to shared default.
    # second changes at step 12 (line 17).
    step = trace["steps"][12]
    changes = step.get("changes", {})
    assert "second" in changes
    assert changes["second"]["new"] == {"type": "list", "items": ["apple", "banana"]}
