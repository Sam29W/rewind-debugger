/* Rewind "Analyze your code" app.
 *
 * UI glue over docs/analyze_worker.js (Pyodide worker). Two-phase flow:
 *   Phase 1: run user code → summary (crash info, changed variables, steps).
 *   Phase 2: if no crash, user picks a variable + enters expected value
 *            → first step where it differs + cause tree ("why").
 * If the code crashes, show the error line and the cause tree for values on it.
 * Nothing is sent to a server.
 */

(function () {
  const sourceInput = document.getElementById("sourceInput");
  const fileInput = document.getElementById("fileInput");
  const btnAnalyze = document.getElementById("btnAnalyze");
  const btnClear = document.getElementById("btnClear");
  const statusBadge = document.getElementById("statusBadge");
  const statusArea = document.getElementById("statusArea");
  const resultArea = document.getElementById("resultArea");

  let worker = null;
  let workerReady = false;
  let pendingRun = false;
  let traceSummary = null;

  // ---------- worker lifecycle ----------

  function initWorker() {
    if (worker) return;
    statusBadge.textContent = "loading Pyodide…";
    statusBadge.className = "badge";
    statusArea.textContent = "Loading Pyodide (this may take a few seconds)…";
    worker = new Worker("analyze_worker.js");
    worker.onmessage = (e) => handleWorkerMessage(e.data);
    worker.onerror = (ev) => {
      statusBadge.textContent = "error";
      statusArea.textContent = "Worker error: " + ev.message;
      pendingRun = false;
      btnAnalyze.disabled = false;
    };
  }

  function handleWorkerMessage(msg) {
    switch (msg.type) {
      case "ready":
        workerReady = true;
        statusBadge.textContent = "ready";
        statusBadge.className = "badge";
        statusArea.textContent = "Ready. Paste or upload a .py file and click Analyze.";
        btnAnalyze.disabled = false;
        break;
      case "initError":
        workerReady = false;
        statusBadge.textContent = "init failed";
        statusArea.innerHTML =
          '<div class="error-box">Failed to initialize Pyodide: ' +
          escapeHtml(String(msg.error)) +
          "</div>";
        btnAnalyze.disabled = true;
        break;
      case "timeout":
        pendingRun = false;
        btnAnalyze.disabled = false;
        statusBadge.textContent = "stopped";
        statusArea.innerHTML =
          '<div class="error-box">Stopped after 10 seconds — the code may be in an infinite loop.</div>';
        break;
      case "result":
        pendingRun = false;
        btnAnalyze.disabled = false;
        statusBadge.textContent = "done";
        traceSummary = msg.result;
        renderPhase1(msg.result);
        break;
      case "analyzeResult":
        pendingRun = false;
        btnAnalyze.disabled = false;
        statusBadge.textContent = "done";
        renderPhase2(msg.result);
        break;
      case "pyodideError":
        pendingRun = false;
        btnAnalyze.disabled = false;
        statusBadge.textContent = "error";
        statusArea.innerHTML =
          '<div class="error-box">Pyodide error: ' +
          escapeHtml(String(msg.error)) +
          "</div>";
        break;
      case "error":
        pendingRun = false;
        btnAnalyze.disabled = false;
        statusBadge.textContent = "error";
        statusArea.innerHTML =
          '<div class="error-box">' + escapeHtml(String(msg.error)) + "</div>";
        break;
    }
  }

  // ---------- input handling ----------

  fileInput.addEventListener("change", (ev) => {
    const f = ev.target.files[0];
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => {
      sourceInput.value = reader.result;
    };
    reader.readAsText(f);
  });

  btnClear.addEventListener("click", () => {
    sourceInput.value = "";
    resultArea.innerHTML = "";
    statusArea.textContent = "Cleared.";
    statusBadge.textContent = "idle";
    statusBadge.className = "badge";
    traceSummary = null;
  });

  btnAnalyze.addEventListener("click", () => {
    const code = sourceInput.value.trim();
    if (!code) {
      statusArea.textContent = "Please paste or upload some Python code.";
      return;
    }
    if (!workerReady || pendingRun) return;
    pendingRun = true;
    btnAnalyze.disabled = true;
    statusBadge.textContent = "running…";
    statusBadge.className = "badge";
    statusArea.textContent = "Running in Pyodide worker…";
    resultArea.innerHTML = "";
    traceSummary = null;
    worker.postMessage({type: "run", payload: {code: code}});
  });

  // ---------- rendering ----------

  function renderPhase1(summary) {
    resultArea.innerHTML = "";

    if (summary.error) {
      // Crash case.
      statusArea.innerHTML =
        '<div class="error-box">Script crashed: <b>' +
        escapeHtml(summary.error_type) +
        "</b>: " +
        escapeHtml(summary.error_message) +
        "</div>";

      // Error line box.
      const errBox = document.createElement("div");
      errBox.className = "panel";
      errBox.innerHTML =
        '<div class="panel-head">Error at line ' +
        escapeHtml(String(summary.error_line)) +
        '</div><div class="empty">Click "Explain values on this line" to see why.</div>';
      resultArea.appendChild(errBox);

      const btnExplain = document.createElement("button");
      btnExplain.textContent = "Explain values on this line";
      btnExplain.className = "secondary";
      btnExplain.onclick = () => {
        // Phase 2 with variable = "" (no specific variable) → show error-line cause tree.
        runPhase2("", "");
      };
      errBox.appendChild(btnExplain);

      return;
    }

    // No crash — show summary + variable picker for phase 2.
    statusArea.innerHTML =
      '<div class="ok-box">No crash. ' +
      escapeHtml(String(summary.steps)) +
      " steps recorded.</div>";

    const info = document.createElement("div");
    info.className = "panel";
    info.innerHTML =
      '<div class="panel-head">Summary</div>' +
      '<div class="line">Steps: <b>' +
      escapeHtml(String(summary.steps)) +
      "</b></div>" +
      (summary.truncated
        ? '<div class="line" style="color: var(--changed)">Truncated at 10,000 steps.</div>'
        : "") +
      '<div class="line">Changed variables: <b>' +
      escapeHtml(String(summary.changed_vars.length)) +
      "</b></div>";
    resultArea.appendChild(info);

    // Variable picker + expected value input for phase 2.
    if (summary.changed_vars.length) {
      const picker = document.createElement("div");
      picker.className = "panel";
      picker.innerHTML =
        '<div class="panel-head">Compare a variable</div>' +
        '<div class="row">' +
        '<select id="varPicker" class="col"></select>' +
        '<input type="text" id="expectedInput" placeholder="expected value (Python literal)" class="col">' +
        '<button id="btnCompare" class="col">Compare</button>' +
        "</div>";
      resultArea.appendChild(picker);

      const sel = picker.querySelector("#varPicker");
      summary.changed_vars.forEach((name) => {
        const o = document.createElement("option");
        o.value = name;
        o.textContent = name;
        sel.appendChild(o);
      });

      const btnCompare = picker.querySelector("#btnCompare");
      btnCompare.addEventListener("click", () => {
        runPhase2(sel.value, picker.querySelector("#expectedInput").value);
      });
    }

    if (summary.truncated) {
      const warn = document.createElement("div");
      warn.className = "warn-box";
      warn.textContent =
        "Trace truncated at 10,000 steps — results may be incomplete.";
      resultArea.appendChild(warn);
    }
  }

  function runPhase2(variable, expectedValue) {
    if (!workerReady || pendingRun) return;
    pendingRun = true;
    btnAnalyze.disabled = true;
    statusBadge.textContent = "analyzing…";
    statusArea.textContent = "Analyzing variable…";
    worker.postMessage({
      type: "analyze",
      payload: {variable: variable, expectedValue: expectedValue},
    });
  }

  function renderPhase2(result) {
    if (result.error) {
      statusArea.innerHTML =
        '<div class="error-box">' + escapeHtml(String(result.error)) + "</div>";
      return;
    }

    if (result.trace.error) {
      // Crash + cause tree for values on the error line.
      statusArea.innerHTML =
        '<div class="error-box">Crashed at line ' +
        escapeHtml(String(result.error_line)) +
        ": " +
        escapeHtml(result.error_type) +
        ": " +
        escapeHtml(result.error_message) +
        "</div>";

      if (result.why) {
        const whyBox = document.createElement("div");
        whyBox.className = "panel";
        whyBox.innerHTML =
          '<div class="panel-head">Why (cause tree)</div>' +
          '<div class="why-tree">' +
          escapeHtml(String(result.why)).replace(/\n/g, "<br>") +
          "</div>";
        resultArea.appendChild(whyBox);
      }
      return;
    }

    // No crash.
    const firstDiff = result.first_diff;
    if (firstDiff) {
      statusArea.innerHTML =
        '<div class="warn-box">Variable <b>' +
        escapeHtml(result.variable) +
        "</b> differs from expected at step " +
        firstDiff.step +
        " (line " +
        firstDiff.line +
        ", " +
        firstDiff.func +
        ").</div>";

      const diffBox = document.createElement("div");
      diffBox.className = "panel";
      diffBox.innerHTML =
        '<div class="panel-head">First difference</div>' +
        '<div class="line"><b>' +
        escapeHtml(result.variable) +
        '</b> = ' +
        fmtValue(firstDiff.new) +
        " (expected: " +
        escapeHtml(String(result.expected_value || "—")) +
        ")</div>" +
        '<div class="hint">First step where the value differs from what you expected.</div>';
      resultArea.appendChild(diffBox);

      if (result.why) {
        const whyBox = document.createElement("div");
        whyBox.className = "panel";
        whyBox.innerHTML =
          '<div class="panel-head">Why it has that value</div>' +
          '<div class="why-tree">' +
          escapeHtml(String(result.why)).replace(/\n/g, "<br>") +
          "</div>";
        resultArea.appendChild(whyBox);
      }
      return;
    }

    // No difference found.
    statusArea.innerHTML =
      '<div class="ok-box">Variable <b>' +
      escapeHtml(result.variable) +
      "</b> matched the expected value at every recorded step.</div>";
    resultArea.innerHTML =
      '<div class="empty">No differences found.</div>';
  }

  function fmtValue(v) {
    if (v === null) return "null";
    if (typeof v === "object") {
      const t = v.type;
      if (t === "list" || t === "tuple" || t === "set")
        return "&lt;" + t + "&gt;[" + (v.items ? v.items.length : 0) + "]";
      if (t === "dict") return "&lt;dict&gt;";
      if (t) return "&lt;" + t + " " + (v.name || "") + "&gt;";
      return JSON.stringify(v);
    }
    if (typeof v === "string") return '"' + escapeHtml(v) + '"';
    return String(v);
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  // ---------- boot ----------

  initWorker();
})();
