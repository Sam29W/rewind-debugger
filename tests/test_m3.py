"""M3: History / state tests."""
from __future__ import annotations

import json

from rewind.trace import load_trace, state_at, variable_history


def make_trace():
    return {
        "version": 1,
        "script": "s.py",
        "source": ["x = 1\n", "x = x + 1\n", "y = x\n"],
        "error": None,
        "truncated": False,
        "steps": [
            {"i": 0, "line": 1, "func": "<module>", "frame": 1, "depth": 0,
             "event": "line", "changes": {"x": {"old": None, "new": 1}}, "stdout": ""},
            {"i": 1, "line": 2, "func": "<module>", "frame": 1, "depth": 0,
             "event": "line", "changes": {"x": {"old": 1, "new": 2}}, "stdout": ""},
            {"i": 2, "line": 3, "func": "<module>", "frame": 1, "depth": 0,
             "event": "line", "changes": {"y": {"old": None, "new": 2}}, "stdout": ""},
        ],
    }


def test_state_at_initial(tmp_path):
    trace = make_trace()
    frames = state_at(trace, 0)
    assert frames[1]["x"] == 1
    assert "y" not in frames[1]


def test_state_at_later(tmp_path):
    trace = make_trace()
    frames = state_at(trace, 1)
    assert frames[1]["x"] == 2


def test_state_at_final(tmp_path):
    trace = make_trace()
    frames = state_at(trace, 2)
    assert frames[1]["x"] == 2
    assert frames[1]["y"] == 2


def test_variable_history(tmp_path):
    trace = make_trace()
    hist = variable_history(trace, "x")
    assert len(hist) == 2
    assert hist[0] == {"step": 0, "line": 1, "func": "<module>", "frame": 1,
                       "old": None, "new": 1}
    assert hist[1] == {"step": 1, "line": 2, "func": "<module>", "frame": 1,
                       "old": 1, "new": 2}


def test_variable_history_unknown(tmp_path):
    trace = make_trace()
    assert variable_history(trace, "zzz") == []


def test_load_trace_roundtrip(tmp_path):
    trace = make_trace()
    p = tmp_path / "trace.json"
    p.write_text(json.dumps(trace))
    loaded = load_trace(str(p))
    assert loaded["version"] == 1
    assert len(loaded["steps"]) == 3


def test_history_state_across_frames():
    trace = {
        "version": 1,
        "script": "s.py",
        "source": [],
        "error": None,
        "truncated": False,
        "steps": [
            {"i": 0, "line": 1, "func": "f", "frame": 1, "depth": 1,
             "event": "line", "changes": {"a": {"old": None, "new": 1}}, "stdout": ""},
            {"i": 1, "line": 2, "func": "g", "frame": 2, "depth": 2,
             "event": "line", "changes": {"a": {"old": None, "new": 2}}, "stdout": ""},
        ],
    }
    frames = state_at(trace, 1)
    assert frames[1]["a"] == 1
    assert frames[2]["a"] == 2
