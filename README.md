# Rewind

A time-travel debugger for Python. Record a script's execution, then travel
backwards through it and ask *why* a variable has its value.

Standard library only (plus `pytest` for tests). Python 3.10+.

## Install

```sh
git clone https://github.com/Sam29W/rewind-debugger.git
cd rewind-debugger
python -m venv .venv
.venv/Scripts\pip install pytest   # Windows: .venv\Scripts\pip install pytest
```

## Demo (3 commands)

```sh
python -m rewind record examples/buggy_cart.py -o out/trace.json
python -m rewind history out/trace.json total
python -m rewind why out/trace.json total
python -m rewind html out/trace.json -o out/replay.html
```

Open `out/replay.html` in any browser for an offline replay page.

## How it works

- **`record`** runs your script with `sys.settrace`, capturing one step per
  line/call/return/exception event plus stdout. Each step records the line,
  function, a unique frame id, call depth, event kind, stdout, and variable
  changes.
- **Attribution**: `sys.settrace` fires a "line" event *before* the line runs,
  so a change seen at one event was caused by the previous line in that frame.
  Changes are attributed to that causing line — including on the final `return`
  event.
- **`history`** prints every step that changed a variable, with old and new
  values.
- **`why`** finds the last change to a variable, uses `ast` to find the names
  that line reads, and recursively explains each from its latest earlier change
  (up to depth 6), following function arguments back to the caller and return
  values back to the callee. It prints an indented tree and says `unknown`
  when a cause can't be determined — it never guesses.
- **`html`** builds one offline HTML file (JS + CSS inlined, no external
  resources) with highlighted source, a variables panel, call depth, output,
  and a timeline slider. Arrow keys step; clicking a variable jumps to its last
  change. Trace data is HTML-escaped so `</script>` can't break the page.

## Limitations

- Threads and `async` are not traced.
- C extensions are not visible to `sys.settrace`.
- Large programs can produce very large traces; recording stops at 10,000 steps
  and marks the trace truncated.
- Values are serialized safely: depth capped at 3, collections at 50 items,
  strings at 200 characters; user-defined `__repr__` is never called.

## Commands

```
python -m rewind record SCRIPT -o TRACE
python -m rewind history TRACE NAME
python -m rewind why TRACE NAME [--step N]
python -m rewind html TRACE -o REPLAY.html
```
