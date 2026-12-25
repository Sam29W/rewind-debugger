/* Rewind replay viewer. Reads trace data from #trace-data JSON and drives the UI. */

(function () {
  const dataEl = document.getElementById("trace-data");
  const codeEl = document.getElementById("code");
  const varsEl = document.getElementById("vars");
  const outputEl = document.getElementById("output");
  const depthEl = document.getElementById("depth");
  const slider = document.getElementById("slider");
  const stepNoEl = document.getElementById("stepNo");
  const stepCountEl = document.getElementById("stepCount");
  const lineHintEl = document.getElementById("lineHint");

  if (!dataEl) return;
  const trace = JSON.parse(dataEl.textContent);
  const steps = trace.steps || [];
  const source = trace.source || [];

  // Map step index -> position index in steps array.
  const stepIndexByI = new Map();
  steps.forEach((s, idx) => stepIndexByI.set(s.i, idx));

  // Frame ids in order of first appearance, with colors.
  const framesInOrder = [];
  const frameSeen = new Set();
  steps.forEach((s) => {
    if (!frameSeen.has(s.frame)) {
      frameSeen.add(s.frame);
      framesInOrder.push(s.frame);
    }
  });
  const frameColors = new Map();
  const hues = [200, 280, 140, 40, 320, 100, 180, 240];
  framesInOrder.forEach((f, i) => {
    frameColors.set(f, hues[i % hues.length]);
  });

  // For each variable name, track the latest step index (position) that changed it.
  const lastChangeByVar = new Map();
  steps.forEach((s, idx) => {
    for (const name of Object.keys(s.changes || {})) {
      lastChangeByVar.set(name, idx);
    }
  });

  let currentIdx = 0;

  function render() {
    if (steps.length === 0) {
      codeEl.textContent = "(no steps)";
      varsEl.textContent = "(no steps)";
      outputEl.textContent = "";
      depthEl.textContent = "";
      slider.max = 0;
      slider.value = 0;
      stepNoEl.textContent = "0";
      stepCountEl.textContent = "0";
      return;
    }

    const step = steps[currentIdx];
    const maxI = steps[steps.length - 1].i;
    slider.max = maxI;
    slider.value = step.i;
    stepNoEl.textContent = step.i;
    stepCountEl.textContent = maxI;

    renderSource(step);
    renderVars(step);
    renderOutput(step);
    renderDepth(step);
  }

  function renderSource(step) {
    codeEl.innerHTML = "";
    const highlightLine = step.line;
    source.forEach((lineText, i) => {
      const lineNo = i + 1;
      const div = document.createElement("div");
      div.className = "line" + (lineNo === highlightLine ? " highlight" : "");
      div.innerHTML = `<span class="lineNum">${lineNo}</span>${escapeHtml(lineText)}`;
      codeEl.appendChild(div);
    });
    codeEl.scrollTop = Math.max(0, (highlightLine - 6) * 24);
    lineHintEl.textContent =
      highlightLine > 0 && highlightLine <= source.length
        ? `line ${highlightLine} · ${step.func} · depth ${step.depth} · ${step.event}`
        : "";
  }

  function renderVars(step) {
    varsEl.innerHTML = "";
    const changes = step.changes || {};
    const names = Object.keys(changes);
    if (names.length === 0) {
      varsEl.textContent = "(no changes this step)";
      return;
    }
    names.forEach((name) => {
      const change = changes[name];
      const div = document.createElement("div");
      div.className = "var jump";
      div.title = `jump to step ${step.i}`;
      div.onclick = () => jumpTo(stepIndexByI.get(step.i));
      const val = change.new;
      const changedCls = name in changes ? "changed" : "";
      div.innerHTML = `<span class="varName">${escapeHtml(name)}</span><span class="meta">← line ${step.line}</span><span class="varVal ${changedCls}">${formatValue(val)}</span>`;
      varsEl.appendChild(div);
    });
  }

  function renderOutput(step) {
    const out = step.stdout || "";
    outputEl.textContent = out;
  }

  function renderDepth(step) {
    const hue = frameColors.get(step.frame) || 200;
    depthEl.innerHTML = `
      <div style="color: var(--accent)">step ${step.i}</div>
      <div>frame <span style="color:hsl(${hue},70%,65%)">#${step.frame}</span></div>
      <div>depth ${step.depth}</div>
      <div style="text-transform:uppercase; font-size: 10px">${step.event}</div>
    `;
  }

  function jumpTo(idx) {
    if (idx == null || idx < 0 || idx >= steps.length) return;
    currentIdx = idx;
    render();
  }

  function stepForward() {
    if (currentIdx < steps.length - 1) currentIdx++;
    render();
  }

  function stepBackward() {
    if (currentIdx > 0) currentIdx--;
    render();
  }

  function formatValue(value) {
    if (value === null) return "null";
    if (typeof value === "object") {
      const t = value.type;
      if (t === "list" || t === "tuple" || t === "set") return `<${t}>${value.items ? "[" + value.items.length + "]" : ""}`;
      if (t === "dict") return "<dict>";
      if (t) return `<${t} ${value.name || ""}>`;
      return JSON.stringify(value);
    }
    if (typeof value === "string") return '"' + escapeHtml(value) + '"';
    return String(value);
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  window.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowRight" || ev.key === "ArrowDown") {
      ev.preventDefault();
      stepForward();
    } else if (ev.key === "ArrowLeft" || ev.key === "ArrowUp") {
      ev.preventDefault();
      stepBackward();
    }
  });

  slider.addEventListener("input", (ev) => {
    currentIdx = stepIndexByI.get(Number(ev.target.value)) ?? currentIdx;
    render();
  });

  render();
})();
