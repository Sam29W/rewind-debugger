/* Rewind "Analyze your code" Web Worker.
 *
 * Loads Pyodide (pinned CDN version), bundles the existing recorder/why
 * modules, runs user Python code entirely in the browser, and returns:
 *   - phase 1: a trace summary (crash info, variables, steps)
 *   - phase 2: a cause tree ("why") for a variable at a given step
 *
 * The trace is stored in the Pyodide namespace between calls.
 * No backend. The only external resource is Pyodide from its CDN.
 */

const PYODIDE_URL =
  "https://cdn.jsdelivr.net/pyodide/v0.27.0/full/pyodide.mjs";

let pyodideReady = false;
let pyodide = null;
let workerTimeout = null;

// Stop the worker after 10 seconds so infinite loops cannot freeze the page.
const MAX_MS = 10_000;

// Python helper: record user code, store trace, return summary.
const RUN_ANALYZE_SRC = `
import json, tempfile, os, sys
from recorder import Recorder
from why import explain, variable_history
from serialize import encode

# Stored between calls so phase 2 can re-analyze without re-running code.
STORED_TRACE = None
STORED_CODE = None


def _encode_value(v):
    return encode(v)


def _values_differ(actual, expected_str):
    """Compare an encoded trace value with a user-entered expected string."""
    try:
        expected = eval(expected_str, {"__builtins__": {}})
    except Exception:
        return str(actual) != expected_str
    return encode(actual) != encode(expected)


def run_record(code):
    """Phase 1: record *code* and return a summary dict."""
    global STORED_TRACE, STORED_CODE
    STORED_CODE = code

    fd, path = tempfile.mkstemp(suffix=".py", dir="/tmp", text=True)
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

    STORED_TRACE = trace

    steps = trace.get("steps", [])
    # Collect all variable names that ever changed (for the picker).
    changed_vars = []
    seen = set()
    for s in steps:
        for name in (s.get("changes") or {}):
            if name not in seen:
                seen.add(name)
                changed_vars.append(name)

    summary = {
        "error": bool(trace.get("error")),
        "truncated": bool(trace.get("truncated", False)),
        "steps": len(steps),
        "changed_vars": changed_vars,
        "source": trace.get("source", []),
    }
    if trace.get("error"):
        summary["error_type"] = trace["error"]["type"]
        summary["error_message"] = trace["error"]["message"]
        summary["error_line"] = steps[-1]["line"] if steps else None
        summary["last_step"] = steps[-1] if steps else None
    return summary


def run_analyze(variable, expected_value):
    """Phase 2: analyze *variable* against *expected_value* using stored trace."""
    trace = STORED_TRACE
    if not trace:
        return {"error": "No trace stored. Run code first."}

    steps = trace.get("steps", [])
    result = {
        "trace": trace,
        "error": trace.get("error"),
        "truncated": bool(trace.get("truncated", False)),
        "variable": variable,
        "expected_value": expected_value,
    }

    if trace.get("error"):
        # Crashed: report error line and cause tree for values on it.
        result["error_line"] = steps[-1]["line"] if steps else None
        result["error_type"] = trace["error"]["type"]
        result["error_message"] = trace["error"]["message"]
        if variable:
            result["why"] = explain(trace, variable)
        return result

    # No crash: find first step where *variable* differs from *expected_value*.
    if variable:
        hist = variable_history(trace, variable)
        first_diff = None
        for h in hist:
            actual = h.get("new")
            if _values_differ(actual, expected_value):
                first_diff = h
                break
        result["first_diff"] = first_diff
        if first_diff:
            result["why"] = explain(trace, variable, step=first_diff["step"])
        else:
            result["why"] = (
                f"{variable!r} never differs from the expected value "
                f"in any recorded step."
            )
    return result
`;

self.onmessage = async (e) => {
  const {type, payload} = e.data;

  if (type === "init") {
    // One-time: load Pyodide and the bundled modules.
    try {
      clearTimeout(workerTimeout);
      workerTimeout = setTimeout(() => {
        self.postMessage({type: "timeout"});
      }, MAX_MS);
      const {loadPyodide} = await import(PYODIDE_URL);
      pyodide = await loadPyodide();
      // Read the bundled module from the same origin as this worker.
      const bundledUrl = new URL("rewind_bundled.py", self.location).href;
      const resp = await fetch(bundledUrl);
      const bundledSrc = await resp.text();
      await pyodide.runPythonAsync(bundledSrc);
      // Define the run_record / run_analyze helpers in the Pyodide namespace.
      await pyodide.runPythonAsync(RUN_ANALYZE_SRC);
      pyodideReady = true;
      clearTimeout(workerTimeout);
      workerTimeout = null;
      self.postMessage({type: "ready"});
    } catch (err) {
      clearTimeout(workerTimeout);
      workerTimeout = null;
      self.postMessage({
        type: "initError",
        error: String(err && err.message ? err.message : err),
      });
    }
    return;
  }

  if (type === "run") {
    if (!pyodideReady) {
      self.postMessage({type: "error", error: "Pyodide not ready"});
      return;
    }
    clearTimeout(workerTimeout);
    workerTimeout = setTimeout(() => {
      self.postMessage({type: "timeout"});
    }, MAX_MS);

    const {code} = payload;
    try {
      const result = await pyodide.runPythonAsync(
        `run_record(${JSON.stringify(code)})`
      );
      clearTimeout(workerTimeout);
      workerTimeout = null;
      self.postMessage({type: "result", result});
    } catch (err) {
      clearTimeout(workerTimeout);
      workerTimeout = null;
      self.postMessage({
        type: "pyodideError",
        error: String(err && err.message ? err.message : err),
      });
    }
    return;
  }

  if (type === "analyze") {
    if (!pyodideReady) {
      self.postMessage({type: "error", error: "Pyodide not ready"});
      return;
    }
    clearTimeout(workerTimeout);
    workerTimeout = setTimeout(() => {
      self.postMessage({type: "timeout"});
    }, MAX_MS);

    const {variable, expectedValue} = payload;
    try {
      const result = await pyodide.runPythonAsync(
        `run_analyze(${JSON.stringify(variable || "")}, ${JSON.stringify(expectedValue || "")})`
      );
      clearTimeout(workerTimeout);
      workerTimeout = null;
      self.postMessage({type: "analyzeResult", result});
    } catch (err) {
      clearTimeout(workerTimeout);
      workerTimeout = null;
      self.postMessage({
        type: "pyodideError",
        error: String(err && err.message ? err.message : err),
      });
    }
    return;
  }

  if (type === "terminate") {
    clearTimeout(workerTimeout);
    workerTimeout = null;
    self.close();
    return;
  }
};
