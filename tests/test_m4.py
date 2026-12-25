"""M4: Why explanation tests."""
from __future__ import annotations

from rewind.why import explain, last_change


def base_trace():
    return {
        "version": 1,
        "script": "s.py",
        "source": [
            "def add(a, b):\n",
            "    c = a + b\n",
            "    return c\n",
            "total = add(2, 3)\n",
        ],
        "error": None,
        "truncated": False,
        "steps": [
            {"i": 0, "line": 1, "func": "<module>", "frame": 1, "depth": 0,
             "event": "line", "changes": {"add": {"old": None,
              "new": {"type": "function", "name": "add"}}}, "stdout": ""},
            {"i": 1, "line": 4, "func": "<module>", "frame": 1, "depth": 0,
             "event": "line", "changes": {"total": {"old": None, "new": 5}},
             "stdout": ""},
            {"i": 2, "line": 2, "func": "add", "frame": 2, "depth": 1,
             "event": "line", "changes": {"c": {"old": None, "new": 5}},
             "stdout": ""},
            {"i": 3, "line": 3, "func": "add", "frame": 2, "depth": 1,
             "event": "line", "changes": {}, "stdout": ""},
            {"i": 4, "line": 3, "func": "add", "frame": 2, "depth": 1,
             "event": "return", "changes": {}, "stdout": ""},
        ],
    }


def test_why_find_last_change():
    trace = base_trace()
    out = explain(trace, "total", step=1)
    assert "total at line 4" in out
    assert "total = add(2, 3)" in out


def test_why_unknown_when_never_assigned():
    trace = base_trace()
    out = explain(trace, "never", step=4)
    assert "unknown" in out


def test_last_change_helper():
    trace = base_trace()
    lc = last_change(trace, "total", step=1)
    assert lc is not None
    assert lc["i"] == 1
    assert last_change(trace, "total", step=0) is None


def test_why_recursive_read_names():
    trace = base_trace()
    out = explain(trace, "c", step=2)
    assert "c at line 2" in out
    # c = a + b reads a and b, which are parameters -> unknown
    assert "unknown" in out
