"""Bundle rewind modules into a single file for Pyodide.

Reads rewind/serialize.py, rewind/trace.py, rewind/recorder.py, rewind/why.py
and resolves relative imports so they can be exec()'d as one module in Pyodide.
"""

from __future__ import annotations

import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REWIND = os.path.join(HERE, "..", "rewind")


def read(name: str) -> str:
    with open(os.path.join(REWIND, name), "r", encoding="utf-8") as fh:
        return fh.read()


def strip_module_header(text: str) -> str:
    """Remove a leading docstring and any ``from __future__`` line."""
    lines = text.splitlines()
    out = []
    i = 0
    # Skip a leading docstring (triple-quoted).
    if lines and (lines[0].strip().startswith('"""') or lines[0].strip().startswith("'''")):
        quote = '"""' if lines[0].startswith('"""') else "'''"
        i = 1
        while i < len(lines) and quote not in lines[i]:
            i += 1
        i += 1  # skip the closing line
    # Skip blank lines and any ``from __future__`` lines.
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped == "" or stripped.startswith("from __future__ import"):
            i += 1
        else:
            break
    return "\n".join(lines[i:])


def main() -> None:
    serialize = strip_module_header(read("serialize.py"))
    trace = strip_module_header(read("trace.py"))
    recorder = strip_module_header(read("recorder.py")).replace(
        "from .serialize import encode", ""
    ).replace(
        "from serialize import encode", ""
    )
    why = strip_module_header(read("why.py"))

    bundled = f'''"""
Bundled Rewind modules for Pyodide.
Generated from rewind/serialize.py, rewind/trace.py, rewind/recorder.py,
rewind/why.py. Relative imports resolved for single-file execution.
"""
from __future__ import annotations

{serialize}

{trace}

{recorder}

{why}
'''

    out_path = os.path.join(HERE, "rewind_bundled.py")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(bundled)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
