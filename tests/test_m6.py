"""M6: Showcase test - buggy_cart discount applied twice."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

REWIND = [sys.executable, "-m", "rewind"]
CART = "examples/buggy_cart.py"


def test_why_reaches_both_discount_lines(tmp_path):
    trace_file = tmp_path / "trace.json"
    res = subprocess.run(REWIND + ["record", CART, "-o", str(trace_file)],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    why = subprocess.run(REWIND + ["why", str(trace_file), "total"],
                         capture_output=True, text=True)
    assert why.returncode == 0, why.stderr
    text = why.stdout
    # Both discount applications must appear in the explanation tree.
    assert "apply_discount(subtotal)" in text, text
    assert "apply_discount(discounted)" in text, text


def test_cart_total_is_wrong_without_crashing(tmp_path):
    trace_file = tmp_path / "t.json"
    res = subprocess.run(REWIND + ["record", CART, "-o", str(trace_file)],
                         capture_output=True, text=True)
    assert res.returncode == 0
    trace = json.loads(trace_file.read_text())
    assert trace["error"] is None
