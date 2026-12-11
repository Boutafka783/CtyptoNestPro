#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
proteus_patch.py
Adds 15 Proteus-style features (v4 = v3's ten + five new ones) to app/src/main/assets/circuit_sim.html (JS/HTML only):
  1) Signal Generator  (type signal_gen: sine / square / triangle, frequency, amplitude + floating panel)
  2) Logic Analyzer    (digital 0/1 mode inside the existing oscilloscope, threshold 2.5 V)
  3) Voltage-colored wires (red > 3 V, blue < 0.5 V, green/yellow in between)
  4) Logic Probes      (draggable probes showing 1 / 0 / Z, saved + restored with the circuit state)
  5) Orthogonal wires  (wires drawn as 90-degree L-routes; hit-testing follows the drawn route)
  6) V/A probes        (top-bar "V/A" button: draggable voltage/current tags on wires, saved + restored)
  7) Properties editor (tap a part -> pencil icon, or long-press -> dialog to type c.val; recompute() runs at once)
  8) Interactive 7-seg / LCD (dynamic digit from the pin voltage; LCD shows READY + voltage; hooked at the end of the existing branch)
  9) Netlist export    (top-bar button, builds "R1 1 2 1000" lines from wires/comps and writes them with saveFile)
 10) Scope cursors     (draggable T1/T2 lines: dT, f, V1, V2; saved with the circuit)

New in v4:
 11) Component labels  (properties pencil gets a "Rename" pill: c.id + every wire / probe key follows the new name)
 12) Simulation speed  (top-bar 0.1x / 1x / 10x -> TIME_SCALE, scope traces cleared, recompute())
 13) Mirroring         (bottom-toolbar "Flip" -> c.flipX; drawComp mirrored with ctx.scale(-1, 1); saved with the circuit)
 14) Net highlighting  (select a wire -> the whole net glows cyan, its terminals are circled)
 15) Fault injection   (top-bar "Fault" -> w.cut = true: the solver ignores the wire; drawn red dashed with an X)

Properties:
  - Idempotent: every feature has a MARK; if the mark is already in the file the feature is skipped.
  - Atomic: all anchors are checked in memory first; if any anchor is missing the file is NOT written.
  - Does not touch CircuitSimulatorActivity.kt, the bridge, or the voice-control code.
Run order in CI:  circuit_patch -> ... -> mech_patch -> proteus_patch -> bridge_patch
"""
import os
import re
import sys

ROOT = os.environ.get("PROJECT_DIR", ".")
HTML_PATH = os.path.join(ROOT, "app", "src", "main", "assets", "circuit_sim.html")

MARK_GEN = "/*PROTEUS_SIGGEN*/"
MARK_LOGIC = "/*PROTEUS_LOGIC*/"
MARK_WIRE = "/*PROTEUS_WIRECOLOR*/"
MARK_PROBE = "/*PROTEUS_PROBES*/"


def die(msg):
    sys.stderr.write("proteus_patch.py: ERROR: " + msg + "\n")
    sys.exit(1)


def read(path):
    if not os.path.isfile(path):
        die("file not found: %s (run the earlier patches first)" % path)
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def append_js(text, js, feature):
    """Insert a JS block right before the LAST </script> of the page."""
    pos = text.rfind("</script>")
    if pos < 0:
        die("[%s] no </script> found in circuit_sim.html" % feature)
    return text[:pos] + js + "\n" + text[pos:]


def apply_feature(text, feature):
    name, mark, edits, block = feature
    if mark in text:
        return text, False
    for edit in edits:
        if callable(edit):                      # soft transform: never aborts, may append to WARNINGS
            text = edit(text)
            continue
        old, new = edit
        n = text.count(old)
        if n != 1:
            die("[%s] anchor must appear exactly once (found %d):\n    %s" % (name, n, old[:110].replace("\n", "\\n")))
        text = text.replace(old, new, 1)
    if block:
        text = append_js(text, block, name)
    if mark not in text:
        die("[%s] internal error: mark not present after patching" % name)
    return text, True


# =====================================================================================================================
# Shared helper: put a new button in the top bar right after the oscilloscope button (and after earlier Proteus buttons)
# =====================================================================================================================
JS_BAR_HELPER = r'''
window.pxAddBar = window.pxAddBar || function (btn) {
  var bar = document.getElementById("paletteBar"), sb = document.getElementById("btnScope");
  if (!bar) return;
  btn.setAttribute("data-px", "1");
  var all = bar.querySelectorAll("[data-px]");
  var anchor = all.length ? all[all.length - 1] : sb;
  if (anchor && anchor.parentNode === bar) anchor.insertAdjacentElement("afterend", btn); else bar.appendChild(btn);
};
'''

# =====================================================================================================================
# Feature 2: Logic Analyzer mode inside the oscilloscope
# =====================================================================================================================
LOGIC_EDITS = [
    # persist the mode with the scope state
    ("return { visible: scope.visible, x: scope.x,",
     "return { visible: scope.visible, logic: !!scope.logic, x: scope.x,"),
    ("scope.visible = !!sc.visible;",
     "scope.visible = !!sc.visible; scope.logic = !!sc.logic;"),
    # trace drawing: digital lanes instead of the analog trace when scope.logic is on
    ("  [scope.probeA, scope.probeB].forEach(function (p) {\n    if (p.data.length < 2) return;",
     "  " + MARK_LOGIC + " if (scope.logic) pxDrawLogic(); else [scope.probeA, scope.probeB].forEach(function (p) {\n    if (p.data.length < 2) return;"),
    ('ctx.fillText("\u00b130V  slow-mo x" + TIME_SCALE,',
     'ctx.fillText((scope.logic ? "LOGIC 2.5V" : "\u00b130V") + "  slow-mo x" + TIME_SCALE,'),
]

LOGIC_JS = MARK_LOGIC + r'''
(function () {
  if (window.__pxLogic) return; window.__pxLogic = 1;
''' + JS_BAR_HELPER + r'''
  var TH = 2.5;
  // two lanes (CH1 on top, CH2 below); square 0/1 steps from the sampled voltages
  window.pxDrawLogic = function () {
    var chans = [scope.probeA, scope.probeB], laneH = scope.h / 2;
    ctx.save();
    chans.forEach(function (p, ci) {
      var top = scope.y + ci * laneH, hiY = top + laneH * 0.30, loY = top + laneH * 0.85;
      ctx.lineWidth = 1; ctx.strokeStyle = "rgba(148,163,184,.35)"; ctx.setLineDash([3, 4]);
      ctx.beginPath(); ctx.moveTo(scope.x, hiY); ctx.lineTo(scope.x + scope.w, hiY); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(scope.x, loY); ctx.lineTo(scope.x + scope.w, loY); ctx.stroke();
      ctx.setLineDash([]);
      if (ci === 1) {
        ctx.strokeStyle = "rgba(148,163,184,.6)";
        ctx.beginPath(); ctx.moveTo(scope.x, top); ctx.lineTo(scope.x + scope.w, top); ctx.stroke();
      }
      if (!p.data || p.data.length < 2) return;
      var dx = scope.w / scope.maxData, prev = null;
      ctx.beginPath(); ctx.strokeStyle = p.col; ctx.lineWidth = 2; ctx.lineJoin = "miter";
      for (var j = 0; j < p.data.length; j++) {
        var x = scope.x + j * dx, lvl = p.data[j] > TH ? 1 : 0, y = lvl ? hiY : loY;
        if (prev === null) ctx.moveTo(x, y);
        else { if (lvl !== prev) ctx.lineTo(x, prev ? hiY : loY); ctx.lineTo(x, y); }
        prev = lvl;
      }
      ctx.lineTo(scope.x + (p.data.length - 1) * dx, prev ? hiY : loY);
      ctx.stroke();
      ctx.fillStyle = prev ? "#4ade80" : "#f87171"; ctx.font = "bold 11px monospace"; ctx.textAlign = "right";
      ctx.fillText(String(prev), scope.x + scope.w - 4, top + 14);
    });
    ctx.restore();
  };

  var btn = document.createElement("button");
  btn.id = "btnLogicMode";
  btn.textContent = "\u{1F4CA} " + (AR ? "محلل منطق" : "Logic");
  function paint() { btn.style.background = scope.logic ? "#0284c7" : ""; }
  btn.onclick = function () {
    scope.logic = !scope.logic;
    if (scope.logic && !scope.visible) { var sb = document.getElementById("btnScopeLegacy") || document.getElementById("btnScope"); if (sb) sb.click(); }
    paint(); draw(); scheduleSave();
  };
  window.pxAddBar(btn);
  paint();

  // keep the button highlight in sync after a state load
  var _load = loadState;
  loadState = function () { var r = _load.apply(this, arguments); paint(); return r; };
})();
'''

# =====================================================================================================================
# Feature 1: Signal Generator
# =====================================================================================================================
GEN_EDITS = [
    # new part type (TYPES is an object, so we add a key)
    ('ac_source:  { prefix: "AC", ar: "تيار متردد", en: "AC Source", vals: [5, 12, 24], def: 12 },',
     'ac_source:  { prefix: "AC", ar: "تيار متردد", en: "AC Source", vals: [5, 12, 24], def: 12 },\n'
     '  ' + MARK_GEN + ' signal_gen: { prefix: "SG", ar: "مولد إشارات", en: "Signal Generator", vals: [1, 2, 3.3, 5, 9, 12, 24], def: 5 },'),
    # it is a voltage source
    ('function isSource(c) { c = aliasView(c); return c.type === "battery" || c.type === "ac_source" ||',
     'function isSource(c) { c = aliasView(c); return c.type === "battery" || c.type === "ac_source" || c.type === "signal_gen" ||'),
    # waveform maths: depends on time (timeSec) and wave type
    ('function srcV(c, t) { return c.type === "ac_source" ? c.val * Math.sin(2 * Math.PI * 50 * t) : c.val; }',
     'function srcV(c, t) {\n'
     '  if (c.type === "signal_gen") {\n'
     '    var A = (isFinite(c.amp) && c.amp > 0) ? Number(c.amp) : c.val;\n'
     '    var F = (isFinite(c.freq) && c.freq > 0) ? Number(c.freq) : 50;\n'
     '    var ph = 2 * Math.PI * F * t;\n'
     '    if (c.wave === "square") return A * (Math.sin(ph) >= 0 ? 1 : -1);\n'
     '    if (c.wave === "triangle") return A * (2 / Math.PI) * Math.asin(Math.sin(ph));\n'
     '    return A * Math.sin(ph);\n'
     '  }\n'
     '  return c.type === "ac_source" ? c.val * Math.sin(2 * Math.PI * 50 * t) : c.val;\n'
     '}'),
    ('vcc = bat.type === "ac_source" ? 5 : bat.val;',
     'vcc = (bat.type === "ac_source" || bat.type === "signal_gen") ? 5 : bat.val;'),
    # time-varying source: keep the animation clock + auto recompute running
    ('function hasAC() { return comps.some(function (c) { return c.type === "ac_source"; }); }',
     'function hasAC() { return comps.some(function (c) { return c.type === "ac_source" || c.type === "signal_gen"; }); }'),
    ('if (c.type === "ac_source") return c.val + "V AC";',
     'if (c.type === "ac_source") return c.val + "V AC";\n'
     '  if (c.type === "signal_gen") return ((isFinite(c.amp) && c.amp > 0) ? c.amp : c.val) + "V " + ((isFinite(c.freq) && c.freq > 0) ? c.freq : 50) + "Hz " + (c.wave === "square" ? "\u2293" : c.wave === "triangle" ? "\u25B3" : "\u223F");'),
    # palette ("Sources" tab)
    ('types: ["battery", "ac_source", "arduino"',
     'types: ["battery", "ac_source", "signal_gen", "arduino"'),
    # symbol on the canvas (new branch before the ac_source symbol)
    ('} else if (c.type === "ac_source") {',
     '} else if (c.type === "signal_gen") {\n'
     '    line(-HL, 0, -16, 0); line(16, 0, HL, 0);\n'
     '    ctx.beginPath(); ctx.arc(0, 0, 16, 0, Math.PI * 2); ctx.stroke();\n'
     '    ctx.beginPath();\n'
     '    if (c.wave === "square") { ctx.moveTo(-9, 4); ctx.lineTo(-9, -5); ctx.lineTo(0, -5); ctx.lineTo(0, 5); ctx.lineTo(9, 5); ctx.lineTo(9, -3); }\n'
     '    else if (c.wave === "triangle") { ctx.moveTo(-9, 0); ctx.lineTo(-4.5, -6); ctx.lineTo(4.5, 6); ctx.lineTo(9, 0); }\n'
     '    else { ctx.moveTo(-9, 0); ctx.quadraticCurveTo(-4.5, -12, 0, 0); ctx.quadraticCurveTo(4.5, 12, 9, 0); }\n'
     '    ctx.stroke();\n'
     '    ctx.save(); ctx.font = "bold 9px sans-serif"; ctx.textAlign = "center"; ctx.fillText(((isFinite(c.freq) && c.freq > 0) ? c.freq : 50) + "Hz", 0, 29); ctx.restore();\n'
     '  } else if (c.type === "ac_source") {'),
    # PCB footprint = same as a battery/source
    ('if (type === "battery" || type === "ac_source" || type === "arduino" || type === "esp32")',
     'if (type === "battery" || type === "ac_source" || type === "signal_gen" || type === "arduino" || type === "esp32")'),
    # save/load: keep wave / freq / amp
    ('outC.push(item);',
     'if (c.type === "signal_gen") {\n'
     '      item.wave = (c.wave === "square" || c.wave === "triangle") ? c.wave : "sine";\n'
     '      var pxF = Number(c.freq); item.freq = (isFinite(pxF) && pxF > 0) ? Math.max(0.1, Math.min(1000, pxF)) : 50;\n'
     '      var pxA = Number(c.amp); item.amp = (isFinite(pxA) && pxA > 0) ? Math.min(50, pxA) : item.val;\n'
     '    }\n'
     '    outC.push(item);'),
]

GEN_JS = MARK_GEN + r'''
(function () {
  if (window.__pxGen) return; window.__pxGen = 1;
''' + JS_BAR_HELPER + r'''
  var panel = document.createElement("div");
  panel.id = "pxGenPanel";
  panel.style.cssText = "display:none;position:fixed;top:120px;left:8px;z-index:60;width:230px;background:var(--panel,#1e293b);color:var(--text,#e2e8f0);" +
    "border:1px solid var(--line,#334155);border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.45);font-size:13px;overflow:hidden";
  var inp = "width:100%;background:#0f172a;color:#e2e8f0;border:1px solid #334155;border-radius:8px;padding:6px 8px;font-size:16px;margin-top:3px";
  panel.innerHTML =
    '<div id="pxGenHead" style="display:flex;align-items:center;gap:6px;padding:8px 10px;background:#0f172a;cursor:move;touch-action:none;user-select:none">' +
    '<b style="flex:1">\u{1F4E1} ' + t("مولد الإشارات", "Signal Generator") + '</b>' +
    '<button id="pxGenClose" style="padding:2px 8px">\u2715</button></div>' +
    '<div style="padding:10px;display:flex;flex-direction:column;gap:8px">' +
    '<div id="pxGenTarget" style="color:#94a3b8;font-size:12px"></div>' +
    '<label>' + t("نوع الموجة", "Waveform") + '<select id="pxWave" style="' + inp + '">' +
    '<option value="sine">Sine</option><option value="square">Square</option><option value="triangle">Triangle</option></select></label>' +
    '<label>' + t("التردد (Hz)", "Frequency (Hz)") + '<input id="pxFreq" type="number" min="0.1" max="1000" step="any" style="' + inp + '"></label>' +
    '<label>' + t("الجهد (V)", "Amplitude (V)") + '<input id="pxAmp" type="number" min="0.1" max="50" step="any" style="' + inp + '"></label>' +
    '<button id="pxGenAdd" class="primary">+ ' + t("إضافة مولد", "Add generator") + '</button>' +
    '<div style="color:#94a3b8;font-size:11px">' + t("المحاكاة بالحركة البطيئة ×", "Slow-motion simulation ×") + TIME_SCALE + '</div></div>';
  document.body.appendChild(panel);
  var elWave = panel.querySelector("#pxWave"), elFreq = panel.querySelector("#pxFreq"), elAmp = panel.querySelector("#pxAmp"), elTgt = panel.querySelector("#pxGenTarget");
  var lastId = null;

  function target() {
    if (sel && sel.kind === "comp") { var s = findComp(sel.id); if (s && s.type === "signal_gen") return s; }
    for (var i = 0; i < comps.length; i++) if (comps[i].type === "signal_gen") return comps[i];
    return null;
  }
  function fill() {
    var c = target();
    elTgt.textContent = c ? (t("العنصر: ", "Part: ") + c.id) : t("لا يوجد مولد — اضغط إضافة", "No generator — tap Add");
    [elWave, elFreq, elAmp].forEach(function (e) { e.disabled = !c; });
    if (!c) return;
    elWave.value = (c.wave === "square" || c.wave === "triangle") ? c.wave : "sine";
    elFreq.value = (isFinite(c.freq) && c.freq > 0) ? c.freq : 50;
    elAmp.value = (isFinite(c.amp) && c.amp > 0) ? c.amp : c.val;
  }
  function apply(commit) {
    var c = target(); if (!c) return;
    if (commit) snap();
    c.wave = (elWave.value === "square" || elWave.value === "triangle") ? elWave.value : "sine";
    var f = parseFloat(elFreq.value); c.freq = isFinite(f) ? Math.max(0.1, Math.min(1000, f)) : 50;
    var a = parseFloat(elAmp.value); c.amp = isFinite(a) ? Math.max(0.1, Math.min(50, a)) : 5;
    var vals = TYPES.signal_gen.vals, best = vals[0];
    vals.forEach(function (v) { if (Math.abs(v - c.amp) < Math.abs(best - c.amp)) best = v; });
    c.val = best;
    recompute();
  }
  elWave.addEventListener("change", function () { apply(true); });
  [elFreq, elAmp].forEach(function (e) {
    e.addEventListener("input", function () { apply(false); });
    e.addEventListener("change", function () { apply(true); });
  });
  panel.querySelector("#pxGenAdd").onclick = function () {
    snap();
    var s = freeSpot(), c = addComp("signal_gen", s.x, s.y);
    if (!c) return;
    c.wave = "sine"; c.freq = 50; c.amp = c.val; sel = { kind: "comp", id: c.id }; pending = null;
    lastId = null; recompute(); fill();
  };
  panel.querySelector("#pxGenClose").onclick = function () { panel.style.display = "none"; btn.style.background = ""; };

  // draggable floating panel
  (function () {
    var head = panel.querySelector("#pxGenHead"), dr = null;
    head.addEventListener("pointerdown", function (e) {
      if (e.target.tagName === "BUTTON") return;
      var r = panel.getBoundingClientRect(); dr = { ox: e.clientX - r.left, oy: e.clientY - r.top };
      try { head.setPointerCapture(e.pointerId); } catch (x) {}
    });
    head.addEventListener("pointermove", function (e) {
      if (!dr) return;
      panel.style.left = Math.max(0, Math.min(window.innerWidth - 60, e.clientX - dr.ox)) + "px";
      panel.style.top = Math.max(0, Math.min(window.innerHeight - 40, e.clientY - dr.oy)) + "px";
    });
    head.addEventListener("pointerup", function () { dr = null; });
    head.addEventListener("pointercancel", function () { dr = null; });
  })();

  var btn = document.createElement("button");
  btn.id = "btnSigGen";
  btn.textContent = "\u{1F4E1} " + t("مولد", "Sig Gen");
  btn.onclick = function () {
    var open = panel.style.display === "none";
    panel.style.display = open ? "block" : "none";
    btn.style.background = open ? "#0284c7" : "";
    if (open) { lastId = null; fill(); }
  };
  window.pxAddBar(btn);

  // follow the selection while the panel is open (does not overwrite what the user is typing)
  var _draw = draw;
  draw = function () {
    _draw();
    if (panel.style.display !== "none") {
      var c = target(), id = c ? c.id : "";
      if (id !== lastId) { lastId = id; fill(); }
    }
  };
  // the +/- tool buttons change c.val; keep the real amplitude in sync
  var _step = stepValue;
  stepValue = function () {
    _step.apply(this, arguments);
    var c = sel && sel.kind === "comp" ? findComp(sel.id) : null;
    if (c && c.type === "signal_gen") { c.amp = c.val; recompute(); if (panel.style.display !== "none") fill(); }
  };
})();
'''

# =====================================================================================================================
# Feature 3: voltage-colored wires
# =====================================================================================================================
WIRE_EDITS = [
    ('ctx.strokeStyle = isSel ? "#38bdf8" : (live ? "#fbbf24" : "#64748b");',
     'ctx.strokeStyle = isSel ? "#38bdf8" : (typeof pxWireColor === "function" ? pxWireColor(w, live) : (live ? "#fbbf24" : "#64748b"));'),
]

WIRE_JS = MARK_WIRE + r'''
// wire colour from the node voltage: > 3 V red, < 0.5 V blue, otherwise green (low) / yellow (high)
function pxWireColor(w, live) {
  try {
    if (!(sim && sim.ok && sim.anyCurrent)) return "#64748b";
    var v = sim.nodeV(w.a);
    if (!isFinite(v)) return live ? "#fbbf24" : "#64748b";
    if (v > 3) return "#ef4444";
    if (v < 0.5) return "#3b82f6";
    return v > 1.75 ? "#fbbf24" : "#4ade80";
  } catch (e) { return live ? "#fbbf24" : "#64748b"; }
}
'''

# =====================================================================================================================
# Feature 4: Logic probes (1 / 0 / Z), saved with the circuit
# =====================================================================================================================
PROBE_EDITS = [
    ("scope: scopeState() }",
     "scope: scopeState(), probes: (window.proteusProbes || []).map(function (p) { return { x: p.x, y: p.y, key: p.key }; }) }"),
]

PROBE_JS = MARK_PROBE + r'''
(function () {
  if (window.__pxProbe) return; window.__pxProbe = 1;
''' + JS_BAR_HELPER + r'''
  var probes = window.proteusProbes = [];
  var mode = false, MAXP = 8, R = 11, pd = null, TH = 2.5;
  var COL = { "1": "#4ade80", "0": "#f87171", "Z": "#94a3b8" };

  function wired(key) { return wires.some(function (w) { return w.a === key || w.b === key; }); }
  function reading(p) {
    if (!p.key || !(sim && sim.ok) || !wired(p.key)) return "Z";
    var v = sim.nodeV(p.key);
    if (!isFinite(v)) return "Z";
    return v > TH ? "1" : "0";
  }
  function where(p) {
    var tp = p.key ? keyPos(p.key) : null;
    return tp ? { x: tp.x, y: tp.y - 22, tx: tp.x, ty: tp.y, snapped: true } : { x: p.x, y: p.y, snapped: false };
  }
  function hitProbe(pt) {
    for (var i = probes.length - 1; i >= 0; i--) { var q = where(probes[i]); if (Math.hypot(q.x - pt.x, q.y - pt.y) < R + 9) return i; }
    return -1;
  }
  function overTool(pt) {
    var hit = false;
    [meter, scope].forEach(function (T) {
      if (!T.visible) return;
      if (pt.x > T.x && pt.x < T.x + T.w && pt.y > T.y && pt.y < T.y + T.h) hit = true;
      [T.probeA, T.probeB].forEach(function (pr) { var q = probePos(pr); if (Math.hypot(q.x - pt.x, q.y - pt.y) < 20) hit = true; });
    });
    return hit;
  }

  function drawProbes() {
    if (!probes.length && !mode) return;
    ctx.save();
    probes.forEach(function (p) {
      if (p.key && !keyPos(p.key)) p.key = null;
      var q = where(p), r = reading(p), col = COL[r];
      if (q.snapped) {
        ctx.beginPath(); ctx.moveTo(q.tx, q.ty); ctx.lineTo(q.x, q.y + R); ctx.lineWidth = 2; ctx.strokeStyle = col; ctx.stroke();
        ctx.beginPath(); ctx.arc(q.tx, q.ty, 3.5, 0, Math.PI * 2); ctx.fillStyle = col; ctx.fill();
      }
      ctx.beginPath(); ctx.arc(q.x, q.y, R, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(15,23,42,.95)"; ctx.fill();
      ctx.lineWidth = 2.5; ctx.strokeStyle = col; ctx.stroke();
      ctx.fillStyle = col; ctx.font = "bold 14px monospace"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(r, q.x, q.y + 1);
    });
    if (pd && pd.hover) {
      var hp = keyPos(pd.hover);
      if (hp) { ctx.beginPath(); ctx.arc(hp.x, hp.y, 12, 0, Math.PI * 2); ctx.lineWidth = 2; ctx.strokeStyle = "#38bdf8"; ctx.stroke(); }
    }
    if (mode) {
      ctx.fillStyle = "#94a3b8"; ctx.font = "11px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
      ctx.fillText(t("وضع المجس: المس فراغاً لإضافة مجس · اسحبه إلى طرف · المس مجساً لحذفه",
                     "Probe mode: tap empty space to add · drag onto a terminal · tap a probe to delete"), cssW / 2, 14);
    }
    ctx.restore();
  }

  var _draw = draw;
  draw = function () { _draw(); drawProbes(); };

  // pointer handling in the capture phase on the parent of the canvas, so it runs before the original handlers
  var stage = cv.parentNode;
  stage.addEventListener("pointerdown", function (e) {
    if (!mode || e.target !== cv) return;
    var pt = evPos(e), i = hitProbe(pt);
    if (i < 0) {
      if (overTool(pt) || hitTerminal(pt) || hitComp(pt) || hitWire(pt) >= 0) return; // let the normal editor handle it
      if (probes.length >= MAXP) return;
      probes.push({ x: pt.x, y: pt.y, key: null });
      pd = { i: probes.length - 1, sx: pt.x, sy: pt.y, moved: false, isNew: true, hover: null };
    } else {
      pd = { i: i, sx: pt.x, sy: pt.y, moved: false, isNew: false, hover: null };
    }
    try { cv.setPointerCapture(e.pointerId); } catch (x) {}
    e.stopImmediatePropagation(); e.preventDefault();
  }, true);
  stage.addEventListener("pointermove", function (e) {
    if (!pd) return;
    var pt = evPos(e), p = probes[pd.i];
    if (!p) { pd = null; return; }
    if (!pd.moved && Math.hypot(pt.x - pd.sx, pt.y - pd.sy) < 6) return;
    pd.moved = true; p.x = pt.x; p.y = pt.y; p.key = null; pd.hover = hitTerminal(pt);
    draw();
  }, true);
  stage.addEventListener("pointerup", function (e) {
    if (!pd) return;
    var pt = evPos(e), p = probes[pd.i], d = pd; pd = null;
    if (p) {
      if (!d.moved && !d.isNew) probes.splice(d.i, 1);                 // tap = delete
      else if (d.moved) { var tk = hitTerminal(pt); p.key = tk || null; if (!tk) { p.x = pt.x; p.y = pt.y; } }
    }
    scheduleSave(); draw();
    e.stopImmediatePropagation();
  }, true);
  stage.addEventListener("pointercancel", function () { pd = null; }, true);

  var btn = document.createElement("button");
  btn.id = "btnLogicProbe";
  btn.textContent = "\u{1F50D} " + t("مجس", "Probe");
  btn.onclick = function () {
    mode = !mode;
    btn.style.background = mode ? "#0284c7" : "";
    if (mode && !probes.length) { probes.push({ x: Math.round(cssW / 2), y: 70, key: null }); scheduleSave(); }
    draw();
  };
  window.pxAddBar(btn);

  // restore the probes together with the rest of the saved circuit
  var _load = loadState;
  loadState = function (obj, forceLayout) {
    var ok = _load.apply(this, arguments);
    if (ok) {
      probes.length = 0;
      if (!forceLayout && obj && Array.isArray(obj.probes)) {
        obj.probes.slice(0, MAXP).forEach(function (q) {
          if (!q || !isFinite(q.x) || !isFinite(q.y)) return;
          var k = (typeof q.key === "string" && keyPos(q.key)) ? q.key : null;
          probes.push({ x: Number(q.x), y: Number(q.y), key: k });
        });
      }
      draw();
    }
    return ok;
  };
})();
'''

# =====================================================================================================================
# Feature 5: Orthogonal wires
#   circuit_patch.py (V62 apply_phone_routing) already draws wires as orthogonal routes and routes hitWire().
#   So no draw()/hitWire() edits here (their anchors no longer exist). We only expose pxWirePath(w), which returns
#   the SAME route V62 draws, so V/A probes, net highlight and fault marks sit exactly on the drawn wire.
# =====================================================================================================================
MARK_ORTHO = "/*PROTEUS_ORTHO*/"

ORTHO_EDITS = []

ORTHO_JS = MARK_ORTHO + r'''
// route of a wire object (same as the drawn one), or null when one of its terminals no longer exists
function pxWirePath(w) {
  var a = keyPos(w.a), b = keyPos(w.b);
  if (!(a && b)) return null;
  return (typeof wireRoutePoints === "function") ? wireRoutePoints(a, b) : [a, b];
}
'''

# =====================================================================================================================
# Feature 6: V/A probes (voltmeter / ammeter tags that sit on a wire), saved with the circuit
#   - top-bar button "V/A": tap empty space (or the wire itself) to add a probe, drag it onto any wire
#   - tap a probe: V -> A -> delete.   V reads sim.nodeV(wire.a),  A reads sim.I (see pxReadWireCurrent)
# =====================================================================================================================
MARK_VAPROBE = "/*PROTEUS_VAPROBE*/"

VAPROBE_EDITS = [
    # scheduleSave payload: add "vaprobes" right after the logic "probes" array written by Feature 4
    ("probes: (window.proteusProbes || []).map(function (p) { return { x: p.x, y: p.y, key: p.key }; }) }",
     "probes: (window.proteusProbes || []).map(function (p) { return { x: p.x, y: p.y, key: p.key }; }), "
     + MARK_VAPROBE + " vaprobes: (window.proteusVAProbes || []).map(function (p) { "
     + 'return { kind: p.kind === "A" ? "A" : "V", a: p.a || null, b: p.b || null, s: p.s, x: p.x, y: p.y }; }) }'),
]

VAPROBE_JS = MARK_VAPROBE + r'''
(function () {
  if (window.__pxVA) return; window.__pxVA = 1;
''' + JS_BAR_HELPER + r'''
  var vps = window.proteusVAProbes = [];
  var mode = false, MAXP = 8, SNAP = 16, pd = null;
  var COL = { V: "#fbbf24", A: "#38bdf8" };
  var wirePath = (typeof pxWirePath === "function") ? pxWirePath : function (w) {
    var a = keyPos(w.a), b = keyPos(w.b); return (a && b) ? [a, b] : null;
  };

  // ---------- readings ----------
  function num(x) { return (typeof x === "number" && isFinite(x)) ? x : null; }
  function readV(w) {
    try { return (sim && sim.ok) ? num(sim.nodeV(w.a)) : null; } catch (e) { return null; }
  }
  // Current through a wire. Override window.pxReadWireCurrent if your sim exposes currents differently.
  window.pxReadWireCurrent = window.pxReadWireCurrent || function (w) {
    var I = sim.I, v = null;
    if (typeof I === "function") {
      v = num(I.call(sim, w));
      if (v === null) v = num(I.call(sim, w.a, w.b));
      if (v === null) v = num(I.call(sim, w.a));
    } else if (I && typeof I === "object") {
      var ks = [w.id, w.a, w.b, w.a + "|" + w.b, w.a + "-" + w.b];
      for (var k = 0; k < ks.length && v === null; k++) if (ks[k] !== undefined) v = num(I[ks[k]]);
    }
    return v;
  };
  function readI(w) {
    try { return (sim && sim.ok) ? window.pxReadWireCurrent(w) : null; } catch (e) { return null; }
  }
  function fmtV(v) {
    if (v === null) return "--";
    var a = Math.abs(v);
    if (a < 0.0005) return "0.0V";
    if (a < 1) return (v * 1000).toFixed(a * 1000 >= 100 ? 0 : 1) + "mV";
    return v.toFixed(a >= 100 ? 0 : 1) + "V";
  }
  function fmtI(i) {
    if (i === null) return "--";
    var a = Math.abs(i);                       // magnitude only: the sign has no meaning on a bare wire
    if (a < 1e-9) return "0mA";
    if (a >= 1) return a.toFixed(2) + "A";
    if (a >= 0.001) return (a * 1000).toFixed(a * 1000 >= 10 ? 0 : 1) + "mA";
    return (a * 1e6).toFixed(a * 1e6 >= 10 ? 0 : 1) + "\u00B5A";
  }

  // ---------- geometry along the orthogonal wire ----------
  function pathLen(P) { var L = 0; for (var i = 1; i < P.length; i++) L += Math.hypot(P[i].x - P[i - 1].x, P[i].y - P[i - 1].y); return L; }
  function pointAt(P, s) {
    var d = Math.max(0, Math.min(1, s)) * pathLen(P);
    for (var i = 1; i < P.length; i++) {
      var seg = Math.hypot(P[i].x - P[i - 1].x, P[i].y - P[i - 1].y);
      if (d <= seg || i === P.length - 1) {
        var f = seg ? Math.min(1, d / seg) : 0;
        return { x: P[i - 1].x + (P[i].x - P[i - 1].x) * f, y: P[i - 1].y + (P[i].y - P[i - 1].y) * f };
      }
      d -= seg;
    }
    return { x: P[0].x, y: P[0].y };
  }
  function project(P, pt) {
    var best = { d: Infinity, s: 0 }, L = pathLen(P) || 1, acc = 0;
    for (var i = 1; i < P.length; i++) {
      var a = P[i - 1], b = P[i], dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy, seg = Math.sqrt(l2);
      var u = l2 ? ((pt.x - a.x) * dx + (pt.y - a.y) * dy) / l2 : 0;
      u = Math.max(0, Math.min(1, u));
      var d = Math.hypot(pt.x - (a.x + u * dx), pt.y - (a.y + u * dy));
      if (d < best.d) best = { d: d, s: (acc + u * seg) / L };
      acc += seg;
    }
    return best;
  }
  // a probe is bound to a wire by its two terminal keys (+ position s along the route), so it survives moves/reloads
  function findWire(p) {
    if (!p.a || !p.b) return null;
    for (var i = 0; i < wires.length; i++) {
      var w = wires[i];
      if (w.a === p.a && w.b === p.b) return w;
      if (w.a === p.b && w.b === p.a) { p.a = w.a; p.b = w.b; p.s = 1 - p.s; return w; }
    }
    return null;
  }
  function attach(p, pt) {
    var bw = null, bd = SNAP, bs = 0;
    for (var i = wires.length - 1; i >= 0; i--) {
      var P = wirePath(wires[i]); if (!P) continue;
      var r = project(P, pt);
      if (r.d < bd) { bd = r.d; bw = wires[i]; bs = r.s; }
    }
    if (bw) { p.a = bw.a; p.b = bw.b; p.s = bs; } else { p.a = null; p.b = null; }
    return bw;
  }
  function overTool(pt) {
    var hit = false;
    [meter, scope].forEach(function (T) {
      if (!T.visible) return;
      if (pt.x > T.x && pt.x < T.x + T.w && pt.y > T.y && pt.y < T.y + T.h) hit = true;
      [T.probeA, T.probeB].forEach(function (pr) { var q = probePos(pr); if (Math.hypot(q.x - pt.x, q.y - pt.y) < 20) hit = true; });
    });
    return hit;
  }
  function hitVP(pt) {
    for (var i = vps.length - 1; i >= 0; i--) {
      var r = vps[i]._r;
      if (r && pt.x >= r.x0 - 4 && pt.x <= r.x1 + 4 && pt.y >= r.y0 - 4 && pt.y <= r.y1 + 8) return i;
    }
    return -1;
  }

  // ---------- drawing ----------
  function rr(x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y); ctx.arcTo(x + w, y, x + w, y + r, r);
    ctx.lineTo(x + w, y + h - r); ctx.arcTo(x + w, y + h, x + w - r, y + h, r); ctx.lineTo(x + r, y + h);
    ctx.arcTo(x, y + h, x, y + h - r, r); ctx.lineTo(x, y + r); ctx.arcTo(x, y, x + r, y, r); ctx.closePath();
  }
  function drawVA() {
    if (!vps.length && !mode) return;
    ctx.save();
    if (pd && pd.moved) {                                  // highlight the wire the probe will snap to
      var hw = findWire(vps[pd.i] || {}), HP = hw ? wirePath(hw) : null;
      if (HP) {
        ctx.beginPath(); ctx.moveTo(HP[0].x, HP[0].y);
        for (var k = 1; k < HP.length; k++) ctx.lineTo(HP[k].x, HP[k].y);
        ctx.lineWidth = 8; ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.strokeStyle = "rgba(56,189,248,.35)"; ctx.stroke();
      }
    }
    vps.forEach(function (p) {
      var w = findWire(p), P = w ? wirePath(w) : null, x = p.x, y = p.y, txt = "?";
      if (P) { var q = pointAt(P, p.s); x = p.x = q.x; y = p.y = q.y; txt = p.kind === "A" ? fmtI(readI(w)) : fmtV(readV(w)); }
      var col = COL[p.kind === "A" ? "A" : "V"];
      ctx.font = "bold 12px monospace";
      var tw = Math.ceil(ctx.measureText(txt).width) + 14, th = 20, bx = x - tw / 2, by = y - 14 - th;
      p._r = { x0: bx, y0: by, x1: bx + tw, y1: y };
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, by + th); ctx.lineWidth = 1.5; ctx.strokeStyle = col; ctx.stroke();
      ctx.beginPath(); ctx.arc(x, y, 3.5, 0, Math.PI * 2); ctx.fillStyle = col; ctx.fill();
      rr(bx, by, tw, th, 6); ctx.fillStyle = "rgba(15,23,42,.95)"; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = col; ctx.stroke();
      ctx.fillStyle = col; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(txt, x, by + th / 2 + 1);
    });
    if (mode) {
      ctx.fillStyle = "#94a3b8"; ctx.font = "11px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
      ctx.fillText(t("مجس V/A: المس سلكاً لإضافة مجس · اسحبه فوق أي سلك · المسه للتبديل V ← A ← حذف",
                     "V/A probe: tap a wire to add · drag onto any wire · tap a probe: V → A → delete"), cssW / 2, 14);
    }
    ctx.restore();
  }
  var _draw = draw;
  draw = function () { _draw(); drawVA(); };

  // ---------- pointer handling (capture phase, runs before the normal editor) ----------
  var stage = cv.parentNode;
  stage.addEventListener("pointerdown", function (e) {
    if (!mode || e.target !== cv) return;
    var pt = evPos(e), i = hitVP(pt);
    if (i < 0) {
      if (overTool(pt) || hitTerminal(pt) || hitComp(pt)) return;     // let the normal editor handle it
      if (vps.length >= MAXP) return;
      var np = { kind: "V", a: null, b: null, s: 0.5, x: pt.x, y: pt.y };
      attach(np, pt); vps.push(np);
      pd = { i: vps.length - 1, sx: pt.x, sy: pt.y, moved: false, isNew: true };
    } else {
      pd = { i: i, sx: pt.x, sy: pt.y, moved: false, isNew: false };
    }
    try { cv.setPointerCapture(e.pointerId); } catch (x) {}
    e.stopImmediatePropagation(); e.preventDefault(); draw();
  }, true);
  stage.addEventListener("pointermove", function (e) {
    if (!pd) return;
    var pt = evPos(e), p = vps[pd.i];
    if (!p) { pd = null; return; }
    if (!pd.moved && Math.hypot(pt.x - pd.sx, pt.y - pd.sy) < 6) return;
    pd.moved = true; p.x = pt.x; p.y = pt.y; attach(p, pt);
    draw();
  }, true);
  stage.addEventListener("pointerup", function (e) {
    if (!pd) return;
    var pt = evPos(e), p = vps[pd.i], d = pd; pd = null;
    if (p) {
      if (d.moved) { attach(p, pt); if (!p.a) { p.x = pt.x; p.y = pt.y; } }
      else if (!d.isNew) { if (p.kind === "V") p.kind = "A"; else vps.splice(d.i, 1); }   // tap: V -> A -> delete
    }
    scheduleSave(); draw();
    e.stopImmediatePropagation();
  }, true);
  stage.addEventListener("pointercancel", function () { pd = null; }, true);

  // ---------- top-bar button ----------
  var btn = document.createElement("button");
  btn.id = "btnVAProbe";
  btn.textContent = "\u26A1 V/A";
  function paint() { btn.style.background = mode ? "#0284c7" : ""; }
  btn.onclick = function () {
    mode = !mode; paint();
    if (mode) { var lp = document.getElementById("btnLogicProbe"); if (lp && lp.style.background) lp.click(); }   // modes are exclusive
    if (mode && !vps.length) { vps.push({ kind: "V", a: null, b: null, s: 0.5, x: Math.round(cssW / 2) + 40, y: 110 }); scheduleSave(); }
    draw();
  };
  window.pxAddBar(btn);
  var lp0 = document.getElementById("btnLogicProbe");
  if (lp0) lp0.addEventListener("click", function () { if (lp0.style.background && mode) { mode = false; paint(); draw(); } });

  // restore the V/A probes together with the rest of the saved circuit
  var _load = loadState;
  loadState = function (obj, forceLayout) {
    var ok = _load.apply(this, arguments);
    if (ok) {
      vps.length = 0;
      if (!forceLayout && obj && Array.isArray(obj.vaprobes)) {
        obj.vaprobes.slice(0, MAXP).forEach(function (q) {
          if (!q || typeof q.x !== "number" || typeof q.y !== "number") return;
          vps.push({
            kind: q.kind === "A" ? "A" : "V",
            a: typeof q.a === "string" ? q.a : null, b: typeof q.b === "string" ? q.b : null,
            s: (typeof q.s === "number" && isFinite(q.s)) ? Math.max(0, Math.min(1, q.s)) : 0.5,
            x: q.x, y: q.y
          });
        });
      }
      draw();
    }
    return ok;
  };
})();
'''


# =====================================================================================================================
# v3 helpers: soft transforms (never abort the build) + shared UI helpers (toast / value dialog)
# =====================================================================================================================
WARNINGS = []


def _match_brace(text, open_idx):
    """Index of the '}' that closes the '{' at open_idx (skips strings and comments); -1 if not found."""
    depth, i, n = 0, open_idx, len(text)
    while i < n:
        ch = text[i]
        if ch in "\"'`":
            q = ch
            i += 1
            while i < n and text[i] != q:
                if text[i] == "\\":
                    i += 1
                i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            if j < 0:
                return -1
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            if j < 0:
                return -1
            i = j + 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _hook_branch(text, regex, call, label):
    """Insert `call(var)` as the LAST statement of every `if (X.type === "<name>") { ... }` branch found by regex."""
    matches = list(regex.finditer(text))
    if not matches:
        WARNINGS.append("[%s] drawing branch not found - left unchanged (static drawing stays)" % label)
        return text
    done = 0
    for m in reversed(matches):
        open_idx = m.end() - 1
        close = _match_brace(text, open_idx)
        if close < 0 or close - open_idx > 8000:
            WARNINGS.append("[%s] could not delimit the branch at offset %d - skipped" % (label, m.start()))
            continue
        text = text[:close] + "\n" + call % m.group(1) + "\n" + text[close:]
        done += 1
    if not done:
        return text
    return text


JS_UI_HELPER = r'''
window.pxToast = window.pxToast || function (msg) {
  var el = document.getElementById("pxToast");
  if (!el) {
    el = document.createElement("div"); el.id = "pxToast";
    el.style.cssText = "position:fixed;left:50%;bottom:70px;transform:translateX(-50%);z-index:120;max-width:84%;padding:8px 14px;border-radius:10px;" +
      "background:#0f172a;color:#e2e8f0;border:1px solid #334155;font-size:13px;box-shadow:0 6px 18px rgba(0,0,0,.45);display:none;text-align:center";
    document.body.appendChild(el);
  }
  el.textContent = msg; el.style.display = "block";
  clearTimeout(el.__t); el.__t = setTimeout(function () { el.style.display = "none"; }, 2400);
};
// our own modal (window.prompt is not available in every WebView): onSubmit(text) returns true to close
window.pxAskValue = window.pxAskValue || function (title, hint, initial, onSubmit) {
  var ov = document.getElementById("pxAskOv");
  if (!ov) {
    ov = document.createElement("div"); ov.id = "pxAskOv";
    ov.style.cssText = "display:none;position:fixed;left:0;top:0;right:0;bottom:0;z-index:110;background:rgba(0,0,0,.55);align-items:center;justify-content:center";
    ov.innerHTML =
      '<div style="width:260px;max-width:88%;background:var(--panel,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--line,#334155);border-radius:14px;padding:14px;box-shadow:0 10px 30px rgba(0,0,0,.5);font-size:13px">' +
      '<div id="pxAskT" style="font-weight:bold;margin-bottom:4px"></div><div id="pxAskH" style="color:#94a3b8;font-size:12px;margin-bottom:8px"></div>' +
      '<input id="pxAskI" type="text" inputmode="decimal" autocomplete="off" style="width:100%;box-sizing:border-box;background:#0f172a;color:#e2e8f0;border:1px solid #334155;border-radius:8px;padding:8px;font-size:16px">' +
      '<div style="display:flex;gap:8px;margin-top:10px"><button id="pxAskC" style="flex:1">\u2715</button><button id="pxAskO" class="primary" style="flex:1">OK</button></div></div>';
    document.body.appendChild(ov);
  }
  var inp = ov.querySelector("#pxAskI");
  ov.querySelector("#pxAskT").textContent = title; ov.querySelector("#pxAskH").textContent = hint || "";
  inp.value = initial === undefined || initial === null ? "" : String(initial);
  function close() { ov.style.display = "none"; }
  function ok() { if (onSubmit(inp.value) !== false) close(); }
  ov.querySelector("#pxAskC").onclick = close;
  ov.querySelector("#pxAskO").onclick = ok;
  inp.onkeydown = function (e) { if (e.key === "Enter") { e.preventDefault(); ok(); } else if (e.key === "Escape") close(); };
  ov.style.display = "flex";
  setTimeout(function () { try { inp.focus(); inp.select(); } catch (x) {} }, 30);
};
// terminal keys of a component. Heuristic: wire-endpoint keys that start with the component id followed by a separator
// ("R1:0", "R1_a" ...). Override window.pxPinKeys(c) if your keys look different.
window.pxPinKeys = window.pxPinKeys || function (c) {
  var out = [], seen = {}, id = String(c.id);
  function mine(k) { return typeof k === "string" && k.indexOf(id) === 0 && (k.length === id.length || !/[A-Za-z0-9]/.test(k.charAt(id.length))); }
  wires.forEach(function (w) { [w.a, w.b].forEach(function (k) { if (mine(k) && !seen[k]) { seen[k] = 1; out.push(k); } }); });
  out.sort(function (p, q) { return p.localeCompare(q, undefined, { numeric: true }); });
  return out;
};
'''

# =====================================================================================================================
# Feature 7: Properties editor (tap a part -> small pencil icon, or long-press -> value dialog)
# =====================================================================================================================
MARK_PROPS = "/*PROTEUS_PROPS*/"

PROPS_JS = MARK_PROPS + r'''
(function () {
  if (window.__pxProps) return; window.__pxProps = 1;
''' + JS_UI_HELPER + r'''
  var LP_MS = 550, IR = 11, press = null, hit = null;

  function compOf(r) {
    if (!r) return null;
    if (typeof r === "object") return r;
    if (typeof r === "string") return findComp(r);
    if (typeof r === "number" && r >= 0) return comps[r] || null;
    return null;
  }
  function editable(c) {
    var T = c && TYPES[c.type];
    return !!(T && Array.isArray(T.vals) && T.vals.length && typeof T.vals[0] === "number" && typeof c.val === "number");
  }
  // "4.7k" -> 4700, "2M" -> 2e6, "0,5" -> 0.5
  function parseNum(s) {
    s = String(s).trim().replace(",", ".");
    var m = /^(-?\d*\.?\d+(?:e[+-]?\d+)?)\s*([kKM]?)$/.exec(s);
    if (!m) return NaN;
    var v = parseFloat(m[1]);
    if (m[2] === "k" || m[2] === "K") v *= 1e3; else if (m[2] === "M") v *= 1e6;
    return v;
  }
  function openEditor(c) {
    var T = TYPES[c.type];
    if (!editable(c)) { pxToast(t("هذا العنصر لا يملك قيمة رقمية", "This part has no numeric value")); return; }
    var title = (AR ? T.ar : T.en) + " \u00B7 " + c.id;
    var hint = t("اكتب القيمة (مثال 4.7k)", "Type a value (e.g. 4.7k)") + " \u2014 " + t("جاهز: ", "presets: ") + T.vals.slice(0, 6).join(", ");
    pxAskValue(title, hint, c.val, function (txt) {
      var v = parseNum(txt);
      var allPos = T.vals.every(function (x) { return x > 0; });
      if (!isFinite(v) || Math.abs(v) > 1e9 || (allPos && v <= 0)) { pxToast(t("قيمة غير صالحة", "Invalid value")); return false; }
      snap();
      c.val = v; c.pxCustom = T.vals.indexOf(v) < 0;
      sel = { kind: "comp", id: c.id };
      recompute(); scheduleSave();
      pxToast(c.id + " = " + v);
      return true;
    });
    var inp = document.getElementById("pxAskI"); if (inp) inp.setAttribute("inputmode", "decimal");
  }
  window.pxOpenValueEditor = openEditor;

  function drawPencil() {
    hit = null;
    if (!sel || sel.kind !== "comp") return;
    var c = findComp(sel.id); if (!c || !editable(c)) return;
    var px = c.x + 34, py = c.y - 36;
    ctx.save();
    ctx.beginPath(); ctx.arc(px, py, IR, 0, Math.PI * 2); ctx.fillStyle = "rgba(15,23,42,.95)"; ctx.fill();
    ctx.lineWidth = 2; ctx.strokeStyle = "#38bdf8"; ctx.stroke();
    ctx.fillStyle = "#38bdf8"; ctx.font = "bold 13px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText("\u270E", px, py + 1);
    ctx.restore();
    hit = { x: px, y: py, id: c.id };
  }
  var _draw = draw;
  draw = function () { _draw(); drawPencil(); };

  function cancelPress() { if (press) { clearTimeout(press.timer); press = null; } }
  var stg = cv.parentNode;
  stg.addEventListener("pointerdown", function (e) {
    if (e.target !== cv) return;
    var pt = evPos(e);
    if (hit && Math.hypot(pt.x - hit.x, pt.y - hit.y) <= IR + 6) {
      var c0 = findComp(hit.id);
      if (c0) { e.stopImmediatePropagation(); e.preventDefault(); openEditor(c0); }
      return;
    }
    cancelPress();
    var c = compOf(hitComp(pt));
    if (c && editable(c)) {
      press = { id: c.id, x: e.clientX, y: e.clientY, timer: setTimeout(function () {
        var cc = press ? findComp(press.id) : null; press = null;
        if (cc) { sel = { kind: "comp", id: cc.id }; draw(); openEditor(cc); }
      }, LP_MS) };
    }
  }, true);
  stg.addEventListener("pointermove", function (e) { if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 8) cancelPress(); }, true);
  stg.addEventListener("pointerup", cancelPress, true);
  stg.addEventListener("pointercancel", cancelPress, true);

  // custom values survive a reload (sanitizeState would snap them to the nearest preset)
  var _load = loadState;
  loadState = function (obj, forceLayout) {
    var ok = _load.apply(this, arguments);
    if (ok && !forceLayout && obj && Array.isArray(obj.comps)) {
      obj.comps.forEach(function (oc) {
        var c = oc && findComp(oc.id), v = oc && Number(oc.val);
        if (c && oc.pxCustom && isFinite(v) && editable(c)) { c.val = v; c.pxCustom = true; }
      });
      recompute();
    }
    return ok;
  };
})();
'''

# =====================================================================================================================
# Feature 8: Interactive 7-segment / LCD (hooked at the end of the existing drawing branches)
# =====================================================================================================================
MARK_SEVEN = "/*PROTEUS_SEVENSEG*/"

SEVEN_JS = MARK_SEVEN + r'''
(function () {
  if (window.__pxSeven) return; window.__pxSeven = 1;
  var DIG = [[1,1,1,1,1,1,0],[0,1,1,0,0,0,0],[1,1,0,1,1,0,1],[1,1,1,1,0,0,1],[0,1,1,0,0,1,1],
             [1,0,1,1,0,1,1],[1,0,1,1,1,1,1],[1,1,1,0,0,0,0],[1,1,1,1,1,1,1],[1,1,1,1,0,1,1]];
  var SEGS = [[-10,-16,8,-16],[10,-14,10,-2],[10,2,10,14],[-10,16,8,16],[-12,2,-12,14],[-12,-14,-12,-2],[-10,0,8,0]];
  function pinWired(c, pin) {
    var k = c.id + "." + pin;
    return wires.some(function (w) { return !w.cut && (w.a === k || w.b === k); });
  }
  // digit = rounded voltage between pin c and pin b (only when pin c is wired; otherwise the static c.val is shown)
  window.pxSevenDyn = function (c) {
    if (!sim || !sim.ok || !pinWired(c, "c")) return;
    var v = sim.nodeV(c.id + ".c") - sim.nodeV(c.id + ".b");
    var d = Math.max(0, Math.min(9, Math.round(Math.abs(v))));
    var lit = Math.abs(sim.V[c.id]) > 2;
    ctx.save();
    ctx.fillStyle = "#0f172a"; ctx.fillRect(-20, -22, 40, 44); ctx.strokeStyle = "#64748b"; ctx.lineWidth = 1.5; ctx.strokeRect(-20, -22, 40, 44);
    ctx.lineWidth = 3; ctx.lineCap = "round";
    for (var k = 0; k < 7; k++) {
      ctx.strokeStyle = (lit && DIG[d][k]) ? "#ef4444" : "#3b1d24";
      ctx.beginPath(); ctx.moveTo(SEGS[k][0], SEGS[k][1]); ctx.lineTo(SEGS[k][2], SEGS[k][3]); ctx.stroke();
    }
    ctx.restore();
  };
  window.pxLcdDyn = function (c) {
    if (!sim || !sim.ok || Math.abs(sim.V[c.id]) <= 3.0) return;
    ctx.save();
    ctx.fillStyle = "#22c55e"; ctx.fillRect(-38, -22, 76, 44); ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 1.5; ctx.strokeRect(-38, -22, 76, 44);
    ctx.fillStyle = "#0f172a"; ctx.font = "bold 10px monospace"; ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
    ctx.fillText("READY", -34, -5);
    ctx.fillText("V=" + Math.abs(sim.V[c.id]).toFixed(2), -34, 12);
    ctx.restore();
  };
})();
'''

# =====================================================================================================================
# Feature 9: Netlist export (top-bar button)
# =====================================================================================================================
MARK_NET = "/*PROTEUS_NETLIST*/"

NET_JS = MARK_NET + r'''
(function () {
  if (window.__pxNet) return; window.__pxNet = 1;
''' + JS_BAR_HELPER + JS_UI_HELPER + r'''
  function fmt(v) { return (typeof v === "number" && isFinite(v)) ? String(+v.toPrecision(8)) : String(v); }
  window.pxBuildNetlist = function () {
    var nm = nodeMap(comps, wires), gnd = -1, i;
    for (i = 0; i < comps.length; i++) { if (isSource(comps[i])) { gnd = nm.node[comps[i].id + ".b"]; break; } }
    if (gnd < 0 && comps.length) gnd = nm.node[comps[0].id + ".b"];
    var num = {}, next = 1, members = {};
    function nn(key) {
      var k = nm.node[key]; if (k === undefined) return "?";
      var s = (k === gnd) ? "0" : (num[k] || (num[k] = next++));
      (members[s] = members[s] || []).push(key);
      return String(s);
    }
    var out = "* ZEVOX netlist (node 0 = ground)\n* " + new Date().toISOString() + "\n\n";
    comps.forEach(function (c) {
      var type = ALIAS[c.type] || c.type, pins = termList(c), nodes = pins.map(function (p) { return nn(c.id + "." + p); });
      var v = c.val, line;
      if (type === "resistor") line = c.id + " " + nodes[0] + " " + nodes[1] + " " + fmt(v);
      else if (type === "capacitor") line = c.id + " " + nodes[0] + " " + nodes[1] + " " + fmt(v / 1e6);
      else if (type === "inductor") line = c.id + " " + nodes[0] + " " + nodes[1] + " " + fmt(v / 1e3);
      else if (type === "battery") line = c.id + " " + nodes[0] + " " + nodes[1] + " DC " + fmt(v);
      else line = c.id + " " + nodes.join(" ") + " " + type + (v !== undefined && v !== 0 ? " " + fmt(v) : "");
      out += line + "\n";
    });
    out += "\n* Nets\n";
    Object.keys(members).sort(function (a, b) { return a - b; }).forEach(function (n) { out += "* N" + n + ": " + members[n].join(" ") + "\n"; });
    var cuts = wires.filter(function (w) { return w.cut; }).length;
    if (cuts) out += "\n* " + cuts + " wire(s) cut by fault injection were ignored\n";
    return out + "\n.end\n";
  };
  var btn = document.createElement("button");
  btn.id = "btnNetlist";
  btn.textContent = "Netlist \u{1F4C4}";
  btn.onclick = function () {
    if (!comps.length) { setStatus("warn", t("الدائرة فارغة!", "Circuit is empty!")); return; }
    var ok = saveFile("circuit.net", "text/plain;charset=utf-8;", window.pxBuildNetlist(), false);
    setStatus(ok ? "ok" : "bad", ok ? t("تم تصدير Netlist.", "Netlist exported.") : t("تعذّر حفظ الملف.", "Could not save the file."));
    pxToast(ok ? "Netlist \u2713" : "Netlist \u2717");
  };
  window.pxAddBar(btn);
})();
'''

# =====================================================================================================================
# Feature 10: Scope cursors T1 / T2
# =====================================================================================================================
MARK_CUR = "/*PROTEUS_CURSORS*/"

CUR_JS = MARK_CUR + r'''
(function () {
  if (window.__pxCur) return; window.__pxCur = 1;
''' + JS_BAR_HELPER + r'''
  var cur = scope.cur = { on: false, f1: 0.3, f2: 0.7 }, dragK = null, COL = { f1: "#f472b6", f2: "#a3e635" };
  function clamp01(x) { return Math.max(0, Math.min(1, x)); }

  // timestamps (real ms) aligned with the sample arrays, so dT can be converted to simulated time
  var _samp = sampleScope;
  sampleScope = function () {
    _samp();
    var n = Math.max(scope.probeA.data.length, scope.probeB.data.length);
    scope.stamps = scope.stamps || [];
    if (!scope.visible || !n) { scope.stamps = []; return; }
    scope.stamps.push(performance.now());
    while (scope.stamps.length > n) scope.stamps.shift();
  };
  function idxOf(f) { return Math.round(clamp01(f) * (scope.maxData - 1)); }
  function stampAt(j) { var s = scope.stamps || []; return s.length ? s[Math.min(j, s.length - 1)] : null; }
  function valAt(p, j) { return (p.data && j < p.data.length) ? p.data[j] : null; }
  function fmtV(v) { return v === null ? "--" : (Math.abs(v) < 1 ? (v * 1000).toFixed(0) + "mV" : v.toFixed(2) + "V"); }
  function fmtT(s) { return s < 1e-3 ? (s * 1e6).toFixed(0) + "\u00B5s" : s < 1 ? (s * 1e3).toFixed(1) + "ms" : s.toFixed(2) + "s"; }
  function fmtF(f) { return f >= 1e3 ? (f / 1e3).toFixed(2) + "kHz" : f.toFixed(1) + "Hz"; }

  function drawCur() {
    if (!cur.on || !scope.visible) return;
    ctx.save();
    [["f1", "T1"], ["f2", "T2"]].forEach(function (k) {
      var x = scope.x + cur[k[0]] * scope.w;
      ctx.strokeStyle = COL[k[0]]; ctx.lineWidth = 1.5; ctx.setLineDash([5, 4]);
      ctx.beginPath(); ctx.moveTo(x, scope.y); ctx.lineTo(x, scope.y + scope.h); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = COL[k[0]]; ctx.beginPath(); ctx.arc(x, scope.y, 6, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#0f172a"; ctx.font = "bold 8px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(k[1], x, scope.y + 0.5);
    });
    var j1 = idxOf(cur.f1), j2 = idxOf(cur.f2), s1 = stampAt(j1), s2 = stampAt(j2), dT = null;
    if (s1 !== null && s2 !== null && s1 !== s2) dT = Math.abs(s2 - s1) / 1000 * TIME_SCALE;
    var l1 = "\u0394T=" + (dT ? fmtT(dT) : "--") + "  f=" + (dT ? fmtF(1 / dT) : "--");
    var l2 = "CH1 V1=" + fmtV(valAt(scope.probeA, j1)) + " V2=" + fmtV(valAt(scope.probeA, j2));
    ctx.font = "bold 10px monospace"; ctx.textBaseline = "alphabetic"; ctx.textAlign = "left"; ctx.fillStyle = "#e2e8f0";
    ctx.fillText(l1, scope.x + 2, scope.y + scope.h + 13); ctx.fillText(l2, scope.x + 2, scope.y + scope.h + 25);
    ctx.restore();
  }
  var _draw = draw;
  draw = function () { _draw(); drawCur(); };

  var stg = cv.parentNode;
  stg.addEventListener("pointerdown", function (e) {
    if (!cur.on || !scope.visible || e.target !== cv) return;
    var pt = evPos(e);
    if (pt.y < scope.y - 12 || pt.y > scope.y + scope.h + 12) return;
    var d1 = Math.abs(pt.x - (scope.x + cur.f1 * scope.w)), d2 = Math.abs(pt.x - (scope.x + cur.f2 * scope.w));
    if (Math.min(d1, d2) > 16) return;
    dragK = d1 <= d2 ? "f1" : "f2";
    try { cv.setPointerCapture(e.pointerId); } catch (x) {}
    e.stopImmediatePropagation(); e.preventDefault();
  }, true);
  stg.addEventListener("pointermove", function (e) {
    if (!dragK) return;
    cur[dragK] = clamp01((evPos(e).x - scope.x) / scope.w); draw();
  }, true);
  function end() { if (dragK) { dragK = null; scheduleSave(); } }
  stg.addEventListener("pointerup", end, true);
  stg.addEventListener("pointercancel", end, true);

  // saved together with the scope state
  var _ss = scopeState;
  scopeState = function () { var o = _ss(); o.cur = { on: !!cur.on, f1: cur.f1, f2: cur.f2 }; return o; };
  var _load = loadState;
  loadState = function (obj) {
    var ok = _load.apply(this, arguments), q = obj && obj.scope && obj.scope.cur;
    if (ok) {
      cur.on = !!(q && q.on); cur.f1 = q && isFinite(q.f1) ? clamp01(q.f1) : 0.3; cur.f2 = q && isFinite(q.f2) ? clamp01(q.f2) : 0.7;
      paint(); draw();
    }
    return ok;
  };

  var btn = document.createElement("button");
  btn.id = "btnScopeCur";
  btn.textContent = "\u27F7 T1/T2";
  function paint() { btn.style.background = cur.on ? "#0284c7" : ""; }
  btn.onclick = function () {
    cur.on = !cur.on;
    if (cur.on && !scope.visible) { var sb = document.getElementById("btnScopeLegacy"); if (sb) sb.click(); }
    paint(); draw(); scheduleSave();
  };
  window.pxAddBar(btn);
  paint();
})();
'''

# =====================================================================================================================
# Feature 11: Component labels (Rename pill next to the properties pencil)
# =====================================================================================================================
MARK_RENAME = "/*PROTEUS_RENAME*/"

RENAME_JS = MARK_RENAME + r'''
(function () {
  if (window.__pxRename) return; window.__pxRename = 1;
''' + JS_UI_HELPER + r'''
  var PW = 50, PH = 20, pill = null;
  function fixKey(k, old, nu) {
    if (typeof k !== "string") return k;
    var i = k.indexOf(".");
    return (i > 0 && k.slice(0, i) === old) ? nu + k.slice(i) : k;
  }
  window.pxRenameComp = function (c, nu) {
    if (!/^[A-Za-z][A-Za-z0-9_-]{0,15}$/.test(nu)) return t("الاسم: حروف/أرقام فقط (بحد أقصى 16، يبدأ بحرف)", "Name: letters/digits only (max 16, starts with a letter)");
    var other = findComp(nu);
    if (other && other !== c) return t("الاسم مستخدم", "Name already in use");
    if (nu === c.id) return "";
    snap();
    var old = c.id; c.id = nu;
    wires.forEach(function (w) { w.a = fixKey(w.a, old, nu); w.b = fixKey(w.b, old, nu); });
    [meter.probeA, meter.probeB, scope.probeA, scope.probeB].forEach(function (p) { p.key = fixKey(p.key, old, nu); });
    (window.proteusProbes || []).forEach(function (p) { p.key = fixKey(p.key, old, nu); });
    (window.proteusVAProbes || []).forEach(function (p) { p.a = fixKey(p.a, old, nu); p.b = fixKey(p.b, old, nu); });
    if (typeof pending === "string") pending = fixKey(pending, old, nu);
    sel = { kind: "comp", id: nu };
    try { if (typeof scpClearData === "function") { scpClearData(); scp.tid = null; } } catch (e) {}
    recompute(); scheduleSave();
    return "";
  };
  function openRename(c) {
    pxAskValue(t("اسم العنصر", "Component name"), t("حروف وأرقام، يبدأ بحرف", "Letters/digits, starts with a letter"), c.id, function (txt) {
      var err = window.pxRenameComp(c, String(txt).trim());
      if (err) { pxToast(err); return false; }
      pxToast(t("تم تغيير الاسم", "Renamed"));
      return true;
    });
    var inp = document.getElementById("pxAskI"); if (inp) inp.setAttribute("inputmode", "text");
  }
  function drawPill() {
    pill = null;
    if (!sel || sel.kind !== "comp") return;
    var c = findComp(sel.id); if (!c) return;
    var x = c.x - 76, y = c.y - 46;
    ctx.save();
    ctx.beginPath(); ctx.moveTo(x + 8, y); ctx.arcTo(x + PW, y, x + PW, y + PH, 8); ctx.arcTo(x + PW, y + PH, x, y + PH, 8);
    ctx.arcTo(x, y + PH, x, y, 8); ctx.arcTo(x, y, x + PW, y, 8); ctx.closePath();
    ctx.fillStyle = "rgba(15,23,42,.95)"; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = "#a78bfa"; ctx.stroke();
    ctx.fillStyle = "#a78bfa"; ctx.font = "bold 11px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(t("اسم", "Rename"), x + PW / 2, y + PH / 2 + 1);
    ctx.restore();
    pill = { x: x, y: y, id: c.id };
  }
  var _draw = draw;
  draw = function () { _draw(); drawPill(); };
  cv.parentNode.addEventListener("pointerdown", function (e) {
    if (e.target !== cv || !pill) return;
    var pt = evPos(e);
    if (pt.x >= pill.x - 4 && pt.x <= pill.x + PW + 4 && pt.y >= pill.y - 4 && pt.y <= pill.y + PH + 4) {
      var c = findComp(pill.id);
      if (c) { e.stopImmediatePropagation(); e.preventDefault(); openRename(c); }
    }
  }, true);
})();
'''

# =====================================================================================================================
# Feature 12: Simulation speed 0.1x / 1x / 10x
# =====================================================================================================================
MARK_SPEED = "/*PROTEUS_SPEED*/"

SPEED_JS = MARK_SPEED + r'''
(function () {
  if (window.__pxSpeed) return; window.__pxSpeed = 1;
''' + JS_BAR_HELPER + r'''
  var BASE = TIME_SCALE, btns = [];
  function paint() { btns.forEach(function (b) { b.style.background = Math.abs(TIME_SCALE - BASE * b.__f) < 1e-12 ? "#0284c7" : ""; }); }
  [0.1, 1, 10].forEach(function (f) {
    var b = document.createElement("button");
    b.id = "btnSpeed" + String(f).replace(".", "_"); b.__f = f; b.textContent = f + "x";
    b.onclick = function () {
      TIME_SCALE = BASE * f;
      scope.probeA.data = []; scope.probeB.data = []; scope.stamps = [];
      try { if (typeof scpClearData === "function") scpClearData(); } catch (e) {}
      paint(); recompute();
    };
    btns.push(b); window.pxAddBar(b);
  });
  paint();
})();
'''

# =====================================================================================================================
# Feature 13: Mirroring (Flip)
# =====================================================================================================================
MARK_MIRROR = "/*PROTEUS_MIRROR*/"

MIRROR_JS = MARK_MIRROR + r'''
(function () {
  if (window.__pxMirror) return; window.__pxMirror = 1;
  var proto = CanvasRenderingContext2D.prototype;
  // terminals follow the mirror (screen-space reflection about the part's vertical axis)
  var _tp = termPos;
  termPos = function (c, which) {
    var p = _tp(c, which);
    return (c && c.flipX) ? { x: 2 * c.x - p.x, y: p.y } : p;
  };
  // drawing: mirrored, but text stays readable
  var _dc = drawComp;
  drawComp = function (c) {
    if (!c || !c.flipX) return _dc(c);
    ctx.save(); ctx.translate(c.x * 2, 0); ctx.scale(-1, 1);
    ctx.fillText = function (s, x, y, mw) {
      var a = ctx.textAlign;
      ctx.save(); ctx.translate(x, y); ctx.scale(-1, 1);
      ctx.textAlign = (a === "left" || a === "start") ? "right" : (a === "right" || a === "end") ? "left" : a;
      proto.fillText.call(ctx, s, 0, 0);
      ctx.restore();
    };
    try { _dc(c); } finally { delete ctx.fillText; ctx.restore(); }
  };
  // saved with the circuit (serialize() writes comps as-is; sanitizeState drops unknown fields, so restore here)
  var _load = loadState;
  loadState = function (obj, forceLayout) {
    var ok = _load.apply(this, arguments);
    if (ok && !forceLayout && obj && Array.isArray(obj.comps)) {
      obj.comps.forEach(function (oc) { var c = oc && findComp(oc.id); if (c && oc.flipX) c.flipX = 1; });
      draw();
    }
    return ok;
  };
  var tools = document.getElementById("tools"), del = document.getElementById("btnDel");
  var btn = document.createElement("button");
  btn.id = "btnFlip"; btn.textContent = "\u21C6 " + (AR ? "عكس" : "Flip");
  btn.onclick = function () {
    if (!sel || sel.kind !== "comp") { pxToast(t("اختر عنصراً أولاً", "Select a part first")); return; }
    var c = findComp(sel.id); if (!c) return;
    snap(); c.flipX = c.flipX ? 0 : 1;
    recompute(); scheduleSave();
  };
  if (tools) { if (del && del.parentNode === tools) tools.insertBefore(btn, del); else tools.appendChild(btn); }
  window.pxToast = window.pxToast || function () {};
})();
'''

# =====================================================================================================================
# Feature 14: Net highlighting
# =====================================================================================================================
MARK_NETHL = "/*PROTEUS_NETHL*/"

NETHL_JS = MARK_NETHL + r'''
(function () {
  if (window.__pxNetHl) return; window.__pxNetHl = 1;
  var wirePath = (typeof pxWirePath === "function") ? pxWirePath : function (w) {
    var a = keyPos(w.a), b = keyPos(w.b); return (a && b) ? [a, b] : null;
  };
  // every wire / terminal connected (through intact wires) to wire #i
  window.pxNetOfWire = function (i) {
    var s = wires[i]; if (!s || s.cut) return null;
    var keys = {}, inNet = {}, changed = true;
    keys[s.a] = 1; keys[s.b] = 1; inNet[i] = 1;
    while (changed) {
      changed = false;
      wires.forEach(function (w, k) {
        if (w.cut || inNet[k]) return;
        if (keys[w.a] || keys[w.b]) { inNet[k] = 1; keys[w.a] = 1; keys[w.b] = 1; changed = true; }
      });
    }
    return { wires: Object.keys(inNet).map(Number), keys: Object.keys(keys) };
  };
  function drawNet() {
    if (!sel || sel.kind !== "wire") return;
    var net = window.pxNetOfWire(sel.i); if (!net) return;
    ctx.save(); ctx.lineCap = "round"; ctx.lineJoin = "round";
    net.wires.forEach(function (k) {
      var P = wirePath(wires[k]); if (!P) return;
      ctx.beginPath(); ctx.moveTo(P[0].x, P[0].y);
      for (var j = 1; j < P.length; j++) ctx.lineTo(P[j].x, P[j].y);
      ctx.shadowColor = "#22d3ee"; ctx.shadowBlur = 12; ctx.lineWidth = 6; ctx.strokeStyle = "rgba(34,211,238,.55)"; ctx.stroke();
    });
    ctx.shadowBlur = 0; ctx.lineWidth = 2; ctx.strokeStyle = "#22d3ee";
    net.keys.forEach(function (k) {
      var p = keyPos(k); if (!p) return;
      ctx.beginPath(); ctx.arc(p.x, p.y, 8, 0, Math.PI * 2); ctx.stroke();
    });
    var v = null; try { v = (sim && sim.ok) ? sim.nodeV(wires[sel.i].a) : null; } catch (e) {}
    var txt = t("شبكة", "Net") + " \u00B7 " + net.keys.length + " " + t("طرف", "pins") + (typeof v === "number" ? " \u00B7 " + v.toFixed(2) + "V" : "");
    ctx.font = "bold 12px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
    var tw = ctx.measureText(txt).width + 16, x = cssW / 2;
    ctx.fillStyle = "rgba(15,23,42,.92)"; ctx.fillRect(x - tw / 2, 24, tw, 22);
    ctx.strokeStyle = "#22d3ee"; ctx.strokeRect(x - tw / 2, 24, tw, 22);
    ctx.fillStyle = "#22d3ee"; ctx.fillText(txt, x, 39);
    ctx.restore();
  }
  var _draw = draw;
  draw = function () { _draw(); drawNet(); };
})();
'''

# =====================================================================================================================
# Feature 15: Fault injection (cut wires)
# =====================================================================================================================
MARK_FAULT = "/*PROTEUS_FAULT*/"

FAULT_JS = MARK_FAULT + r'''
(function () {
  if (window.__pxFault) return; window.__pxFault = 1;
''' + JS_BAR_HELPER + JS_UI_HELPER + r'''
  var mode = false;
  var wirePath = (typeof pxWirePath === "function") ? pxWirePath : function (w) {
    var a = keyPos(w.a), b = keyPos(w.b); return (a && b) ? [a, b] : null;
  };
  // the solver, netlist and SPICE export all build nets through nodeMap(): a cut wire simply does not connect
  var _nm = nodeMap;
  nodeMap = function (cs, ws) {
    return _nm(cs, (ws || []).filter(function (w) { return !(w && w.cut); }));
  };
  function midpoint(P) {
    var L = 0, i;
    for (i = 1; i < P.length; i++) L += Math.hypot(P[i].x - P[i - 1].x, P[i].y - P[i - 1].y);
    var d = L / 2;
    for (i = 1; i < P.length; i++) {
      var seg = Math.hypot(P[i].x - P[i - 1].x, P[i].y - P[i - 1].y);
      if (d <= seg || i === P.length - 1) { var f = seg ? Math.min(1, d / seg) : 0; return { x: P[i - 1].x + (P[i].x - P[i - 1].x) * f, y: P[i - 1].y + (P[i].y - P[i - 1].y) * f }; }
      d -= seg;
    }
    return P[0];
  }
  function drawFault() {
    var any = wires.some(function (w) { return w.cut; });
    if (!any && !mode) return;
    ctx.save(); ctx.lineCap = "round"; ctx.lineJoin = "round";
    wires.forEach(function (w) {
      if (!w.cut) return;
      var P = wirePath(w); if (!P) return;
      ctx.beginPath(); ctx.moveTo(P[0].x, P[0].y);
      for (var j = 1; j < P.length; j++) ctx.lineTo(P[j].x, P[j].y);
      ctx.setLineDash([6, 5]); ctx.lineWidth = 3; ctx.strokeStyle = "#ef4444"; ctx.stroke(); ctx.setLineDash([]);
      var m = midpoint(P);
      ctx.fillStyle = "rgba(15,23,42,.95)"; ctx.beginPath(); ctx.arc(m.x, m.y, 9, 0, Math.PI * 2); ctx.fill();
      ctx.lineWidth = 2.5; ctx.beginPath(); ctx.moveTo(m.x - 5, m.y - 5); ctx.lineTo(m.x + 5, m.y + 5); ctx.moveTo(m.x + 5, m.y - 5); ctx.lineTo(m.x - 5, m.y + 5); ctx.stroke();
    });
    if (mode) {
      ctx.fillStyle = "#f87171"; ctx.font = "11px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
      ctx.fillText(t("عطل: المس سلكاً لقطعه أو إعادته", "Fault: tap a wire to cut / restore it"), cssW / 2, 14);
    }
    ctx.restore();
  }
  var _draw = draw;
  draw = function () { _draw(); drawFault(); };

  cv.parentNode.addEventListener("pointerdown", function (e) {
    if (!mode || e.target !== cv) return;
    var i = hitWire(evPos(e));
    if (i < 0) return;
    e.stopImmediatePropagation(); e.preventDefault();
    snap();
    wires[i].cut = !wires[i].cut;
    if (!wires[i].cut) delete wires[i].cut;
    recompute(); scheduleSave();
    pxToast(wires[i] && wires[i].cut ? t("تم قطع السلك", "Wire cut") : t("أُعيد السلك", "Wire restored"));
  }, true);

  // saved with the circuit (sanitizeState keeps only a/b, so restore the flag here)
  var _load = loadState;
  loadState = function (obj, forceLayout) {
    var ok = _load.apply(this, arguments);
    if (ok && !forceLayout && obj && Array.isArray(obj.wires)) {
      var any = false;
      obj.wires.forEach(function (ow) {
        if (!ow || !ow.cut) return;
        wires.forEach(function (w) { if (w.a === ow.a && w.b === ow.b) { w.cut = true; any = true; } });
      });
      if (any) recompute();
    }
    return ok;
  };

  var btn = document.createElement("button");
  btn.id = "btnFault";
  btn.textContent = "\u26A0 " + (AR ? "عطل" : "Fault");
  function paint() { btn.style.background = mode ? "#b91c1c" : ""; }
  btn.onclick = function () {
    mode = !mode; paint();
    if (mode) {                       // modes are exclusive
      ["btnVAProbe", "btnLogicProbe"].forEach(function (id) { var b = document.getElementById(id); if (b && b.style.background) b.click(); });
    }
    draw();
  };
  ["btnVAProbe", "btnLogicProbe"].forEach(function (id) {
    var b = document.getElementById(id);
    if (b) b.addEventListener("click", function () { if (mode && b.style.background) { mode = false; paint(); draw(); } });
  });
  window.pxAddBar(btn);
})();
'''

# =====================================================================================================================
# Driver
# =====================================================================================================================
def _hook_in_func(text, fn_sig, regex, call, label):
    """Like _hook_branch, but only inside one function body (so simulate() etc. are never touched)."""
    i = text.find(fn_sig)
    if i < 0:
        WARNINGS.append("[%s] function %s not found - static drawing stays" % (label, fn_sig))
        return text
    ob = text.index("{", i)
    cb = _match_brace(text, ob)
    if cb < 0:
        WARNINGS.append("[%s] could not delimit %s - static drawing stays" % (label, fn_sig))
        return text
    return text[:i] + _hook_branch(text[i:cb + 1], regex, call, label) + text[cb + 1:]


SEVEN_EDITS = [
    lambda text: _hook_in_func(text, "function drawComp(c) {",
                               re.compile(r'else if \((\w+)\.type === "seven_seg"\) \{'), "if (window.pxSevenDyn) pxSevenDyn(%s);", "7-seg"),
    lambda text: _hook_in_func(text, "function drawComp(c) {",
                               re.compile(r'else if \((\w+)\.type === "lcd_16x2"\) \{'), "if (window.pxLcdDyn) pxLcdDyn(%s);", "LCD"),
]

FEATURES = [
    ("1 Signal generator",   MARK_GEN,    GEN_EDITS,       GEN_JS),
    ("2 Logic analyzer",     MARK_LOGIC,  LOGIC_EDITS,     LOGIC_JS),
    ("3 Wire colors",        MARK_WIRE,   WIRE_EDITS,      WIRE_JS),
    ("4 Logic probes",       MARK_PROBE,  PROBE_EDITS,     PROBE_JS),
    ("5 Orthogonal wires",   MARK_ORTHO,  ORTHO_EDITS,     ORTHO_JS),
    ("6 V/A probes",         MARK_VAPROBE, VAPROBE_EDITS,  VAPROBE_JS),
    ("7 Properties editor",  MARK_PROPS,  [],              PROPS_JS),
    ("8 7-seg / LCD",        MARK_SEVEN,  SEVEN_EDITS,     SEVEN_JS),
    ("9 Netlist export",     MARK_NET,    [],              NET_JS),
    ("10 Scope cursors",     MARK_CUR,    [],              CUR_JS),
    ("11 Rename",            MARK_RENAME, [],              RENAME_JS),
    ("12 Simulation speed",  MARK_SPEED,  [],              SPEED_JS),
    ("13 Mirroring",         MARK_MIRROR, [],              MIRROR_JS),
    ("14 Net highlight",     MARK_NETHL,  [],              NETHL_JS),
    ("15 Fault injection",   MARK_FAULT,  [],              FAULT_JS),
]


UI_MARK = "<!--ZV_UI_SHEET-->"
UI_BLOCK = UI_MARK + r"""
<style>
.zvu-off{display:none!important}
#zvuBtn{order:-1;flex:none;min-height:44px;padding:0 12px;border:0;border-radius:10px;background:#2563eb;color:#fff;font-weight:700}
#zvuSheet{position:fixed;left:0;right:0;bottom:0;max-height:65vh;overflow:auto;z-index:2147483000;background:#111c2e;color:#fff;border-radius:18px 18px 0 0;box-shadow:0 -8px 30px #0009;padding:12px 12px calc(12px + env(safe-area-inset-bottom,0px));display:none}
#zvuSheet h4{margin:12px 4px 6px;font-size:13px;color:#93c5fd}
#zvuSheet .g{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px}
#zvuSheet button{min-height:48px;border:1px solid #334155;border-radius:10px;background:#1e293b;color:#fff;font-size:14px}
</style>
<script>
(function(){
  var sheet=document.createElement('div'), btn=document.createElement('button');
  sheet.id='zvuSheet'; btn.id='zvuBtn'; btn.type='button';
  var names={'zv67-open':['المنطق الرقمي','Digital Logic'],'zv68-open':['منطق المخطط','Schematic Logic'],
    'zv69open':['الحافلات الرقمية','Digital Buses'],'zv70-open':['المنطق التسلسلي','Sequential Logic'],
    'zv71-open':['الشرائح الرقمية','Digital ICs'],'zv72-open':['ربط الأطراف','Pin Bridge'],
    'zv75-open':['أرجل الشرائح','IC Pinout'],'zv76-open':['قائمة الشبكات','Netlist'],
    'zv77-open':['فحص ERC','ERC Check'],'zv78-open':['تتبع الإشارة','Signal Trace']};
  function ar(){ return typeof AR!=='undefined' && !!AR; }
  function floating(){
    return [].filter.call(document.body.children,function(e){
      if(e===sheet||e===btn) return false;
      if(e.id==='zvAddonMenu') return true;
      return e.tagName==='BUTTON' && (e.classList.contains('zvu-off')||(getComputedStyle(e).position==='fixed'&&getComputedStyle(e).display!=='none'));
    });
  }
  function tidy(){
    floating().forEach(function(e){ e.classList.add('zvu-off'); });
    [].forEach.call(document.body.children,function(e){
      if(e.tagName==='DIV' && e.textContent.indexOf('metal fn:')===0) e.classList.add('zvu-off');
    });
    var label='🧰'; btn.setAttribute('aria-label',ar()?'الأدوات':'Tools'); if(btn.textContent!==label) btn.textContent=label;
  }
  function render(){
    sheet.textContent=''; var seen={}; sheet.dir=ar()?'rtl':'ltr';
    var groups=[[ar()?'الرسم':'Drawing',[]],[ar()?'الرقمي':'Digital',[]],[ar()?'الفحص':'Checks',[]],[ar()?'تحليل وأدوات':'Analysis & tools',[]]];
    floating().forEach(function(e){
      var list=e.tagName==='BUTTON'?[e]:[].slice.call(e.querySelectorAll('button'));
      list.forEach(function(o){
        var text=o.textContent.trim();
        if(o.style.display==='none'||o.disabled||!text||/[▲▼]|Advanced tools|الإضافات/.test(text)) return;
        if(seen[text]) return; seen[text]=1;
        var n=names[o.id], g=e.id==='zvAddonMenu'?3:!n?0:/zv(76|77|78)/.test(o.id)?2:1;
        groups[g][1].push([n?n[ar()?0:1]:text.replace(/\s*V\d+$/,''),o]);
      });
    });
    var close=document.createElement('button'); close.type='button'; close.textContent=ar()?'✕ إغلاق':'✕ Close';
    close.onclick=function(){ sheet.style.display='none'; }; sheet.appendChild(close);
    groups.forEach(function(g){
      if(!g[1].length) return;
      var h=document.createElement('h4'), box=document.createElement('div'); h.textContent=g[0]; box.className='g';
      g[1].forEach(function(it){
        var b=document.createElement('button'); b.type='button'; b.textContent=it[0];
        b.onclick=function(ev){ ev.stopPropagation(); sheet.style.display='none'; it[1].click(); };
        box.appendChild(b);
      });
      sheet.appendChild(h); sheet.appendChild(box);
    });
  }
  btn.onclick=function(ev){ ev.stopPropagation(); render(); sheet.style.display='block'; };
  function start(){
    var dock=document.getElementById('zvMobileDock');
    if(!dock) return;               /* no dock: leave the old UI untouched */
    dock.insertBefore(btn,dock.firstChild); dock.style.overflowX='auto';
    document.body.appendChild(sheet); tidy();
    new MutationObserver(tidy).observe(document.body,{childList:true});
  }
  if(document.readyState==='complete') setTimeout(start,300);
  else window.addEventListener('load',function(){ setTimeout(start,300); });
})();
</script>
"""

def apply_ui(text):
    """One tools sheet instead of the floating buttons (runs after all features)."""
    if UI_MARK in text:
        return text, False
    i = text.rfind("</body>")
    if i < 0:
        die("UI sheet: </body> not found")
    return text[:i] + UI_BLOCK + text[i:], True


def main():
    dry = "--dry-run" in sys.argv
    text = read(HTML_PATH)
    done, skipped = [], []
    for feat in FEATURES:
        text, changed = apply_feature(text, feat)
        (done if changed else skipped).append(feat[0])
    text, changed = apply_ui(text)
    (done if changed else skipped).append("UI tools sheet")
    for w in WARNINGS:
        sys.stderr.write("proteus_patch.py: WARNING: " + w + "\n")
    if dry:
        print(">> DRY-RUN (nothing written). would apply: %s" % (", ".join(done) or "-"))
        print("   already present: %s" % (", ".join(skipped) or "-"))
        return 0
    if done:
        tmp = HTML_PATH + ".tmp"
        write(tmp, text)
        os.replace(tmp, HTML_PATH)
    print(">> PROTEUS patch: applied %d, already present %d, warnings %d" % (len(done), len(skipped), len(WARNINGS)))
    for n in done:
        print("   + " + n)
    for n in skipped:
        print("   = " + n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
