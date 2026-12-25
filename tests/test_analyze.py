"""Analyze page tests — Python logic used by the Pyodide worker."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from rewind.recorder import Recorder
from rewind.why import explain
from rewind.trace import variable_history
from rewind.serialize import encode


def run_record(code):
    tmpdir = os.path.join(os.path.dirname(__file__), "_tmp_analyze")
    os.makedirs(tmpdir, exist_ok=True)
    fd, path = tempfile.mkstemp(suffix=".py", dir=tmpdir, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(code)
        rec = Recorder()
        trace = rec.record(path)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    return trace


def test_analyze_crash_reports_error_line():
    code = "x = 1\n1/0\n"
    trace = run_record(code)
    assert trace["error"] is not None
    assert trace["error"]["type"] == "ZeroDivisionError"
    steps = trace["steps"]
    assert steps[-1]["line"] is not None


def test_analyze_wrong_value_finds_first_diff():
    code = (
        "def cart_total(items):\n"
        "    subtotal = 0\n"
        "    for price in items:\n"
        "        subtotal += price\n"
        "    return subtotal * 2\n"
        "\n"
        "total = cart_total([100, 50, 25])\n"
        "print(total)\n"
    )
    trace = run_record(code)
    assert trace["error"] is None
    hist = variable_history(trace, "total")
    last = hist[-1]
    assert last["new"] == 350, f"expected 350, got {last['new']}"
    # The first step where it differs from expected 175 is the last step.
    why = explain(trace, "total", step=last["step"])
    assert "cart_total" in why


def test_analyze_matching_value_no_diff():
    code = "total = 42\nprint(total)\n"
    trace = run_record(code)
    assert trace["error"] is None
    hist = variable_history(trace, "total")
    assert hist[0]["new"] == 42


def test_bundled_module_imports():
    """The bundled rewind module used by Pyodide must contain all symbols."""
    bundled_path = os.path.join(os.path.dirname(__file__), "..", "docs", "rewind_bundled.py")
    assert os.path.exists(bundled_path), "docs/rewind_bundled.py must exist"
    ns = {}
    with open(bundled_path, "r", encoding="utf-8") as fh:
        exec(fh.read(), ns)
    assert "Recorder" in ns
    assert "explain" in ns
    assert "variable_history" in ns
    assert "encode" in ns
    # Recorder must actually work.
    rec = ns["Recorder"]()
    code = "x = 1\ny = x + 1\n"
    tmpdir = os.path.join(os.path.dirname(__file__), "_tmp_analyze")
    os.makedirs(tmpdir, exist_ok=True)
    fd, path = tempfile.mkstemp(suffix=".py", dir=tmpdir, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(code)
        trace = rec.record(path)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    assert trace["version"] == 1
    assert len(trace["steps"]) > 0
    shutil.rmtree(tmpdir, ignore_errors=True)
