"""Build an offline HTML replay page from a trace.

The page is a single HTML file with inlined JS and CSS: highlighted source with
the current line highlighted, a variables panel showing every variable in scope
(with changed values marked old -> new), a call stack with arguments, a why
panel, output, and a timeline slider. Arrow keys step; clicking a variable
jumps to its last change; clicking "why?" shows a variable's cause tree.
Trace data is escaped so a string containing </script> cannot break the page.
Dark theme, usable on narrow screens.
"""

from __future__ import annotations

import ast
import json
import os
from typing import Any, Dict, List

_HERE = os.path.dirname(__file__)


def _read_names_python(text: str) -> List[str]:
    """Return names read (Load context) on a source line using Python's ast."""
    names: List[str] = []
    text = text.strip()
    if not text or text.startswith("#"):
        return names
    try:
        tree = ast.parse(text, mode="exec")
    except SyntaxError:
        try:
            tree = ast.parse(text, mode="eval").body
        except SyntaxError:
            return names
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.append(node.id)
    return names


def build(trace: Dict[str, Any], out_path: str) -> None:
    """Write the replay page to *out_path*."""
    viewer_js = _read("viewer.js")
    viewer_css = _read("viewer.css")

    # Attach read-names per step for the JS-side why engine.
    source = trace.get("source", [])
    for step in trace.get("steps", []):
        line = step.get("line")
        if step.get("event") == "line" and line and 1 <= line <= len(source):
            step["reads"] = _read_names_python(source[line - 1])
        else:
            step["reads"] = []

    data = _escape_json(trace)

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rewind replay</title>
<style>{viewer_css}</style>
</head>
<body>
<div id="root">
  <div class="bar">
    <h1>Rewind</h1>
    <div class="controls">
      <button id="btnFirst" title="First step">&#9668;&#9668;</button>
      <button id="btnPrev" title="Previous step">&#9664;</button>
      <button id="btnPlay" title="Play / Pause">&#9658;</button>
      <button id="btnNext" title="Next step">&#9654;</button>
      <button id="btnLast" title="Last step">&#9658;&#9658;</button>
    </div>
    <div class="status">step <span id="stepNo">0</span> / <span id="stepCount">0</span></div>
  </div>
  <div class="main">
    <div class="panel source">
      <div class="panel-head">Source</div>
      <pre class="code" id="code"></pre>
      <div class="hint" id="lineHint"></div>
    </div>
    <div class="sidebar">
      <div class="panel vars">
        <div class="panel-head">Variables</div>
        <div class="varlist" id="vars"></div>
      </div>
      <div class="panel stack">
        <div class="panel-head">Call stack</div>
        <div class="stacklist" id="stack"></div>
      </div>
      <div class="panel why">
        <div class="panel-head">Why</div>
        <div class="whylist" id="why"></div>
      </div>
    </div>
  </div>
  <div class="panel output">
    <div class="panel-head">Output</div>
    <pre class="out" id="output"></pre>
  </div>
  <div class="slider-wrap">
    <input type="range" min="0" max="0" value="0" id="slider">
  </div>
  <div class="footer">Arrow keys step &nbsp;|&nbsp; click a variable to jump to its last change &nbsp;|&nbsp; click "why?" to explain a variable</div>
</div>
<script id="trace-data" type="application/json">{data}</script>
<script>{viewer_js}</script>
</body>
</html>"""
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(page)


def _read(name: str) -> str:
    path = os.path.join(_HERE, name)
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _escape_json(value: Any) -> str:
    """JSON-dump *value* with every ``<`` escaped so ``</script>`` can't break out."""
    text = json.dumps(value)
    text = text.replace("</script>", "<\\/script>")
    text = text.replace("<", "\\u003c")
    text = text.replace(">", "\\u003e")
    text = text.replace("&", "\\u0026")
    text = text.replace("'", "\\u0027")
    return text
