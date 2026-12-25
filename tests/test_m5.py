"""M5: HTML replay page tests."""
from __future__ import annotations

import json

from rewind.html import build


def test_html_contains_escaped_trace(tmp_path):
    trace = {
        "version": 1,
        "script": "s.py",
        "source": ["x = '</script>'\n", "print(x)\n"],
        "error": None,
        "truncated": False,
        "steps": [
            {"i": 0, "line": 1, "func": "<module>", "frame": 1, "depth": 0,
             "event": "line", "changes": {}, "stdout": ""},
            {"i": 1, "line": 2, "func": "<module>", "frame": 1, "depth": 0,
             "event": "line", "changes": {"x": {"old": None, "new": "</script>"}},
             "stdout": ""},
        ],
    }
    out = tmp_path / "replay.html"
    build(trace, str(out))
    content = out.read_text()
    # Extract the JSON payload inside the trace-data script block.
    tag_start = content.index('<script id="trace-data"')
    gt = content.index(">", tag_start)
    end = content.index("</script>", gt)
    payload = content[gt + 1:end]
    # The trace payload must not contain a literal </script> or a raw "<"
    # (all are escaped to \u003c), so a malicious string cannot break out.
    assert "</script>" not in payload
    assert "<" not in payload
    # The malicious string is present but escaped.
    assert "\\u003c\\/script\\u003e" in payload
    assert "id=\"code\"" in content


def test_html_includes_source_and_slider(tmp_path):
    trace = {
        "version": 1,
        "script": "s.py",
        "source": ["x = 1\n"],
        "error": None,
        "truncated": False,
        "steps": [
            {"i": 0, "line": 1, "func": "<module>", "frame": 1, "depth": 0,
             "event": "line", "changes": {}, "stdout": ""},
        ],
    }
    out = tmp_path / "replay.html"
    build(trace, str(out))
    content = out.read_text()
    assert "x = 1" in content
    assert 'type="range"' in content
    assert "id=\"code\"" in content
    assert "id=\"vars\"" in content
    assert "id=\"output\"" in content
