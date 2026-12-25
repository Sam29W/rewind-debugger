/* Rewind replay viewer. Reads trace data from #trace-data JSON and drives the UI.
 *
 * Features:
 *   - Variables panel: every variable in scope at the current step, with
 *     changed values shown as "old -> new".
 *   - Current line highlighted and scrolled into view at every step.
 *   - Why panel: clicking "why?" beside a variable shows its cause tree.
 *   - Call stack: active functions with their arguments.
 *   - Controls: first, previous, play/pause, next, last.
 *   - Timeline slider, arrow keys, click a variable to jump to its last change.
 */

(function () {
  const dataEl = document.getElementById("trace-data");
  if (!dataEl) return;
  const trace = JSON.parse(dataEl.textContent);
  const steps = trace.steps || [];
  const source = trace.source || [];

  const codeEl = document.getElementById("code");
  const varsEl = document.getElementById("vars");
  const stackEl = document.getElementById("stack");
  const whyEl = document.getElementById("why");
  const outputEl = document.getElementById("output");
  const slider = document.getElementById("slider");
  const stepNoEl = document.getElementById("stepNo");
  const stepCountEl = document.getElementById("stepCount");
  const lineHintEl = document.getElementById("lineHint");
  const btnFirst = document.getElementById("btnFirst");
  const btnPrev = document.getElementById("btnPrev");
  const btnPlay = document.getElementById("btnPlay");
  const btnNext = document.getElementById("btnNext");
  const btnLast = document.getElementById("btnLast");

  // Map step i -> position index.
  const stepIndexByI = new Map();
  steps.forEach((s, idx) => stepIndexByI.set(s.i, idx));

  // Frame colors.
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
  framesInOrder.forEach((f, i) => frameColors.set(f, hues[i % hues.length]));

  // lastChangeByVar: latest step position (globally) that changed each var.
  const lastChangeByVar = new Map();
  steps.forEach((s, idx) => {
    for (const name of Object.keys(s.changes || {})) {
      lastChangeByVar.set(name, idx);
    }
  });

  // Build call stack active at each position (outermost first).
  const stackAt = [];
  const activeStack = [];
  steps.forEach((s) => {
    stackAt.push(activeStack.slice());
    if (s.event === "call") {
      activeStack.push(s.frame);
    } else if (s.event === "return" || s.event === "exception") {
      while (activeStack.length && activeStack[activeStack.length - 1] !== s.frame) {
        activeStack.pop();
      }
      if (activeStack.length) activeStack.pop();
    }
  });

  // Reconstruct per-frame variable state at each position.
  const stateAt = [];
  const frameState = new Map(); // frameId -> Map name -> value
  steps.forEach((s) => {
    const fs = frameState.get(s.frame) || new Map();
    if (!frameState.has(s.frame)) frameState.set(s.frame, fs);
    for (const [name, change] of Object.entries(s.changes || {})) {
      if (change && change.new !== undefined) fs.set(name, change.new);
      else fs.delete(name);
    }
    const snap = new Map();
    for (const [fid, m] of frameState) snap.set(fid, new Map(m));
    stateAt.push(snap);
  });

  let currentIdx = 0;
  let playing = false;
  let timer = null;

  // ---------- formatting ----------

  function fmtValue(value) {
    if (value === null) return "null";
    if (typeof value === "object") {
      const t = value.type;
      if (t === "list" || t === "tuple" || t === "set")
        return `<${t}>[${value.items ? value.items.length : 0}]`;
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

  // ---------- navigation ----------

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

  function goFirst() {
    currentIdx = 0;
    render();
  }

  function goLast() {
    currentIdx = steps.length - 1;
    render();
  }

  function togglePlay() {
    playing = !playing;
    btnPlay.textContent = playing ? "&#10073;&#10073;" : "&#9658;";
    if (playing) timer = setInterval(() => {
      if (currentIdx < steps.length - 1) stepForward();
      else { playing = false; btnPlay.textContent = "&#9658;"; clearInterval(timer); timer = null; }
    }, 700);
    else { clearInterval(timer); timer = null; }
  }

  // ---------- render ----------

  function render() {
    if (steps.length === 0) {
      codeEl.textContent = "(no steps)";
      varsEl.textContent = "(no steps)";
      stackEl.textContent = "(no steps)";
      whyEl.textContent = "";
      outputEl.textContent = "";
      slider.max = 0; slider.value = 0;
      stepNoEl.textContent = "0"; stepCountEl.textContent = "0";
      btnPlay.textContent = "&#9658;";
      return;
    }

    const step = steps[currentIdx];
    const maxI = steps[steps.length - 1].i;
    slider.max = maxI;
    slider.value = step.i;
    stepNoEl.textContent = step.i;
    stepCountEl.textContent = maxI;
    btnPlay.textContent = playing ? "&#10073;&#10073;" : "&#9658;";

    renderSource(step);
    renderVars(step);
    renderStack(step);
    renderOutput(step);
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
    // Scroll highlighted line into view.
    if (highlightLine > 0) {
      setTimeout(() => {
        const lines = codeEl.querySelectorAll(".line");
        const node = lines[highlightLine - 1];
        if (node) node.scrollIntoView({ block: "nearest", inline: "nearest" });
      }, 0);
    }
    lineHintEl.textContent =
      highlightLine > 0 && highlightLine <= source.length
        ? `line ${highlightLine} · ${step.func} · ${step.event}`
        : "";
  }

  function renderVars(step) {
    varsEl.innerHTML = "";
    const snap = stateAt[currentIdx] || new Map();
    // Show innermost frame first (reverse of outermost-first stack).
    const stack = stackAt[currentIdx] || [];
    let shownAny = false;
    for (let si = stack.length - 1; si >= 0; si--) {
      const fid = stack[si];
      const fs = snap.get(fid);
      if (!fs || fs.size === 0) continue;
      const frameLabel = step.func === undefined ? "" : "";
      // Find function name for this frame from steps.
      const frameFunc = frameFuncName(fid);
      const group = document.createElement("div");
      group.className = "varframe";
      const head = document.createElement("div");
      head.className = "varframe-head";
      const hue = frameColors.get(fid) || 200;
      head.innerHTML = `<span class="frameLabel">frame #${fid}</span>
        <span class="frameFunc">${escapeHtml(frameFunc)}</span>`;
      group.appendChild(head);
      const list = document.createElement("div");
      list.className = "varframe-list";
      const changes = step.changes || {};
      [...fs.entries()].sort((a, b) => a[0].localeCompare(b[0])).forEach(([name, val]) => {
        const div = document.createElement("div");
        div.className = "var jump";
        const changed = name in changes;
        div.classList.add(changed ? "changed" : "");
        const ch = changes[name];
        const oldTxt = changed && ch && ch.old !== undefined ? " <span class=\"oldarrow\">&rarr;</span> " + fmtValue(ch.old) : "";
        div.innerHTML = `<span class="varName">${escapeHtml(name)}</span>
          ${changed ? `<span class="meta">← line ${step.line}</span>` : ""}
          <span class="varVal">${fmtValue(val)}</span>${oldTxt}
          ${changed ? `<button class="whybtn" title="why?">why?</button>` : ""}`;
        // why? button for this variable
        const btn = div.querySelector(".whybtn");
        if (btn) {
          btn.onclick = (ev) => {
            ev.stopPropagation();
            showWhy(name, currentIdx);
          };
        }
        list.appendChild(div);
        shownAny = true;
      });
      group.appendChild(list);
      varsEl.appendChild(group);
    }
    if (!shownAny) varsEl.textContent = "(no variables in scope)";
  }

  function frameFuncName(fid) {
    for (const s of steps) {
      if (s.frame === fid) return s.func;
    }
    return "?";
  }

  function renderStack(step) {
    stackEl.innerHTML = "";
    const stack = stackAt[currentIdx] || [];
    if (stack.length === 0) {
      stackEl.textContent = "(no call stack)";
      return;
    }
    // innermost (current) first.
    for (let si = stack.length - 1; si >= 0; si--) {
      const fid = stack[si];
      const func = frameFuncName(fid);
      const hue = frameColors.get(fid) || 200;
      const div = document.createElement("div");
      div.className = "stackframe";
      div.innerHTML = `<span class="stackFunc" style="color:hsl(${hue},70%,65%)">${escapeHtml(func)}</span>
        <span class="stackFrame">#${fid}</span>`;
      stackEl.appendChild(div);
    }
  }

  function renderOutput(step) {
    outputEl.textContent = step.stdout || "";
  }

  // ---------- why engine (ported from rewind/why.py) ----------

  function lastChangePos(steps, name, frame, stepI) {
    let found = null;
    for (const s of steps) {
      if (s.i > stepI) break;
      if (name in (s.changes || {})) {
        if (frame == null || s.frame === frame) found = s;
      }
    }
    return found;
  }

  function callerChange(steps, frame, stepI) {
    // Find this frame's first step; the step just before is in caller frame.
    let ownFirst = null;
    let idx = -1;
    for (let i = 0; i < steps.length; i++) {
      if (steps[i].frame === frame) { ownFirst = steps[i]; idx = i; break; }
    }
    if (!ownFirst || idx === 0) return null;
    const prev = steps[idx - 1];
    if (prev.frame === frame) return null;
    return prev;
  }

  function showWhy(name, startPos) {
    const maxDepth = 6;
    const seen = new Set();
    const lines = explainJS(name, null, steps[startPos].i, startPos, maxDepth, seen);
    whyEl.innerHTML = "";
    if (!lines || lines.length === 0) {
      whyEl.textContent = "unknown";
      return;
    }
    const container = document.createElement("div");
    container.className = "whytree";
    lines.forEach((line) => {
      const div = document.createElement("div");
      div.className = "whynode";
      div.innerHTML = line.html;
      if (line.pos != null && line.line != null) {
        div.title = `jump to line ${line.line}`;
        div.onclick = (ev) => {
          ev.stopPropagation();
          jumpTo(line.pos);
        };
      }
      container.appendChild(div);
    });
    whyEl.appendChild(container);
  }

  function explainJS(name, frame, stepI, pos, depth, seen) {
    const change = lastChangePos(steps, name, frame, stepI);
    if (!change) {
      const where = frame == null ? "any frame" : `frame ${frame}`;
      return [{ html: `<span class="why-unknown">unknown: ${jsonQuote(name)} (no earlier assignment in ${where})</span>` }];
    }
    const key = change.frame + "|" + name + "|" + change.i;
    if (seen.has(key)) {
      return [{ html: `<span class="why-cycle">(cycle) ${jsonQuote(name)} at line ${change.line}</span>` }];
    }
    seen.add(key);

    const indent = maxDepthParam(depth);
    const prefix = "&nbsp;".repeat(indent * 2);
    const line = change.line;
    const src = escapeHtml(sourceLine(source, line));
    const chInfo = (change.changes || {})[name] || {};
    const newVal = chInfo.new !== undefined ? chInfo.new : null;
    const lines = [{
      html: `${prefix}<span class="whyname">${escapeHtml(name)}</span> at line ${line}: ${src} &nbsp;<span class="whyarrow">=&gt;</span>&nbsp; ${fmtValue(newVal)}`,
      pos: stepIndexByI.get(change.i),
      line: change.line,
    }];

    const depthLeft = depth - 1;
    if (depthLeft <= 0) {
      lines.push({ html: `${prefix}&nbsp;&nbsp;<span class="why-muted">(depth limit reached)</span>` });
      return lines;
    }

    const reads = change.reads || [];
    for (const rname of reads) {
      if (rname === name) continue;
      let earlier = lastChangePos(steps, rname, change.frame, change.i - 1);
      if (earlier) {
        const child = explainJS(rname, change.frame, earlier.i, stepIndexByI.get(earlier.i), depthLeft, seen);
        child.forEach(c => {
          c.html = `${prefix}&nbsp;&nbsp;` + c.html;
          lines.push(c);
        });
      } else {
        const caller = callerChange(steps, change.frame, change.i);
        if (caller) {
          const child = explainJS(rname, caller.frame, caller.i, stepIndexByI.get(caller.i), depthLeft, seen);
          child.forEach(c => {
            c.html = `${prefix}&nbsp;&nbsp;` + c.html;
            lines.push(c);
          });
        } else {
          lines.push({
            html: `${prefix}&nbsp;&nbsp;<span class="why-unknown">${jsonQuote(rname)}: unknown (no earlier assignment; parameter or builtin)</span>`,
          });
        }
      }
    }
    return lines;
  }

  function maxDepthParam(d) { return 6 - d; }

  function sourceLine(src, line) {
    if (line >= 1 && line <= src.length) return src[line - 1];
    return "<line " + line + ">";
  }

  function jsonQuote(s) { return '"' + escapeHtml(s) + '"'; }

  // ---------- event wiring ----------

  btnFirst.addEventListener("click", goFirst);
  btnPrev.addEventListener("click", stepBackward);
  btnPlay.addEventListener("click", togglePlay);
  btnNext.addEventListener("click", stepForward);
  btnLast.addEventListener("click", goLast);

  slider.addEventListener("input", (ev) => {
    currentIdx = stepIndexByI.get(Number(ev.target.value)) ?? currentIdx;
    render();
  });

  window.addEventListener("keydown", (ev) => {
    if (ev.target && (ev.target.tagName === "INPUT" || ev.target.tagName === "TEXTAREA")) return;
    if (ev.key === "ArrowRight" || ev.key === "ArrowDown") { ev.preventDefault(); stepForward(); }
    else if (ev.key === "ArrowLeft" || ev.key === "ArrowUp") { ev.preventDefault(); stepBackward(); }
    else if (ev.key === " ") { ev.preventDefault(); togglePlay(); }
    else if (ev.key === "Home") { ev.preventDefault(); goFirst(); }
    else if (ev.key === "End") { ev.preventDefault(); goLast(); }
  });

  render();
})();
