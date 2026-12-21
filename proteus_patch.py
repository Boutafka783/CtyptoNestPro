#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
proteus_patch.py
Adds 25 Proteus-style features (V87 adds the LF357 family and differential op-amp voltage-noise propagation) to app/src/main/assets/circuit_sim.html (JS/HTML only):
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

New in v9:
  21) Noise PSD analyzer: Welch PSD from captured transient samples, integrated RMS, CSV export.
New in v10:
  22) Equivalent resistor thermal-noise and junction shot-noise source estimates over a selectable bandwidth, with per-part table and CSV; no MNA injection or network transfer calculation.
New in V85:
  BJT collector/base shot noise, MOSFET channel thermal noise, and optional user-defined 1/f coefficient propagated through the AC network.
New in V86:
  Typical independent op-amp input-current-noise presets for supported pxNl amplifier models, propagated through AC to the selected output.
New in V99:
  Solver self-test panel (top-bar button + window.pxSelfTest.run()): reference circuits (dividers, series/parallel, power balance,
  open circuit) run in temporary arrays through simulate() and are compared with the analytic solution (1% tolerance); CSV export.
  After patching, proteus_patch.py itself runs the self-test in headless Chromium (needs Playwright; skipped with a warning
  if missing; PROTEUS_SELFTEST=0 disables, =strict makes it mandatory, =warn only reports deviations), so build.yml needs no extra step.
  Also: probe/V-A serialize() hooks no longer depend on `scope: scopeState() }` being the last field.
New in V87:
  LF155/LF156/LF256/LF257/LF355/LF356/LF357 are available as 8-pin JFET-input op-amp models. The LF family adds TI-typical input-voltage and input-current noise; differential series voltage-noise sources are solved using augmented MNA.

New in v6:
 17) Professional BOM & component audit: grouped bill of materials, reference designators,
     missing-value warnings, live search, CSV export, and live refresh from the schematic.

New in v4:
 11) Component labels  (properties pencil gets a "Rename" pill: c.id + every wire / probe key follows the new name)
 12) Simulation speed  (top-bar 0.1x / 1x / 10x -> TIME_SCALE, scope traces cleared, recompute())
 13) Mirroring         (bottom-toolbar "Flip" -> c.flipX; drawComp mirrored with ctx.scale(-1, 1); saved with the circuit)
 14) Net highlighting  (select a wire -> the whole net glows cyan, its terminals are circled)
 15) Fault injection   (top-bar "Fault" -> w.cut = true: the solver ignores the wire; drawn red dashed with an X)
 16) Pro tool palette  (searchable workshop tools, Ctrl/⌘+K shortcut, Escape close, responsive desktop/mobile layout)

New in V98 (merged from the former tft_patch.py):
  ST7789 TFT display simulation engine (240x320 controller, SPI/dirty-rect host layer, signal model derived from the
  schematic, virtual monitor program, test panel + live thumbnail inside DSP1). Applied LAST, after the tool hub,
  exactly like the old separate step; idempotent via MARK_TFT. A leftover tft_patch.py run is a harmless no-op.

Properties:
  - Idempotent: every feature has a MARK; if the mark is already in the file the feature is skipped.
  - Atomic: all anchors are checked in memory first; if any anchor is missing the file is NOT written.
  - Does not touch CircuitSimulatorActivity.kt, the bridge, or the voice-control code.
Run order in CI:  circuit_patch -> ... -> mech_patch -> proteus_patch (now includes the TFT engine) -> bridge_patch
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
PROBE_SAVE_JS = "probes: (window.proteusProbes || []).map(function (p) { return { x: p.x, y: p.y, key: p.key }; })"


def _probe_serialize(text):
    """Add `probes` to serialize()'s JSON. Tolerates later fields after `scope` (e.g. `pcb:` added by circuit_patch),
    so it no longer depends on `scope: scopeState() }` being the end of the object."""
    m = re.search(r"function serialize\(\)[^\n]*?scope: scopeState\(\)", text)
    if not m:
        die("[4 Logic probes] serialize() with `scope: scopeState()` not found")
    if len(re.findall(r"function serialize\(\)[^\n]*?scope: scopeState\(\)", text)) != 1:
        die("[4 Logic probes] serialize() anchor must appear exactly once")
    return text[:m.end()] + ", " + PROBE_SAVE_JS + text[m.end():]


PROBE_EDITS = [_probe_serialize]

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
    (PROBE_SAVE_JS,
     PROBE_SAVE_JS + ", "
     + MARK_VAPROBE + " vaprobes: (window.proteusVAProbes || []).map(function (p) { "
     + 'return { kind: p.kind === "A" ? "A" : "V", a: p.a || null, b: p.b || null, s: p.s, x: p.x, y: p.y }; })'),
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

# =====================================================================================================================
# Feature 17: Professional bill of materials + component audit
# =====================================================================================================================
MARK_BOM = "/*PROTEUS_BOM_AUDIT_V6*/"
BOM_JS = MARK_BOM + r'''
(function () {
  if (window.__pxBomAuditV6) return; window.__pxBomAuditV6 = 1;
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>\"']/g, function (c) { return ({"&":"&amp;","<":"&lt;",">":"&gt;",'\"':"&quot;", "'":"&#39;"})[c]; }); }
  function val(c) { return c && (c.val != null ? c.val : c.value != null ? c.value : c.model != null ? c.model : ""); }
  function snapshot() {
    var src = Array.isArray(window.comps) ? window.comps : [], groups = {}, missing = [], total = 0;
    src.forEach(function (c, i) {
      if (!c || typeof c !== "object") return;
      var type = String(c.type || c.kind || "Unknown"), value = String(val(c) == null ? "" : val(c)).trim();
      var ref = String(c.id || c.ref || (type + "?" + (i + 1)));
      var key = type.toLowerCase() + "\u0000" + value.toLowerCase();
      if (!groups[key]) groups[key] = { type: type, value: value, refs: [] };
      groups[key].refs.push(ref); total++;
      if (!value) missing.push({ ref: ref, type: type });
    });
    return { rows: Object.keys(groups).map(function (k) { return groups[k]; }).sort(function (a,b) { return a.type.localeCompare(b.type) || a.value.localeCompare(b.value); }), missing: missing, total: total };
  }
  function csv(data) {
    function q(x) { return '"' + String(x == null ? "" : x).replace(/"/g, '""') + '"'; }
    var lines = [["Quantity", "Component", "Value / Model", "Reference designators"]];
    data.rows.forEach(function (r) { lines.push([r.refs.length, r.type, r.value, r.refs.join(", ")]); });
    return "\uFEFF" + lines.map(function (r) { return r.map(q).join(","); }).join("\r\n");
  }
  function mount() {
    if (document.getElementById("pxBomBtn")) return;
    var btn = document.createElement("button"); btn.id = "pxBomBtn"; btn.type = "button";
    btn.textContent = "BOM"; btn.title = "Bill of materials & component audit";
    btn.style.cssText = "min-height:40px;padding:0 11px;border:1px solid #0e7490;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800";
    var bar = document.getElementById("paletteBar");
    if (window.pxAddBar) window.pxAddBar(btn); else if (bar) bar.appendChild(btn); else { btn.style.cssText += ";position:fixed;right:12px;top:12px;z-index:10020"; document.body.appendChild(btn); }
    var ov = document.createElement("div"); ov.id = "pxBomOverlay";
    ov.style.cssText = "display:none;position:fixed;inset:0;z-index:2147483001;background:#020617d9;align-items:center;justify-content:center;padding:12px;box-sizing:border-box";
    ov.innerHTML = '<section style="width:min(900px,100%);max-height:92vh;overflow:auto;background:#0f172a;color:#e2e8f0;border:1px solid #334155;border-radius:16px;padding:14px;box-sizing:border-box;font:14px system-ui"><header style="display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap"><b style="font-size:18px">▦ Bill of Materials · Audit</b><div style="display:flex;gap:7px"><button data-refresh>Refresh</button><button data-export>Export CSV</button><button data-close>✕</button></div></header><p id="pxBomStats" style="color:#94a3b8"></p><input id="pxBomSearch" type="search" placeholder="Search component, value, reference…" style="box-sizing:border-box;width:100%;min-height:42px;padding:8px 11px;border-radius:9px;border:1px solid #475569;background:#111c2e;color:white"><div id="pxBomWarnings"></div><div style="overflow:auto;margin-top:10px"><table style="width:100%;border-collapse:collapse;text-align:left"><thead><tr style="color:#7dd3fc"><th style="padding:9px">Qty</th><th>Component</th><th>Value / Model</th><th>References</th></tr></thead><tbody id="pxBomRows"></tbody></table></div><small style="display:block;color:#94a3b8;margin-top:10px">Generated from the current schematic component list. Verify manufacturer part numbers and footprints before procurement.</small></section>';
    document.body.appendChild(ov);
    var latest = null;
    function render() {
      latest = snapshot(); var q = (document.getElementById("pxBomSearch").value || "").trim().toLowerCase();
      document.getElementById("pxBomStats").textContent = latest.total + " components · " + latest.rows.length + " grouped line items · " + latest.missing.length + " missing values";
      document.getElementById("pxBomWarnings").innerHTML = latest.missing.length ? '<div style="margin:9px 0;padding:9px;border:1px solid #92400e;background:#451a03;border-radius:9px;color:#fde68a">⚠ Missing value/model: ' + latest.missing.map(function(x){return esc(x.ref);}).join(", ") + '</div>' : '<div style="margin:9px 0;color:#86efac">✓ No missing component values detected.</div>';
      var rows = latest.rows.filter(function(r){return [r.type,r.value,r.refs.join(" ")].join(" ").toLowerCase().indexOf(q)>=0;});
      document.getElementById("pxBomRows").innerHTML = rows.map(function(r){return '<tr style="border-top:1px solid #334155"><td style="padding:9px">'+r.refs.length+'</td><td>'+esc(r.type)+'</td><td>'+esc(r.value || "—")+'</td><td style="font-family:monospace;font-size:12px">'+esc(r.refs.join(", "))+'</td></tr>';}).join("") || '<tr><td colspan="4" style="padding:18px;color:#94a3b8">No matching components.</td></tr>';
    }
    btn.addEventListener("click", function(){ov.style.display="flex";render();});
    ov.addEventListener("click", function(e){if(e.target===ov||e.target.closest("[data-close]")){ov.style.display="none";return;}if(e.target.closest("[data-refresh]")){render();return;}if(e.target.closest("[data-export]")){if(!latest)render();var blob=new Blob([csv(latest)],{type:"text/csv;charset=utf-8"}),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="circuit-bom.csv";document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url);},1000);}});
    document.getElementById("pxBomSearch").addEventListener("input",render);
    document.addEventListener("keydown",function(e){if(e.key==="Escape"&&ov.style.display==="flex")ov.style.display="none";});
  }
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",mount);else mount();
})();
'''


MARK_STRESS = "/*PROTEUS_STRESS_V79*/"
STRESS_JS = r'''
/*PROTEUS_STRESS_V79*/
(function(){
  if(window.__pxStress79)return;window.__pxStress79=1;
  var limits={},panel=null,last=[];
  var tr=function(a,b){return window.AR===false?b:a;};
  function esc(x){return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function num(x){x=Number(x);return Number.isFinite(x)?x:0;}
  function defaultLimit(c){if(c.type==='resistor')return {kind:'power',value:.25,unit:'W',source:'default'};if(c.type==='led'||c.type==='rgb_led'||c.type==='ws2812')return {kind:'current',value:.02,unit:'A',source:'default'};if(c.type==='fuse')return {kind:'current',value:Math.max(.001,num(c.val)),unit:'A',source:'component'};return null;}
  function limitFor(c){return limits[String(c.id)]||defaultLimit(c);}
  function rows(){var cs=Array.isArray(window.comps)?window.comps:[],s=window.sim||null;return cs.map(function(c){var v=s&&s.ok?Math.abs(num(s.V&&s.V[c.id])):null,i=s&&s.ok?Math.abs(num(s.I&&s.I[c.id])):null,w=s&&s.ok?Math.abs(num(s.P&&s.P[c.id])):null,lim=limitFor(c),ratio=null,metric='—',state='unknown';if(lim&&s&&s.ok){var measured=lim.kind==='power'?w:i;ratio=measured/Math.max(1e-12,lim.value);metric=lim.kind==='power'?'P '+w.toFixed(4)+' W':'I '+i.toFixed(4)+' A';state=ratio>=1?'fail':ratio>=.8?'warn':'ok';}else if(s&&s.ok)state='unrated';return {id:c.id,type:c.type,v:v,i:i,p:w,limit:lim,ratio:ratio,metric:metric,state:state};});}
  function fmt(x,u){return x==null?'—':(Math.abs(x)>=100?x.toFixed(1):x.toPrecision(4))+' '+u;}
  function render(){last=rows();var q=panel.querySelector('#px79q').value.trim().toLowerCase(),filter=panel.querySelector('#px79filter').value,shown=last.filter(function(r){return (!q||(String(r.id)+' '+r.type).toLowerCase().indexOf(q)>=0)&&(filter==='all'||r.state===filter);}),bad=last.filter(function(r){return r.state==='fail'}).length,warn=last.filter(function(r){return r.state==='warn'}).length,un=last.filter(function(r){return r.state==='unrated'}).length;panel.querySelector('#px79summary').innerHTML='<b>'+tr('نتيجة فحص الإجهاد','Stress audit')+'</b> · '+(window.sim&&window.sim.ok?tr('حل الدائرة متاح','Circuit solution available'):tr('شغّل/أصلح المحاكاة أولاً','Run/fix simulation first'))+'<div class="px79stats"><span>🔴 '+bad+' '+tr('تجاوز','over')+'</span><span>🟠 '+warn+' '+tr('قريب من الحد','near limit')+'</span><span>⚪ '+un+' '+tr('بلا تصنيف','unrated')+'</span></div>';panel.querySelector('#px79body').innerHTML=shown.map(function(r){var l=r.limit,lim=l?fmt(l.value,l.unit)+(l.source==='default'?' · '+tr('افتراضي','default'):''):'—';return '<article class="px79row"><div><b>'+esc(r.id)+'</b> <small>'+esc(r.type)+'</small><span class="px79state '+r.state+'">'+({fail:tr('تجاوز الحد','LIMIT EXCEEDED'),warn:tr('تحذير','WARNING'),ok:tr('ضمن الحد','WITHIN LIMIT'),unrated:tr('غير مصنّف','UNRATED'),unknown:tr('لا توجد قراءة','NO READING')}[r.state])+'</span></div><div class="px79metrics">'+tr('الجهد','Voltage')+': '+fmt(r.v,'V')+' · '+tr('التيار','Current')+': '+fmt(r.i,'A')+' · '+tr('القدرة','Power')+': '+fmt(r.p,'W')+'</div><div class="px79edit"><span>'+tr('حد التقييم','Audit limit')+': '+lim+'</span><button data-limit="'+esc(r.id)+'">'+tr('ضبط الحد','Set limit')+'</button></div>'+(r.ratio!=null?'<div class="px79bar"><i style="width:'+Math.min(100,Math.max(0,r.ratio*100))+'%"></i></div>':'')+'</article>';}).join('')||'<p>'+tr('لا توجد عناصر مطابقة.','No matching components.')+'</p>';}
  function edit(id){var c=(window.comps||[]).find(function(x){return String(x.id)===String(id)});if(!c)return;var d=limitFor(c),kind=d?d.kind:(c.type==='resistor'?'power':'current'),unit=kind==='power'?'W':'A',old=d?d.value:'',raw=prompt(tr('أدخل حد '+(kind==='power'?'القدرة بالواط':'التيار بالأمبير')+' للعنصر ','Enter '+(kind==='power'?'power limit in watts for ':'current limit in amps for '))+id,old);if(raw===null)return;var val=Number(raw);if(!Number.isFinite(val)||val<=0){alert(tr('أدخل قيمة موجبة صحيحة.','Enter a valid positive value.'));return;}limits[String(id)]={kind:kind,value:val,unit:unit,source:'user'};try{localStorage.setItem('pxStress79Limits',JSON.stringify(limits));}catch(e){}render();}
  function csv(){var data=last.length?last:rows(),lines=[['ref','type','voltage_V','current_A','power_W','limit_kind','limit_value','status'].join(',')];data.forEach(function(r){lines.push([r.id,r.type,r.v==null?'':r.v,r.i==null?'':r.i,r.p==null?'':r.p,r.limit?r.limit.kind:'',r.limit?r.limit.value:'',r.state].map(function(x){return '"'+String(x).replace(/"/g,'""')+'"'}).join(','));});var blob=new Blob([lines.join('\n')],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='zevox-component-stress-v79.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url)},1000);}
  function open(){if(!panel){panel=document.createElement('section');panel.id='px79panel';panel.innerHTML='<header><b>⚡ '+tr('تحليل القدرة وإجهاد المكونات V79','Power & Component Stress V79')+'</b><button data-close>✕</button></header><p class="px79note">'+tr('يعتمد على قراءات المحاكي الحالية. الحدود الافتراضية إرشادية وليست بديلاً عن ورقة بيانات القطعة؛ العناصر غير المصنفة لا يُفترض لها حد.','Uses current simulator readings. Default limits are indicative, not datasheet ratings; unrated parts are not assigned guessed limits.')+'</p><div id="px79summary"></div><div class="px79tools"><input id="px79q" placeholder="Search / بحث"><select id="px79filter"><option value="all">'+tr('الكل','All')+'</option><option value="fail">'+tr('تجاوز الحد','Over limit')+'</option><option value="warn">'+tr('تحذير','Warning')+'</option><option value="ok">'+tr('ضمن الحد','Within limit')+'</option><option value="unrated">'+tr('غير مصنف','Unrated')+'</option></select><button data-refresh>'+tr('تحديث','Refresh')+'</button><button data-csv>CSV</button></div><div id="px79body"></div><footer>'+tr('النسبة محسوبة من حد التقييم المدخل أو الافتراضي. لا يتم تقدير درجة حرارة فعلية دون نموذج حراري وبيانات تبريد.','Ratio uses the entered/default audit limit. Actual temperature is not estimated without a thermal model and cooling data.')+'</footer>';document.body.appendChild(panel);panel.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;if(b.hasAttribute('data-close'))panel.style.display='none';if(b.hasAttribute('data-refresh'))render();if(b.hasAttribute('data-limit'))edit(b.getAttribute('data-limit'));if(b.hasAttribute('data-csv'))csv();});panel.querySelector('#px79q').addEventListener('input',render);panel.querySelector('#px79filter').addEventListener('change',render);document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel.style.display==='block')panel.style.display='none';});}panel.style.display='block';render();}
  try{limits=JSON.parse(localStorage.getItem('pxStress79Limits')||'{}')||{};}catch(e){limits={};}
  function install(){var st=document.createElement('style');st.textContent='#px79-open{min-height:40px;padding:7px 11px;border:1px solid #0ea5e9;border-radius:9px;background:#082f49;color:#e0f2fe;font-weight:800}#px79panel{position:fixed;z-index:2147483100;inset:3%;display:none;overflow:auto;background:#081321;color:#e5eefb;border:1px solid #0ea5e9;border-radius:15px;padding:12px;font:14px system-ui;box-shadow:0 15px 60px #000b}#px79panel header,#px79panel .px79tools,#px79panel .px79edit,#px79panel .px79stats{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}#px79panel header{font-size:16px;margin-bottom:8px}#px79panel button,#px79panel input,#px79panel select{min-height:40px;padding:7px 10px;border-radius:8px;border:1px solid #475569;background:#17283d;color:#fff;max-width:100%}#px79panel .px79note,#px79panel footer{font-size:12px;color:#fbbf24;line-height:1.6}#px79summary{padding:10px;background:#13243a;border-radius:9px;margin:9px 0}#px79panel .px79row{padding:10px;margin:8px 0;background:#122238;border:1px solid #334155;border-radius:9px}#px79panel .px79state{float:right;padding:3px 7px;border-radius:7px;font-size:11px}#px79panel .fail{color:#fecaca;background:#7f1d1d}#px79panel .warn{color:#fde68a;background:#78350f}#px79panel .ok{color:#bbf7d0;background:#14532d}#px79panel .unrated,#px79panel .unknown{color:#cbd5e1;background:#334155}#px79panel .px79metrics{font-size:12px;color:#cbd5e1;margin:7px 0}#px79panel .px79bar{height:6px;background:#26384d;border-radius:9px;overflow:hidden;margin-top:8px}#px79panel .px79bar i{display:block;height:100%;background:#f59e0b}';document.head.appendChild(st);var b=document.createElement('button');b.id='px79-open';b.type='button';b.textContent='⚡ '+tr('إجهاد القطع','Stress');b.onclick=open;if(window.pxAddBar)window.pxAddBar(b);else{var bar=document.getElementById('paletteBar');if(bar)bar.appendChild(b);else document.body.appendChild(b);}}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
})();

'''

MARK_FFT = "/*PROTEUS_FFT_V80*/"
FFT_JS = MARK_FFT + r'''
(function(){
  if(window.__pxFft80)return;window.__pxFft80=1;
  var history=[],maxSamples=8192,panel=null,mode='v',lastResult=null;
  function tr(a,b){return window.AR===false?b:a;}
  function finite(x){return typeof x==='number'&&isFinite(x);}
  function esc(x){return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function capture(){var tx=window.pxTx,s=window.sim,cs=window.comps;if(!tx||!s||!s.ok||!Array.isArray(cs)||!finite(tx.t))return;var row={t:tx.t,v:{},i:{}};cs.forEach(function(c){var id=String(c.id),v=s.V&&s.V[c.id],i=s.I&&s.I[c.id];if(finite(v))row.v[id]=v;if(finite(i))row.i[id]=i;});if(history.length&&row.t<=history[history.length-1].t)return;history.push(row);if(history.length>maxSamples)history.splice(0,history.length-maxSamples);}
  function hook(){var tx=window.pxTx;if(!tx||typeof tx.step!=='function'||tx.step.__pxFftWrapped)return false;var orig=tx.step,depth=0;function step(){depth++;try{return orig.apply(this,arguments);}finally{depth--;if(depth===0)capture();}}step.__pxFftWrapped=true;tx.step=step;return true;}
  function fft(re,im){var n=re.length,j=0;for(var i=1;i<n;i++){var bit=n>>1;for(;j&bit;bit>>=1)j^=bit;j^=bit;if(i<j){var t=re[i];re[i]=re[j];re[j]=t;t=im[i];im[i]=im[j];im[j]=t;}}for(var len=2;len<=n;len<<=1){var ang=-2*Math.PI/len,wr0=Math.cos(ang),wi0=Math.sin(ang);for(var k=0;k<n;k+=len){var wr=1,wi=0;for(var q=0;q<len/2;q++){var u=k+q,v=k+q+len/2,tr=wr*re[v]-wi*im[v],ti=wr*im[v]+wi*re[v];re[v]=re[u]-tr;im[v]=im[u]-ti;re[u]+=tr;im[u]+=ti;var nw=wr*wr0-wi*wi0;wi=wr*wi0+wi*wr0;wr=nw;}}}}
  function interp(a,b,t,key,id){var x=a[key][id],y=b[key][id];return finite(x)&&finite(y)?x+(y-x)*t:null;}
  function analyze(){var id=panel.querySelector('#px80part').value,key=mode==='v'?'v':'i',n0=history.length;if(n0<64)return {error:tr('اجمع عينات أكثر بتشغيل المحاكاة الزمنية.','Collect more samples by running transient simulation.')};var end=history[n0-1].t,lo=Math.max(0,n0-2048),src=history.slice(lo);if(src.length<64)return {error:tr('العينات غير كافية.','Not enough samples.')};var span=end-src[0].t;if(!(span>0))return {error:tr('الفترة الزمنية غير صالحة.','Invalid time window.')};var n=Math.min(2048,Math.pow(2,Math.floor(Math.log(src.length)/Math.LN2)));if(n<64)return {error:tr('يلزم 64 عينة على الأقل.','At least 64 samples are required.')};var dt=span/(n-1),x=new Array(n),mean=0;for(var z=0;z<n;z++){var t=src[0].t+z*dt,ix=0;while(ix<src.length-2&&src[ix+1].t<t)ix++;var f=(t-src[ix].t)/(src[ix+1].t-src[ix].t||1),val=interp(src[ix],src[ix+1],f,key,id);if(!finite(val))return {error:tr('لا توجد قراءة كافية لهذا العنصر.','No sufficient readings for this component.')};x[z]=val;mean+=val;}mean/=n;var re=new Array(n),im=new Array(n).fill(0),sumw=0;for(z=0;z<n;z++){var w=.5-.5*Math.cos(2*Math.PI*z/(n-1));sumw+=w;re[z]=(x[z]-mean)*w;}fft(re,im);var mags=new Array(n/2+1);for(z=0;z<=n/2;z++)mags[z]=2*Math.hypot(re[z],im[z])/sumw;mags[0]=Math.abs(mean);var peak=1;for(z=2;z<n/2;z++)if(mags[z]>mags[peak])peak=z;var fundamental=peak/(n*dt),harm2=0;for(var h=2;h<=10;h++){var bin=Math.round(peak*h);if(bin>=n/2)break;harm2+=mags[bin]*mags[bin];}var thd=mags[peak]>1e-15?Math.sqrt(harm2)/mags[peak]*100:null,cycles=fundamental*span;return {id:id,mode:mode,n:n,dt:dt,span:span,mean:mean,peak:mags[peak],fundamental:fundamental,thd:thd,cycles:cycles,mags:mags,df:1/(n*dt)};}
  function draw(r){var c=panel.querySelector('canvas'),ctx=c.getContext('2d'),w=c.width=c.clientWidth*devicePixelRatio,h=c.height=190*devicePixelRatio;ctx.clearRect(0,0,w,h);ctx.fillStyle='#081321';ctx.fillRect(0,0,w,h);if(!r||r.error){ctx.fillStyle='#fbbf24';ctx.fillText(r?r.error:'',12,24);return;}var max=0;for(var i=1;i<r.mags.length;i++)max=Math.max(max,r.mags[i]);max=max||1;ctx.strokeStyle='#24384e';ctx.lineWidth=1;for(i=0;i<5;i++){var y=10+i*(h-30)/4;ctx.beginPath();ctx.moveTo(42,y);ctx.lineTo(w-8,y);ctx.stroke();}ctx.strokeStyle='#38bdf8';ctx.lineWidth=2;ctx.beginPath();for(i=1;i<r.mags.length;i++){var xx=42+(i-1)/(r.mags.length-2)*(w-54),yy=h-20-r.mags[i]/max*(h-42);if(i===1)ctx.moveTo(xx,yy);else ctx.lineTo(xx,yy);}ctx.stroke();ctx.fillStyle='#cbd5e1';ctx.font=(11*devicePixelRatio)+'px sans-serif';ctx.fillText('0 Hz',42,h-4);ctx.fillText((r.df*(r.mags.length-1)).toPrecision(3)+' Hz',w-75,h-4);}
  function render(){var r=analyze();lastResult=r;panel.querySelector('#px80stats').innerHTML=r.error?'<p>'+esc(r.error)+'</p>':'<div><b>'+tr('التردد الأساسي','Fundamental')+'</b>: '+r.fundamental.toPrecision(4)+' Hz</div><div><b>'+tr('THD (حتى التوافق العاشر)','THD (through 10th harmonic)')+'</b>: '+(r.thd==null?'—':r.thd.toFixed(3)+'%')+'</div><div><b>'+tr('سعة التوافق الأساسي','Fundamental amplitude')+'</b>: '+r.peak.toPrecision(4)+' '+(mode==='v'?'V':'A')+' · <b>'+tr('عدد الدورات','Cycles')+'</b>: '+r.cycles.toFixed(1)+'</div><small>'+tr('عدد العينات','Samples')+': '+r.n+' · Δf: '+r.df.toPrecision(3)+' Hz</small>'+(r.cycles<5?'<p class="px80warn">'+tr('تحذير: أقل من 5 دورات؛ نتيجة THD استرشادية وغير مستقرة.','Warning: fewer than 5 cycles; THD is indicative and may be unstable.')+'</p>':'');draw(r);}
  function csv(){if(!lastResult||lastResult.error)return;var r=lastResult,lines=['frequency_Hz,amplitude_'+(mode==='v'?'V':'A')];for(var i=1;i<r.mags.length;i++)lines.push((i*r.df)+','+r.mags[i]);var blob=new Blob([lines.join('\n')],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='zevox_fft_'+r.id+'.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url);},1000);}
  function open(){if(!panel){panel=document.createElement('section');panel.id='px80panel';panel.innerHTML='<header><b>📊 '+tr('تحليل الطيف وTHD V80','Spectrum & THD Analysis V80')+'</b><button data-close>✕</button></header><p>'+tr('حلّل جهد أو تيار عنصر أثناء المحاكاة الزمنية. تُعاد مواءمة العينات زمنياً قبل FFT.','Analyze a component voltage or current during transient simulation. Samples are resampled uniformly before FFT.')+'</p><div class="px80tools"><select id="px80part"></select><select id="px80mode"><option value="v">'+tr('الجهد','Voltage')+'</option><option value="i">'+tr('التيار','Current')+'</option></select><button data-run>'+tr('تحليل','Analyze')+'</button><button data-csv>CSV</button></div><canvas></canvas><div id="px80stats"></div><footer>'+tr('ملاحظة: التحليل يستخدم نافذة Hann وFFT أحادي الجانب؛ THD محسوب من التوافقيات 2–10 بالنسبة لأقوى مركبة غير DC. الدقة تعتمد على معدل أخذ العينات وعدد الدورات.','Uses a Hann window and one-sided FFT; THD sums harmonics 2–10 relative to the strongest non-DC bin. Accuracy depends on sampling rate and cycle count.')+'</footer>';document.body.appendChild(panel);panel.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;if(b.hasAttribute('data-close'))panel.style.display='none';if(b.hasAttribute('data-run'))render();if(b.hasAttribute('data-csv'))csv();});panel.querySelector('#px80mode').addEventListener('change',function(){mode=this.value;render();});}var sel=panel.querySelector('#px80part'),old=sel.value,cs=Array.isArray(window.comps)?window.comps:[];sel.innerHTML=cs.map(function(c){return '<option value="'+esc(c.id)+'">'+esc(c.id)+' · '+esc(c.type)+'</option>';}).join('');if(old&&cs.some(function(c){return String(c.id)===old;}))sel.value=old;panel.style.display='block';render();}
  function install(){if(!hook()){setTimeout(install,100);return;}var st=document.createElement('style');st.textContent='#px80-open{min-height:40px;padding:7px 11px;border:1px solid #7c3aed;border-radius:9px;background:#2e1065;color:#ede9fe;font-weight:800}#px80panel{position:fixed;z-index:2147483101;inset:3%;display:none;overflow:auto;background:#081321;color:#e5eefb;border:1px solid #8b5cf6;border-radius:15px;padding:12px;font:14px system-ui;box-shadow:0 15px 60px #000b}#px80panel header,#px80panel .px80tools{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}#px80panel button,#px80panel select{min-height:40px;padding:7px 10px;border-radius:8px;border:1px solid #475569;background:#17283d;color:#fff}#px80panel canvas{display:block;width:100%;height:190px;margin-top:12px;background:#081321;border-radius:8px}#px80stats{line-height:1.9;padding:10px;background:#13243a;border-radius:9px;margin-top:10px}#px80panel footer,#px80panel p{font-size:12px;color:#a9bfd8;line-height:1.6}#px80panel .px80warn{color:#fbbf24}';document.head.appendChild(st);var b=document.createElement('button');b.id='px80-open';b.type='button';b.textContent='📊 '+tr('FFT / THD','FFT / THD');b.onclick=open;if(window.pxAddBar)window.pxAddBar(b);else{var bar=document.getElementById('paletteBar');if(bar)bar.appendChild(b);else document.body.appendChild(b);}}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
})();
'''


MARK_TRANSIENT_AUDIT = "/*PROTEUS_TRANSIENT_AUDIT_V81*/"
TRANSIENT_AUDIT_JS = MARK_TRANSIENT_AUDIT + r'''
/*PROTEUS_TRANSIENT_AUDIT_V81*/
(function(){
  if(window.__pxTransientAudit81)return;window.__pxTransientAudit81=1;
  var samples=[],panel=null,lastT=-1,last=null,mode='v',tol=2;
  var tr=function(a,b){return window.AR===false?b:a;};
  function esc(x){return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function finite(x){return typeof x==='number'&&Number.isFinite(x);}
  function capture(){var tx=window.pxTx,s=window.sim,cs=Array.isArray(window.comps)?window.comps:[];if(!tx||!finite(tx.t)||!s||!s.ok||!s.V)return;if(tx.t<lastT-1e-12){samples=[];lastT=-1;}if(tx.t<=lastT+1e-12)return;var v={},i={};cs.forEach(function(c){var id=String(c.id),vv=s.V[id],ii=s.I&&s.I[id];if(finite(vv))v[id]=vv;if(finite(ii))i[id]=ii;});samples.push({t:tx.t,v:v,i:i});lastT=tx.t;if(samples.length>6000)samples.splice(0,1000);}
  function hook(){var tx=window.pxTx;if(!tx||typeof tx.step!=='function'||tx.step.__pxTransientAudit81)return false;var orig=tx.step;function step(){var r=orig.apply(this,arguments);capture();return r;}step.__pxTransientAudit81=true;tx.step=step;return true;}
  function analyze(){var id=panel.querySelector('#px81part').value,key=mode==='v'?'v':'i',data=[];samples.forEach(function(s){var y=s[key][id];if(finite(y))data.push({t:s.t,y:y});});if(data.length<20)return {error:tr('شغّل المحاكاة الزمنية واجمع 20 عينة على الأقل.','Run transient simulation and collect at least 20 samples.')};var n=data.length,k0=Math.max(0,Math.floor(n*.9)),initial=data[0].y,tail=data.slice(k0),final=tail.reduce(function(a,p){return a+p.y;},0)/tail.length,amp=final-initial;if(Math.abs(amp)<1e-12)return {error:tr('استجابة العنصر صغيرة جداً لحساب مؤشرات الاستقرار.','Response amplitude is too small to calculate settling metrics.')};var dir=amp>=0?1:-1,peak=data[0].y,peakIndex=0;for(var j=1;j<n;j++){if((data[j].y-final)*dir>(peak-final)*dir){peak=data[j].y;peakIndex=j;}}
    var over=Math.max(0,(peak-final)*dir),overshoot=over/Math.abs(amp)*100,t10=null,t90=null;for(j=0;j<n;j++){var prog=(data[j].y-initial)*dir;if(t10===null&&prog>=Math.abs(amp)*.1)t10=data[j].t;if(t90===null&&prog>=Math.abs(amp)*.9)t90=data[j].t;}
    var band=Math.max(Math.abs(amp)*tol/100,1e-12),settle=null;for(j=n-1;j>=0;j--){if(Math.abs(data[j].y-final)>band){settle=j+1<n?data[j+1].t:null;break;}if(j===0)settle=data[0].t;}
    var ripple2=0;tail.forEach(function(q){ripple2+=(q.y-final)*(q.y-final);});var ripple=Math.sqrt(ripple2/tail.length),rms2=0;data.forEach(function(q){rms2+=q.y*q.y;});var rms=Math.sqrt(rms2/n),maxAbs=data.reduce(function(a,q){return Math.max(a,Math.abs(q.y));},0);
    return {id:id,mode:mode,n:n,initial:initial,final:final,amplitude:amp,peak:peak,peakTime:data[peakIndex].t,overshoot:overshoot,rise:t10!==null&&t90!==null?t90-t10:null,settling:settle===null?null:settle-data[0].t,settled:settle!==null,ripple:ripple,rms:rms,maxAbs:maxAbs,tol:tol,data:data};}
  function draw(r){var c=panel.querySelector('canvas'),ctx=c.getContext('2d'),w=c.width=Math.max(320,c.clientWidth)*devicePixelRatio,h=c.height=190*devicePixelRatio;ctx.clearRect(0,0,w,h);ctx.fillStyle='#081321';ctx.fillRect(0,0,w,h);if(!r||r.error){ctx.fillStyle='#fbbf24';ctx.fillText(r?r.error:'',12,24);return;}var mn=Infinity,mx=-Infinity;r.data.forEach(function(q){mn=Math.min(mn,q.y);mx=Math.max(mx,q.y);});if(mx-mn<1e-12){mx+=1;mn-=1;}var pad=(mx-mn)*.12;mn-=pad;mx+=pad;ctx.strokeStyle='#26384e';ctx.lineWidth=1;for(var g=0;g<5;g++){var yy=12+g*(h-34)/4;ctx.beginPath();ctx.moveTo(42,yy);ctx.lineTo(w-8,yy);ctx.stroke();}function py(v){return h-22-(v-mn)/(mx-mn)*(h-42);}var band=Math.abs(r.amplitude)*r.tol/100;ctx.fillStyle='rgba(34,197,94,.12)';ctx.fillRect(42,Math.max(10,py(r.final+band)),w-50,Math.max(1,py(r.final-band)-py(r.final+band)));ctx.strokeStyle='#22c55e';ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(42,py(r.final));ctx.lineTo(w-8,py(r.final));ctx.stroke();ctx.setLineDash([]);ctx.strokeStyle='#38bdf8';ctx.lineWidth=2;ctx.beginPath();r.data.forEach(function(q,i){var x=42+i/(r.data.length-1)*(w-54),y=py(q.y);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.stroke();ctx.fillStyle='#cbd5e1';ctx.font=(11*devicePixelRatio)+'px sans-serif';ctx.fillText(r.data[0].t.toPrecision(3)+' s',42,h-4);ctx.fillText(r.data[r.data.length-1].t.toPrecision(3)+' s',w-75,h-4);}
  function fmt(x,u){return x===null||!finite(x)?'—':x.toPrecision(4)+' '+u;}
  function render(){var r=analyze();last=r;var el=panel.querySelector('#px81stats');if(r.error){el.innerHTML='<p>'+esc(r.error)+'</p>';draw(r);return;}var unit=mode==='v'?'V':'A';el.innerHTML='<div><b>'+tr('القيمة النهائية','Final value')+'</b>: '+fmt(r.final,unit)+' · <b>'+tr('قيمة البداية','Initial value')+'</b>: '+fmt(r.initial,unit)+'</div><div><b>'+tr('تجاوز القمة','Overshoot')+'</b>: '+r.overshoot.toFixed(2)+'% · <b>'+tr('زمن الصعود 10–90%','Rise time 10–90%')+'</b>: '+fmt(r.rise,'s')+'</div><div><b>'+tr('زمن الاستقرار','Settling time')+'</b>: '+(r.settled?fmt(r.settling,'s'):tr('لم يستقر ضمن نافذة القياس','Not settled in capture window'))+' · <b>'+tr('تموج آخر 10%','Last-10% ripple RMS')+'</b>: '+fmt(r.ripple,unit)+'</div><div><b>RMS</b>: '+fmt(r.rms,unit)+' · <b>'+tr('أقصى مقدار','Maximum magnitude')+'</b>: '+fmt(r.maxAbs,unit)+'</div><small>'+tr('العينات','Samples')+': '+r.n+' · '+tr('هامش الاستقرار','Settling band')+': ±'+r.tol+'% من مقدار الاستجابة</small>';draw(r);}
  function csv(){if(!last||last.error)return;var lines=['time_s,value_'+(mode==='v'?'V':'A')];last.data.forEach(function(q){lines.push(q.t+','+q.y);});var blob=new Blob([lines.join('\n')],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='zevox_transient_response_'+last.id+'.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url);},1000);}
  function open(){if(!panel){panel=document.createElement('section');panel.id='px81panel';panel.innerHTML='<header><b>📈 '+tr('محلل الاستجابة الزمنية V81','Transient Response Analyzer V81')+'</b><button data-close>✕</button></header><p>'+tr('يقيس استجابة الجهد أو التيار المسجلة أثناء transient: تجاوز القمة، زمن الصعود، زمن الاستقرار، والتموج المتبقي. هذه مؤشرات استجابة زمنية وليست تحليلاً لهامش استقرار حلقة التحكم.','Measures captured transient voltage/current response: overshoot, rise time, settling time and residual ripple. These are time-domain response metrics, not closed-loop gain/phase-margin analysis.')+'</p><div class="px81tools"><select id="px81part"></select><select id="px81mode"><option value="v">'+tr('الجهد','Voltage')+'</option><option value="i">'+tr('التيار','Current')+'</option></select><select id="px81tol"><option value="2">±2%</option><option value="5">±5%</option></select><button data-run>'+tr('تحليل','Analyze')+'</button><button data-csv>CSV</button></div><canvas></canvas><div id="px81stats"></div><footer>'+tr('يُحسب المستوى النهائي من متوسط آخر 10% من العينات. عدم العثور على زمن استقرار يعني أن الإشارة لم تبقَ داخل النطاق المحدد حتى نهاية نافذة التسجيل.','Final level is the mean of the last 10% of samples. No settling time means the signal did not remain inside the selected band through the end of capture.')+'</footer>';document.body.appendChild(panel);panel.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;if(b.hasAttribute('data-close'))panel.style.display='none';if(b.hasAttribute('data-run'))render();if(b.hasAttribute('data-csv'))csv();});panel.querySelector('#px81mode').addEventListener('change',function(){mode=this.value;render();});panel.querySelector('#px81tol').addEventListener('change',function(){tol=Number(this.value)||2;render();});}var sel=panel.querySelector('#px81part'),old=sel.value,cs=Array.isArray(window.comps)?window.comps:[];sel.innerHTML=cs.map(function(c){return '<option value="'+esc(c.id)+'">'+esc(c.id)+' · '+esc(c.type)+'</option>';}).join('');if(old&&cs.some(function(c){return String(c.id)===old;}))sel.value=old;panel.style.display='block';render();}
  function install(){if(!hook()){setTimeout(install,100);return;}var st=document.createElement('style');st.textContent='#px81-open{min-height:40px;padding:7px 11px;border:1px solid #16a34a;border-radius:9px;background:#052e24;color:#dcfce7;font-weight:800}#px81panel{position:fixed;z-index:2147483102;inset:3%;display:none;overflow:auto;background:#081321;color:#e5eefb;border:1px solid #16a34a;border-radius:15px;padding:12px;font:14px system-ui;box-shadow:0 15px 60px #000b}#px81panel header,#px81panel .px81tools{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}#px81panel button,#px81panel select{min-height:40px;padding:7px 10px;border-radius:8px;border:1px solid #475569;background:#17283d;color:#fff}#px81panel canvas{display:block;width:100%;height:190px;margin-top:12px;background:#081321;border-radius:8px}#px81stats{line-height:1.9;padding:10px;background:#13243a;border-radius:9px;margin-top:10px}#px81panel footer,#px81panel p{font-size:12px;color:#a9bfd8;line-height:1.6}';document.head.appendChild(st);var b=document.createElement('button');b.id='px81-open';b.type='button';b.textContent='📈 '+tr('استجابة زمنية','Transient');b.onclick=open;if(window.pxAddBar)window.pxAddBar(b);else{var bar=document.getElementById('paletteBar');if(bar)bar.appendChild(b);else document.body.appendChild(b);}}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
})();
'''



MARK_NOISE_PSD = "/*PROTEUS_NOISE_PSD_V82*/"
NOISE_PSD_JS = MARK_NOISE_PSD + r'''
/*PROTEUS_NOISE_PSD_V82*/
(function(){
  if(window.__pxNoisePsd82)return;window.__pxNoisePsd82=1;
  var samples=[],lastT=-1,panel=null,last=null,mode='v';
  var tr=function(a,b){return window.AR===false?b:a;};
  function esc(x){return String(x==null?'':x).replace(/[&<>\"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c];});}
  function finite(x){return typeof x==='number'&&Number.isFinite(x);}
  function capture(){var tx=window.pxTx,s=window.sim,cs=Array.isArray(window.comps)?window.comps:[];if(!tx||!finite(tx.t)||!s||!s.ok||!s.V)return;if(tx.t<lastT-1e-12){samples=[];lastT=-1;}if(tx.t<=lastT+1e-12)return;var v={},i={};cs.forEach(function(c){var id=String(c.id),vv=s.V[id],ii=s.I&&s.I[id];if(finite(vv))v[id]=vv;if(finite(ii))i[id]=ii;});samples.push({t:tx.t,v:v,i:i});lastT=tx.t;if(samples.length>8000)samples.splice(0,2000);}
  function hook(){var tx=window.pxTx;if(!tx||typeof tx.step!=='function'||tx.step.__pxNoiseWrapped82)return false;var orig=tx.step;function step(){var r=orig.apply(this,arguments);capture();return r;}step.__pxNoiseWrapped82=true;tx.step=step;return true;}
  function fft(re,im){var n=re.length,j=0;for(var i=1;i<n;i++){var bit=n>>1;for(;j&bit;bit>>=1)j^=bit;j^=bit;if(i<j){var t=re[i];re[i]=re[j];re[j]=t;t=im[i];im[i]=im[j];im[j]=t;}}for(var len=2;len<=n;len<<=1){var a=-2*Math.PI/len,wr0=Math.cos(a),wi0=Math.sin(a);for(var k=0;k<n;k+=len){var wr=1,wi=0;for(var q=0;q<len/2;q++){var u=k+q,v=k+q+len/2,tr=wr*re[v]-wi*im[v],ti=wr*im[v]+wi*re[v];re[v]=re[u]-tr;im[v]=im[u]-ti;re[u]+=tr;im[u]+=ti;var nw=wr*wr0-wi*wi0;wi=wr*wi0+wi*wr0;wr=nw;}}}}
  function analyze(){var id=panel.querySelector('#px82part').value,key=mode==='v'?'v':'i',src=[];samples.forEach(function(s){if(finite(s[key][id]))src.push({t:s.t,y:s[key][id]});});if(src.length<128)return {error:tr('اجمع 128 عينة على الأقل من المحاكاة الزمنية.','Capture at least 128 transient samples.')};var span=src[src.length-1].t-src[0].t;if(!(span>0))return {error:tr('الفترة الزمنية غير صالحة.','Invalid capture time span.')};var n=Math.min(4096,Math.pow(2,Math.floor(Math.log(src.length)/Math.LN2)));if(n<128)return {error:tr('العينات غير كافية.','Not enough samples.')};var dt=span/(n-1),x=new Array(n),mean=0,ix=0;for(var j=0;j<n;j++){var t=src[0].t+j*dt;while(ix<src.length-2&&src[ix+1].t<t)ix++;var f=(t-src[ix].t)/(src[ix+1].t-src[ix].t||1);x[j]=src[ix].y+(src[ix+1].y-src[ix].y)*f;mean+=x[j];}mean/=n;
    var seg=Math.min(Number(panel.querySelector('#px82seg').value)||256,n),hop=seg>>1,win=new Array(seg),sumw2=0;for(j=0;j<seg;j++){win[j]=.5-.5*Math.cos(2*Math.PI*j/(seg-1));sumw2+=win[j]*win[j];}var psd=new Array(seg/2+1).fill(0),count=0;
    for(var start=0;start+seg<=n;start+=hop){var re=new Array(seg),im=new Array(seg).fill(0);for(j=0;j<seg;j++)re[j]=(x[start+j]-mean)*win[j];fft(re,im);for(j=0;j<=seg/2;j++){var pwr=(re[j]*re[j]+im[j]*im[j])/(1/dt*sumw2);if(j!==0&&j!==seg/2)pwr*=2;psd[j]+=pwr;}count++;}
    if(!count)return {error:tr('تعذر تقسيم الإشارة إلى مقاطع كافية.','Unable to form sufficient Welch segments.')};for(j=0;j<psd.length;j++)psd[j]/=count;var df=1/(seg*dt),variance=0;for(j=1;j<psd.length;j++)variance+=psd[j]*df;var rms=Math.sqrt(Math.max(0,variance)),peak=1;for(j=2;j<psd.length;j++)if(psd[j]>psd[peak])peak=j;var freq=psd.map(function(_,k){return k*df;});return {id:id,n:n,seg:seg,count:count,fs:1/dt,df:df,mean:mean,rms:rms,variance:variance,peakHz:freq[peak],peakPsd:psd[peak],psd:psd,freq:freq,unit:mode==='v'?'V':'A',duration:span};}
  function draw(r){var c=panel.querySelector('canvas'),ctx=c.getContext('2d'),w=c.width=Math.max(320,c.clientWidth)*devicePixelRatio,h=c.height=190*devicePixelRatio;ctx.fillStyle='#081321';ctx.fillRect(0,0,w,h);if(!r||r.error){ctx.fillStyle='#fbbf24';ctx.fillText(r?r.error:'',12,24);return;}var vals=r.psd.slice(1).filter(finite),mx=Math.max.apply(null,vals.concat([1e-30])),mn=Math.max(1e-30,mx*1e-7);ctx.strokeStyle='#26384e';for(var g=0;g<5;g++){var yy=12+g*(h-30)/4;ctx.beginPath();ctx.moveTo(42,yy);ctx.lineTo(w-8,yy);ctx.stroke();}ctx.strokeStyle='#f59e0b';ctx.lineWidth=2;ctx.beginPath();r.psd.forEach(function(v,i){if(i===0)return;var x=42+(i-1)/(r.psd.length-2)*(w-52),y=h-18-(Math.log10(Math.max(mn,v))-Math.log10(mn))/(Math.log10(mx)-Math.log10(mn)||1)*(h-34);if(i===1)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.stroke();ctx.fillStyle='#cbd5e1';ctx.font=(11*devicePixelRatio)+'px sans-serif';ctx.fillText(r.df.toPrecision(3)+' Hz/bin',42,h-4);ctx.fillText((r.freq[r.freq.length-1]).toPrecision(3)+' Hz',w-75,h-4);}
  function render(){var r=analyze();last=r;var el=panel.querySelector('#px82stats');if(r.error){el.innerHTML='<p>'+esc(r.error)+'</p>';draw(r);return;}var u=r.unit;el.innerHTML='<div><b>'+tr('ضوضاء RMS المقدّرة','Estimated noise RMS')+'</b>: '+r.rms.toPrecision(4)+' '+u+' · <b>'+tr('المتوسط المستبعد','Removed DC mean')+'</b>: '+r.mean.toPrecision(4)+' '+u+'</div><div><b>'+tr('قمة كثافة الطيف','Peak PSD')+'</b>: '+r.peakPsd.toExponential(3)+' '+u+'²/Hz عند '+r.peakHz.toPrecision(4)+' Hz</div><small>'+tr('معدل العينات','Sample rate')+': '+r.fs.toPrecision(4)+' Hz · Δf: '+r.df.toPrecision(4)+' Hz · '+tr('مقاطع Welch','Welch segments')+': '+r.count+' · '+tr('العينات','Samples')+': '+r.n+'</small>';draw(r);}
  function csv(){if(!last||last.error)return;var u=last.unit,lines=['frequency_Hz,psd_'+u+'2_per_Hz'];last.psd.forEach(function(v,i){lines.push(last.freq[i]+','+v);});var blob=new Blob([lines.join('\n')],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='zevox_noise_psd_'+last.id+'.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url);},1000);}
  function open(){if(!panel){panel=document.createElement('section');panel.id='px82panel';panel.innerHTML='<header><b>〰️ '+tr('محلل الضوضاء PSD V82','Noise Spectrum / PSD Analyzer V82')+'</b><button data-close>✕</button></header><p>'+tr('يقدّر ضوضاء/تموج الإشارة المرصودة من عينات transient باستخدام طريقة Welch وكثافة القدرة الطيفية PSD، مع تكامل الطيف لحساب RMS. هذه قراءة لما ظهر في المحاكاة الزمنية وليست توليداً فيزيائياً لضوضاء Johnson-Nyquist أو Shot داخل نماذج العناصر.','Estimates observed signal noise/ripple from transient samples using Welch PSD and integrates the spectrum for RMS. This measures what is present in the transient capture; it does not physically inject Johnson-Nyquist or shot noise into device models.')+'</p><div class="px82tools"><select id="px82part"></select><select id="px82mode"><option value="v">'+tr('الجهد','Voltage')+'</option><option value="i">'+tr('التيار','Current')+'</option></select><select id="px82seg"><option value="128">128</option><option value="256" selected>256</option><option value="512">512</option><option value="1024">1024</option></select><button data-run>'+tr('تحليل PSD','Analyze PSD')+'</button><button data-csv>CSV</button></div><canvas></canvas><div id="px82stats"></div><footer>'+tr('يستخدم إزالة المتوسط ونافذة Hann وتقسيم Welch بتداخل 50%. يجب أن تكون مدة الالتقاط ومعدل العينات مناسبين للنطاق الترددي المطلوب؛ لا يمكن استنتاج ضوضاء أعلى من حد Nyquist.','Uses mean removal, a Hann window and Welch segments with 50% overlap. Capture duration and sample rate must suit the desired bandwidth; noise above Nyquist cannot be inferred.')+'</footer>';document.body.appendChild(panel);panel.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;if(b.hasAttribute('data-close'))panel.style.display='none';if(b.hasAttribute('data-run'))render();if(b.hasAttribute('data-csv'))csv();});panel.querySelector('#px82mode').addEventListener('change',function(){mode=this.value;render();});}var sel=panel.querySelector('#px82part'),old=sel.value,cs=Array.isArray(window.comps)?window.comps:[];sel.innerHTML=cs.map(function(c){return '<option value="'+esc(c.id)+'">'+esc(c.id)+' · '+esc(c.type)+'</option>';}).join('');if(old&&cs.some(function(c){return String(c.id)===old;}))sel.value=old;panel.style.display='block';render();}
  function install(){if(!hook()){setTimeout(install,100);return;}var st=document.createElement('style');st.textContent='#px82-open{min-height:40px;padding:7px 11px;border:1px solid #d97706;border-radius:9px;background:#451a03;color:#ffedd5;font-weight:800}#px82panel{position:fixed;z-index:2147483103;inset:3%;display:none;overflow:auto;background:#081321;color:#e5eefb;border:1px solid #d97706;border-radius:15px;padding:12px;font:14px system-ui;box-shadow:0 15px 60px #000b}#px82panel header,#px82panel .px82tools{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}#px82panel button,#px82panel select{min-height:40px;padding:7px 10px;border-radius:8px;border:1px solid #475569;background:#17283d;color:#fff}#px82panel canvas{display:block;width:100%;height:190px;margin-top:12px;background:#081321;border-radius:8px}#px82stats{line-height:1.9;padding:10px;background:#13243a;border-radius:9px;margin-top:10px}#px82panel footer,#px82panel p{font-size:12px;color:#a9bfd8;line-height:1.6}';document.head.appendChild(st);var b=document.createElement('button');b.id='px82-open';b.type='button';b.textContent='〰️ '+tr('تحليل الضوضاء','Noise PSD');b.onclick=open;if(window.pxAddBar)window.pxAddBar(b);else{var bar=document.getElementById('paletteBar');if(bar)bar.appendChild(b);else document.body.appendChild(b);}}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
})();
'''


MARK_NOISE_MODEL = "/*PROTEUS_NOISE_MODEL_V83*/"
NOISE_MODEL_JS = MARK_NOISE_MODEL + r'''
/*PROTEUS_NOISE_MODEL_V83*/
(function(){
  if(window.__pxNoiseModel83)return;window.__pxNoiseModel83=1;
  var panel=null,last=null,kB=1.380649e-23,qE=1.602176634e-19;
  var tr=function(a,b){return window.AR===false?b:a;};
  function esc(x){return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function si(x){if(typeof x==='number')return x;var m=String(x==null?'':x).trim().replace(/,/g,'.').match(/^([+-]?(?:\d+\.?\d*|\.\d+))\s*([pnumkKMGTµu]?)/);if(!m)return null;var z=Number(m[1]),u=m[2];return z*({p:1e-12,n:1e-9,u:1e-6,µ:1e-6,m:1e-3,k:1e3,K:1e3,M:1e6,G:1e9,T:1e12,'':1}[u]||1);}
  function calc(){
    var T=Math.max(1,Number(panel.querySelector('#px83temp').value)||300),f1=Math.max(0,Number(panel.querySelector('#px83lo').value)||0),f2=Math.max(f1,Number(panel.querySelector('#px83hi').value)||20000),bw=f2-f1;
    if(!(bw>0))return {error:tr('يجب أن يكون الحد الأعلى أكبر من الحد الأدنى.','Upper frequency must exceed lower frequency.')};
    var cs=Array.isArray(window.comps)?window.comps:[],sim=window.sim||{},rows=[];
    cs.forEach(function(c){if(!c||!c.id)return;var type=String(c.type||'').toLowerCase(),id=String(c.id),R=si(c.val!=null?c.val:c.value),rawI=sim.ok&&sim.I?sim.I[id]:null,I=rawI!=null&&Number.isFinite(Number(rawI))?Math.abs(Number(rawI)):null,kind='',density=null,unit='',note='';
      if(type.indexOf('resistor')>=0&&R>0){kind='Johnson–Nyquist';density=Math.sqrt(4*kB*T*R);unit='V/√Hz';note='R='+R.toPrecision(4)+' Ω';}
      else if(/diode|zener|led|bjt|transistor/.test(type)&&I!==null){kind='Shot (estimate)';density=Math.sqrt(2*qE*I);unit='A/√Hz';note='|I|='+I.toPrecision(4)+' A';}
      if(density!==null)rows.push({id:id,type:type,kind:kind,density:density,unit:unit,rms:density*Math.sqrt(bw),note:note});
    });
    rows.sort(function(a,b){return b.rms-a.rms;});
    return {temperature:T,low:f1,high:f2,bw:bw,rows:rows};
  }
  function csv(){if(!last||last.error)return;var lines=['reference,type,noise_model,source_density,unit,band_rms,operating_point'];last.rows.forEach(function(r){lines.push([r.id,r.type,r.kind,r.density,r.unit,r.rms,r.note].map(function(x){return '"'+String(x==null?'':x).replace(/"/g,'""')+'"';}).join(','));});var blob=new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='zevox_noise_model_v83.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url);},1000);}
  function render(){last=calc();var el=panel.querySelector('#px83out');if(last.error){el.textContent=last.error;return;}var html='<div class="px83summary"><b>'+tr('نطاق التحليل','Analysis band')+'</b>: '+last.low+'–'+last.high+' Hz ('+last.bw+' Hz) · '+tr('الحرارة','Temperature')+': '+last.temperature+' K</div>';
    html+='<div style="overflow:auto"><table><thead><tr><th>'+tr('العنصر','Part')+'</th><th>'+tr('النموذج','Model')+'</th><th>'+tr('كثافة المصدر','Source density')+'</th><th>'+tr('RMS ضمن النطاق','Band RMS')+'</th><th>'+tr('نقطة التشغيل','Operating point')+'</th></tr></thead><tbody>';
    last.rows.forEach(function(r){html+='<tr><td>'+esc(r.id)+'<small>'+esc(r.type)+'</small></td><td>'+esc(r.kind)+'</td><td>'+r.density.toExponential(3)+' '+r.unit+'</td><td>'+r.rms.toExponential(3)+' '+(r.unit.indexOf('V')===0?'V':'A')+'</td><td>'+esc(r.note)+'</td></tr>';});
    html+='</tbody></table></div>';if(!last.rows.length)html+='<p>'+tr('لم يتم العثور على مقاومات بقيمة قابلة للقراءة أو عناصر اتجاهية لها تيار تشغيل.','No readable resistor values or junction devices with operating current were found.')+'</p>';
    html+='<p class="px83note">'+tr('هذه تقديرات لمصادر ضوضاء مكافئة لكل عنصر: Johnson للمقاومات وShot اعتماداً على |I| المحسوب. لا نحسب ضوضاء خرج الدائرة لأن نقل كل مصدر عبر الشبكة غير متاح هنا. لا تُحقن هذه المصادر في محلّل MNA، ولا يشمل التقدير ضوضاء 1/f أو المضخمات أو الارتباطات. تيار العنصر الاتجاهي مجرد تقريب لتيار الوصلة.','These are per-component equivalent source estimates: resistor Johnson noise and shot noise based on solved |I|. They are not combined into a circuit output-noise figure because transfer through the network is not calculated. Sources are not injected into MNA; 1/f, amplifier noise and correlations are omitted. Device current is only an approximation to junction current.')+'</p>';el.innerHTML=html;
  }
  function open(){if(!panel){panel=document.createElement('section');panel.id='px83panel';panel.innerHTML='<header><b>⚛ '+tr('نمذجة مصادر الضوضاء V83','Noise Source Modeling V83')+'</b><button data-close>✕</button></header><p>'+tr('تقدير حراري Johnson–Nyquist للمقاومات وShot للأجهزة الاتجاهية انطلاقاً من نقطة تشغيل المحاكاة. اختر نطاق التردد ودرجة الحرارة.','Estimate resistor Johnson–Nyquist and junction-device shot-noise sources from the simulated operating point. Set bandwidth and temperature.')+'</p><div class="px83tools"><label>T (K)<input id="px83temp" type="number" min="1" value="300"></label><label>f low (Hz)<input id="px83lo" type="number" min="0" value="0"></label><label>f high (Hz)<input id="px83hi" type="number" min="1" value="20000"></label><button data-run>'+tr('احسب','Calculate')+'</button><button data-csv>CSV</button></div><div id="px83out"></div>';document.body.appendChild(panel);panel.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;if(b.hasAttribute('data-close'))panel.style.display='none';if(b.hasAttribute('data-run'))render();if(b.hasAttribute('data-csv'))csv();});}panel.style.display='block';render();}
  function install(){var st=document.createElement('style');st.textContent='#px83-open{min-height:40px;padding:7px 11px;border:1px solid #0d9488;border-radius:9px;background:#134e4a;color:#ccfbf1;font-weight:800}#px83panel{position:fixed;z-index:2147483104;inset:3%;display:none;overflow:auto;background:#081321;color:#e5eefb;border:1px solid #0d9488;border-radius:15px;padding:12px;font:14px system-ui;box-shadow:0 15px 60px #000b}#px83panel header,#px83panel .px83tools{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}#px83panel button,#px83panel input{min-height:38px;padding:6px 9px;border-radius:8px;border:1px solid #475569;background:#17283d;color:#fff}#px83panel label{display:grid;gap:3px;font-size:11px;color:#a9bfd8}#px83out{line-height:1.65}#px83out table{width:100%;border-collapse:collapse;text-align:left;font-size:12px}#px83out th,#px83out td{padding:8px;border-bottom:1px solid #334155}#px83out small{display:block;color:#94a3b8}#px83out .px83summary{padding:9px;margin:8px 0;background:#13243a;border-radius:9px}#px83out .px83note{font-size:12px;color:#a9bfd8;line-height:1.6}';document.head.appendChild(st);var b=document.createElement('button');b.id='px83-open';b.type='button';b.textContent='⚛ '+tr('نمذجة الضوضاء','Noise Model');b.onclick=open;if(window.pxAddBar)window.pxAddBar(b);else{var bar=document.getElementById('paletteBar');if(bar)bar.appendChild(b);else document.body.appendChild(b);}}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
})();
'''


MARK_NOISE_OUTPUT = "/*PROTEUS_NOISE_OUTPUT_V84*/"
NOISE_OUTPUT_JS = MARK_NOISE_OUTPUT + r'''
/*PROTEUS_NOISE_OUTPUT_V84*/
(function(){
 if(window.__pxNoiseOutput84)return;window.__pxNoiseOutput84=1;
 var panel=null,last=null,tr=function(a,b){return window.AR===false?b:a;};
 function esc(x){return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
 function open(){if(!window.pxAc||typeof window.pxAc.analyzeNoiseCircuit!=='function'){alert(tr('محرك AC غير متاح.','AC engine is unavailable.'));return;}
  if(!panel){panel=document.createElement('section');panel.id='px84panel';panel.innerHTML='<header><b>∿ '+tr('ضوضاء خرج الدائرة V84','Circuit Output Noise V84')+'</b><button data-close>✕</button></header><p>'+tr('يحوّل ضوضاء Johnson للمقاومات وShot التقديرية للدايودات إلى مصادر Norton مكافئة، ثم يحل تأثير كل مصدر عبر شبكة AC ويجمع PSD غير المترابط عند عقدة الخرج.','Converts resistor Johnson and estimated diode shot noise into equivalent Norton sources, propagates each through the AC network, then sums uncorrelated output PSD at the selected node.')+'</p><div class="px84tools"><label>'+tr('الدخل المرجعي','Reference source')+'<select id="px84in"></select></label><label>'+tr('عقدة الخرج','Output node')+'<select id="px84out"></select></label><label>T (K)<input id="px84t" type="number" min="1" value="300"></label><label>f low (Hz)<input id="px84lo" type="number" min="0" value="10"></label><label>f high (Hz)<input id="px84hi" type="number" min="1" value="1000000"></label><button data-run>'+tr('احسب ضوضاء الخرج','Calculate output noise')+'</button><button data-csv>CSV</button></div><div id="px84result"></div>';document.body.appendChild(panel);panel.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;if(b.hasAttribute('data-close'))panel.style.display='none';if(b.hasAttribute('data-run'))run();if(b.hasAttribute('data-csv'))csv();});}
  var cs=Array.isArray(window.comps)?window.comps:[],src=cs.filter(function(c){return window.isSource&&window.isSource(c);}),pins=[];
  try{var pa=window.scope&&window.scope.probeA&&window.scope.probeA.key;if(pa)pins.push({key:pa,label:pa});var nm=window.nodeMap(cs,window.wires||[]);Object.keys(nm.node||{}).forEach(function(k){if(!pins.some(function(p){return p.key===k;}))pins.push({key:k,label:k});});}catch(e){}
  panel.querySelector('#px84in').innerHTML=src.map(function(c){return '<option value="'+esc(c.id)+'">'+esc(c.id)+'</option>';}).join('');panel.querySelector('#px84out').innerHTML=pins.map(function(p){return '<option value="'+esc(p.key)+'">'+esc(p.label)+'</option>';}).join('');panel.style.display='block';run();
 }
 function run(){var el=panel.querySelector('#px84result'),r=window.pxAc.analyzeNoiseCircuit(panel.querySelector('#px84in').value,panel.querySelector('#px84out').value,+panel.querySelector('#px84lo').value,+panel.querySelector('#px84hi').value,+panel.querySelector('#px84t').value);last=r;if(r.error){el.textContent=tr('تعذر التحليل: ','Analysis failed: ')+r.error;return;}var h='<div class="px84summary"><b>'+tr('ضوضاء الخرج الكلية RMS','Total output noise RMS')+'</b>: '+r.outputRms.toExponential(4)+' V<br>'+tr('النطاق','Band')+': '+r.fmin+'–'+r.fmax+' Hz · T='+r.temperature+' K · '+tr('المصادر','Sources')+': '+r.contributions.length+'</div><table><thead><tr><th>'+tr('المصدر','Source')+'</th><th>'+tr('النموذج','Model')+'</th><th>RMS (V)</th></tr></thead><tbody>';
  r.contributions.forEach(function(x){h+='<tr><td>'+esc(x.id)+'</td><td>'+esc(x.model)+'</td><td>'+x.rms.toExponential(4)+'</td></tr>';});h+='</tbody></table>';if(r.skipped&&r.skipped.length)h+='<p>⚠ '+tr('عناصر غير مدعومة في نموذج AC: ','Unsupported AC elements: ')+esc(r.skipped.join(', '))+'</p>';h+='<p class="px84note">'+tr('الحساب يجمع المصادر غير المترابطة بالقدرة (PSD) ثم يدمجها عددياً على التردد. مصادر المقاومات ودايودات الوصلات فقط مشمولة حالياً؛ لا يشمل ضوضاء BJT الداخلية أو MOSFET أو المضخمات أو 1/f أو الارتباطات. قد تفشل النتائج إذا كانت نقطة التشغيل أو شبكة AC غير صالحة.','Uncorrelated sources are summed in power (PSD) and numerically integrated over frequency. Only resistor and junction-diode sources are included; internal BJT, MOSFET, amplifier, 1/f and correlated noise are not. Results depend on a valid operating point and AC network.')+'</p>';el.innerHTML=h;}
 function csv(){if(!last||last.error)return;var lines=['source,model,output_noise_rms_V'];last.contributions.forEach(function(x){lines.push([x.id,x.model,x.rms].join(','));});lines.push('TOTAL,combined,'+last.outputRms);var blob=new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'}),u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='zevox_output_noise_v84.csv';a.click();setTimeout(function(){URL.revokeObjectURL(u);},1000);}
 function install(){var st=document.createElement('style');st.textContent='#px84-open{min-height:40px;padding:7px 11px;border:1px solid #7c3aed;border-radius:9px;background:#3b0764;color:#f3e8ff;font-weight:800}#px84panel{position:fixed;z-index:2147483105;inset:3%;display:none;overflow:auto;background:#081321;color:#e5eefb;border:1px solid #7c3aed;border-radius:15px;padding:12px;font:14px system-ui;box-shadow:0 15px 60px #000b}#px84panel header,#px84panel .px84tools{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}#px84panel button,#px84panel input,#px84panel select{min-height:38px;padding:6px 9px;border-radius:8px;border:1px solid #475569;background:#17283d;color:#fff}#px84panel label{display:grid;gap:3px;font-size:11px;color:#a9bfd8}#px84result{line-height:1.7}#px84result table{width:100%;border-collapse:collapse;font-size:12px}#px84result td,#px84result th{padding:8px;border-bottom:1px solid #334155;text-align:left}#px84result .px84summary{padding:10px;background:#13243a;border-radius:9px;margin:10px 0}#px84result .px84note,#px84result p{font-size:12px;color:#a9bfd8;line-height:1.6}';document.head.appendChild(st);var b=document.createElement('button');b.id='px84-open';b.type='button';b.textContent='∿ '+tr('ضوضاء الخرج','Output Noise');b.onclick=open;if(window.pxAddBar)window.pxAddBar(b);else{var bar=document.getElementById('paletteBar');if(bar)bar.appendChild(b);else document.body.appendChild(b);}}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
})();
'''


MARK_NOISE_ADV = "/*PROTEUS_NOISE_ADV_V85*/"
NOISE_ADV_EDITS = [
    ("/*PROTEUS_NOISE_OUTPUT_V84*/\n(function(){", "/*PROTEUS_NOISE_OUTPUT_V84*/\n/*PROTEUS_NOISE_ADV_V85*/\n(function(){"),
    ("tr('ضوضاء خرج الدائرة V84','Circuit Output Noise V84')", "tr('ضوضاء خرج الدائرة V85','Circuit Output Noise V85')"),
    ('<label>T (K)<input id="px84t" type="number" min="1" value="300"></label><label>f low (Hz)', '<label>T (K)<input id="px84t" type="number" min="1" value="300"></label><label>Kf (A²)<input id="px84kf" type="number" min="0" step="any" value="0"></label><label>f low (Hz)'),
    ("+panel.querySelector('#px84hi').value,+panel.querySelector('#px84t').value);", "+panel.querySelector('#px84hi').value,+panel.querySelector('#px84t').value,+panel.querySelector('#px84kf').value);"),
    ('مصادر المقاومات ودايودات الوصلات فقط مشمولة حالياً؛ لا يشمل ضوضاء BJT الداخلية أو MOSFET أو المضخمات أو 1/f أو الارتباطات.', 'يشمل مقاومات Johnson وShot تقديري للدايود وShot للمجمّع/القاعدة في BJT وضوضاء القناة الحرارية للـ MOSFET بتقريب القناة الطويلة في التشبع. معامل Kf الاختياري يضيف 1/f يحدده المستخدم لفروع BJT/MOSFET ولا يُستخرج من نشرات البيانات، ويُستخدم حد أدنى 1 Hz عند DC. لا يشمل ضوضاء المضخمات أو مقاومة القاعدة أو الارتباطات أو نماذج flicker التفصيلية.'),
    ('Only resistor and junction-diode sources are included; internal BJT, MOSFET, amplifier, 1/f and correlated noise are not.', 'Includes resistor Johnson, estimated diode shot, BJT collector/base shot and MOSFET channel thermal noise using the long-channel saturation approximation. Optional Kf applies a user-specified 1/f current-noise coefficient to BJT/MOSFET branches; it is not extracted from device datasheets; a 1 Hz floor is used at DC. Op-amp noise, base-resistance noise, correlations and detailed device flicker models remain omitted.'),
    ("zevox_output_noise_v84.csv", "zevox_output_noise_v85.csv"),
]

MARK_NOISE_OPAMP = "/*PROTEUS_OPAMP_NOISE_V86*/"
NOISE_OPAMP_EDITS = [
    ("/*PROTEUS_NOISE_ADV_V85*/\n(function(){", "/*PROTEUS_NOISE_ADV_V85*/\n/*PROTEUS_OPAMP_NOISE_V86*/\n(function(){"),
    ("ضوضاء المضخمات أو مقاومة القاعدة أو الارتباطات أو نماذج flicker التفصيلية.", "ضوضاء الجهد للمضخمات ومقاومة القاعدة والارتباطات ونماذج flicker التفصيلية غير مشمولة. تُضاف هنا ضوضاء تيار الدخل للموديلات المدعومة بقيم كثافة نموذجية مستقلة لكل مدخل، وليست مواصفات مضمونة لكل قطعة."),
    ("Op-amp noise, base-resistance noise, correlations and detailed device flicker models remain omitted.", "Op-amp voltage noise, base-resistance noise, correlations and detailed device flicker models remain omitted. Supported amplifier models now include independent typical input-current-noise densities at each input; presets are not guaranteed per-device datasheet values."),
    ("zevox_output_noise_v85.csv", "zevox_output_noise_v86.csv"),
]

MARK_LF357_FAMILY = "/*PROTEUS_LF357_FAMILY_V87*/"
LF357_FAMILY_EDITS = [
    ("/*PROTEUS_OPAMP_NOISE_V86*/\n(function(){", "/*PROTEUS_OPAMP_NOISE_V86*/\n/*PROTEUS_LF357_FAMILY_V87*/\n(function(){"),
    ("ضوضاء الجهد للمضخمات ومقاومة القاعدة والارتباطات ونماذج flicker التفصيلية غير مشمولة. تُضاف هنا ضوضاء تيار الدخل للموديلات المدعومة بقيم كثافة نموذجية مستقلة لكل مدخل، وليست مواصفات مضمونة لكل قطعة.", "تُحسب ضوضاء تيار الدخل وضوضاء الجهد التفاضلية للموديلات المدعومة. عائلة LF155/LF156/LF256/LF257/LF355/LF356/LF357 تستخدم نقاط TI النموذجية عند 100Hz و1kHz (25°C و±15V) مع استيفاء لوغاريتمي بينهما. LF357 يتطلب كسباً مغلقاً لا يقل عن 5 للاستقرار؛ لا يفرض النموذج هذا الشرط تلقائياً. لا تشمل النتائج الارتباطات أو ضوضاء 1/f التفصيلية خارج نقاط البيانات.") ,
    ("Op-amp voltage noise, base-resistance noise, correlations and detailed device flicker models remain omitted. Supported amplifier models now include independent typical input-current-noise densities at each input; presets are not guaranteed per-device datasheet values.", "Supported op-amps include input-current noise; the LF155/LF156/LF256/LF257/LF355/LF356/LF357 family also includes differential series input-voltage noise. TI typical values at 100Hz and 1kHz (25°C, ±15V) are log-interpolated between points. LF357 requires closed-loop gain >=5 for stability; the educational model does not enforce it. Noise correlations and detailed 1/f spectra remain outside this model."),
    ("zevox_output_noise_v86.csv", "zevox_output_noise_v87.csv"),
]

# =====================================================================================================================
# Feature 27: Advanced display studio (LCD / OLED / TFT / LED matrix / 7-segment)
# =====================================================================================================================
MARK_DISPLAY_STUDIO = "/*PROTEUS_DISPLAY_STUDIO_V88*/"
DISPLAY_STUDIO_JS = MARK_DISPLAY_STUDIO + r'''
(function(){
  if(window.__pxDisplayStudioV88)return;window.__pxDisplayStudioV88=1;
  function tr(ar,en){return (typeof AR!=='undefined'&&AR)?ar:en;}
  var btn=document.createElement('button');btn.id='px88-open';btn.textContent='▣ '+tr('استوديو الشاشات','Display Studio');
  var panel=null,state={kind:'lcd16',line1:'ZEVOX WORKSHOP',line2:'DISPLAY READY',line3:'V=5.00V',line4:'SYSTEM ONLINE',brightness:85,fg:'#38f5a5',bg:'#071b18'};
  var types=[['lcd16','LCD 16×2','LCD 16x2'],['lcd20','LCD 20×4','LCD 20x4'],['oled','OLED SSD1306','OLED 128x64'],['oled9','OLED SSD1309','OLED 128x64'],['tft7735','TFT ST7735','TFT 160x128'],['tft9341','TFT ILI9341','TFT 240x320'],['tft9486','TFT ILI9486','TFT 320x480'],['nokia','Nokia 5110','PCD8544 84x48'],['seven','7-Segment 4 digits','4-digit LED'],['matrix','LED Matrix','MAX7219 8x8']];
  function create(){
    if(panel)return panel;
    panel=document.createElement('section');panel.id='px88-panel';
    panel.innerHTML='<header class="px88-head"><b>▣ '+tr('استوديو الشاشات المتقدمة V88','Advanced Display Studio V88')+'</b><button data-close>✕</button></header><div class="px88-layout"><div class="px88-preview"><div class="px88-device"><canvas id="px88-canvas" width="640" height="420"></canvas></div><small id="px88-info"></small></div><div class="px88-controls"><label>'+tr('نوع الشاشة','Display type')+'<select id="px88-kind">'+types.map(function(t){return '<option value="'+t[0]+'">'+t[1]+' — '+t[2]+'</option>';}).join('')+'</select></label>';
    for(var i=1;i<=4;i++)panel.innerHTML+='<label>'+tr('السطر ','Line ')+i+'<input id="px88-l'+i+'" maxlength="32"></label>';
    panel.innerHTML+='<label>'+tr('سطوع الشاشة','Brightness')+' <output id="px88-bright-out"></output><input id="px88-bright" type="range" min="10" max="100" value="85"></label><div class="px88-colors"><label>'+tr('لون النص','Text color')+'<input id="px88-fg" type="color"></label><label>'+tr('لون الخلفية','Background')+'<input id="px88-bg" type="color"></label></div><div class="px88-actions"><button data-demo>'+tr('بيانات تجريبية','Demo data')+'</button><button data-export>'+tr('تصدير PNG','Export PNG')+'</button><button data-json>'+tr('حفظ الإعدادات JSON','Save JSON')+'</button></div><p class="px88-note">'+tr('هذه معاينة تصميمية تفاعلية. محاكاة بروتوكولات SPI/I²C/parallel وتوقيتات المتحكم ليست جزءاً من هذه المعاينة.','Interactive visual preview. SPI/I²C/parallel protocol and controller timing simulation are not included in this preview.')+'</p></div></div>';
    document.body.appendChild(panel);panel.querySelector('[data-close]').onclick=close;
    panel.querySelector('#px88-kind').onchange=function(){state.kind=this.value;draw();};
    for(let i=1;i<=4;i++)(function(n){var el=panel.querySelector('#px88-l'+n);el.value=state['line'+n];el.oninput=function(){state['line'+n]=this.value;draw();};})(i);
    panel.querySelector('#px88-bright').oninput=function(){state.brightness=+this.value;panel.querySelector('#px88-bright-out').textContent=state.brightness+'%';draw();};
    panel.querySelector('#px88-fg').oninput=function(){state.fg=this.value;draw();};panel.querySelector('#px88-bg').oninput=function(){state.bg=this.value;draw();};
    panel.querySelector('[data-demo]').onclick=function(){state.line1='ZEVOX DISPLAY';state.line2='SENSOR: ACTIVE';state.line3='TEMP: 24.8 C';state.line4='VOLTAGE: 5.00V';sync();draw();};
    panel.querySelector('[data-export]').onclick=function(){var a=document.createElement('a');a.download='zevox-display-preview.png';a.href=panel.querySelector('canvas').toDataURL('image/png');a.click();};
    panel.querySelector('[data-json]').onclick=function(){var blob=new Blob([JSON.stringify(state,null,2)],{type:'application/json'}),u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='zevox-display-config.json';a.click();setTimeout(function(){URL.revokeObjectURL(u);},1000);};
    sync();return panel;
  }
  function sync(){if(!panel)return;for(var i=1;i<=4;i++)panel.querySelector('#px88-l'+i).value=state['line'+i];panel.querySelector('#px88-kind').value=state.kind;panel.querySelector('#px88-bright').value=state.brightness;panel.querySelector('#px88-bright-out').textContent=state.brightness+'%';panel.querySelector('#px88-fg').value=state.fg;panel.querySelector('#px88-bg').value=state.bg;}
  function draw(){if(!panel)return;var c=panel.querySelector('canvas'),x=c.getContext('2d'),k=state.kind,scale=state.brightness/100;x.clearRect(0,0,640,420);x.fillStyle='#111827';x.fillRect(12,12,616,396);x.fillStyle='#64748b';x.fillRect(30,30,580,360);
    var sx=70,sy=72,sw=500,sh=276;if(k==='tft9341'||k==='tft9486'){sw=300;sh=320;sx=170;sy=48;}if(k==='seven'){sw=440;sh=180;sx=100;sy=120;}if(k==='matrix'){sw=300;sh=300;sx=170;sy=60;}if(k==='nokia'){sw=460;sh=260;sx=90;sy=80;}
    x.fillStyle=state.bg;x.fillRect(sx,sy,sw,sh);x.save();x.globalAlpha=scale;x.fillStyle=state.fg;x.strokeStyle=state.fg;
    if(k==='seven'){var digits=String(state.line1||'1234').replace(/\D/g,'').slice(0,4).padStart(4,'0'),map={0:'abcdef',1:'bc',2:'abged',3:'abgcd',4:'fgbc',5:'afgcd',6:'afgecd',7:'abc',8:'abcdefg',9:'abfgcd'},seg={a:[0,0,42,8],b:[42,8,8,42],c:[42,58,8,42],d:[0,92,42,8],e:[-8,58,8,42],f:[-8,8,8,42],g:[0,46,42,8]};digits.split('').forEach(function(d,i){var ox=sx+58+i*105,oy=sy+35;Object.keys(seg).forEach(function(s){var a=seg[s],on=(map[d]||'').indexOf(s)>=0;x.fillStyle=on?state.fg:'#263238';x.fillRect(ox+a[0],oy+a[1],a[2],a[3]);});});}
    else if(k==='matrix'){for(var r=0;r<8;r++)for(var col=0;col<8;col++){var on=((r*7+col*3+String(state.line1).length)%5)<2;x.globalAlpha=on?scale:.12;x.fillStyle=state.fg;x.beginPath();x.arc(sx+35+col*33,sy+35+r*33,10,0,Math.PI*2);x.fill();}}
    else{var rows=k==='lcd20'?4:2,mono=(k==='lcd16'||k==='lcd20'),font=mono?25:k==='nokia'?22:24;x.font='bold '+font+'px monospace';x.textBaseline='middle';x.textAlign='left';for(var j=0;j<rows;j++){var line=state['line'+(j+1)]||'';if(mono)line=line.slice(0,k==='lcd20'?20:16);x.fillText(line,sx+18,sy+sh*(j+0.7)/(rows+0.2),sw-36);}if(k.indexOf('tft')===0){x.fillStyle='#f59e0b';x.fillRect(sx+18,sy+sh-34,sw-36,5);x.fillStyle='#38bdf8';x.fillRect(sx+18,sy+sh-24,(sw-36)*.68,5);}if(k==='oled'||k==='oled9'||k==='nokia'){x.globalAlpha=scale*.55;for(var gx=0;gx<sw;gx+=12)for(var gy=0;gy<sh;gy+=12)x.fillRect(sx+gx,sy+gy,1,1);}}
    x.restore();panel.querySelector('#px88-info').textContent=types.filter(function(t){return t[0]===k;})[0][2]+' · '+state.brightness+'%';}
  function render(){create();sync();panel.style.display='flex';draw();}function close(){if(panel)panel.style.display='none';}
  btn.onclick=render;var style=document.createElement('style');style.textContent='#px88-open{min-height:40px;padding:7px 11px;border:1px solid #0891b2;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800;white-space:nowrap}#px88-panel{display:none;position:fixed;inset:0;z-index:2147482990;background:#020617f2;color:#e2e8f0;flex-direction:column;overflow:auto;padding:10px;box-sizing:border-box;font:14px system-ui}#px88-panel .px88-head{display:flex;justify-content:space-between;align-items:center;padding:8px 4px;position:sticky;top:0;background:#020617;z-index:2}#px88-panel button,#px88-panel select,#px88-panel input{font:inherit}#px88-panel button{min-height:40px;border:1px solid #475569;border-radius:9px;background:#1e293b;color:#fff;padding:7px 10px}#px88-panel .px88-layout{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(260px,.7fr);gap:12px;max-width:1200px;width:100%;margin:10px auto}#px88-panel .px88-device,#px88-panel .px88-controls{background:#0f172a;border:1px solid #334155;border-radius:14px;padding:10px}#px88-panel canvas{display:block;width:100%;height:auto;max-height:68vh;object-fit:contain}#px88-panel .px88-controls{display:flex;flex-direction:column;gap:8px}#px88-panel label{display:flex;flex-direction:column;gap:4px;color:#cbd5e1;font-size:12px}#px88-panel input:not([type=color]):not([type=range]),#px88-panel select{width:100%;min-height:40px;box-sizing:border-box;background:#111c2e;color:#fff;border:1px solid #475569;border-radius:8px;padding:7px}#px88-panel .px88-colors,#px88-panel .px88-actions{display:grid;grid-template-columns:1fr 1fr;gap:8px}#px88-panel .px88-note{font-size:11px;color:#94a3b8;line-height:1.5}@media(max-width:720px){#px88-panel .px88-layout{grid-template-columns:1fr}#px88-panel canvas{max-height:42vh}}';document.head.appendChild(style);
  function install(){var bar=document.getElementById('paletteBar');if(!bar){setTimeout(install,350);return;}if(!document.getElementById('px88-open')){var scope=document.getElementById('btnScope');if(scope&&scope.parentNode===bar)scope.insertAdjacentElement('afterend',btn);else bar.appendChild(btn);}}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel&&panel.style.display==='flex')close();});
})();
'''



# =====================================================================================================================
# Feature 28: Display bus and controller laboratory (I2C / SPI / parallel)
# =====================================================================================================================
MARK_DISPLAY_BUS_LAB = "/*PROTEUS_DISPLAY_BUS_LAB_V89*/"
DISPLAY_BUS_LAB_JS = MARK_DISPLAY_BUS_LAB + r"""
(function(){
  if(window.__pxDisplayBusLabV89)return;window.__pxDisplayBusLabV89=1;
  var tr=function(ar,en){return (typeof AR!=='undefined'&&AR)?ar:en;};
  var btn=document.createElement('button'),panel=null;
  btn.id='px89-open';btn.textContent='⌁ '+tr('مختبر توصيل الشاشات','Display Bus Lab');
  var state={protocol:'i2c',controller:'esp32',display:'ssd1306',address:'0x3C',sda:'21',scl:'22',mosi:'23',miso:'19',sck:'18',cs:'5',dc:'2',rst:'4',message:'HELLO ZEVOX',parallel:'8'};
  var specs={
    i2c:{name:'I²C',pins:[['SDA','sda'],['SCL','scl']],note:'Two-wire shared bus; address is required.'},
    spi:{name:'SPI',pins:[['MOSI','mosi'],['MISO','miso'],['SCK','sck'],['CS','cs'],['D/C','dc'],['RESET','rst']],note:'Clocked serial bus; display modules commonly use MOSI, SCK, CS and D/C.'},
    parallel:{name:'Parallel',pins:[['D0–D7','parallel'],['CS','cs'],['D/C','dc'],['RESET','rst']],note:'Parallel data bus; pin count and timing depend on the controller.'}
  };
  var displays={ssd1306:{label:'OLED SSD1306',bus:'i2c'},ssd1309:{label:'OLED SSD1309',bus:'i2c'},sh1106:{label:'OLED SH1106',bus:'i2c'},ili9341:{label:'TFT ILI9341',bus:'spi'},st7735:{label:'TFT ST7735',bus:'spi'},ili9486:{label:'TFT ILI9486',bus:'spi'},pcd8544:{label:'Nokia 5110 / PCD8544',bus:'spi'},lcd1602:{label:'LCD 1602 backpack',bus:'i2c'},lcd_parallel:{label:'LCD 1602 parallel',bus:'parallel'}};
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function pinRows(){return specs[state.protocol].pins.map(function(p){return '<label>'+p[0]+'<input data-pin="'+p[1]+'" value="'+esc(state[p[1]])+'"></label>';}).join('');}
  function make(){
    if(panel)return panel;
    panel=document.createElement('section');panel.id='px89-panel';
    panel.innerHTML='<header><b>⌁ '+tr('مختبر ناقل الشاشات V89','Display Bus & Controller Lab V89')+'</b><button data-close>✕</button></header><div class="px89-grid"><section class="px89-card"><h3>'+tr('إعداد التوصيل','Connection setup')+'</h3><label>'+tr('المتحكم','Controller')+'<select id="px89-mcu"><option value="esp32">ESP32</option><option value="uno">Arduino UNO</option><option value="mega">Arduino Mega</option></select></label><label>'+tr('الشاشة','Display module')+'<select id="px89-display">'+Object.keys(displays).map(function(k){return '<option value="'+k+'">'+displays[k].label+'</option>';}).join('')+'</select></label><label>'+tr('البروتوكول','Bus protocol')+'<select id="px89-proto"><option value="i2c">I²C</option><option value="spi">SPI</option><option value="parallel">Parallel</option></select></label><div id="px89-pins"></div><label id="px89-address-wrap">'+tr('عنوان I²C','I²C address')+'<input id="px89-address" value="0x3C"></label><p id="px89-note"></p><button data-validate>'+tr('فحص التوصيل','Validate wiring')+'</button><p id="px89-result" aria-live="polite"></p></section><section class="px89-card"><h3>'+tr('اختبار الإرسال','Transmission test')+'</h3><label>'+tr('النص المراد عرضه','Display message')+'<textarea id="px89-message" rows="3">HELLO ZEVOX</textarea></label><button data-run>'+tr('محاكاة الإرسال','Run transmission')+'</button><h4>'+tr('سجل الإشارات','Signal trace')+'</h4><pre id="px89-trace">—</pre><h4>'+tr('مثال كود Arduino','Arduino code example')+'</h4><pre id="px89-code"></pre><div class="px89-actions"><button data-copy>'+tr('نسخ الكود','Copy code')+'</button><button data-download>'+tr('تنزيل الكود','Download code')+'</button></div></section></div><p class="px89-foot">'+tr('المختبر ينشئ مخطط توصيل وسجلًا تعليميًا وأمثلة كود؛ لا يدّعي تشغيل محاكاة كهربائية زمنية فعلية أو الاتصال بلوحة حقيقية.','This lab generates wiring guidance, an educational signal trace and code examples; it does not claim real-time electrical simulation or connection to physical hardware.')+'</p>';
    document.body.appendChild(panel);
    panel.querySelector('[data-close]').onclick=close;
    panel.querySelector('#px89-mcu').onchange=function(){state.controller=this.value;update();};
    panel.querySelector('#px89-display').onchange=function(){state.display=this.value;var bus=displays[state.display].bus;state.protocol=bus;panel.querySelector('#px89-proto').value=bus;update();};
    panel.querySelector('#px89-proto').onchange=function(){state.protocol=this.value;update();};
    panel.querySelector('#px89-address').oninput=function(){state.address=this.value;};
    panel.querySelector('#px89-message').oninput=function(){state.message=this.value;};
    panel.querySelector('[data-validate]').onclick=validate;
    panel.querySelector('[data-run]').onclick=run;
    panel.querySelector('[data-copy]').onclick=function(){var s=code();if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(s).then(function(){result(tr('تم نسخ الكود','Code copied'));},function(){result(tr('تعذر النسخ؛ استخدم التنزيل','Copy unavailable; use download'));});else result(tr('النسخ غير مدعوم في هذا المتصفح','Clipboard is unavailable'));};
    panel.querySelector('[data-download]').onclick=function(){var a=document.createElement('a'),u=URL.createObjectURL(new Blob([code()],{type:'text/plain'}));a.href=u;a.download='display_bus_example.ino';a.click();setTimeout(function(){URL.revokeObjectURL(u);},1200);};
    update();return panel;
  }
  function update(){
    if(!panel)return;
    panel.querySelector('#px89-mcu').value=state.controller;panel.querySelector('#px89-display').value=state.display;panel.querySelector('#px89-proto').value=state.protocol;
    panel.querySelector('#px89-pins').innerHTML=pinRows();
    panel.querySelectorAll('[data-pin]').forEach(function(el){el.oninput=function(){state[this.getAttribute('data-pin')]=this.value;};});
    panel.querySelector('#px89-address-wrap').style.display=state.protocol==='i2c'?'flex':'none';
    panel.querySelector('#px89-address').value=state.address;
    panel.querySelector('#px89-note').textContent=specs[state.protocol].note;
    panel.querySelector('#px89-message').value=state.message;
    panel.querySelector('#px89-code').textContent=code();
    panel.querySelector('#px89-trace').textContent='—';
    panel.querySelector('#px89-result').textContent='';
  }
  function result(s){panel.querySelector('#px89-result').textContent=s;}
  function validate(){
    var errors=[],seen={},pins=specs[state.protocol].pins;
    pins.forEach(function(p){var v=String(state[p[1]]||'').trim();if(!v)errors.push(p[0]+' is empty');if(v&&seen[v])errors.push('Pin '+v+' is assigned more than once');seen[v]=true;if(!/^[A-Za-z0-9_]+$/.test(v))errors.push('Invalid pin value: '+v);});
    if(state.protocol==='i2c'&&!/^0x[0-9a-f]{1,2}$/i.test(state.address))errors.push('I2C address must look like 0x3C');
    if(state.controller==='uno'&&state.protocol==='i2c'&&(state.sda!=='A4'||state.scl!=='A5'))errors.push('UNO hardware I2C normally uses SDA=A4 and SCL=A5');
    if(state.controller==='uno'&&state.protocol==='spi'&&(state.mosi!=='11'||state.miso!=='12'||state.sck!=='13'))errors.push('UNO hardware SPI normally uses MOSI=11, MISO=12, SCK=13');
    if(errors.length)result(tr('توجد ملاحظات: ','Issues: ')+errors.join(' · '));else result(tr('الإعدادات الأساسية متناسقة. راجع ورقة بيانات وحدتك قبل التوصيل.','Basic settings are consistent. Check your module datasheet before wiring.'));
    return !errors.length;
  }
  function code(){
    var msg=JSON.stringify(state.message),d=state.display;
    if(state.protocol==='i2c'){
      var addr=parseInt(state.address,16);if(!isFinite(addr))addr=0x3c;
      return '#include <Wire.h>\\n// Example I2C transaction (controller-specific display library required)\\nconst uint8_t DISPLAY_ADDR = 0x'+addr.toString(16).toUpperCase()+';\\nvoid setup(){ Wire.begin('+state.sda+', '+state.scl+'); Serial.begin(115200); }\\nvoid loop(){ const char *message = '+msg+'; Wire.beginTransmission(DISPLAY_ADDR); Wire.write(0x00); Wire.write((const uint8_t*)message, strlen(message)); Wire.endTransmission(); delay(1000); }\\n// Add the correct driver library and initialization sequence for '+d+'.';
    }
    if(state.protocol==='spi'){
      return '// SPI example; confirm voltage levels and controller command set.\\n#define DISP_MOSI '+state.mosi+'\\n#define DISP_MISO '+state.miso+'\\n#define DISP_SCK '+state.sck+'\\n#define DISP_CS '+state.cs+'\\n#define DISP_DC '+state.dc+'\\n#define DISP_RST '+state.rst+'\\nvoid setup(){ pinMode(DISP_CS,OUTPUT); pinMode(DISP_DC,OUTPUT); pinMode(DISP_RST,OUTPUT); SPI.begin(DISP_SCK,DISP_MISO,DISP_MOSI,DISP_CS); }\\nvoid loop(){ const char *message = '+msg+'; // Send commands/data using the '+d+' driver library.\\n}';
    }
    return '// Parallel display wiring template; implement timing from the controller datasheet.\\n#define DISP_DATA_WIDTH '+state.parallel+'\\n#define DISP_CS '+state.cs+'\\n#define DISP_DC '+state.dc+'\\n#define DISP_RST '+state.rst+'\\nvoid setup(){ pinMode(DISP_CS,OUTPUT); pinMode(DISP_DC,OUTPUT); pinMode(DISP_RST,OUTPUT); }\\nvoid loop(){ const char *message = '+msg+'; // Write bytes using the module-specific parallel driver.\\n}';
  }
  function run(){
    if(!validate())return;
    var bytes=unescape(encodeURIComponent(state.message)),arr=[];for(var i=0;i<bytes.length;i++)arr.push(bytes.charCodeAt(i));
    var lines=['Display: '+displays[state.display].label,'Bus: '+specs[state.protocol].name,'Payload: '+arr.length+' UTF-8 byte(s)'];
    if(state.protocol==='i2c')lines.push('START','Address '+state.address+' + WRITE','Control byte 0x00 (illustrative)','DATA: '+arr.map(function(v){return '0x'+v.toString(16).padStart(2,'0');}).join(' '),'STOP');
    else if(state.protocol==='spi')lines.push('CS LOW','Clock '+arr.length*8+' data bit(s)','MOSI bytes: '+arr.map(function(v){return '0x'+v.toString(16).padStart(2,'0');}).join(' '),'CS HIGH');
    else lines.push('CS ACTIVE','Parallel data bytes: '+arr.map(function(v){return '0x'+v.toString(16).padStart(2,'0');}).join(' '),'Controller-specific WR/RD timing omitted');
    panel.querySelector('#px89-trace').textContent=lines.join('\\n');panel.querySelector('#px89-code').textContent=code();
  }
  function open(){make();panel.style.display='flex';update();}
  function close(){if(panel)panel.style.display='none';}
  var style=document.createElement('style');style.textContent='#px89-open{min-height:40px;padding:7px 11px;border:1px solid #0e7490;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800;white-space:nowrap}#px89-panel{display:none;position:fixed;inset:0;z-index:2147482991;background:#020617f5;color:#e2e8f0;overflow:auto;padding:12px;box-sizing:border-box;font:14px system-ui;flex-direction:column}#px89-panel header{display:flex;justify-content:space-between;align-items:center;position:sticky;top:0;background:#020617;padding:8px;z-index:2}#px89-panel button,#px89-panel input,#px89-panel select,#px89-panel textarea{font:inherit}#px89-panel button{min-height:40px;border:1px solid #475569;border-radius:8px;background:#1e293b;color:white;padding:7px 10px}#px89-panel .px89-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;max-width:1100px;width:100%;margin:12px auto}#px89-panel .px89-card{background:#0f172a;border:1px solid #334155;border-radius:13px;padding:12px;display:flex;flex-direction:column;gap:9px;min-width:0}#px89-panel h3,#px89-panel h4{margin:2px 0}#px89-panel label{display:flex;flex-direction:column;gap:4px;color:#cbd5e1;font-size:12px}#px89-panel input,#px89-panel select,#px89-panel textarea{width:100%;min-height:40px;box-sizing:border-box;background:#111c2e;color:white;border:1px solid #475569;border-radius:8px;padding:8px}#px89-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#020617;border:1px solid #334155;border-radius:8px;padding:10px;min-height:70px;color:#a7f3d0;font-size:12px}#px89-panel .px89-actions{display:flex;gap:8px;flex-wrap:wrap}#px89-panel .px89-foot{max-width:1100px;margin:4px auto 20px;color:#94a3b8;font-size:11px;line-height:1.5}#px89-panel #px89-result{color:#fbbf24;font-size:12px;line-height:1.5}@media(max-width:700px){#px89-panel .px89-grid{grid-template-columns:1fr}}';document.head.appendChild(style);
  function install(){var bar=document.getElementById('paletteBar');if(!bar){setTimeout(install,350);return;}if(!document.getElementById('px89-open'))bar.appendChild(btn);}
  btn.onclick=open;if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
  document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel&&panel.style.display==='flex')close();});
})();
"""



# =====================================================================================================================
# Feature 29: Interactive display runtime bench V90
# =====================================================================================================================
MARK_DISPLAY_RUNTIME_BENCH = "/*PROTEUS_DISPLAY_RUNTIME_BENCH_V90*/"
DISPLAY_RUNTIME_BENCH_JS = MARK_DISPLAY_RUNTIME_BENCH + r"""
(function(){
 if(window.__pxDisplayRuntimeV90)return;window.__pxDisplayRuntimeV90=true;
 var btn=document.createElement('button'),panel=null;
 var cfg={kind:'oled',text:'ZEVORIX DISPLAY',line2:'LIVE FRAMEBUFFER',brightness:90,fg:'#55e6c1',bg:'#07131f',cols:16,rows:2};
 var tr=function(a,b){return typeof AR!=='undefined'&&AR?a:b;};
 function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
 function make(){
  if(panel)return panel;
  panel=document.createElement('section');panel.id='px90-panel';
  panel.innerHTML='<header><b>▣ '+tr('منضدة العرض الحي V90','Live Display Runtime Bench V90')+'</b><button data-close>✕</button></header><div class="px90-layout"><section class="px90-card"><h3>'+tr('إعدادات وحدة العرض','Display module')+'</h3><label>'+tr('نوع الشاشة','Display type')+'<select id="px90-kind"><option value="lcd">LCD character 16×2</option><option value="lcd20">LCD character 20×4</option><option value="oled">OLED 128×64</option><option value="tft">TFT 240×320</option><option value="matrix">LED matrix 8×8</option><option value="seven">7-segment ×4</option></select></label><label>'+tr('السطر الأول / النص','Line 1 / text')+'<textarea id="px90-text" rows="2"></textarea></label><label>'+tr('السطر الثاني','Line 2')+'<input id="px90-line2"></label><label>'+tr('السطوع','Brightness')+'<input id="px90-bright" type="range" min="5" max="100" value="90"></label><div class="px90-colors"><label>'+tr('لون المقدمة','Foreground')+'<input id="px90-fg" type="color"></label><label>'+tr('لون الخلفية','Background')+'<input id="px90-bg" type="color"></label></div><button data-render>'+tr('تحديث إطار العرض','Render frame')+'</button><button data-export>'+tr('تصدير الإطار PNG','Export frame PNG')+'</button><button data-state>'+tr('تنزيل حالة الإطار JSON','Export frame state JSON')+'</button></section><section class="px90-card px90-preview"><h3>'+tr('المعاينة الحية','Live preview')+'</h3><canvas id="px90-canvas" width="640" height="400"></canvas><p id="px90-meta"></p><pre id="px90-buffer"></pre></section></div><p class="px90-foot">'+tr('محرك عرض بصري لإطار الشاشة الافتراضي. لا يمثل قياساً كهربائياً أو توقيتاً حقيقياً لوحدة تحكم فعلية.','Visual renderer for a virtual display frame. It is not an electrical measurement or real controller timing model.')+'</p>';
  document.body.appendChild(panel);
  panel.querySelector('[data-close]').onclick=close;
  ['kind','text','line2','bright','fg','bg'].forEach(function(k){panel.querySelector('#px90-'+k).addEventListener('input',function(){cfg[k]=k==='bright'?Number(this.value):this.value;draw();});});
  panel.querySelector('[data-render]').onclick=draw;
  panel.querySelector('[data-export]').onclick=function(){var a=document.createElement('a');a.download='display-frame-v90.png';a.href=panel.querySelector('canvas').toDataURL('image/png');a.click();};
  panel.querySelector('[data-state]').onclick=function(){var blob=new Blob([JSON.stringify({version:90,display:cfg,frame:frameData()},null,2)],{type:'application/json'}),a=document.createElement('a'),u=URL.createObjectURL(blob);a.href=u;a.download='display-frame-v90.json';a.click();setTimeout(function(){URL.revokeObjectURL(u);},1000);};
  sync();return panel;
 }
 function sync(){if(!panel)return;Object.keys(cfg).forEach(function(k){var el=panel.querySelector('#px90-'+k);if(el)el.value=cfg[k];});draw();}
 function frameData(){return {type:cfg.kind,text:cfg.text,line2:cfg.line2,brightness:cfg.brightness,foreground:cfg.fg,background:cfg.bg};}
 function draw(){
  if(!panel)return;var c=panel.querySelector('canvas'),x=c.getContext('2d'),w=c.width,h=c.height,b=cfg.brightness/100;
  x.fillStyle=cfg.bg;x.fillRect(0,0,w,h);x.save();x.globalAlpha=b;
  if(cfg.kind==='lcd'||cfg.kind==='lcd20'){
   var cols=cfg.kind==='lcd'?16:20,rows=cfg.kind==='lcd'?2:4,margin=24,cw=(w-48)/cols,ch=(h-48)/rows;
   x.fillStyle='#183b32';x.fillRect(12,12,w-24,h-24);x.fillStyle=cfg.fg;x.font='bold '+Math.floor(ch*.48)+'px monospace';
   var lines=[cfg.text,cfg.line2,'',''];for(var r=0;r<rows;r++)x.fillText(String(lines[r]||'').slice(0,cols),margin,margin+ch*(r+.68));
   panel.querySelector('#px90-meta').textContent=cols+' columns × '+rows+' rows · character-cell preview';
  }else if(cfg.kind==='matrix'){
   var cell=38,gap=8,ox=(w-(8*cell+7*gap))/2,oy=(h-(8*cell+7*gap))/2,txt=(cfg.text||'').charCodeAt(0)||0;
   for(var yy=0;yy<8;yy++)for(var xx=0;xx<8;xx++){var on=((txt>>((xx+yy)%8))&1)&&((xx*3+yy*5)%3!==0);x.fillStyle=on?cfg.fg:'#183044';x.beginPath();x.arc(ox+xx*(cell+gap)+cell/2,oy+yy*(cell+gap)+cell/2,cell*.35,0,Math.PI*2);x.fill();}
   panel.querySelector('#px90-meta').textContent='8 × 8 LED matrix · deterministic demo pattern from first character';
  }else if(cfg.kind==='seven'){
   var digits=(cfg.text.match(/[0-9]/g)||['8','8','8','8']).slice(0,4);while(digits.length<4)digits.push(' ');
   var segs={0:'abcdef',1:'bc',2:'abged',3:'abgcd',4:'fgbc',5:'afgcd',6:'afgecd',7:'abc',8:'abcdefg',9:'abfgcd'};
   var dw=105,dh=230,ox=(w-4*dw-3*25)/2,oy=(h-dh)/2;
   digits.forEach(function(d,i){var on=segs[d]||'',sx=ox+i*(dw+25),t=16,coords=[[[sx+t,oy],[sx+dw-t,oy]],[[sx+dw,oy+t],[sx+dw,oy+dh/2-t]],[[sx+dw,oy+dh/2+t],[sx+dw,oy+dh-t]],[[sx+t,oy+dh],[sx+dw-t,oy+dh]],[[sx,oy+dh/2+t],[sx,oy+dh-t]],[[sx,oy+t],[sx,oy+dh/2-t]],[[sx+t,oy+dh/2],[sx+dw-t,oy+dh/2]]];'abcdefg'.split('').forEach(function(s,j){x.strokeStyle=on.indexOf(s)>=0?cfg.fg:'#263746';x.lineWidth=13;x.lineCap='round';x.beginPath();x.moveTo(coords[j][0][0],coords[j][0][1]);x.lineTo(coords[j][1][0],coords[j][1][1]);x.stroke();});});
   panel.querySelector('#px90-meta').textContent='Four-digit seven-segment preview · digits extracted from text';
  }else{
   var scale=2,ox=40,oy=30,cols=cfg.kind==='tft'?24:32,rows=cfg.kind==='tft'?32:16,cw=(w-80)/cols,ch=(h-60)/rows;
   x.fillStyle=cfg.fg;x.font='bold '+Math.floor(ch*.72)+'px sans-serif';x.textAlign='center';x.textBaseline='middle';
   var words=(cfg.text+' '+cfg.line2).split(' '),line='',lines=[];words.forEach(function(word){if((line+' '+word).length>cols){lines.push(line);line=word;}else line+=(line?' ':'')+word;});if(line)lines.push(line);
   lines.slice(0,rows).forEach(function(s,i){x.fillText(s, w/2,oy+i*ch+ch/2);});
   panel.querySelector('#px90-meta').textContent=(cfg.kind==='tft'?'240 × 320 TFT':'128 × 64 OLED')+' · scaled text framebuffer preview';
  }
  x.restore();
  var bytes=Array.from(new TextEncoder().encode(cfg.text+'\\n'+cfg.line2));
  panel.querySelector('#px90-buffer').textContent='UTF-8 payload: '+bytes.length+' bytes\\nHEX: '+bytes.slice(0,96).map(function(v){return v.toString(16).padStart(2,'0');}).join(' ')+'\\n'+(bytes.length>96?'… truncated':'');
 }
 function open(){make();panel.style.display='flex';sync();}
 function close(){if(panel)panel.style.display='none';}
 var style=document.createElement('style');style.textContent='#px90-open{min-height:40px;padding:7px 11px;border:1px solid #0e7490;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800}#px90-panel{display:none;position:fixed;inset:0;z-index:2147482992;background:#020617f7;color:#e2e8f0;overflow:auto;padding:12px;box-sizing:border-box;flex-direction:column;font:14px system-ui}#px90-panel header{display:flex;justify-content:space-between;align-items:center;position:sticky;top:0;background:#020617;padding:8px;z-index:2}#px90-panel button{min-height:42px;border:1px solid #475569;border-radius:8px;background:#1e293b;color:white;padding:8px}#px90-panel .px90-layout{display:grid;grid-template-columns:minmax(230px,340px) minmax(0,1fr);gap:12px;max-width:1200px;width:100%;margin:12px auto}#px90-panel .px90-card{background:#0f172a;border:1px solid #334155;border-radius:13px;padding:12px;display:flex;flex-direction:column;gap:9px;min-width:0}#px90-panel label{display:flex;flex-direction:column;gap:4px;color:#cbd5e1;font-size:12px}#px90-panel input,#px90-panel select,#px90-panel textarea{width:100%;min-height:38px;box-sizing:border-box;background:#111c2e;color:white;border:1px solid #475569;border-radius:8px;padding:7px}#px90-panel .px90-colors{display:grid;grid-template-columns:1fr 1fr;gap:8px}#px90-panel canvas{width:100%;height:auto;max-height:65vh;object-fit:contain;background:#07131f;border:1px solid #334155;border-radius:10px;image-rendering:auto}#px90-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#020617;border:1px solid #334155;border-radius:8px;padding:9px;color:#a7f3d0;font-size:11px}#px90-panel .px90-foot{max-width:1200px;margin:4px auto 20px;color:#94a3b8;font-size:11px;line-height:1.5}@media(max-width:760px){#px90-panel .px90-layout{grid-template-columns:1fr}#px90-panel canvas{max-height:42vh}}';document.head.appendChild(style);
 function install(){var bar=document.getElementById('paletteBar');if(!bar){setTimeout(install,350);return;}if(!document.getElementById('px90-open'))bar.appendChild(btn);}
 btn.id='px90-open';btn.type='button';btn.textContent='▣ '+tr('منضدة العرض الحي','Live Display Bench');btn.onclick=open;
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
 document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel&&panel.style.display==='flex')close();});
})();
"""



# =====================================================================================================================
# Feature 30: Sensor-to-display integration workbench V91
# =====================================================================================================================
MARK_SENSOR_DISPLAY_INTEGRATION = "/*PROTEUS_SENSOR_DISPLAY_INTEGRATION_V91*/"
SENSOR_DISPLAY_INTEGRATION_JS = MARK_SENSOR_DISPLAY_INTEGRATION + r"""
(function(){
 if(window.__pxSensorDisplayV91)return;window.__pxSensorDisplayV91=true;
 var button=document.createElement('button'),panel=null,timer=null;
 var state={source:'pot',display:'lcd',value:512,min:0,max:1023,unit:'raw',title:'SENSOR',format:'value',running:false,interval:500,history:[]};
 var tr=function(a,b){return typeof AR!=='undefined'&&AR?a:b;};
 function el(id){return panel.querySelector('#px91-'+id);}
 function clamp(v,a,b){return Math.max(a,Math.min(b,v));}
 function sample(){
  var v=Number(state.value);
  if(state.source==='pot')v=Number(state.value);
  else if(state.source==='ldr')v=clamp(Number(state.value),0,1023);
  else if(state.source==='temp')v=Number(state.value)/10;
  else if(state.source==='ultra')v=Number(state.value);
  else if(state.source==='counter')v=Number(state.value)+state.history.length;
  return v;
 }
 function formatted(v){
  if(state.format==='percent')return (100*(v-state.min)/(state.max-state.min||1)).toFixed(1)+'%';
  if(state.format==='bar')return '█'.repeat(clamp(Math.round(16*(v-state.min)/(state.max-state.min||1)),0,16))+'░'.repeat(16-clamp(Math.round(16*(v-state.min)/(state.max-state.min||1)),0,16));
  return Number(v).toFixed(state.source==='temp'?1:0)+(state.unit==='raw'?'':(' '+state.unit));
 }
 function make(){
  if(panel)return panel;
  panel=document.createElement('section');panel.id='px91-panel';
  panel.innerHTML='<header><b>⌁ '+tr('مختبر ربط الحساسات بالشاشات V91','Sensor-to-Display Integration V91')+'</b><button data-close>✕</button></header><div class="px91-grid"><section class="px91-card"><h3>'+tr('مصدر الإشارة','Signal source')+'</h3><label>'+tr('الحساس الافتراضي','Virtual sensor')+'<select id="px91-source"><option value="pot">Potentiometer / ADC</option><option value="ldr">LDR light level</option><option value="temp">Temperature ×10</option><option value="ultra">Ultrasonic distance</option><option value="counter">Digital counter</option></select></label><label>'+tr('قيمة الإدخال','Input value')+'<input id="px91-value" type="number" value="512"></label><label>'+tr('الحد الأدنى','Minimum')+'<input id="px91-min" type="number" value="0"></label><label>'+tr('الحد الأقصى','Maximum')+'<input id="px91-max" type="number" value="1023"></label><label>'+tr('الوحدة','Unit')+'<input id="px91-unit" value="raw"></label><label>'+tr('عنوان الشاشة','Display heading')+'<input id="px91-title" value="SENSOR"></label><label>'+tr('تنسيق القيمة','Value format')+'<select id="px91-format"><option value="value">Numeric value</option><option value="percent">Percentage</option><option value="bar">Progress bar</option></select></label><label>'+tr('فترة التحديث (ms)','Update interval (ms)')+'<input id="px91-interval" type="number" min="100" max="10000" value="500"></label><div class="px91-actions"><button data-on>'+tr('بدء التحديث','Start updates')+'</button><button data-off>'+tr('إيقاف','Stop')+'</button><button data-step>'+tr('قراءة واحدة','Single sample')+'</button></div><p id="px91-status"></p></section><section class="px91-card"><h3>'+tr('الشاشة الافتراضية','Virtual display')+'</h3><div id="px91-screen"><small id="px91-heading">SENSOR</small><strong id="px91-reading">512</strong><div id="px91-bar"></div><small id="px91-sub">ADC INPUT</small></div><h4>'+tr('سجل القراءات','Reading history')+'</h4><pre id="px91-history"></pre><div class="px91-actions"><button data-csv>'+tr('تصدير CSV','Export CSV')+'</button><button data-json>'+tr('تصدير JSON','Export JSON')+'</button><button data-code>'+tr('عرض مثال Arduino','Show Arduino example')+'</button></div><pre id="px91-code" style="display:none"></pre></section></div><p class="px91-foot">'+tr('هذا مختبر إشارات افتراضية لتجربة مسار البيانات من الحساس إلى الشاشة. لا يقرأ حساسات حقيقية ولا يحاكي الدارة الكهربائية أو توقيت المتحكم فعلياً.','This is a virtual signal-flow lab for sensor-to-display experiments. It does not read physical sensors or simulate the electrical circuit or real controller timing.')+'</p>';
  document.body.appendChild(panel);
  panel.querySelector('[data-close]').onclick=close;
  ['source','value','min','max','unit','title','format','interval'].forEach(function(k){el(k).addEventListener('input',function(){state[k]=k==='value'||k==='min'||k==='max'||k==='interval'?Number(this.value):this.value;if(k==='interval')state.interval=clamp(state.interval||500,100,10000);render();});});
  panel.querySelector('[data-on]').onclick=start;panel.querySelector('[data-off]').onclick=stop;panel.querySelector('[data-step]').onclick=take;
  panel.querySelector('[data-csv]').onclick=function(){download('sensor-display-log.csv','time,value,formatted\\n'+state.history.map(function(r){return r.time+','+r.value+','+JSON.stringify(r.formatted);}).join('\\n'));};
  panel.querySelector('[data-json]').onclick=function(){download('sensor-display-log.json',JSON.stringify({version:91,settings:state,readings:state.history},null,2));};
  panel.querySelector('[data-code]').onclick=function(){var c=el('code');c.style.display=c.style.display==='none'?'block':'none';c.textContent=arduino();};
  render();return panel;
 }
 function render(){
  if(!panel)return;el('source').value=state.source;el('value').value=state.value;el('min').value=state.min;el('max').value=state.max;el('unit').value=state.unit;el('title').value=state.title;el('format').value=state.format;el('interval').value=state.interval;
  var v=sample();el('heading').textContent=state.title||'SENSOR';el('reading').textContent=formatted(v);el('sub').textContent=state.source.toUpperCase()+' · '+new Date().toLocaleTimeString();
  var pct=clamp(100*(v-state.min)/(state.max-state.min||1),0,100);el('bar').style.width=pct+'%';el('bar').style.display=state.format==='bar'?'block':'none';
  el('history').textContent=state.history.slice(-20).map(function(r){return r.time+'  '+r.value+'  '+r.formatted;}).join('\\n')||'No samples yet';
  el('status').textContent=state.running?tr('التحديث الدوري يعمل','Periodic updates running'):tr('التحديث متوقف','Updates stopped');
 }
 function take(){var v=sample(),r={time:new Date().toISOString(),value:v,formatted:formatted(v)};state.history.push(r);if(state.history.length>500)state.history.shift();render();}
 function start(){stop();state.running=true;take();timer=setInterval(take,clamp(state.interval||500,100,10000));render();}
 function stop(){if(timer)clearInterval(timer);timer=null;state.running=false;if(panel)render();}
 function close(){stop();if(panel)panel.style.display='none';}
 function download(name,data){var a=document.createElement('a'),u=URL.createObjectURL(new Blob([data],{type:'text/plain'}));a.href=u;a.download=name;a.click();setTimeout(function(){URL.revokeObjectURL(u);},1000);}
 function arduino(){var pin=state.source==='counter'?'2':'A0';return '// Template only: select and install a display library for your module.\\nconst int SENSOR_PIN = '+pin+';\\nvoid setup(){ Serial.begin(115200); }\\nvoid loop(){ int raw = analogRead(SENSOR_PIN);\\n  // Send raw to your display driver here.\\n  Serial.println(raw); delay('+clamp(state.interval||500,100,10000)+');\\n}';}
 function open(){make();panel.style.display='flex';render();}
 var style=document.createElement('style');style.textContent='#px91-open{min-height:40px;padding:7px 11px;border:1px solid #0e7490;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800}#px91-panel{display:none;position:fixed;inset:0;z-index:2147482993;background:#020617f8;color:#e2e8f0;overflow:auto;padding:12px;box-sizing:border-box;flex-direction:column;font:14px system-ui}#px91-panel header{display:flex;justify-content:space-between;align-items:center;position:sticky;top:0;background:#020617;padding:8px;z-index:2}#px91-panel button{min-height:40px;border:1px solid #475569;border-radius:8px;background:#1e293b;color:white;padding:7px 10px}#px91-panel .px91-grid{display:grid;grid-template-columns:minmax(230px,340px) minmax(0,1fr);gap:12px;max-width:1100px;width:100%;margin:12px auto}#px91-panel .px91-card{background:#0f172a;border:1px solid #334155;border-radius:13px;padding:12px;display:flex;flex-direction:column;gap:9px;min-width:0}#px91-panel label{display:flex;flex-direction:column;gap:4px;color:#cbd5e1;font-size:12px}#px91-panel input,#px91-panel select{width:100%;min-height:38px;box-sizing:border-box;background:#111c2e;color:white;border:1px solid #475569;border-radius:8px;padding:7px}#px91-panel .px91-actions{display:flex;gap:7px;flex-wrap:wrap}#px91-panel #px91-screen{min-height:190px;background:#061b23;border:5px solid #334155;border-radius:14px;padding:18px;display:flex;flex-direction:column;justify-content:space-between;color:#6fffd2;font-family:monospace;box-shadow:inset 0 0 22px #0b5b4b}#px91-panel #px91-reading{font-size:clamp(28px,6vw,56px);overflow-wrap:anywhere}#px91-panel #px91-bar{height:10px;background:#4ade80;border-radius:8px;max-width:100%}#px91-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#020617;border:1px solid #334155;border-radius:8px;padding:9px;color:#a7f3d0;font-size:11px;max-height:230px;overflow:auto}#px91-panel .px91-foot{max-width:1100px;margin:4px auto 20px;color:#94a3b8;font-size:11px;line-height:1.5}@media(max-width:720px){#px91-panel .px91-grid{grid-template-columns:1fr}}';document.head.appendChild(style);
 button.id='px91-open';button.type='button';button.textContent='⌁ '+tr('مختبر الحساسات والشاشات','Sensor → Display Lab');button.onclick=open;
 function install(){var bar=document.getElementById('paletteBar');if(!bar){setTimeout(install,350);return;}if(!document.getElementById('px91-open'))bar.appendChild(button);}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
 document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel&&panel.style.display==='flex')close();});
})();
"""



# =====================================================================================================================
# Feature 31: Arduino logic and display lab V92
# =====================================================================================================================
MARK_ARDUINO_LOGIC_DISPLAY = "/*PROTEUS_ARDUINO_LOGIC_DISPLAY_LAB_V92*/"
ARDUINO_LOGIC_DISPLAY_JS = MARK_ARDUINO_LOGIC_DISPLAY + r"""
(function(){
 if(window.__pxArduinoLogicV92)return;window.__pxArduinoLogicV92=true;
 var button=document.createElement('button'),panel=null,runner=null;
 var examples={
 blink:'// Blink example (supported subset)\nint LED_PIN = 13;\nvoid setup() {\n  pinMode(LED_PIN, OUTPUT);\n}\nvoid loop() {\n  digitalWrite(LED_PIN, HIGH);\n  delay(500);\n  digitalWrite(LED_PIN, LOW);\n  delay(500);\n}',
 sensor:'// Virtual sensor threshold example\nint SENSOR_PIN = A0;\nint LED_PIN = 13;\nvoid setup() {\n  pinMode(LED_PIN, OUTPUT);\n  Serial.begin(9600);\n}\nvoid loop() {\n  int value = analogRead(SENSOR_PIN);\n  if (value > 600) {\n    digitalWrite(LED_PIN, HIGH);\n  } else {\n    digitalWrite(LED_PIN, LOW);\n  }\n  Serial.println(value);\n  delay(250);\n}',
 counter:'// Counter-to-display demonstration (virtual serial output)\nint count = 0;\nvoid setup() { Serial.begin(9600); }\nvoid loop() {\n  count = count + 1;\n  Serial.println(count);\n  delay(1000);\n}'
 };
 var state={code:examples.blink,sensor:512,logs:[],pins:{},running:false,steps:0};
 var tr=function(a,b){return typeof AR!=='undefined'&&AR?a:b;};
 function q(id){return panel.querySelector('#px92-'+id);}
 function make(){
  if(panel)return panel;
  panel=document.createElement('section');panel.id='px92-panel';
  panel.innerHTML='<header><b>▣ '+tr('مختبر منطق Arduino والشاشات V92','Arduino Logic & Display Lab V92')+'</b><button data-close>✕</button></header><div class="px92-grid"><section class="px92-card"><h3>'+tr('برنامج Arduino','Arduino sketch')+'</h3><label>'+tr('قوالب جاهزة','Examples')+'<select id="px92-example"><option value="blink">LED Blink</option><option value="sensor">Sensor threshold</option><option value="counter">Counter / Serial</option></select></label><textarea id="px92-code" rows="18" spellcheck="false"></textarea><label>'+tr('قيمة الحساس الافتراضي A0','Virtual sensor value A0')+'<input id="px92-sensor" type="range" min="0" max="1023" value="512"></label><div class="px92-actions"><button data-run>'+tr('تشغيل','Run')+'</button><button data-stop>'+tr('إيقاف','Stop')+'</button><button data-reset>'+tr('إعادة ضبط','Reset')+'</button></div><p id="px92-status"></p></section><section class="px92-card"><h3>'+tr('لوحة المراقبة','Monitor panel')+'</h3><div id="px92-ledrow"><span id="px92-led"></span><b id="px92-ledlabel">LED D13 OFF</b></div><div class="px92-screen"><small>VIRTUAL DISPLAY / SERIAL</small><strong id="px92-display">READY</strong><small id="px92-sensorread">A0 = 512</small></div><h4>Serial Monitor</h4><pre id="px92-serial"></pre><h4>'+tr('حالة الأرجل','Pin states')+'</h4><pre id="px92-pins"></pre></section></div><p class="px92-foot">'+tr('يدعم هذا المشغل التعليمي مجموعة محدودة من أوامر Arduino الشائعة (pinMode، digitalWrite، analogRead، Serial، delay، if/else والعدادات البسيطة). لا يقوم بترجمة C++ كاملة أو محاكاة كهربائية دقيقة.','This educational runner supports a limited subset of common Arduino statements (pinMode, digitalWrite, analogRead, Serial, delay, if/else and simple counters). It is not a full C++ compiler or precision electrical simulator.')+'</p>';
  document.body.appendChild(panel);
  panel.querySelector('[data-close]').onclick=close;
  q('example').onchange=function(){state.code=examples[this.value];q('code').value=state.code;};
  q('code').oninput=function(){state.code=this.value;};
  q('sensor').oninput=function(){state.sensor=Number(this.value);q('sensorread').textContent='A0 = '+state.sensor;};
  panel.querySelector('[data-run]').onclick=start;panel.querySelector('[data-stop]').onclick=stop;panel.querySelector('[data-reset]').onclick=reset;
  q('code').value=state.code;return panel;
 }
 function log(s){state.logs.push(String(s));if(state.logs.length>100)state.logs.shift();q('serial').textContent=state.logs.join('\\n');}
 function setPin(pin,val){state.pins[String(pin)]=val?1:0;var led=state.pins['13']||0;q('led').style.background=led?'#4ade80':'#334155';q('led').style.boxShadow=led?'0 0 22px #4ade80':'none';q('ledlabel').textContent='LED D13 '+(led?'ON':'OFF');q('pins').textContent=Object.keys(state.pins).sort().map(function(k){return 'D'+k+' = '+state.pins[k];}).join('\\n')||'No configured output pins';}
 function parseSketch(code){
  var cleaned=code.replace(/\/\/.*$/gm,'').replace(/\/\*[\s\S]*?\*\//g,'');
  var setup=(cleaned.match(/void\s+setup\s*\(\s*\)\s*\{([\s\S]*?)\}/)||[])[1]||'';
  var loop=(cleaned.match(/void\s+loop\s*\(\s*\)\s*\{([\s\S]*)\}\s*$/)||[])[1]||'';
  if(!loop)throw Error('Could not find a simple void loop() { ... } block.');
  var vars={},decl=/\b(?:int|long|byte|bool)\s+([A-Za-z_]\w*)\s*=\s*(-?\d+)\s*;/g,m;
  while((m=decl.exec(cleaned)))vars[m[1]]=Number(m[2]);
  function statements(src){return src.split(/;\s*(?:\n|$)/).map(function(s){return s.trim();}).filter(Boolean);}
  return {setup:statements(setup),loop:statements(loop),vars:vars};
 }
 function evaluateExpr(expr,vars){
  expr=expr.trim().replace(/\bHIGH\b/g,'1').replace(/\bLOW\b/g,'0').replace(/\bA0\b/g,'0');
  if(/[^A-Za-z0-9_+\-*/%().<>=!&| \t]/.test(expr))throw Error('Unsupported expression: '+expr);
  var keys=Object.keys(vars).sort(function(a,b){return b.length-a.length;});
  keys.forEach(function(k){expr=expr.replace(new RegExp('\\b'+k+'\\b','g'),String(vars[k]));});
  if(/[A-Za-z_]/.test(expr))throw Error('Unknown variable in expression: '+expr);
  if(!/^[0-9+\-*/%().<>=!&| \t]+$/.test(expr))throw Error('Unsafe expression');
  return Function('"use strict";return ('+expr+');')();
 }
 function execute(src,vars){
  var lines=src.split(/;\s*(?:\n|$)/).map(function(s){return s.trim();}).filter(Boolean);
  for(var i=0;i<lines.length;i++){
   var s=lines[i],m;
   if((m=s.match(/^(?:pinMode)\s*\(\s*([A-Za-z0-9_]+)\s*,\s*(?:OUTPUT|INPUT)\s*\)$/)))continue;
   if((m=s.match(/^digitalWrite\s*\(\s*([A-Za-z0-9_]+)\s*,\s*(HIGH|LOW|[01])\s*\)$/))){var pin=vars[m[1]]!==undefined?vars[m[1]]:m[1];setPin(pin,m[2]==='HIGH'||m[2]==='1');continue;}
   if((m=s.match(/^Serial\.(?:println|print)\s*\((.*)\)$/))){var val=m[1].trim();if(/^["'].*["']$/.test(val))log(val.slice(1,-1));else if(/^analogRead\s*\(\s*A0\s*\)$/.test(val))log(state.sensor);else log(evaluateExpr(val,vars));continue;}
   if((m=s.match(/^([A-Za-z_]\w*)\s*=\s*(.+)$/))){if(vars[m[1]]===undefined)throw Error('Variable not declared: '+m[1]);vars[m[1]]=evaluateExpr(m[2],vars);continue;}
   if((m=s.match(/^([A-Za-z_]\w*)\s*\+\+$/))){if(vars[m[1]]===undefined)throw Error('Variable not declared: '+m[1]);vars[m[1]]++;continue;}
   if((m=s.match(/^([A-Za-z_]\w*)\s*--$/))){if(vars[m[1]]===undefined)throw Error('Variable not declared: '+m[1]);vars[m[1]]--;continue;}
   if((m=s.match(/^delay\s*\(\s*(\d+)\s*\)$/)))continue;
   if((m=s.match(/^int\s+([A-Za-z_]\w*)\s*=\s*analogRead\s*\(\s*A0\s*\)$/))){vars[m[1]]=state.sensor;continue;}
   if((m=s.match(/^int\s+([A-Za-z_]\w*)\s*=\s*(-?\d+)$/))){vars[m[1]]=Number(m[2]);continue;}
   throw Error('Unsupported statement: '+s);
  }
 }
 function runOne(){
  if(!state.program)return;
  try{
   var src=state.program.loop.join(';\n')+';';
   var ifm=src.match(/if\s*\(([^)]+)\)\s*\{([\s\S]*?)\}\s*else\s*\{([\s\S]*?)\}/);
   if(ifm){var cond=!!evaluateExpr(ifm[1],state.program.vars);execute(cond?ifm[2]:ifm[3],state.program.vars);src=src.replace(ifm[0],'');}
   execute(src,state.program.vars);state.steps++;q('display').textContent='STEP '+state.steps;q('sensorread').textContent='A0 = '+state.sensor;
  }catch(e){stop();q('status').textContent='Runtime error: '+e.message;log('ERROR: '+e.message);}
 }
 function start(){
  stop();try{state.program=parseSketch(q('code').value);state.logs=[];state.steps=0;state.pins={};q('serial').textContent='';setPin(13,0);execute(state.program.setup.join(';\n')+';',state.program.vars);state.running=true;q('status').textContent='Running supported sketch subset…';runOne();runner=setInterval(runOne,400);}catch(e){q('status').textContent='Compile/parse error: '+e.message;}
 }
 function stop(){if(runner)clearInterval(runner);runner=null;state.running=false;if(panel&&q('status'))q('status').textContent='Stopped';}
 function reset(){stop();state.logs=[];state.steps=0;state.pins={};if(panel){q('serial').textContent='';q('display').textContent='READY';q('status').textContent='Reset';setPin(13,0);}}
 function close(){stop();if(panel)panel.style.display='none';}
 function open(){make();panel.style.display='flex';q('code').value=state.code;q('sensorread').textContent='A0 = '+state.sensor;}
 var style=document.createElement('style');style.textContent='#px92-open{min-height:40px;padding:7px 11px;border:1px solid #0e7490;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800}#px92-panel{display:none;position:fixed;inset:0;z-index:2147482994;background:#020617f8;color:#e2e8f0;overflow:auto;padding:12px;box-sizing:border-box;flex-direction:column;font:14px system-ui}#px92-panel header{display:flex;justify-content:space-between;align-items:center;position:sticky;top:0;background:#020617;padding:8px;z-index:2}#px92-panel button{min-height:40px;border:1px solid #475569;border-radius:8px;background:#1e293b;color:white;padding:7px 10px}#px92-panel .px92-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;max-width:1150px;width:100%;margin:12px auto}#px92-panel .px92-card{background:#0f172a;border:1px solid #334155;border-radius:13px;padding:12px;display:flex;flex-direction:column;gap:9px;min-width:0}#px92-panel label{display:flex;flex-direction:column;gap:4px;color:#cbd5e1;font-size:12px}#px92-panel input,#px92-panel select,#px92-panel textarea{width:100%;min-height:38px;box-sizing:border-box;background:#111c2e;color:white;border:1px solid #475569;border-radius:8px;padding:8px}#px92-panel textarea{font-family:monospace;line-height:1.4;resize:vertical}#px92-panel .px92-actions{display:flex;gap:7px;flex-wrap:wrap}#px92-panel #px92-ledrow{display:flex;align-items:center;gap:12px;padding:8px}#px92-panel #px92-led{width:24px;height:24px;border-radius:50%;background:#334155;border:2px solid #64748b}#px92-panel .px92-screen{background:#061b23;border:5px solid #334155;border-radius:12px;padding:14px;display:flex;flex-direction:column;gap:10px;color:#6fffd2;font-family:monospace;min-height:115px}#px92-panel .px92-screen strong{font-size:28px;overflow-wrap:anywhere}#px92-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#020617;border:1px solid #334155;border-radius:8px;padding:9px;color:#a7f3d0;font-size:11px;max-height:220px;overflow:auto}#px92-panel .px92-foot{max-width:1150px;margin:4px auto 20px;color:#94a3b8;font-size:11px;line-height:1.5}@media(max-width:720px){#px92-panel .px92-grid{grid-template-columns:1fr}}';document.head.appendChild(style);
 button.id='px92-open';button.type='button';button.textContent='▣ '+tr('مختبر Arduino','Arduino Logic Lab');button.onclick=open;
 function install(){var bar=document.getElementById('paletteBar');if(!bar){setTimeout(install,350);return;}if(!document.getElementById('px92-open'))bar.appendChild(button);}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
 document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel&&panel.style.display==='flex')close();});
})();
"""



# =====================================================================================================================
# Feature 32: Microcontroller GPIO workbench V93
# =====================================================================================================================
MARK_MICROCONTROLLER_GPIO = "/*PROTEUS_MICROCONTROLLER_GPIO_LAB_V93*/"
MICROCONTROLLER_GPIO_JS = MARK_MICROCONTROLLER_GPIO + r"""
(function(){
 if(window.__pxGpioLabV93)return;window.__pxGpioLabV93=true;
 var button=document.createElement('button'),panel=null,states={},selected='13',board='uno',mode='digital';
 var timer=null,history=[];
 var tr=function(a,b){return typeof AR!=='undefined'&&AR?a:b;};
 var maps={
  uno:{name:'Arduino UNO',pins:['0','1','2','3','4','5','6','7','8','9','10','11','12','13','A0','A1','A2','A3','A4','A5'],pwm:['3','5','6','9','10','11'],analog:['A0','A1','A2','A3','A4','A5']},
  mega:{name:'Arduino Mega',pins:Array.from({length:54},function(_,i){return String(i);}).concat(['A0','A1','A2','A3','A4','A5','A6','A7']),pwm:['2','3','4','5','6','7','8','9','10','11','12','13','44','45','46'],analog:Array.from({length:16},function(_,i){return 'A'+i;})},
  esp32:{name:'ESP32 DevKit',pins:['0','2','4','5','12','13','14','15','16','17','18','19','21','22','23','25','26','27','32','33','34','35'],pwm:['0','2','4','5','12','13','14','15','16','17','18','19','21','22','23','25','26','27','32','33'],analog:['0','2','4','12','13','14','15','25','26','27','32','33','34','35']}
 };
 function q(id){return panel.querySelector('#px93-'+id);}
 function val(pin){return states[board+':'+pin]||{direction:'INPUT',digital:0,analog:0,pwm:0,pull:'none'};}
 function set(pin,obj){states[board+':'+pin]=Object.assign(val(pin),obj);render();}
 function make(){
  if(panel)return panel;
  panel=document.createElement('section');panel.id='px93-panel';
  panel.innerHTML='<header><b>▦ '+tr('مختبر أرجل المتحكم GPIO V93','Microcontroller GPIO Workbench V93')+'</b><button data-close>✕</button></header><div class="px93-layout"><section class="px93-card"><h3>'+tr('إعداد اللوحة والأرجل','Board and pin setup')+'</h3><label>'+tr('نوع المتحكم','Controller')+'<select id="px93-board"><option value="uno">Arduino UNO</option><option value="mega">Arduino Mega</option><option value="esp32">ESP32 DevKit</option></select></label><label>'+tr('الرجل المختارة','Selected pin')+'<select id="px93-pin"></select></label><label>'+tr('اتجاه الرجل','Pin direction')+'<select id="px93-direction"><option>INPUT</option><option>OUTPUT</option></select></label><label>'+tr('المقاومة الداخلية','Internal pull resistor')+'<select id="px93-pull"><option value="none">None</option><option value="up">INPUT_PULLUP</option><option value="down">Pull-down (conceptual)</option></select></label><label>'+tr('الوضع الرقمي','Digital state')+'<select id="px93-digital"><option value="0">LOW / 0</option><option value="1">HIGH / 1</option></select></label><label>'+tr('القيمة التناظرية','Analog input / ADC')+'<input id="px93-analog" type="range" min="0" max="4095" value="0"></label><label>'+tr('خرج PWM','PWM duty')+'<input id="px93-pwm" type="range" min="0" max="255" value="0"></label><div class="px93-actions"><button data-apply>'+tr('تطبيق الإعداد','Apply pin state')+'</button><button data-clear>'+tr('مسح سجل الإشارات','Clear trace')+'</button></div><p id="px93-status"></p></section><section class="px93-card"><h3>'+tr('خريطة الأرجل','Pin map')+'</h3><div id="px93-map"></div><h3>'+tr('مراقب الإشارات','Signal monitor')+'</h3><div class="px93-meter"><span id="px93-meterbar"></span></div><pre id="px93-readout"></pre><pre id="px93-trace"></pre><div class="px93-actions"><button data-export>'+tr('تصدير حالة GPIO JSON','Export GPIO JSON')+'</button><button data-csv>'+tr('تصدير سجل CSV','Export trace CSV')+'</button></div></section></div><p class="px93-foot">'+tr('خريطة GPIO تفاعلية تعليمية مستقلة. أسماء الأرجل والقدرات مبنية على ملفات تعريف شائعة؛ تحقق من لوحة التطوير الفعلية. لا يوجد اتصال كهربائي أو ربط تلقائي مع محرك الدائرة في هذه المرحلة.','Standalone educational GPIO map. Pin names and capabilities use common board profiles; verify your exact development board. There is no electrical connection or automatic coupling to the circuit engine in this stage.')+'</p>';
  document.body.appendChild(panel);
  panel.querySelector('[data-close]').onclick=close;
  q('board').onchange=function(){board=this.value;selected=maps[board].pins[0];render();};
  q('pin').onchange=function(){selected=this.value;renderControls();};
  panel.querySelector('[data-apply]').onclick=apply;
  panel.querySelector('[data-clear]').onclick=function(){history=[];render();};
  panel.querySelector('[data-export]').onclick=function(){download('gpio-state-v93.json',JSON.stringify({version:93,board:board,pins:states},null,2),'application/json');};
  panel.querySelector('[data-csv]').onclick=function(){download('gpio-trace-v93.csv','time,board,pin,direction,digital,analog,pwm\\n'+history.map(function(r){return [r.time,r.board,r.pin,r.direction,r.digital,r.analog,r.pwm].join(',');}).join('\\n'),'text/csv');};
  ['direction','pull','digital','analog','pwm'].forEach(function(k){q(k).addEventListener('input',function(){var o={};o[k]=k==='analog'||k==='pwm'||k==='digital'?Number(this.value):this.value;set(selected,o);});});
  render();return panel;
 }
 function render(){
  if(!panel)return;q('board').value=board;
  q('pin').innerHTML=maps[board].pins.map(function(pin){return '<option value="'+pin+'">'+(pin.charAt(0)==='A'?'Analog ':'GPIO ')+pin+'</option>';}).join('');
  q('pin').value=selected;renderControls();
  q('map').innerHTML=maps[board].pins.map(function(pin){var s=val(pin),cls=s.direction==='OUTPUT'?(s.digital?'high':'low'):'input';return '<button type="button" data-gpiopin="'+pin+'" class="px93-pin '+cls+'"><b>'+pin+'</b><small>'+s.direction+'</small></button>';}).join('');
  q('map').querySelectorAll('[data-gpiopin]').forEach(function(b){b.onclick=function(){selected=this.getAttribute('data-gpiopin');render();};});
  var s=val(selected),max=board==='esp32'?4095:1023,pct=Math.max(0,Math.min(100,s.analog/max*100));
  q('meterbar').style.width=pct+'%';
  q('readout').textContent=maps[board].name+'\\nPin: '+selected+'\\nMode: '+s.direction+'\\nDigital: '+s.digital+'\\nAnalog: '+s.analog+' / '+max+'\\nPWM: '+s.pwm+'/255 ('+(s.pwm/255*100).toFixed(1)+'%)\\nPull: '+s.pull;
  q('trace').textContent=history.slice(-18).map(function(r){return r.time+'  '+r.board+' '+r.pin+' D'+r.digital+' A'+r.analog+' PWM'+r.pwm;}).join('\\n')||'No GPIO events yet';
  q('status').textContent='Selected '+selected+' · '+(maps[board].pwm.indexOf(selected)>=0?'PWM capable':'no PWM in selected profile')+' · '+(maps[board].analog.indexOf(selected)>=0?'ADC capable':'not an ADC input');
 }
 function renderControls(){var s=val(selected);['direction','pull','digital','analog','pwm'].forEach(function(k){q(k).value=s[k];});}
 function apply(){
  var s=val(selected),max=board==='esp32'?4095:1023;
  if(s.direction==='OUTPUT'&&maps[board].analog.indexOf(selected)>=0&&selected.charAt(0)==='A'){q('status').textContent='Analog input pin selected: verify board-specific digital GPIO mapping.';}
  if(s.pwm>0&&maps[board].pwm.indexOf(selected)<0){q('status').textContent='Warning: selected pin is not listed as PWM-capable in this board profile.';}
  var r={time:new Date().toISOString(),board:board,pin:selected,direction:s.direction,digital:s.digital,analog:Math.min(max,s.analog),pwm:s.pwm};history.push(r);if(history.length>300)history.shift();render();
 }
 function download(name,data,type){var a=document.createElement('a'),u=URL.createObjectURL(new Blob([data],{type:type}));a.href=u;a.download=name;a.click();setTimeout(function(){URL.revokeObjectURL(u);},1000);}
 function open(){make();panel.style.display='flex';render();}
 function close(){if(panel)panel.style.display='none';}
 var style=document.createElement('style');style.textContent='#px93-open{min-height:40px;padding:7px 11px;border:1px solid #0e7490;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800}#px93-panel{display:none;position:fixed;inset:0;z-index:2147482995;background:#020617f8;color:#e2e8f0;overflow:auto;padding:12px;box-sizing:border-box;flex-direction:column;font:14px system-ui}#px93-panel header{display:flex;justify-content:space-between;align-items:center;position:sticky;top:0;background:#020617;padding:8px;z-index:2}#px93-panel button{min-height:38px;border:1px solid #475569;border-radius:8px;background:#1e293b;color:white;padding:6px 9px}#px93-panel .px93-layout{display:grid;grid-template-columns:minmax(230px,340px) minmax(0,1fr);gap:12px;max-width:1200px;width:100%;margin:12px auto}#px93-panel .px93-card{background:#0f172a;border:1px solid #334155;border-radius:13px;padding:12px;display:flex;flex-direction:column;gap:9px;min-width:0}#px93-panel label{display:flex;flex-direction:column;gap:4px;color:#cbd5e1;font-size:12px}#px93-panel input,#px93-panel select{width:100%;min-height:38px;box-sizing:border-box;background:#111c2e;color:white;border:1px solid #475569;border-radius:8px;padding:7px}#px93-panel .px93-actions{display:flex;gap:7px;flex-wrap:wrap}#px93-panel #px93-map{display:grid;grid-template-columns:repeat(auto-fill,minmax(68px,1fr));gap:6px;max-height:220px;overflow:auto}#px93-panel .px93-pin{display:flex;flex-direction:column;align-items:center;gap:2px;min-height:48px}#px93-panel .px93-pin small{font-size:9px;color:#cbd5e1}#px93-panel .px93-pin.high{background:#14532d;border-color:#4ade80}#px93-panel .px93-pin.low{background:#334155}#px93-panel .px93-pin.input{background:#164e63}#px93-panel .px93-meter{height:12px;background:#1e293b;border-radius:10px;overflow:hidden}#px93-panel #px93-meterbar{display:block;height:100%;width:0;background:#2dd4bf}#px93-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#020617;border:1px solid #334155;border-radius:8px;padding:9px;color:#a7f3d0;font-size:11px;max-height:190px;overflow:auto}#px93-panel .px93-foot{max-width:1200px;margin:4px auto 20px;color:#94a3b8;font-size:11px;line-height:1.5}@media(max-width:760px){#px93-panel .px93-layout{grid-template-columns:1fr}}';document.head.appendChild(style);
 button.id='px93-open';button.type='button';button.textContent='▦ '+tr('مختبر GPIO','GPIO Lab');button.onclick=open;
 function install(){var bar=document.getElementById('paletteBar');if(window.pxAddBar)window.pxAddBar(button);else if(bar)bar.appendChild(button);else{button.style.position='fixed';button.style.right='12px';button.style.bottom='80px';document.body.appendChild(button);}}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
 document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel&&panel.style.display==='flex')close();});
})();
"""



# =====================================================================================================================
# Feature 33: Firmware BIN manager and programming preparation V94
# =====================================================================================================================
MARK_FIRMWARE_BIN_PROGRAMMER = "/*PROTEUS_FIRMWARE_MULTI_IMAGE_PACKAGER_V96*/"
FIRMWARE_BIN_PROGRAMMER_JS = MARK_FIRMWARE_BIN_PROGRAMMER + r"""
(function(){
 if(window.__pxFirmwarePackV96)return;window.__pxFirmwarePackV96=true;
 var button=document.createElement('button'),panel=null,files=[],cfg={board:'esp32',flash:'4',baud:'460800'};
 var boards={
  esp32:{name:'ESP32 classic',flash:null,tool:'esptool'},
  uno:{name:'Arduino UNO / ATmega328P',flash:32768,tool:'avrdude'},
  mega:{name:'Arduino Mega 2560 / ATmega2560',flash:262144,tool:'avrdude'},
  rp2040:{name:'RP2040 / Raspberry Pi Pico',flash:2097152,tool:'UF2 bootloader'},
  stm32:{name:'STM32 family',flash:null,tool:'STM32CubeProgrammer / dfu-util'},
  generic:{name:'Generic MCU',flash:null,tool:'Vendor programmer'}
 };
 var tr=function(a,b){return typeof AR!=='undefined'&&AR?a:b;};
 function q(id){return panel.querySelector('#px96-'+id);}
 function ext(name){var m=String(name).toLowerCase().match(/\.([a-z0-9]+)$/);return m?m[1]:'';}
 function num(v){var n=/^0x/i.test(String(v).trim())?parseInt(String(v).trim(),16):parseInt(v,10);return Number.isFinite(n)&&n>=0?n:NaN;}
 function crc32(bytes){var c=0xffffffff;for(var i=0;i<bytes.length;i++){c^=bytes[i];for(var j=0;j<8;j++)c=(c>>>1)^((c&1)?0xedb88320:0);}return ((c^0xffffffff)>>>0).toString(16).padStart(8,'0').toUpperCase();}
 function parseHex(bytes){
  var t=new TextDecoder().decode(bytes),lines=t.replace(/\r/g,'').split('\n').map(function(x){return x.trim();}).filter(Boolean),count=0,min=Infinity,max=0,base=0,eof=false,errors=[];
  lines.forEach(function(line,idx){if(line[0]!==':'){errors.push('HEX line '+(idx+1)+': missing colon');return;}var h=line.slice(1);if(h.length<10||h.length%2){errors.push('HEX line '+(idx+1)+': bad length');return;}var a=[];for(var i=0;i<h.length;i+=2){var v=parseInt(h.slice(i,i+2),16);if(!Number.isFinite(v)){errors.push('HEX line '+(idx+1)+': bad hex');return;}a.push(v);}var len=a[0],addr=(a[1]<<8)|a[2],type=a[3];if(a.length!==len+5||(a.reduce(function(x,y){return x+y;},0)&255)!==0){errors.push('HEX line '+(idx+1)+': count/checksum error');return;}if(type===0&&len){var s=base+addr;min=Math.min(min,s);max=Math.max(max,s+len-1);count+=len;}else if(type===1)eof=true;else if(type===2&&len===2)base=((a[4]<<8)|a[5])<<4;else if(type===4&&len===2)base=((a[4]<<8)|a[5])<<16;});
  if(!eof)errors.push('HEX EOF record missing');return {valid:!errors.length,errors:errors,bytes:count,min:min===Infinity?null:min,max:count?max:null,format:'Intel HEX'};
 }
 function inspect(f){
  var e=ext(f.name),b=f.bytes;
  if(['hex','ihx','ihex'].indexOf(e)>=0)return parseHex(b);
  if(e==='uf2'){var ok=b.length>=512&&b.length%512===0,err=[];if(ok){for(var i=0;i<b.length/512;i++){var d=new DataView(b.buffer,b.byteOffset+i*512,512);if(d.getUint32(0,true)!==0x0A324655||d.getUint32(4,true)!==0x9E5D5157||d.getUint32(508,true)!==0x0AB16F30){err.push('UF2 block '+i+' invalid magic');break;}}}else err.push('UF2 length must be a multiple of 512 bytes');return {valid:ok&&!err.length,errors:err,format:'UF2',bytes:b.length};}
  if(['srec','s19','s28','s37','mot'].indexOf(e)>=0){var s=new TextDecoder().decode(b),valid=/^S[0-9]/m.test(s)&&/S[789][0-9A-Fa-f]*/.test(s);return {valid:valid,errors:valid?[]:['S-record structure/termination not recognized'],format:'Motorola S-record',bytes:b.length};}
  if(['elf','axf','out'].indexOf(e)>=0){var okElf=b.length>4&&b[0]===0x7f&&b[1]===0x45&&b[2]===0x4c&&b[3]===0x46;return {valid:okElf,errors:okElf?[]:['ELF signature missing'],format:'ELF/AXF/OUT',bytes:b.length};}
  if(e==='dfu')return {valid:b.length>16,errors:b.length>16?[]:['DFU file too small'],format:'DFU container',bytes:b.length};
  if(['bin','eep','rom','img'].indexOf(e)>=0)return {valid:b.length>0,errors:b.length?[]:['Empty binary file'],format:e.toUpperCase(),bytes:b.length};
  return {valid:false,errors:['Unsupported extension'],format:'Unknown',bytes:b.length};
 }
 function addFiles(list){
  Array.from(list||[]).forEach(function(f){if(files.some(function(x){return x.name===f.name&&x.size===f.size&&x.lastModified===f.lastModified;}))return;files.push({name:f.name,size:f.size,lastModified:f.lastModified,type:f.type,bytes:null,offset:'',status:'Loading'});});
  renderFiles();
  var jobs=files.filter(function(x){return !x.bytes;}).map(async function(x){var f=Array.from(list).find(function(y){return y.name===x.name&&y.size===x.size&&y.lastModified===x.lastModified;});if(!f)return;x.bytes=new Uint8Array(await f.arrayBuffer());x.analysis=inspect(x);x.crc=crc32(x.bytes);x.status='Loaded';});
  Promise.all(jobs).then(function(){renderFiles();validate();});
 }
 function make(){
  if(panel)return panel;
  panel=document.createElement('section');panel.id='px96-panel';
  panel.innerHTML='<header><b>🧩 '+tr('حزمة Firmware متعددة الملفات V96','Multi-image Firmware Packager V96')+'</b><button data-close>✕</button></header><div class="px96-layout"><section class="px96-card"><h3>'+tr('إضافة ملفات Firmware','Add firmware images')+'</h3><label>'+tr('اختر ملفاً أو عدة ملفات','Select one or multiple files')+'<input id="px96-files" type="file" multiple accept=".bin,.hex,.ihx,.ihex,.srec,.s19,.s28,.s37,.mot,.uf2,.elf,.axf,.out,.dfu,.eep,.rom,.img"></label><div id="px96-fileslist"></div><div class="px96-actions"><button data-clear>'+tr('مسح الملفات','Clear files')+'</button><button data-check>'+tr('فحص الحزمة','Validate package')+'</button></div><label>'+tr('المتحكم المستهدف','Target controller')+'<select id="px96-board"><option value="esp32">ESP32 classic</option><option value="uno">Arduino UNO / ATmega328P</option><option value="mega">Arduino Mega 2560 / ATmega2560</option><option value="rp2040">RP2040 / Pico</option><option value="stm32">STM32</option><option value="generic">Generic MCU</option></select></label><label>'+tr('حجم Flash لـ ESP32','ESP32 flash size')+'<select id="px96-flash"><option value="2">2 MB</option><option value="4" selected>4 MB</option><option value="8">8 MB</option><option value="16">16 MB</option></select></label><label>'+tr('سرعة الاتصال','Serial baud')+'<select id="px96-baud"><option>115200</option><option>230400</option><option selected>460800</option><option>921600</option></select></label><p class="px96-hint">'+tr('أدخل عنوان Flash لكل ملف BIN يدوياً. لا تفترض عناوين ESP32 القياسية؛ تختلف حسب اللوحة ومخطط التقسيم.','Enter the flash address for every BIN manually. Do not assume standard ESP32 offsets; they depend on board and partition layout.')+'</p><div id="px96-result"></div></section><section class="px96-card"><h3>'+tr('تقرير الحزمة','Package report')+'</h3><pre id="px96-report">Add firmware files to begin.</pre><h3>'+tr('تعليمات البرمجة','Programming instructions')+'</h3><pre id="px96-command">No instructions generated.</pre><div class="px96-actions"><button data-command>'+tr('إنشاء التعليمات','Generate instructions')+'</button><button data-copy>'+tr('نسخ','Copy')+'</button><button data-manifest>'+tr('تنزيل Manifest JSON','Download JSON manifest')+'</button></div></section></div><p class="px96-foot">'+tr('هذه المرحلة تدعم تجهيز حزم متعددة الصور والتحقق من التداخلات والعناوين. لا تنفذ الكتابة الفعلية على المتحكم؛ يلزم برنامج برمجة خارجي أو جسر USB/OTG أصلي.','This stage prepares multi-image packages and checks address overlaps. It does not physically program the MCU; an external programmer or native USB/OTG bridge is required.')+'</p>';
  document.body.appendChild(panel);panel.querySelector('[data-close]').onclick=close;q('files').onchange=function(){addFiles(this.files);this.value='';};
  q('board').onchange=validate;q('flash').onchange=validate;q('baud').onchange=validate;
  panel.querySelector('[data-clear]').onclick=function(){files=[];renderFiles();validate();};
  panel.querySelector('[data-check]').onclick=validate;panel.querySelector('[data-command]').onclick=command;
  panel.querySelector('[data-copy]').onclick=copyCommand;panel.querySelector('[data-manifest]').onclick=manifest;
  return panel;
 }
 function renderFiles(){
  if(!panel)return;var box=q('fileslist');box.textContent='';
  files.forEach(function(f,i){var row=document.createElement('div');row.className='px96-file';
   var name=document.createElement('div');name.className='px96-name';name.textContent=f.name+' · '+f.size.toLocaleString()+' bytes · '+f.status;row.appendChild(name);
   var lab=document.createElement('label');lab.textContent=tr('عنوان Flash (للملفات الثنائية)','Flash address (for binary images)');
   var inp=document.createElement('input');inp.placeholder='e.g. 0x10000';inp.value=f.offset;inp.oninput=function(){f.offset=this.value;};lab.appendChild(inp);row.appendChild(lab);
   var del=document.createElement('button');del.textContent='✕';del.onclick=function(){files.splice(i,1);renderFiles();validate();};row.appendChild(del);box.appendChild(row);
  });
 }
 function validate(){
  if(!panel)return false;cfg.board=q('board').value;cfg.flash=q('flash').value;cfg.baud=q('baud').value;
  var errors=[],warnings=[],b=boards[cfg.board],flash=cfg.board==='esp32'?Number(cfg.flash)*1048576:b.flash,segments=[];
  if(!files.length)errors.push('No firmware files selected.');
  files.forEach(function(f,i){
   if(!f.bytes){errors.push(f.name+': still loading');return;}
   var a=f.analysis||inspect(f),e=ext(f.name);if(!a.valid)(a.errors||['Invalid format']).forEach(function(x){errors.push(f.name+': '+x);});
   if(e==='bin'||e==='img'||e==='rom'){
    var off=num(f.offset);if(!Number.isFinite(off))errors.push(f.name+': enter a valid flash address (hex or decimal).');
    else{var end=off+f.size-1;segments.push({name:f.name,start:off,end:end,size:f.size});if(flash&&end>=flash)errors.push(f.name+': exceeds selected flash capacity.');}
   }else if(f.offset.trim())warnings.push(f.name+': address is ignored for this file format.');
   if(cfg.board==='esp32'&&e!=='bin')warnings.push(f.name+': ESP32 esptool multi-image flashing normally uses BIN images; verify conversion and tool support.');
   if(cfg.board==='rp2040'&&e!=='uf2')warnings.push(f.name+': Pico drag-and-drop workflow expects UF2.');
   if(['uno','mega'].indexOf(cfg.board)>=0&&['hex','ihx','ihex','eep'].indexOf(e)<0)warnings.push(f.name+': AVR commonly uses Intel HEX/EEPROM formats.');
  });
  segments.sort(function(a,b){return a.start-b.start;});
  for(var j=1;j<segments.length;j++)if(segments[j].start<=segments[j-1].end)errors.push('Address overlap: '+segments[j-1].name+' and '+segments[j].name+'.');
  if(files.length>1&&cfg.board!=='esp32')warnings.push('Multi-file programming sequence is not universal for this target; verify each file and address with the vendor tool.');
  q('report').textContent='Target: '+b.name+'\\nFiles: '+files.length+'\\n'+files.map(function(f){return f.name+' | '+(f.analysis?f.analysis.format:'loading')+' | '+(f.crc?'CRC32 '+f.crc:'');}).join('\\n')+'\\n\\n'+(errors.length?'ERRORS:\\n- '+errors.join('\\n- ')+'\\n':'No structural/address errors detected.\\n')+(warnings.length?'WARNINGS:\\n- '+warnings.join('\\n- '):'No additional warnings.');
  q('result').textContent=errors.length?'Package validation failed: '+errors.length+' issue(s).':'Basic package checks passed; review warnings and exact board memory map.';
  q('result').className=errors.length?'px96-error':'px96-ok';return !errors.length;
 }
 function command(){
  if(!validate())return;var board=cfg.board,cmd='',es=files.map(function(f){return ext(f.name);});
  if(board==='esp32'&&es.every(function(e){return e==='bin';})){
   cmd='python -m esptool --chip esp32 --port PORT --baud '+cfg.baud+' write-flash '+files.map(function(f){return '0x'+num(f.offset).toString(16)+' "'+f.name+'"';}).join(' ')+'\\n# Confirm each offset against this board’s exact partition table and bootloader build.';
  }else if(['uno','mega'].indexOf(board)>=0&&files.length===1&&['hex','ihx','ihex'].indexOf(es[0])>=0){
   cmd='avrdude -v -p '+(board==='uno'?'atmega328p':'atmega2560')+' -c arduino -P PORT -b 115200 -D -U flash:w:"'+files[0].name+'":i';
  }else if(board==='rp2040'&&files.length===1&&es[0]==='uf2'){
   cmd='RP2040 UF2: hold BOOTSEL, connect USB, wait for RPI-RP2 drive, then copy "'+files[0].name+'" to the drive.';
  }else if(board==='stm32'&&files.length===1&&['hex','ihx','ihex'].indexOf(es[0])>=0){
   cmd='STM32_Programmer_CLI -c port=USB1 -w "'+files[0].name+'" -v -rst\\n# Confirm exact STM32 model, boot mode and programmer connection.';
  }else if(board==='stm32'&&files.length===1&&es[0]==='dfu'){
   cmd='dfu-util -a 0 -D "'+files[0].name+'"\\n# Confirm DFU target, VID/PID and memory mapping.';
  }else{
   cmd='No universal safe command for this combination.\\nUse the MCU vendor programmer and confirm exact device, memory map, boot mode and file offsets.\\nFiles:\\n'+files.map(function(f){return f.name+' @ '+(f.offset||'format-defined address');}).join('\\n');
  }
  q('command').textContent=cmd;
 }
 function copyCommand(){var s=q('command').textContent;if(!s||s==='No instructions generated.')return;if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(s).then(function(){q('result').textContent='Instructions copied.';}).catch(function(){q('result').textContent='Clipboard unavailable; copy manually.';});}
 function manifest(){
  var data={version:96,target:cfg.board,board:boards[cfg.board],flash_mb:cfg.flash,baud:cfg.baud,images:files.map(function(f){return {name:f.name,size:f.size,format:f.analysis&&f.analysis.format,offset:f.offset||null,crc32:f.crc||null,valid:!!(f.analysis&&f.analysis.valid)};}),limitations:['Manifest does not contain the binary payloads.','No physical flashing is performed.','Verify target MCU and memory map before programming.']};
  var a=document.createElement('a'),u=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.href=u;a.download='firmware-package-manifest-v96.json';a.click();setTimeout(function(){URL.revokeObjectURL(u);},1000);
 }
 function open(){make();panel.style.display='flex';validate();}
 function close(){if(panel)panel.style.display='none';}
 var style=document.createElement('style');style.textContent='#px96-open{min-height:40px;padding:7px 11px;border:1px solid #0e7490;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800}#px96-panel{display:none;position:fixed;inset:0;z-index:2147482996;background:#020617f8;color:#e2e8f0;overflow:auto;padding:12px;box-sizing:border-box;flex-direction:column;font:14px system-ui}#px96-panel header{display:flex;justify-content:space-between;align-items:center;position:sticky;top:0;background:#020617;padding:8px;z-index:2}#px96-panel button{min-height:38px;border:1px solid #475569;border-radius:8px;background:#1e293b;color:white;padding:7px 10px}#px96-panel .px96-layout{display:grid;grid-template-columns:minmax(230px,1fr) minmax(0,1fr);gap:12px;max-width:1200px;width:100%;margin:12px auto}#px96-panel .px96-card{background:#0f172a;border:1px solid #334155;border-radius:13px;padding:12px;display:flex;flex-direction:column;gap:9px;min-width:0}#px96-panel label{display:flex;flex-direction:column;gap:4px;color:#cbd5e1;font-size:12px}#px96-panel input,#px96-panel select{width:100%;min-height:38px;box-sizing:border-box;background:#111c2e;color:white;border:1px solid #475569;border-radius:8px;padding:7px}#px96-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#020617;border:1px solid #334155;border-radius:8px;padding:10px;color:#a7f3d0;font-size:11px;max-height:340px;overflow:auto}#px96-panel .px96-file{display:grid;grid-template-columns:minmax(0,1fr) 150px 38px;align-items:end;gap:7px;padding:8px;border:1px solid #334155;border-radius:9px;margin:6px 0}#px96-panel .px96-name{font-size:11px;overflow-wrap:anywhere;color:#a5f3fc}#px96-panel .px96-actions{display:flex;gap:7px;flex-wrap:wrap}#px96-panel .px96-hint,#px96-panel .px96-foot{color:#94a3b8;font-size:11px;line-height:1.5}#px96-panel .px96-error{color:#fca5a5}#px96-panel .px96-ok{color:#86efac}@media(max-width:720px){#px96-panel .px96-layout{grid-template-columns:1fr}#px96-panel .px96-file{grid-template-columns:1fr} }';document.head.appendChild(style);
 button.id='px96-open';button.type='button';button.textContent='🧩 '+tr('حزمة Firmware','Firmware Packager');button.onclick=open;
 function install(){var bar=document.getElementById('paletteBar');if(window.pxAddBar)window.pxAddBar(button);else if(bar)bar.appendChild(button);else{button.style.position='fixed';button.style.right='12px';button.style.bottom='130px';document.body.appendChild(button);}}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
 document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel&&panel.style.display==='flex')close();});
})();
"""


# =====================================================================================================================
# Feature 34: USB OTG and serial connection diagnostics V97
# =====================================================================================================================
MARK_USB_OTG_SERIAL_LAB = "/*PROTEUS_USB_OTG_SERIAL_LAB_V97*/"
USB_OTG_SERIAL_LAB_JS = MARK_USB_OTG_SERIAL_LAB + r"""

(function(){
 if(window.__pxUsbSerialLabV97)return;window.__pxUsbSerialLabV97=true;
 var btn=document.createElement('button'),panel=null,port=null,reader=null,writer=null,reading=false,logs=[];
 var tr=function(a,b){return typeof AR!=='undefined'&&AR?a:b;};
 function log(s){var line=new Date().toLocaleTimeString()+'  '+s;logs.push(line);if(logs.length>500)logs.shift();var o=panel&&panel.querySelector('#px97-log');if(o)o.textContent=logs.join('\n');}
 function el(tag,attrs,txt){var n=document.createElement(tag);Object.keys(attrs||{}).forEach(function(k){n.setAttribute(k,attrs[k]);});if(txt!==undefined)n.textContent=txt;return n;}
 function status(){var s=panel.querySelector('#px97-status');var serial=!!(navigator.serial&&navigator.serial.requestPort),usb=!!(navigator.usb&&navigator.usb.requestDevice);if(window.AndroidUsb){s.textContent='Android USB: available';return;}s.textContent='Web Serial: '+(serial?'available':'not supported')+' | WebUSB: '+(usb?'available':'not supported')+' | Secure context: '+(window.isSecureContext?'yes':'no');}
 function make(){
  if(panel)return;
  panel=el('section',{id:'px97-panel','aria-label':'USB OTG serial lab'});
  var head=el('header',{},'🔌 USB / OTG Connection Lab V26');var close=el('button',{},'✕');close.onclick=function(){panel.style.display='none';};head.appendChild(close);panel.appendChild(head);
  var note=el('p',{class:'px97-note'},'This bench tests browser transport support and provides a serial console where supported. It does not flash firmware. Android browser support varies by device and browser.');
  panel.appendChild(note);
  if(window.AndroidUsb)note.textContent='Native Android USB serial (OTG). It does not flash firmware.';
  var st=el('div',{id:'px97-status',class:'px97-status'},'');panel.appendChild(st);
  var actions=el('div',{class:'px97-actions'});
  var connect=el('button',{},'Connect Serial');connect.onclick=connectSerial;
  var usb=el('button',{},'Detect USB device');usb.onclick=detectUsb;
  var disconnect=el('button',{},'Disconnect');disconnect.onclick=disconnectPort;
  var clear=el('button',{},'Clear log');clear.onclick=function(){logs=[];panel.querySelector('#px97-log').textContent='';};
  actions.append(connect,usb,disconnect,clear);panel.appendChild(actions);
  var baud=el('select',{id:'px97-baud'});['9600','19200','38400','57600','115200','230400','460800'].forEach(function(v){baud.appendChild(el('option',{value:v},v+' baud'));});baud.value='115200';
  var label=el('label',{},'Serial baud rate');label.appendChild(baud);panel.appendChild(label);
  var consoleBox=el('textarea',{id:'px97-input',rows:'3',placeholder:'Enter text to send to the connected serial device'});panel.appendChild(consoleBox);
  var send=el('button',{},'Send text');send.onclick=sendText;panel.appendChild(send);
  var logBox=el('pre',{id:'px97-log'},'');panel.appendChild(logBox);
  var exportBtn=el('button',{},'Export connection log');exportBtn.onclick=exportLog;panel.appendChild(exportBtn);
  var foot=el('p',{class:'px97-note'},'If Serial is unavailable on Android, use a compatible native Android USB-serial bridge or a supported desktop browser. USB permission and OTG hardware are required. Device-specific bootloader/programmer protocols are not implemented here.');
  panel.appendChild(foot);document.body.appendChild(panel);status();
 }
 var dec=null;
 window.zvUsbEvent=function(e){
  if(e.type==='data'){dec=dec||new TextDecoder();var bin=atob(e.text),bytes=new Uint8Array(bin.length);for(var i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);log('RX: '+dec.decode(bytes,{stream:true}));}
  else{if(e.type!=='error')dec=null;log('USB '+e.type+': '+e.text);}
 };
 async function connectSerial(){
  if(window.AndroidUsb){log('Connecting...');window.AndroidUsb.connect(Number(panel.querySelector('#px97-baud').value));return;}
  if(!navigator.serial||!navigator.serial.requestPort){log('Web Serial API is not supported in this browser.');return;}
  try{
   port=await navigator.serial.requestPort();
   await port.open({baudRate:Number(panel.querySelector('#px97-baud').value)});
   writer=port.writable.getWriter();log('Serial port opened.');
   status();readLoop();
  }catch(e){log('Serial connection failed: '+(e&&e.message||e));}
 }
 async function readLoop(){
  if(!port||!port.readable)return;
  reading=true;
  try{
   reader=port.readable.getReader();var decoder=new TextDecoder();
   while(reading){var r=await reader.read();if(r.done)break;if(r.value)log('RX: '+decoder.decode(r.value,{stream:true}));}
  }catch(e){log('Read error: '+(e&&e.message||e));}
  finally{try{if(reader)reader.releaseLock();}catch(_){}reader=null;reading=false;}
 }
 async function sendText(){
  if(window.AndroidUsb){var t=panel.querySelector('#px97-input').value;if(t){window.AndroidUsb.write(t+'\n');log('TX: '+t);}return;}
  if(!writer){log('No serial writer. Connect a serial port first.');return;}
  try{var s=panel.querySelector('#px97-input').value;if(!s)return;await writer.write(new TextEncoder().encode(s+'\n'));log('TX: '+s);}
  catch(e){log('Write error: '+(e&&e.message||e));}
 }
 async function disconnectPort(){
  if(window.AndroidUsb){window.AndroidUsb.disconnect();return;}
  reading=false;
  try{if(reader)await reader.cancel();}catch(_){}
  try{if(writer){writer.releaseLock();writer=null;}}catch(_){}
  try{if(port)await port.close();}catch(e){log('Close warning: '+(e&&e.message||e));}
  port=null;log('Serial disconnected.');if(panel)status();
 }
 async function detectUsb(){
  if(window.AndroidUsb){log('USB: '+window.AndroidUsb.list());return;}
  if(!navigator.usb||!navigator.usb.requestDevice){log('WebUSB is not supported in this browser.');return;}
  try{
   var d=await navigator.usb.requestDevice({filters:[]});
   log('USB device selected: '+(d.productName||'Unknown product')+' | Vendor ID: 0x'+d.vendorId.toString(16)+' | Product ID: 0x'+d.productId.toString(16));
   log('Device selection only; no vendor-specific flashing protocol was started.');
  }catch(e){log('USB selection cancelled or failed: '+(e&&e.message||e));}
 }
 function exportLog(){
  var blob=new Blob([logs.join('\n')+'\n'],{type:'text/plain'}),u=URL.createObjectURL(blob),a=el('a',{href:u,download:'usb-serial-session-log.txt'});
  document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u);},1000);
 }
 var style=el('style',{},'#px97-open{min-height:40px;padding:8px 12px;border:1px solid #0e7490;border-radius:9px;background:#164e63;color:#ecfeff;font-weight:800}#px97-panel{display:none;position:fixed;inset:0;z-index:2147482997;background:#020617;color:#e2e8f0;overflow:auto;padding:12px;box-sizing:border-box;flex-direction:column;gap:10px;font:14px system-ui}#px97-panel header{display:flex;justify-content:space-between;align-items:center;font-weight:800}#px97-panel button,#px97-panel select,#px97-panel textarea{min-height:40px;border:1px solid #475569;border-radius:9px;background:#1e293b;color:#fff;padding:8px;box-sizing:border-box}#px97-panel textarea{width:100%;background:#0f172a}#px97-panel .px97-actions{display:flex;flex-wrap:wrap;gap:7px}#px97-panel .px97-note{color:#94a3b8;line-height:1.5;font-size:12px}#px97-panel .px97-status{padding:10px;border:1px solid #0e7490;border-radius:9px;overflow-wrap:anywhere}#px97-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0b1220;border:1px solid #334155;border-radius:9px;padding:10px;min-height:180px;max-height:40vh;overflow:auto;color:#a7f3d0}');
 document.head.appendChild(style);
 btn.id='px97-open';btn.type='button';btn.textContent='🔌 '+tr('اتصال USB/OTG','USB / OTG Lab');btn.onclick=function(){make();panel.style.display='flex';status();};
 function install(){var bar=document.getElementById('paletteBar');if(window.pxAddBar)window.pxAddBar(btn);else if(bar)bar.appendChild(btn);else{btn.style.position='fixed';btn.style.right='12px';btn.style.bottom='185px';document.body.appendChild(btn);}}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
 document.addEventListener('keydown',function(e){if(e.key==='Escape'&&panel&&panel.style.display==='flex')panel.style.display='none';});
})();
"""


MARK_SELFTEST = "/*PROTEUS_SELFTEST_V99*/"


def _fix_mosfet_labels(text):
    """The N-MOSFET is drawn with pin a at the bottom and both solvers use Vgs = V(c) - V(a), i.e. a = SOURCE, b = DRAIN,
    but the on-canvas label table said a = DRAIN.  Make the labels match the drawing and the solver (labels only)."""
    old, new = 'mosfet_n:["DRAIN","SOURCE","GATE"]', 'mosfet_n:["SOURCE","DRAIN","GATE"]'
    n = text.count(old)
    if n == 1:
        return text.replace(old, new, 1)
    if n == 0 and new not in text:
        WARNINGS.append("MOSFET pin-label table not found; labels were not corrected")
    return text

SELFTEST_JS = MARK_SELFTEST + r'''
(function () {
  if (window.__pxSelfTest99) return; window.__pxSelfTest99 = 1;
  function tr(a, b) { return window.AR === false ? b : a; }
  function esc(x) { return String(x == null ? "" : x).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  var TOL_REL = 0.01, TOL_ABS = 1e-6, panel = null, last = [];

  // ---- reference circuits: built in temporary arrays, the user's schematic is never touched ----
  function part(id, type, val) { return { id: id, type: type, x: 0, y: 0, rot: 0, val: val, closed: true }; }
  function W(a, b) { return { a: a, b: b }; }
  function series(vs, rs) {            // B1 -> R1 -> R2 ... -> back to B1.b ; returns comps/wires
    var comps = [part("B1", "battery", vs)], wires = [], prev = "B1.a";
    rs.forEach(function (r, i) { var id = "R" + (i + 1); comps.push(part(id, "resistor", r)); wires.push(W(prev, id + ".a")); prev = id + ".b"; });
    wires.push(W(prev, "B1.b"));
    return { comps: comps, wires: wires };
  }
  var CASES = [
    { name: tr("مقسم جهد 1k/1k عند 10V", "Voltage divider 1k/1k at 10 V"),
      build: function () { return series(10, [1000, 1000]); },
      expect: function (n) { return [["V(R1.b)", n("R1.b"), 5, "V"], ["|I(B1)|", null, 0.005, "A", "B1"]]; } },
    { name: tr("مقسم جهد 2k/1k عند 12V", "Voltage divider 2k/1k at 12 V"),
      build: function () { return series(12, [2000, 1000]); },
      expect: function (n) { return [["V(R1.b)", n("R1.b"), 4, "V"], ["|I(B1)|", null, 0.004, "A", "B1"]]; } },
    { name: tr("ثلاث مقاومات على التوالي 1k+2k+3k عند 12V", "Three series resistors 1k+2k+3k at 12 V"),
      build: function () { return series(12, [1000, 2000, 3000]); },
      expect: function (n) { return [["V(R1.b)", n("R1.b"), 10, "V"], ["V(R2.b)", n("R2.b"), 6, "V"], ["|I(B1)|", null, 0.002, "A", "B1"]]; } },
    { name: tr("مقاومتان متوازيتان 330Ω عند 9V", "Two parallel 330 ohm resistors at 9 V"),
      build: function () {
        var c = [part("B1", "battery", 9), part("R1", "resistor", 330), part("R2", "resistor", 330)];
        return { comps: c, wires: [W("B1.a", "R1.a"), W("B1.a", "R2.a"), W("R1.b", "B1.b"), W("R2.b", "B1.b")] };
      },
      expect: function () { return [["|I(B1)|", null, 9 / 165, "A", "B1"], ["|I(R1)|", null, 9 / 330, "A", "R1"]]; } },
    { name: tr("مقسم محمَّل: 1k ثم (1k ∥ 1k) عند 10V", "Loaded divider: 1k then (1k || 1k) at 10 V"),
      build: function () {
        var c = [part("B1", "battery", 10), part("R1", "resistor", 1000), part("R2", "resistor", 1000), part("R3", "resistor", 1000)];
        return { comps: c, wires: [W("B1.a", "R1.a"), W("R1.b", "R2.a"), W("R1.b", "R3.a"), W("R2.b", "B1.b"), W("R3.b", "B1.b")] };
      },
      expect: function (n) { return [["V(R1.b)", n("R1.b"), 10 / 3, "V"]]; } },
    { name: tr("اتزان القدرة (المصدر = مجموع المقاومات)", "Power balance (source = sum of resistors)"),
      build: function () { return series(12, [1000, 2000, 3000]); },
      power: true },
    { name: tr("دائرة مفتوحة: لا تيار", "Open circuit: no current"),
      build: function () { var c = [part("B1", "battery", 9), part("R1", "resistor", 1000)]; return { comps: c, wires: [W("B1.a", "R1.a")] }; },
      expect: function () { return [["|I(B1)|", null, 0, "A", "B1"]]; } },
    { name: tr("دايود سيليكون مباشر: 5V عبر 1k", "Forward silicon diode: 5 V through 1k"),
      build: function () {
        var c = [part("B1", "battery", 5), part("R1", "resistor", 1000), part("D1", "diode", "silicon")];
        return { comps: c, wires: [W("B1.a", "R1.a"), W("R1.b", "D1.a"), W("D1.b", "B1.b")] };
      },
      expect: function (n) { return [["V(D1) 0.5-0.8 V", n("R1.b"), [0.5, 0.8], "V"], ["|I(B1)| 4.2-4.5 mA", null, [0.0042, 0.0045], "A", "B1"]]; } },
    { name: tr("دايود معكوس: لا تيار تقريباً", "Reverse-biased diode: ~no current"),
      build: function () {
        var c = [part("B1", "battery", 5), part("R1", "resistor", 1000), part("D1", "diode", "silicon")];
        return { comps: c, wires: [W("B1.a", "R1.a"), W("R1.b", "D1.b"), W("D1.a", "B1.b")] };
      },
      expect: function () { return [["|I(B1)| < 10 uA", null, [0, 1e-5], "A", "B1"]]; } },
    { name: tr("شحن RC: 5V، 1k، 100µF (τ = 0.1 s)", "RC charging: 5 V, 1k, 100 uF (tau = 0.1 s)"), tol: 0.02,
      build: function () {
        var c = [part("B1", "battery", 5), part("R1", "resistor", 1000), part("C1", "capacitor", 100)];
        return { comps: c, wires: [W("B1.a", "R1.a"), W("R1.b", "C1.a"), W("C1.b", "B1.b")] };
      },
      trans: { h: 1e-3, steps: 500, measure: function (S) {
        return [["V(C) at 1 tau", S.at(0.1, function (s) { return s.nodeV("C1.a"); }), 5 * (1 - Math.exp(-1)), "V"],
                ["V(C) at 5 tau", S.at(0.5, function (s) { return s.nodeV("C1.a"); }), 5 * (1 - Math.exp(-5)), "V"]]; } } },
    { name: tr("ارتفاع تيار RL: 10V، 100Ω، 100mH (τ = 1 ms)", "RL current rise: 10 V, 100 ohm, 100 mH (tau = 1 ms)"), tol: 0.02,
      build: function () {
        var c = [part("B1", "battery", 10), part("R1", "resistor", 100), part("L1", "inductor", 100)];
        return { comps: c, wires: [W("B1.a", "R1.a"), W("R1.b", "L1.a"), W("L1.b", "B1.b")] };
      },
      trans: { h: 1e-5, steps: 500, measure: function (S) {
        return [["I(L) at 1 tau", S.at(1e-3, function (s) { return Math.abs(s.I.L1); }), 0.1 * (1 - Math.exp(-1)), "A"],
                ["I(L) at 5 tau", S.at(5e-3, function (s) { return Math.abs(s.I.L1); }), 0.1 * (1 - Math.exp(-5)), "A"]]; } } },
    { name: tr("مرشح RC تمرير منخفض عند fc (50Hz): كسب 0.707", "RC low-pass at fc (50 Hz): gain 0.707"), tol: 0.03,
      build: function () {
        var c = [part("AC1", "ac_source", 12), part("R1", "resistor", 1000), part("C1", "capacitor", 1e6 / (2 * Math.PI * 50 * 1000))];
        return { comps: c, wires: [W("AC1.a", "R1.a"), W("R1.b", "C1.a"), W("C1.b", "AC1.b")] };
      },
      trans: { h: 2e-4, steps: 1000, measure: function (S) {
        return [["peak V(C), last cycle", S.peak(0.18, 0.2, function (s) { return s.nodeV("C1.a"); }), 12 / Math.SQRT2, "V"]]; } } }
  ];


  // ---- IC-level cases (logic gates, comparator-style op-amp, BJT switches) -------------------------------------
  // The simulator models these as threshold devices, so the checks are truth tables / switching thresholds,
  // not analog gain. HIGH = within 0.5 V of the 5 V rail, LOW = within 0.5 V of ground.
  var HI = [4.5, 5.1], LO = [-0.05, 0.5];
  function logicCase(type, label, fn, inputs) {
    var combos = inputs === 1 ? [[0], [1]] : [[0, 0], [0, 1], [1, 0], [1, 1]];
    return { name: tr("بوابة ", "Gate ") + label + tr(": جدول الحقيقة", ": truth table"), variants: combos.map(function (v) {
      return {
        tag: v.join(""),
        build: function () {
          var c = [part("B1", "battery", 5), part("U1", type, 0), part("R1", "resistor", 10000)];
          var w = [W("U1.out", "R1.a"), W("R1.b", "B1.b")];
          w.push(W(v[0] ? "B1.a" : "B1.b", "U1.a"));
          if (inputs === 2) w.push(W(v[1] ? "B1.a" : "B1.b", "U1.b"));
          return { comps: c, wires: w };
        },
        expect: function (n) { return [["V(out)", n("U1.out"), fn.apply(null, v) ? HI : LO, "V"]]; }
      };
    }) };
  }
  CASES.push(
    logicCase("gate_not", "NOT", function (a) { return !a; }, 1),
    logicCase("gate_and", "AND", function (a, b) { return a && b; }, 2),
    logicCase("gate_or", "OR", function (a, b) { return a || b; }, 2),
    logicCase("gate_nand", "NAND", function (a, b) { return !(a && b); }, 2),
    logicCase("gate_xor", "XOR", function (a, b) { return a !== b; }, 2),
    logicCase("gate_xnor", "XNOR", function (a, b) { return a === b; }, 2)
  );

  // The MNA engine drives the full rail; the SPICE-DC LM358 model limits the high level to V+ - 1.5 V (about 7.5 V, like the real part).
  // So the HIGH window is [V+ - 2 V, V+]; both engines must stay inside it.
  function opCase(pHigh) {   // pin b = non-inverting (+), pin a = inverting (-); 9 V supply, 6 V vs 3 V
    return { tag: pHigh ? "V+ > V-" : "V+ < V-", build: function () {
      var c = [part("B1", "battery", 9), part("OP1", "opamp", "LM358"), part("R1", "resistor", 10000),
               part("R2", "resistor", 1000), part("R3", "resistor", 2000), part("R4", "resistor", 2000), part("R5", "resistor", 1000)];
      var hiP = pHigh ? ["R2", "R3"] : ["R4", "R5"], loN = pHigh ? ["R4", "R5"] : ["R2", "R3"];
      var w = [W("OP1.c", "R1.a"), W("R1.b", "B1.b"),
        W("B1.a", "R2.a"), W("R2.b", "R3.a"), W("R3.b", "B1.b"),    // divider 1: 2k/1k from the top -> 6 V at R2.b? (1k over 2k)
        W("B1.a", "R4.a"), W("R4.b", "R5.a"), W("R5.b", "B1.b")];   // divider 2: 2k/1k -> 3 V at R4.b
      w.push(W("R2.b", pHigh ? "OP1.b" : "OP1.a"), W("R4.b", pHigh ? "OP1.a" : "OP1.b"));
      return { comps: c, wires: w };
    }, expect: function (n) { return [["V(out)", n("OP1.c"), pHigh ? [7.0, 9.1] : [-0.05, 0.8], "V"]]; } };
  }
  CASES.push({ name: tr("مضخم عمليات (مقارِن): V+ مقابل V-", "Op-amp (comparator): V+ vs V-"), variants: [opCase(true), opCase(false)] });

  function bjt(type, baseNode, emitterTop) {   // collector load 1 k, base through 10 k to the given node
    return function () {
      var c = [part("B1", "battery", 5), part("Q1", type, type === "transistor" ? "NPN" : "PNP"), part("RB", "resistor", 10000), part("RC", "resistor", 1000)];
      var w = emitterTop
        ? [W("B1.a", "Q1.b"), W("Q1.a", "RC.a"), W("RC.b", "B1.b"), W("RB.a", baseNode), W("RB.b", "Q1.c")]
        : [W("B1.a", "RC.a"), W("RC.b", "Q1.a"), W("Q1.b", "B1.b"), W("RB.a", baseNode), W("RB.b", "Q1.c")];
      return { comps: c, wires: w };
    };
  }
  CASES.push(
    { name: tr("ترانزستور NPN كمفتاح", "NPN transistor as a switch"), variants: [
      { tag: tr("القاعدة 5V (يوصل)", "base 5 V (on)"), build: bjt("transistor", "B1.a", false), expect: function (n) { return [["V(collector)", n("Q1.a"), [0, 0.5], "V"]]; } },
      { tag: tr("القاعدة 0V (يقطع)", "base 0 V (off)"), build: bjt("transistor", "B1.b", false), expect: function (n) { return [["V(collector)", n("Q1.a"), [4.9, 5.1], "V"]]; } } ] },
    { name: tr("ترانزستور PNP كمفتاح علوي", "PNP transistor as a high-side switch"), variants: [
      { tag: tr("القاعدة 0V (يوصل)", "base 0 V (on)"), build: bjt("transistor_pnp", "B1.b", true), expect: function (n) { return [["V(collector)", n("Q1.a"), [4.5, 5.1], "V"]]; } },
      { tag: tr("القاعدة 5V (يقطع)", "base 5 V (off)"), build: bjt("transistor_pnp", "B1.a", true), expect: function (n) { return [["V(collector)", n("Q1.a"), [-0.05, 0.5], "V"]]; } } ] }
  );

  // N-MOSFET as drawn and as solved by both engines: pin a = SOURCE (bottom), b = DRAIN (top), c = GATE; Vgs = V(c) - V(a).
  // (The on-canvas label table used to say a = DRAIN; _fix_mosfet_labels below corrects it.)  Gate on the rail = on, on ground = off.
  function mos(model, vdd, gateHigh) {
    return function () {
      var c = [part("B1", "battery", vdd), part("M1", "mosfet_n", model), part("RD", "resistor", 1000)];
      return { comps: c, wires: [W("B1.a", "RD.a"), W("RD.b", "M1.b"), W("M1.a", "B1.b"), W(gateHigh ? "B1.a" : "B1.b", "M1.c")] };
    };
  }
  function drainIs(range) { return function (n) { return [["V(drain)", n("M1.b"), range, "V"]]; }; }
  CASES.push({ name: tr("MOSFET قناة N كمفتاح", "N-MOSFET as a switch"), variants: [
    { tag: "IRF540 Vgs=12V", build: mos("IRF540", 12, true), expect: drainIs([0, 1.0]) },
    { tag: "IRF540 Vgs=0V", build: mos("IRF540", 12, false), expect: drainIs([11.5, 12.1]) },
    { tag: "IRLZ44 Vgs=5V", build: mos("IRLZ44", 5, true), expect: drainIs([0, 1.0]) },
    { tag: "IRLZ44 Vgs=0V", build: mos("IRLZ44", 5, false), expect: drainIs([4.5, 5.1]) } ] });

  // 555: pins a = supply, b = ground, c = output. The output toggles with wall-clock time at c.val Hz (50% duty);
  // below ~2 V of supply the chip is dead.  Sampled at fixed times, so the result is deterministic.
  function t555(vcc, hz, real) {
    return function () {
      var c = [part("B1", "battery", vcc), part("IC1", "timer555", hz), part("R1", "resistor", 10000)];
      return { comps: c, wires: [W("B1.a", "IC1.a"), W("IC1.b", "B1.b"), W("IC1.c", "R1.a"), W("R1.b", "B1.b")], real: real };
    };
  }
  function outIs(range) { return function (n) { return [["V(out)", n("IC1.c"), range, "V"]]; }; }
  CASES.push({ name: tr("مؤقت 555 (1 Hz، 5V): الخرج عبر الزمن", "555 timer (1 Hz, 5 V): output over time"), variants: [
    { tag: "t=0.25 s", build: t555(5, 1, 0.25), expect: outIs([-0.05, 0.5]) },
    { tag: "t=0.75 s", build: t555(5, 1, 0.75), expect: outIs([4.5, 5.1]) },
    { tag: "t=1.25 s", build: t555(5, 1, 1.25), expect: outIs([-0.05, 0.5]) },
    { tag: "t=1.75 s", build: t555(5, 1, 1.75), expect: outIs([4.5, 5.1]) },
    { tag: tr("تغذية 1.5V (ميت)", "1.5 V supply (dead)"), build: t555(1.5, 1, 0.75), expect: outIs([-0.05, 0.5]) } ] });

  function runCase(cs) {
    var sim, fn = window.simulate || (typeof simulate === "function" ? simulate : null);
    if (!fn) return { name: cs.name, status: "skip", rows: [], note: tr("دالة simulate غير متاحة.", "simulate() is unavailable.") };
    if (cs.variants) return runVariants(cs);
    var b = cs.build();
    if (cs.trans) return runTransient(cs, b);
    try { sim = fn(b.comps, b.wires, 0, b.real || 0); } catch (e) { return { name: cs.name, status: "fail", rows: [], note: String(e && e.message || e) }; }
    var nv = function (k) { return sim && sim.nodeV ? Number(sim.nodeV(k)) : NaN; };
    var cur = function (id) { return sim && sim.I ? Math.abs(Number(sim.I[id] || 0)) : NaN; };
    var rows = [], engine = sim && sim.engine ? sim.engine : "MNA";
    if (cs.power) {
      var vb = Number(b.comps[0].val), ps = vb * cur("B1"), pr = 0;
      b.comps.forEach(function (c) {
        if (c.type !== "resistor") return;
        var d = nv(c.id + ".a") - nv(c.id + ".b"); pr += d * d / Number(c.val);
      });
      rows.push({ label: "P(source)", got: ps, want: pr, unit: "W", ok: Math.abs(ps - pr) <= Math.max(TOL_ABS * 1e-3, Math.abs(pr) * TOL_REL) });
    } else {
      (cs.expect(nv) || []).forEach(function (e) {
        var got = e[1] != null ? e[1] : cur(e[4]), want = e[2], rng = Array.isArray(want);
        rows.push({ label: e[0], got: got, want: want, unit: e[3], ok: isFinite(got) && (rng ? (got >= want[0] && got <= want[1]) : Math.abs(got - want) <= Math.max(TOL_ABS, Math.abs(want) * TOL_REL)) });
      });
    }
    var okAll = rows.length > 0 && rows.every(function (r) { return r.ok; });
    return { name: cs.name, status: okAll ? "pass" : "fail", rows: rows, engine: engine };
  }

  function runVariants(cs) {
    var rows = [], engine = "", notes = [];
    cs.variants.forEach(function (v) {
      var r = runCase({ name: cs.name, build: v.build, expect: v.expect });
      if (r.engine) engine = r.engine; if (r.note) notes.push(r.note);
      r.rows.forEach(function (x) { x.label = v.tag + " \u2192 " + x.label; rows.push(x); });
    });
    var okAll = rows.length > 0 && !notes.length && rows.every(function (r) { return r.ok; });
    return { name: cs.name, status: okAll ? "pass" : (notes.length && !rows.length ? "skip" : "fail"), rows: rows, engine: engine, note: notes[0] };
  }

  // Runs the time engine on a TEMPORARY schematic: every piece of global state it touches is saved and restored.
  function runTransient(cs, b) {
    var tx = window.pxTx, fn = window.simulate || (typeof simulate === "function" ? simulate : null);
    if (!tx || typeof tx.step !== "function" || !fn) return { name: cs.name, status: "skip", rows: [], note: tr("محرك transient غير متاح.", "Transient engine unavailable.") };
    if (tx.on) return { name: cs.name, status: "skip", rows: [], note: tr("أوقف المحاكاة الزمنية الجارية ثم أعد التشغيل.", "Stop the running time simulation, then run again.") };
    var keep = { comps: window.comps, wires: window.wires, sim: window.sim, simTime: window.simTime, on: tx.on, t: tx.t, dt: tx.dt, S: tx.S, be: tx.be, beLeft: tx.beLeft, committed: tx.committed, method: tx.method };
    var samples = [], rows = [], engine = "";
    try {
      window.comps = b.comps; window.wires = b.wires; window.sim = null; window.simTime = 0;
      tx.on = true; tx.t = 0; tx.dt = cs.trans.h; tx.S = {}; tx.beLeft = 2; tx.committed = null; tx.method = "TR";
      for (var i = 0; i < cs.trans.steps; i++) {
        var s = tx.step(cs.trans.h);
        if (!s || !s.ok) return { name: cs.name, status: "fail", rows: [], note: tr("تعذّر حل الدائرة عند الزمن ", "Solve failed at t = ") + tx.t.toExponential(2) };
        samples.push({ t: tx.t, nodeV: s.nodeV, I: s.I }); engine = s.engine || "MNA";
      }
    } catch (e) {
      return { name: cs.name, status: "fail", rows: [], note: String(e && e.message || e) };
    } finally {
      window.comps = keep.comps; window.wires = keep.wires; window.sim = keep.sim; window.simTime = keep.simTime;
      tx.on = keep.on; tx.t = keep.t; tx.dt = keep.dt; tx.S = keep.S; tx.be = keep.be; tx.beLeft = keep.beLeft; tx.committed = keep.committed; tx.method = keep.method;
    }
    function nearest(t) { var best = samples[0], d = Infinity; samples.forEach(function (q) { var x = Math.abs(q.t - t); if (x < d) { d = x; best = q; } }); return best; }
    var S = {
      at: function (t, f) { return f(nearest(t)); },
      peak: function (t0, t1, f) { var m = -Infinity; samples.forEach(function (q) { if (q.t >= t0 && q.t <= t1) m = Math.max(m, Math.abs(f(q))); }); return m; }
    };
    var tol = cs.tol || 0.02;
    cs.trans.measure(S).forEach(function (e) {
      rows.push({ label: e[0], got: e[1], want: e[2], unit: e[3], ok: isFinite(e[1]) && Math.abs(e[1] - e[2]) <= Math.abs(e[2]) * tol });
    });
    var okAll = rows.length > 0 && rows.every(function (r) { return r.ok; });
    return { name: cs.name, status: okAll ? "pass" : "fail", rows: rows, engine: engine + " · ±" + Math.round(tol * 100) + "%" };
  }

  function fmt(v, u) {
    if (!isFinite(v)) return "NaN";
    var a = Math.abs(v), s = a >= 1 ? v.toPrecision(5) : a >= 1e-3 ? (v * 1e3).toPrecision(5) + " m" : (v * 1e6).toPrecision(5) + " µ";
    return s.replace(/\.?0+( |$)/, "$1") + u;
  }
  function runAll() { last = CASES.map(runCase); return last; }
  function csv() {
    var lines = ["case,measure,got,expected,unit,status"];
    last.forEach(function (r) { r.rows.forEach(function (x) { lines.push([r.name, x.label, x.got, Array.isArray(x.want) ? x.want.join("..") : x.want, x.unit, x.ok ? "pass" : "fail"].map(function (v) { return '"' + String(v).replace(/"/g, '""') + '"'; }).join(",")); }); });
    var blob = new Blob(["﻿" + lines.join("\n")], { type: "text/csv;charset=utf-8" }), a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "solver_selftest.csv"; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  function render() {
    runAll();
    var p = last.filter(function (r) { return r.status === "pass"; }).length;
    var html = '<div class="px99sum ' + (p === last.length ? "ok" : "bad") + '">' + p + " / " + last.length + " " + tr("اختبارات ناجحة", "tests passed") + "</div>";
    last.forEach(function (r) {
      html += '<section class="px99case ' + r.status + '"><b>' + (r.status === "pass" ? "✔ " : r.status === "skip" ? "– " : "✘ ") + esc(r.name) + "</b>" + (r.engine ? ' <small>' + esc(r.engine) + "</small>" : "");
      if (r.note) html += "<p>" + esc(r.note) + "</p>";
      r.rows.forEach(function (x) { html += '<div class="px99row ' + (x.ok ? "ok" : "bad") + '"><span>' + esc(x.label) + "</span><span>" + tr("المحاكي", "sim") + " " + fmt(x.got, x.unit) + "</span><span>" + tr("المتوقع", "expected") + " " + (Array.isArray(x.want) ? fmt(x.want[0], x.unit) + " – " + fmt(x.want[1], x.unit) : fmt(x.want, x.unit)) + "</span></div>"; });
      html += "</section>";
    });
    panel.querySelector("#px99body").innerHTML = html;
  }
  function open() {
    if (!panel) {
      panel = document.createElement("section"); panel.id = "px99panel";
      panel.innerHTML = '<header><b>🧪 ' + tr("اختبار ذاتي للمحاكي V99", "Solver Self-Test V99") + '</b><button data-close>✕</button></header><p class="px99note">' +
        tr("يشغّل دوائر مرجعية في ذاكرة مؤقتة (دائرتك لا تُمَسّ) ويقارن النتائج بالحل التحليلي (تسامح 1% للتيار المستمر و2–3% للحالات العابرة). نجاحها لا يثبت دقة كل النماذج، لكن فشلها يدل على خلل في المحرك الحالي.", "Runs reference circuits in temporary memory (your schematic is untouched) and compares against the analytic solution (1% DC, 2-3% transient). Passing does not prove every model is accurate; failing signals a defect in the current engine.") +
        '</p><div class="px99tools"><button data-run>' + tr("إعادة التشغيل", "Run again") + '</button><button data-csv>CSV</button></div><div id="px99body"></div>';
      document.body.appendChild(panel);
      panel.addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        if (b.hasAttribute("data-close")) panel.style.display = "none";
        if (b.hasAttribute("data-run")) render();
        if (b.hasAttribute("data-csv")) csv();
      });
      document.addEventListener("keydown", function (e) { if (e.key === "Escape" && panel.style.display === "block") panel.style.display = "none"; });
    }
    panel.style.display = "block"; render();
  }
  function install() {
    var st = document.createElement("style");
    st.textContent = "#px99-open{min-height:40px;padding:7px 11px;border:1px solid #22c55e;border-radius:9px;background:#052e16;color:#dcfce7;font:600 13px system-ui;cursor:pointer}" +
      "#px99panel{display:none;position:fixed;inset:5% 4%;max-width:720px;margin:auto;z-index:10030;background:#0f172a;color:#e2e8f0;border:1px solid #334155;border-radius:14px;padding:12px;overflow:auto;font:13px system-ui}" +
      "#px99panel header{display:flex;justify-content:space-between;align-items:center;gap:8px}#px99panel button{min-height:36px;padding:5px 10px;border-radius:8px;border:1px solid #475569;background:#1e293b;color:#e2e8f0;cursor:pointer}" +
      ".px99note{color:#94a3b8;line-height:1.5}.px99tools{display:flex;gap:8px;margin:8px 0}.px99sum{padding:8px 10px;border-radius:9px;font-weight:700;margin-bottom:8px}.px99sum.ok{background:#14532d}.px99sum.bad{background:#7f1d1d}" +
      ".px99case{border:1px solid #334155;border-radius:9px;padding:8px 10px;margin:6px 0}.px99case.fail{border-color:#ef4444}.px99case.pass{border-color:#22c55e}.px99case small{color:#94a3b8}" +
      ".px99row{display:grid;grid-template-columns:1.1fr 1.4fr 1.4fr;gap:6px;font-size:12px;padding:2px 0}.px99row.bad{color:#fca5a5}.px99row.ok{color:#bbf7d0}";
    document.head.appendChild(st);
    var btn = document.createElement("button"); btn.id = "px99-open"; btn.textContent = "🧪 " + tr("اختبار المحاكي", "Self-Test");
    btn.addEventListener("click", open);
    if (window.pxAddBar) window.pxAddBar(btn); else document.body.appendChild(btn);
    window.pxSelfTest = { run: runAll, open: open, cases: CASES.length };
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", install); else install();
})();
'''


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
    ("17 BOM & component audit", MARK_BOM, [], BOM_JS),
    ("18 Power & component stress audit V79", MARK_STRESS, [], STRESS_JS),
    ("19 Spectrum and THD analysis V80", MARK_FFT, [], FFT_JS),
    ("20 Transient response analyzer V81", MARK_TRANSIENT_AUDIT, [], TRANSIENT_AUDIT_JS),
    ("21 Noise PSD analyzer V82", MARK_NOISE_PSD, [], NOISE_PSD_JS),
    ("22 Physical noise source estimates V83", MARK_NOISE_MODEL, [], NOISE_MODEL_JS),
    ("23 Circuit output noise analysis V84", MARK_NOISE_OUTPUT, [], NOISE_OUTPUT_JS),
    ("24 BJT MOSFET noise models V85", MARK_NOISE_ADV, NOISE_ADV_EDITS, ""),
    ("25 Op-amp input current noise V86", MARK_NOISE_OPAMP, NOISE_OPAMP_EDITS, ""),
    ("26 LF357 family and voltage noise V87", MARK_LF357_FAMILY, LF357_FAMILY_EDITS, ""),
    ("27 Advanced display studio V88", MARK_DISPLAY_STUDIO, [], DISPLAY_STUDIO_JS),
    ("28 Display bus and controller lab V89", MARK_DISPLAY_BUS_LAB, [], DISPLAY_BUS_LAB_JS),
    ("29 Interactive display runtime bench V90", MARK_DISPLAY_RUNTIME_BENCH, [], DISPLAY_RUNTIME_BENCH_JS),
    ("30 Sensor-to-display integration workbench V91", MARK_SENSOR_DISPLAY_INTEGRATION, [], SENSOR_DISPLAY_INTEGRATION_JS),
    ("31 Arduino logic and display lab V92", MARK_ARDUINO_LOGIC_DISPLAY, [], ARDUINO_LOGIC_DISPLAY_JS),
    ("32 Microcontroller GPIO workbench V93", MARK_MICROCONTROLLER_GPIO, [], MICROCONTROLLER_GPIO_JS),
    ("33 Multi-image firmware package manager V96", MARK_FIRMWARE_BIN_PROGRAMMER, [], FIRMWARE_BIN_PROGRAMMER_JS),
    ("34 USB OTG and serial connection lab V97", MARK_USB_OTG_SERIAL_LAB, [], USB_OTG_SERIAL_LAB_JS),
    ("35 Solver self-test V99", MARK_SELFTEST, [_fix_mosfet_labels], SELFTEST_JS),
]


UI_MARK = "<!--ZV_UI_SHEET_V5-->"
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
      if(e===sheet||e===btn||e.id==='zvChatFab') return false;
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
<style>
#zvuSheet{max-height:min(78vh,760px);background:#0b1220;border:1px solid #334155;box-shadow:0 -12px 40px #000b}
#zvuSheet .zvu-search{width:100%;box-sizing:border-box;min-height:46px;margin:4px 0 10px;padding:0 13px;border:1px solid #475569;border-radius:12px;background:#111c2e;color:#fff;font-size:15px}
#zvuSheet .g{grid-template-columns:repeat(2,minmax(0,1fr))}
#zvuSheet button{border-radius:12px;font-weight:650;touch-action:manipulation}
@media(min-width:700px){#zvuSheet{left:auto;right:18px;bottom:18px;width:min(520px,calc(100vw - 36px));max-height:82vh;border-radius:20px}}
</style>
<script>
(function(){
  if(window.__zvProToolsSearchV5)return;window.__zvProToolsSearchV5=1;
  function enhance(){
    var sheet=document.getElementById('zvuSheet');
    if(!sheet||sheet.style.display==='none'||sheet.querySelector('.zvu-search'))return;
    var input=document.createElement('input');input.className='zvu-search';input.type='search';
    input.placeholder=(typeof AR!=='undefined'&&AR)?'ابحث عن أداة في الورشة...':'Search workshop tools...';
    input.setAttribute('aria-label',input.placeholder);
    sheet.insertBefore(input,sheet.children[1]||null);
    input.addEventListener('input',function(){
      var q=input.value.trim().toLocaleLowerCase(), groups=sheet.querySelectorAll('h4');
      groups.forEach(function(h){
        var grid=h.nextElementSibling, visible=0;
        if(!grid)return;
        [].forEach.call(grid.querySelectorAll('button'),function(b){
          var show=!q||b.textContent.toLocaleLowerCase().indexOf(q)>=0;
          b.style.display=show?'':'none';if(show)visible++;
        });
        h.style.display=visible?'':'none';grid.style.display=visible?'':'none';
      });
    });
    input.focus();
  }
  document.addEventListener('keydown',function(e){
    if((e.ctrlKey||e.metaKey)&&String(e.key).toLowerCase()==='k'){e.preventDefault();var b=document.getElementById('zvuBtn');if(b)b.click();setTimeout(enhance,0);}
    if(e.key==='Escape'){var s=document.getElementById('zvuSheet');if(s)s.style.display='none';}
  });
  if(window.MutationObserver&&document.body)new MutationObserver(enhance).observe(document.body,{childList:true,subtree:true});
  enhance();
})();
</script>
"""

def apply_ui(text):
    """Install or upgrade the searchable professional tools sheet."""
    if UI_MARK in text:
        return text, False
    old_mark = "<!--ZV_UI_SHEET-->"
    if old_mark in text:
        start = text.rfind(old_mark)
        end = text.find("</body>", start)
        if end < 0:
            die("UI sheet upgrade: </body> not found")
        text = text[:start] + text[end:]
    i = text.rfind("</body>")
    if i < 0:
        die("UI sheet: </body> not found")
    return text[:i] + UI_BLOCK + text[i:], True


HUB_MARK = "<!--ZV_TOOL_HUB_V28-->"
HUB_BLOCK = HUB_MARK + r"""
<style>
#zvHub{display:none;position:fixed;inset:0;z-index:2147483100;background:#0b1220;color:#e2e8f0;flex-direction:column;font:14px system-ui}
#zvHub .top{display:flex;gap:8px;padding:10px;border-bottom:1px solid #334155}
#zvHub input{flex:1;min-width:0;min-height:44px;padding:0 12px;border-radius:10px;border:1px solid #334155;background:#111c2e;color:#fff;font-size:15px}
#zvHub button{min-height:48px;padding:6px 8px;border-radius:10px;border:1px solid #334155;background:#1e293b;color:#fff;font-size:13px}
#zvHub .list{flex:1;overflow:auto;padding:10px}
#zvHub h4{margin:0 0 8px;width:100%;text-align:start;background:#111c2e;font-size:14px;color:#93c5fd}
#zvHub .g{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px;margin:0 0 14px}
</style>
<script>
(function(){
  if(window.__zvHub)return;window.__zvHub=true;
  function tr(a,b){return typeof AR!=='undefined'&&AR?a:b;}
  var FAV=['btnGallery','zv-station-open','btnDemo','btnMeter','btnScopeLegacy','btnSave','btnErc'];
  var CATS=[
    ['edit','الرسم والتحرير','Draw & edit',/حافلة|أسماء الشبكات|نقطة تفرع|bus$/i],
    ['file','الملفات والمشاريع','Files & projects',/^btn(Demo|Gallery|BOM|Spice|Export|Import|Download|Save|Load|Clear|ScopeCsv)$|netlist|pxBom/i],
    ['geo','الجيوفيزياء والفيزياء','Geophysics & physics',/metal|gradio|ert|gpr|geo|maxwell|fem|physic|3d|motor|field|v3[0-9]|v4[0-7]|zv(29|3[0-9]|4[0-7])/i],
    ['hw','العتاد والشاشات والمتحكمات','Hardware, displays & MCU',/px(88|89|9[0-8])|zv-station|usb|gpio|firmware|hardware|bridge|adc/i],
    ['digital','المنطق الرقمي','Digital logic',/zv(67|68|69|7[0-8])|logic|digital|IcErc/i],
    ['measure','القياس والإشارات','Measure & signals',/meter|scope|probe|siggen|sig gen/i],
    ['analysis','التحليل والمحاكاة','Analysis & simulation',/px(79|8[0-4])|erc|bode|sweep|tran|monte|analy|noise|fft|mna|تحليل/i],
    ['other','أخرى','Other',/./]
  ];
  var SOURCES='#zvHdrPop button,#zvToolsPop button,#zvAddonMenuItems button,body>button';
  var SKIP=/^(zvToolsBtn|zvuBtn|zvHdrBtn|btnMore|btnLang|btnClose|zvAiMoreBtn|zvChatFab)$/;
  var hub=null,list=null,input=null,open={file:true};
  function collect(){
    var seen={},out=[];
    [].forEach.call(document.querySelectorAll(SOURCES),function(b){
      var label=b.textContent.trim();
      var v=(label.match(/V\d{2}/)||[])[0];
      if(v&&b.closest('#zvAddonMenuItems')&&[].some.call(document.querySelectorAll('body>button'),function(x){return x.textContent.indexOf(v)>=0;}))return;
      if(!label||SKIP.test(b.id)||b.disabled||seen[label])return;
      seen[label]=1;out.push({el:b,id:b.id,label:label});
    });
    return out;
  }
  function tile(t){
    var b=document.createElement('button');b.type='button';b.textContent=t.label;
    b.onclick=function(){hide();setTimeout(function(){t.el.click();},0);};
    return b;
  }
  function section(key,title,items,expanded,fixed){
    if(!items.length)return;
    var h=document.createElement('h4'),g=document.createElement('div'),head=document.createElement('button');
    head.type='button';head.textContent=(fixed?'':(expanded?'▾ ':'▸ '))+title+' ('+items.length+')';
    head.style.cssText='width:100%;background:#111c2e;color:#93c5fd;text-align:start';
    if(!fixed)head.onclick=function(){open[key]=!open[key];render();};
    h.appendChild(head);g.className='g';
    if(expanded)items.forEach(function(t){g.appendChild(tile(t));});
    list.appendChild(h);list.appendChild(g);
  }
  function render(){
    var q=input.value.trim().toLowerCase(),all=collect(),groups={};
    list.textContent='';
    all.forEach(function(t){
      if(q&&(t.label+' '+t.id).toLowerCase().indexOf(q)<0)return;
      for(var i=0;i<CATS.length;i++)if(CATS[i][3].test(t.id)||CATS[i][3].test(t.label)){(groups[CATS[i][0]]=groups[CATS[i][0]]||[]).push(t);break;}
    });
    if(!q)section('fav',tr('الأكثر استخدامًا','Quick access'),FAV.map(function(id){return all.filter(function(t){return t.id===id;})[0];}).filter(Boolean),true,true);
    CATS.forEach(function(c){section(c[0],tr(c[1],c[2]),groups[c[0]]||[],!!q||!!open[c[0]],!!q);});
  }
  function make(){
    hub=document.createElement('div');hub.id='zvHub';
    var top=document.createElement('div'),x=document.createElement('button');top.className='top';
    input=document.createElement('input');input.type='search';input.oninput=render;
    x.type='button';x.textContent='✕';x.onclick=hide;
    list=document.createElement('div');list.className='list';
    top.appendChild(input);top.appendChild(x);hub.appendChild(top);hub.appendChild(list);document.body.appendChild(hub);
  }
  function show(){if(!hub)make();hub.dir=tr('rtl','ltr');input.placeholder=tr('ابحث عن أداة…','Search tools…');input.value='';hub.style.display='flex';render();}
  function hide(){if(hub)hub.style.display='none';}
  window.zvToolHub={open:show,close:hide};
  window.addEventListener('click',function(e){
    var b=e.target&&e.target.closest&&e.target.closest('#zvToolsBtn,#zvuBtn');
    if(b){e.preventDefault();e.stopImmediatePropagation();show();}
  },true);
  var st=document.createElement('style');st.textContent='#zvuBtn{display:none!important}';document.head.appendChild(st);
})();
</script>
"""


def apply_hub(text):
    if HUB_MARK in text:
        return text, False
    i = text.rfind("</body>")
    if i < 0:
        die("Tool hub: </body> not found")
    return text[:i] + HUB_BLOCK + text[i:], True


# ---------------------------------------------------------------------------
# V98 - ST7789 TFT display simulation engine (merged from tft_patch.py)
# ---------------------------------------------------------------------------
MARK_TFT = "/*PROTEUS_TFT_ENGINE_V98*/"
TFT_REQUIRED = (
    "function recompute(fast)",
    "function nodeMap(comps, wires)",
    "function drawComp(c)",
    "function isSource(",
    "id=\"paletteBar\"",
    "</script>",
)

TFT_ENGINE_JS = r'''
/*PROTEUS_TFT_ENGINE_V98*/
(function () {
  'use strict';
  var root = (typeof window !== 'undefined') ? window : globalThis;
  if (root.pxTft && root.pxTft.version) return;
  var W = 240, H = 320;

  /* =====================================================================================
     0) Helpers + 5x7 font (ASCII 32..95, lower-case is folded to upper-case)
     ===================================================================================== */
  var FONT5 = [
    0x00,0x00,0x00,0x00,0x00, 0x00,0x00,0x5F,0x00,0x00, 0x00,0x07,0x00,0x07,0x00, 0x14,0x7F,0x14,0x7F,0x14,
    0x24,0x2A,0x7F,0x2A,0x12, 0x23,0x13,0x08,0x64,0x62, 0x36,0x49,0x56,0x20,0x50, 0x00,0x05,0x03,0x00,0x00,
    0x00,0x1C,0x22,0x41,0x00, 0x00,0x41,0x22,0x1C,0x00, 0x14,0x08,0x3E,0x08,0x14, 0x08,0x08,0x3E,0x08,0x08,
    0x00,0x50,0x30,0x00,0x00, 0x08,0x08,0x08,0x08,0x08, 0x00,0x60,0x60,0x00,0x00, 0x20,0x10,0x08,0x04,0x02,
    0x3E,0x51,0x49,0x45,0x3E, 0x00,0x42,0x7F,0x40,0x00, 0x42,0x61,0x51,0x49,0x46, 0x21,0x41,0x45,0x4B,0x31,
    0x18,0x14,0x12,0x7F,0x10, 0x27,0x45,0x45,0x45,0x39, 0x3C,0x4A,0x49,0x49,0x30, 0x01,0x71,0x09,0x05,0x03,
    0x36,0x49,0x49,0x49,0x36, 0x06,0x49,0x49,0x29,0x1E, 0x00,0x36,0x36,0x00,0x00, 0x00,0x56,0x36,0x00,0x00,
    0x08,0x14,0x22,0x41,0x00, 0x14,0x14,0x14,0x14,0x14, 0x00,0x41,0x22,0x14,0x08, 0x02,0x01,0x51,0x09,0x06,
    0x32,0x49,0x79,0x41,0x3E, 0x7E,0x11,0x11,0x11,0x7E, 0x7F,0x49,0x49,0x49,0x36, 0x3E,0x41,0x41,0x41,0x22,
    0x7F,0x41,0x41,0x22,0x1C, 0x7F,0x49,0x49,0x49,0x41, 0x7F,0x09,0x09,0x09,0x01, 0x3E,0x41,0x49,0x49,0x7A,
    0x7F,0x08,0x08,0x08,0x7F, 0x00,0x41,0x7F,0x41,0x00, 0x20,0x40,0x41,0x3F,0x01, 0x7F,0x08,0x14,0x22,0x41,
    0x7F,0x40,0x40,0x40,0x40, 0x7F,0x02,0x0C,0x02,0x7F, 0x7F,0x04,0x08,0x10,0x7F, 0x3E,0x41,0x41,0x41,0x3E,
    0x7F,0x09,0x09,0x09,0x06, 0x3E,0x41,0x51,0x21,0x5E, 0x7F,0x09,0x19,0x29,0x46, 0x46,0x49,0x49,0x49,0x31,
    0x01,0x01,0x7F,0x01,0x01, 0x3F,0x40,0x40,0x40,0x3F, 0x1F,0x20,0x40,0x20,0x1F, 0x3F,0x40,0x38,0x40,0x3F,
    0x63,0x14,0x08,0x14,0x63, 0x07,0x08,0x70,0x08,0x07, 0x61,0x51,0x49,0x45,0x43, 0x00,0x7F,0x41,0x41,0x00,
    0x02,0x04,0x08,0x10,0x20, 0x00,0x41,0x41,0x7F,0x00, 0x04,0x02,0x01,0x02,0x04, 0x40,0x40,0x40,0x40,0x40
  ];
  function c565(r, g, b) { return ((r & 248) << 8) | ((g & 252) << 3) | (b >> 3); }
  function hex565(h) { var n = parseInt(h.slice(1), 16); return c565((n >> 16) & 255, (n >> 8) & 255, n & 255); }
  function hx(n) { return (n < 16 ? '0' : '') + n.toString(16).toUpperCase(); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function fmtV(v) { var a = Math.abs(v); return a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : a >= 1 ? v.toFixed(2) : (v * 1000).toFixed(0) + 'M'; }
  function fmtT(s) { var a = Math.abs(s); if (a >= 1) return s.toFixed(a >= 10 ? 1 : 2) + 'S'; if (a >= 1e-3) return (s * 1e3).toFixed(a >= 1e-2 ? 1 : 2) + 'MS'; return (s * 1e6).toFixed(1) + 'US'; }
  function fmtF(f) { if (f >= 1e6) return (f / 1e6).toFixed(2) + 'MHZ'; if (f >= 1e3) return (f / 1e3).toFixed(2) + 'KHZ'; return f.toFixed(f < 10 ? 3 : 1) + 'HZ'; }
  var CMD_NAMES = { 0x00: 'NOP', 0x01: 'SWRESET', 0x10: 'SLPIN', 0x11: 'SLPOUT', 0x13: 'NORON', 0x20: 'INVOFF', 0x21: 'INVON', 0x26: 'GAMSET', 0x28: 'DISPOFF', 0x29: 'DISPON', 0x2A: 'CASET', 0x2B: 'RASET', 0x2C: 'RAMWR', 0x35: 'TEON', 0x36: 'MADCTL', 0x3A: 'COLMOD', 0x3C: 'RAMWRC', 0x51: 'WRDISBV', 0x53: 'WRCTRLD' };
  var GAMMA_CURVES = [2.2, 1.8, 2.5, 1.0];

  /* =====================================================================================
     1) ST7789 controller model: command set, address window, MADCTL, COLMOD, power states
     ===================================================================================== */
  function ST7789() {
    this.vram = new Uint32Array(W * H);          /* RGB666 per pixel: r6<<12 | g6<<6 | b6 */
    this.stats = { cmds: 0, dataBytes: 0, ignored: 0, unknown: 0, pixels: 0, clipped: 0 };
    this.log = []; this.last = null; this.t = 0;
    this.hwReset(0);
  }
  var SP = ST7789.prototype;
  SP.softDefaults = function () {
    this.sleep = true; this.on = false; this.inv = false; this.madctl = 0; this.colmod = 0x66; this.gc = 0;
    this.ctrl = 0; this.bright = 0; this.tear = false;
    this.cs = 0; this.ce = W - 1; this.rs = 0; this.re = H - 1; this.c = 0; this.r = 0;
    this.cur = -1; this.par = []; this.pix = []; this.nib = null;
  };
  SP.hwReset = function (t) {
    this.vram.fill(0); this.t = t || 0; this.softDefaults();
    this.busyUntil = this.t + 120; this.readyAt = this.t + 120;
    this.note('HW RESET');
  };
  SP.note = function (name) {
    var e = { t: this.t, c: -1, name: name, p: [], n: 0 };
    this.log.push(e); if (this.log.length > 400) this.log.shift(); this.last = e;
  };
  SP.advance = function (t) { if (t > this.t) this.t = t; };
  SP.cmd = function (c) {
    c &= 255; this.stats.cmds++; this.par = []; this.pix = []; this.nib = null;
    var e = { t: this.t, c: c, name: CMD_NAMES[c] || ('?' + hx(c)), p: [], n: 0 };
    this.log.push(e); if (this.log.length > 400) this.log.shift(); this.last = e;
    if (this.t < this.busyUntil) { this.stats.ignored++; this.cur = -1; e.name += ' (BUSY-DROPPED)'; return false; }
    this.cur = c;
    switch (c) {
      case 0x00: case 0x13: case 0x3C: break;
      case 0x01: this.softDefaults(); this.busyUntil = this.t + 120; this.readyAt = this.t + 120; break;
      case 0x10: if (!this.sleep) { this.sleep = true; this.busyUntil = this.t + 5; } break;
      case 0x11: if (this.sleep) { this.sleep = false; this.busyUntil = this.t + 5; this.readyAt = this.t + 120; } break;
      case 0x20: this.inv = false; break;
      case 0x21: this.inv = true; break;
      case 0x28: this.on = false; break;
      case 0x29: this.on = true; break;
      case 0x2C: this.c = this.cs; this.r = this.rs; break;
      case 0x2A: case 0x2B: case 0x26: case 0x35: case 0x36: case 0x3A: case 0x51: case 0x53: break;
      default: this.stats.unknown++; e.name += ' (UNKNOWN)'; break;
    }
    if (c === 0x3C) { /* RAMWRC: continue from current pointer */ }
    return true;
  };
  SP.data = function (b) {
    b &= 255; this.stats.dataBytes++;
    var L = this.last; if (L) { L.n++; if (L.p.length < 8) L.p.push(b); }
    switch (this.cur) {
      case 0x2A: case 0x2B:
        this.par.push(b);
        if (this.par.length === 4) {
          var s = (this.par[0] << 8) | this.par[1], e = (this.par[2] << 8) | this.par[3];
          if (s > e) this.stats.ignored++;
          else if (this.cur === 0x2A) { this.cs = s; this.ce = e; this.c = s; }
          else { this.rs = s; this.re = e; this.r = s; }
          this.par = [];
        }
        break;
      case 0x2C: case 0x3C: this.pixByte(b); break;
      case 0x36: this.madctl = b; this.cur = -2; break;
      case 0x3A: this.colmod = b & 0x77; this.cur = -2; break;
      case 0x26: this.gc = b === 2 ? 1 : b === 4 ? 2 : b === 8 ? 3 : 0; this.cur = -2; break;
      case 0x51: this.bright = b; this.cur = -2; break;
      case 0x53: this.ctrl = b; this.cur = -2; break;
      case 0x35: this.tear = true; this.cur = -2; break;
      case -1: this.stats.ignored++; break;
      default: break;
    }
  };
  SP.bpp = function () { var f = this.colmod & 7; return f === 5 ? 2 : f === 6 ? 3 : 1.5; };
  SP.pixByte = function (b) {
    var f = this.colmod & 7, p = this.pix;
    p.push(b);
    if (f === 5 && p.length === 2) {
      var v = (p[0] << 8) | p[1], r5 = v >> 11, g6 = (v >> 5) & 63, b5 = v & 31;
      this.put(((r5 << 1 | r5 >> 4) << 12) | (g6 << 6) | (b5 << 1 | b5 >> 4)); this.pix = [];
    } else if (f === 6 && p.length === 3) {
      this.put(((p[0] >> 2) << 12) | ((p[1] >> 2) << 6) | (p[2] >> 2)); this.pix = [];
    } else if (f === 3 && p.length === 3) {      /* 12-bit: [R1G1][B1R2][G2B2] */
      var n = [p[0] >> 4, p[0] & 15, p[1] >> 4, p[1] & 15, p[2] >> 4, p[2] & 15];
      function e6(x) { return (x << 2) | (x >> 2); }
      this.put((e6(n[0]) << 12) | (e6(n[1]) << 6) | e6(n[2]));
      this.put((e6(n[3]) << 12) | (e6(n[4]) << 6) | e6(n[5])); this.pix = [];
    }
  };
  SP.map = function (c, r) {                      /* address (column,row) -> vram index, honouring MADCTL */
    var m = this.madctl, mv = m & 0x20, mx = m & 0x40, my = m & 0x80;
    var nc = mv ? H : W, nr = mv ? W : H;
    if (c < 0 || r < 0 || c >= nc || r >= nr) return -1;
    var ce = mx ? nc - 1 - c : c, re = my ? nr - 1 - r : r;
    return mv ? ce * W + re : re * W + ce;
  };
  SP.put = function (v18) {
    var i = this.map(this.c, this.r);
    if (i < 0) this.stats.clipped++; else { this.vram[i] = v18; this.stats.pixels++; }
    if (++this.c > this.ce) { this.c = this.cs; if (++this.r > this.re) this.r = this.rs; }
  };
  /* Host fast paths: identical to byte-wise transfers (verified by selfTest) but without per-byte dispatch. */
  SP.streamFill565 = function (n, v565) {
    if (this.cur !== 0x2C && this.cur !== 0x3C) return;
    var v18 = conv565(v565), bytes = n * this.bpp(); this.stats.dataBytes += bytes;
    if (this.last) this.last.n += bytes;
    for (var i = 0; i < n; i++) this.put(v18);
  };
  SP.streamRows565 = function (arr, off, n) {
    if (this.cur !== 0x2C && this.cur !== 0x3C) return;
    var bytes = n * this.bpp(); this.stats.dataBytes += bytes;
    if (this.last) this.last.n += bytes;
    for (var i = 0; i < n; i++) this.put(conv565(arr[off + i]));
  };
  function conv565(v) { var r5 = v >> 11, g6 = (v >> 5) & 63, b5 = v & 31; return ((r5 << 1 | r5 >> 4) << 12) | (g6 << 6) | (b5 << 1 | b5 >> 4); }
  SP.visible = function () { return !this.sleep && this.on && this.t >= this.readyAt; };
  SP.dims = function (view) {
    if (view === 'physical') return { w: W, h: H };
    return (this.madctl & 0x20) ? { w: H, h: W } : { w: W, h: H };
  };
  var gammaCache = {};
  function gammaLut(g) {
    var k = String(g); if (gammaCache[k]) return gammaCache[k];
    var lut = new Uint8Array(256), e = g / 2.2;
    for (var i = 0; i < 256; i++) lut[i] = Math.round(255 * Math.pow(i / 255, e));
    return (gammaCache[k] = lut);
  }
  /* panel: {ips:true} IPS modules need INVON for correct polarity; backlight 0..1 */
  SP.render = function (out, opts) {
    opts = opts || {};
    var view = opts.view || 'logical', bl = opts.backlight == null ? 1 : opts.backlight;
    var d = this.dims(view), w = d.w, h = d.h, n = w * h, i, x, y;
    var lut = gammaLut(GAMMA_CURVES[this.gc] || 2.2);
    var f = bl * ((this.ctrl & 0x20) ? this.bright / 255 : 1);
    var effInv = (opts.ips === false) ? this.inv : !this.inv;
    var bgr = (this.madctl & 0x08) !== 0, vis = this.visible();
    if (!vis) { for (i = 0; i < n; i++) { out[i * 4] = 0; out[i * 4 + 1] = 0; out[i * 4 + 2] = 0; out[i * 4 + 3] = 255; } return d; }
    var vr = this.vram, p = 0;
    for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
      var idx = view === 'physical' ? y * W + x : this.map(x, y), v = idx < 0 ? 0 : vr[idx];
      var r6 = (v >> 12) & 63, g6 = (v >> 6) & 63, b6 = v & 63, t;
      if (bgr) { t = r6; r6 = b6; b6 = t; }
      if (effInv) { r6 = 63 - r6; g6 = 63 - g6; b6 = 63 - b6; }
      out[p++] = lut[(r6 << 2) | (r6 >> 4)] * f; out[p++] = lut[(g6 << 2) | (g6 >> 4)] * f; out[p++] = lut[(b6 << 2) | (b6 >> 4)] * f; out[p++] = 255;
    }
    return d;
  };
  SP.regs = function () {
    return { sleep: this.sleep, displayOn: this.on, visible: this.visible(), inversion: this.inv, madctl: '0x' + hx(this.madctl), colmod: '0x' + hx(this.colmod), gamma: GAMMA_CURVES[this.gc], window: { c: [this.cs, this.ce], r: [this.rs, this.re] }, brightness: this.bright, wrctrld: '0x' + hx(this.ctrl), stats: JSON.parse(JSON.stringify(this.stats)) };
  };

  /* =====================================================================================
     2) Host-side drawing: RGB565 canvas (software back-buffer) + SPI transport accounting
     ===================================================================================== */
  function Canvas16(w, h) { this.w = w; this.h = h; this.buf = new Uint16Array(w * h); }
  var CP = Canvas16.prototype;
  CP.fill = function (c) { this.buf.fill(c); };
  CP.px = function (x, y, c) { if (x >= 0 && y >= 0 && x < this.w && y < this.h) this.buf[y * this.w + x] = c; };
  CP.rect = function (x, y, w, h, c) {
    var x0 = Math.max(0, x), y0 = Math.max(0, y), x1 = Math.min(this.w, x + w), y1 = Math.min(this.h, y + h);
    for (var j = y0; j < y1; j++) { var o = j * this.w; for (var i = x0; i < x1; i++) this.buf[o + i] = c; }
  };
  CP.frame = function (x, y, w, h, c) { this.rect(x, y, w, 1, c); this.rect(x, y + h - 1, w, 1, c); this.rect(x, y, 1, h, c); this.rect(x + w - 1, y, 1, h, c); };
  CP.line = function (x0, y0, x1, y1, c) {
    var dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1, e = dx + dy, g = 0;
    while (g++ < 2000) { this.px(x0, y0, c); if (x0 === x1 && y0 === y1) break; var e2 = 2 * e; if (e2 >= dy) { e += dy; x0 += sx; } if (e2 <= dx) { e += dx; y0 += sy; } }
  };
  CP.text = function (x, y, s, c, sc, bg) {
    sc = sc || 1; s = String(s);
    for (var k = 0; k < s.length; k++) {
      var ch = s.charCodeAt(k); if (ch >= 97 && ch <= 122) ch -= 32; if (ch < 32 || ch > 95) ch = 63;
      var g = (ch - 32) * 5, ox = x + k * 6 * sc;
      if (bg != null) this.rect(ox, y, 6 * sc, 8 * sc, bg);
      for (var col = 0; col < 5; col++) { var bits = FONT5[g + col]; for (var row = 0; row < 7; row++) if (bits & (1 << row)) this.rect(ox + col * sc, y + row * sc, sc, sc, c); }
    }
  };
  function Host(dev) { this.dev = dev; }
  Host.prototype.cmd = function (c, params) { this.dev.cmd(c); if (params) for (var i = 0; i < params.length; i++) this.dev.data(params[i]); };
  Host.prototype.window = function (x0, y0, x1, y1) {
    this.cmd(0x2A, [x0 >> 8, x0 & 255, x1 >> 8, x1 & 255]); this.cmd(0x2B, [y0 >> 8, y0 & 255, y1 >> 8, y1 & 255]); this.dev.cmd(0x2C);
  };
  Host.prototype.fill = function (x, y, w, h, c) { if (w <= 0 || h <= 0) return; this.window(x, y, x + w - 1, y + h - 1); this.dev.streamFill565(w * h, c); };
  Host.prototype.flush = function (cv, x, y, w, h) {
    x = Math.max(0, x); y = Math.max(0, y); w = Math.min(w, cv.w - x); h = Math.min(h, cv.h - y); if (w <= 0 || h <= 0) return;
    this.window(x, y, x + w - 1, y + h - 1);
    for (var j = 0; j < h; j++) this.dev.streamRows565(cv.buf, (y + j) * cv.w + x, w);
  };
  Host.prototype.traffic = function () { return this.dev.stats.cmds + this.dev.stats.dataBytes; };
  function busMs(bytes, cmds, mhz) { return bytes * 8 / (mhz * 1e6) * 1000 + cmds * 0.004; }

  /* =====================================================================================
     3) Signal model: electrical state of the schematic -> waveforms
        Shape comes from the topology (CD4047 4.4RC, 74HC04 inversion, op-amp RC low-pass);
        the time-average of every waveform equals the DC node voltage from the circuit solver.
     ===================================================================================== */
  var RX_INV = /(^|_)74(hc|hct|ls|s)?04$|^gate_not$/;
  var RX_OPA = /^(lf[123]\d\d|lm358|lm324|lm741|tl0[78]\d|ne5532|opamp\w*)$/;
  function numVal(c) { var v = Number(c.val); return isFinite(v) ? v : 0; }
  function buildModel(env) {
    var M = { ok: false, reason: '', warnings: [], present: false };
    var comps = env.comps || [], wires = env.wires || [], sim = env.sim;
    var dsp = null, i;
    for (i = 0; i < comps.length; i++) if (comps[i].type === 'st7789' && (!env.pick || env.pick === comps[i].id)) { dsp = comps[i]; break; }
    if (!dsp) { M.reason = 'nodisplay'; return M; }
    M.present = true; M.id = dsp.id; M.enabled = String(dsp.val) === 'ON';
    if (!sim || !sim.ok) { M.reason = 'nosim'; return M; }
    var nm = env.nodeMap(comps, wires).node;
    function net(k) { return nm[k]; }
    function wired(k) { for (var j = 0; j < wires.length; j++) if (!wires[j].cut && (wires[j].a === k || wires[j].b === k)) return true; return false; }
    var srcs = comps.filter(env.isSource), gnd = srcs.length ? net(srcs[0].id + '.b') : undefined;
    var vcc = 0; srcs.forEach(function (s) { vcc = Math.max(vcc, Math.abs(sim.nodeV(s.id + '.a') - sim.nodeV(s.id + '.b'))); });
    M.vcc = vcc;
    M.pinA = dsp.id + '.a'; M.pinB = dsp.id + '.b'; M.pinC = dsp.id + '.c';
    M.wiredA = wired(M.pinA); M.wiredB = wired(M.pinB); M.wiredC = wired(M.pinC);
    M.gndOk = srcs.length > 0 && M.wiredB && net(M.pinB) === gnd && Math.abs(sim.nodeV(M.pinB)) < 0.3;
    if (!srcs.length) M.reason = 'nosource'; else if (!M.gndOk) M.reason = 'nognd'; else if (vcc < 2.4) M.reason = 'lowvcc';
    M.overV = vcc > 3.6;
    if (M.overV) M.warnings.push({ k: 'overvoltage', ar: 'جهد التغذية ' + vcc.toFixed(1) + ' فولت يتجاوز الحد 3.6 فولت لوحدة ST7789 (تحتاج منظماً 3.3 فولت).', en: 'Supply ' + vcc.toFixed(1) + ' V exceeds the 3.6 V limit of an ST7789 module (needs a 3.3 V regulator).' });
    if (!M.wiredA) M.warnings.push({ k: 'nosig', ar: 'طرف الإشارة DSP.a غير موصول.', en: 'Signal pin .a is not wired.' });
    if (!M.wiredC) M.warnings.push({ k: 'noclk', ar: 'طرف الساعة DSP.c غير موصول.', en: 'Clock pin .c is not wired.' });

    function rcFrom(n, skipTimingOwner) {          /* resistor from net n to net m, capacitor m -> gnd */
      for (var a = 0; a < comps.length; a++) {
        var r = comps[a]; if (r.type !== 'resistor') continue;
        var ends = ['a', 'b'];
        for (var e = 0; e < 2; e++) {
          if (net(r.id + '.' + ends[e]) !== n) continue;
          var m = net(r.id + '.' + ends[1 - e]);
          for (var b = 0; b < comps.length; b++) {
            var cp = comps[b]; if (cp.type !== 'capacitor') continue;
            var ca = net(cp.id + '.a'), cb = net(cp.id + '.b');
            if ((ca === m && cb === gnd) || (cb === m && ca === gnd)) { var R = numVal(r), C = numVal(cp) * 1e-6; if (R > 0 && C > 0) return { R: R, C: C, rid: r.id, cid: cp.id }; }
          }
        }
      }
      return null;
    }
    function shapeOf(n, depth) {
      if (depth > 8) return { kind: 'dc' };
      for (var j = 0; j < comps.length; j++) {
        var c = comps[j], t = c.type;
        if (t === 'cd4047' && net(c.id + '.c') === n) {
          var rc = rcFrom(n);
          if (rc) return { kind: 'sq', f: 1 / (4.4 * rc.R * rc.C), duty: 0.5, inv: false, tau: 0, src: c.id + ' f=1/(4.4*' + rc.rid + '*' + rc.cid + ')' };
          return { kind: 'sq', f: 1000, duty: 0.5, inv: false, tau: 0, src: c.id + ' (RC not found: assumed 1 kHz)', assumed: true };
        }
        if (RX_INV.test(t) && net(c.id + '.c') === n) {
          var s1 = shapeOf(net(c.id + '.a'), depth + 1), o = {}; for (var k in s1) o[k] = s1[k]; if (o.kind === 'sq') o.inv = !o.inv; o.src = (s1.src || '') + ' > ' + c.id + ' (INV)'; return o;
        }
        if (RX_OPA.test(t) && net(c.id + '.c') === n) {
          var s2 = shapeOf(net(c.id + '.a'), depth + 1), o2 = {}; for (var k2 in s2) o2[k2] = s2[k2];
          var rc2 = rcFrom(n);
          if (o2.kind === 'sq' && rc2) { o2.tau = (o2.tau || 0) + rc2.R * rc2.C; o2.src = (s2.src || '') + ' > ' + c.id + '+' + rc2.rid + rc2.cid + ' (RC LP)'; }
          else o2.src = (s2.src || '') + ' > ' + c.id;
          return o2;
        }
      }
      return { kind: 'dc' };
    }
    function chan(label, key) {
      var n = net(key), mean = sim.nodeV(key), sh = shapeOf(n, 0), d = sh.kind === 'sq' ? (sh.inv ? 1 - sh.duty : sh.duty) : 1;
      var o = { label: label, key: key, mean: mean, shape: sh, norm: d, peak: sh.kind === 'sq' ? mean / d : mean };
      if (o.peak > vcc * 1.05 && vcc > 0) M.warnings.push({ k: 'peak', ar: label + ': القمة المستنتجة ' + o.peak.toFixed(2) + ' فولت فوق التغذية.', en: label + ': implied peak ' + o.peak.toFixed(2) + ' V is above supply.' });
      return o;
    }
    M.ch = [chan('CH1 CLK', M.pinC), chan('CH2 SIG', M.pinA)];
    var ref = M.ch[0].shape.kind === 'sq' ? M.ch[0] : M.ch[1].shape.kind === 'sq' ? M.ch[1] : null;
    M.f = ref ? ref.shape.f : 0; M.T = M.f ? 1 / M.f : 0; M.duty = ref ? ref.shape.duty : 0;
    M.ok = true;
    M.powered = M.gndOk && vcc >= 2.4;
    return M;
  }
  function wave(ch, t) {                           /* instantaneous volts of a channel at time t (s) */
    var sh = ch.shape;
    if (sh.kind !== 'sq') return ch.mean;
    var T = 1 / sh.f, ph = t / T; ph -= Math.floor(ph);
    var d = sh.duty, s;
    if (sh.tau > 0) {
      var ah = Math.exp(-d * T / sh.tau), al = Math.exp(-(1 - d) * T / sh.tau);
      var vL = al * (1 - ah) / (1 - ah * al), vHend = 1 - (1 - vL) * ah;
      if (ph < d) s = 1 - (1 - vL) * Math.exp(-ph * T / sh.tau);
      else s = vHend * Math.exp(-(ph - d) * T / sh.tau);
    } else s = ph < d ? 1 : 0;
    if (sh.inv) s = 1 - s;
    return ch.mean * s / ch.norm;
  }
  function niceMax(v) { if (!(v > 0)) return 1; var e = Math.pow(10, Math.floor(Math.log(v) / Math.LN10)), m = v / e; return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * e; }

  /* =====================================================================================
     4) Station = virtual signal-monitor firmware + controller + power/boot sequencing
     ===================================================================================== */
  var COL = { bg: hex565('#0b1220'), hdr: hex565('#13294b'), grid: hex565('#1f3556'), scopeBg: hex565('#050b14'), ch1: hex565('#fbbf24'), ch2: hex565('#22d3ee'), txt: hex565('#e2e8f0'), dim: hex565('#7f93b0'), ok: hex565('#34d399'), bad: hex565('#f87171'), white: 0xFFFF, black: 0 };
  var ROT_MADCTL = [0x00, 0x60, 0xC0, 0xA0];
  function Station() {
    this.dev = new ST7789(); this.host = new Host(this.dev);
    this.cfg = { run: true, speed: 0, view: 'logical', rot: 0, spiMHz: 40, ips: true, sendInvon: true, backlight: 1, strict: false, pattern: 0 };
    this.env = null; this.model = { ok: false, present: false, reason: 'init' };
    this.ms = 0; this.state = 'off'; this.steps = []; this.bootT0 = 0; this.simT = 0; this.lastMs = null;
    this.fb = null; this.frameBytes = 0; this.frameMs = 0; this.fps = 0; this.fpsN = 0; this.fpsT = 0; this.frames = 0; this.nextFrame = 0; this.damaged = false;
    this.layoutKey = '';
  }
  var TP = Station.prototype;
  TP.getModel = function () {
    var e = this.env || pageEnv(); if (!e) return this.model;
    var m = buildModel(e); this.model = m; return m;
  };
  TP.dimsLogical = function () { return (this.cfg.rot & 1) ? { w: H, h: W } : { w: W, h: H }; };
  TP.schedulePowerUp = function (ms) {
    var self = this, dev = this.dev, host = this.host, cfg = this.cfg;
    this.state = 'boot'; this.bootT0 = ms; this.layoutKey = '';
    dev.hwReset(ms); this.damaged = false;
    var s = [];
    function at(t, fn) { s.push({ at: t, fn: fn }); }
    at(130, function () { host.cmd(0x01); });
    at(290, function () { host.cmd(0x11); });
    at(300, function () { host.cmd(0x3A, [0x55]); });
    at(310, function () { host.cmd(0x36, [ROT_MADCTL[cfg.rot & 3]]); });
    at(315, function () { if (cfg.sendInvon) host.cmd(0x21); else host.cmd(0x20); host.cmd(0x13); });
    at(320, function () { var d = self.dimsLogical(); host.window(0, 0, d.w - 1, d.h - 1); dev.streamFill565(d.w * d.h, 0); });
    at(425, function () { host.cmd(0x29); });
    at(430, function () { self.fb = new Canvas16(self.dimsLogical().w, self.dimsLogical().h); self.drawStatic(); self.state = 'ready'; self.layoutKey = cfg.rot + ''; });
    this.steps = s;
  };
  TP.powerDown = function (why) { if (this.state !== 'off') this.dev.note('POWER LOST: ' + why); this.state = 'off'; this.steps = []; this.dev.hwReset(this.ms); this.dev.sleep = true; };
  TP.reboot = function () { this.state = 'off'; };
  TP.reconfigure = function () { if (this.state === 'ready') { this.host.cmd(0x36, [ROT_MADCTL[this.cfg.rot & 3]]); this.host.cmd(this.cfg.sendInvon ? 0x21 : 0x20); var d = this.dimsLogical(); this.fb = new Canvas16(d.w, d.h); this.host.fill(0, 0, d.w, d.h, 0); this.drawStatic(); this.layoutKey = this.cfg.rot + ''; } };
  TP.layout = function () {
    var d = this.dimsLogical(), L = { w: d.w, h: d.h, land: d.w > d.h };
    L.hdr = 22; L.sx = 4; L.sy = 26; L.sw = d.w - 8; L.sh = L.land ? 96 : 140; L.ty = L.sy + L.sh + 6; L.stH = 16; L.stY = d.h - L.stH;
    return L;
  };
  TP.drawStatic = function () {
    var L = this.layout(), fb = this.fb, host = this.host, m = this.model;
    fb.fill(COL.bg);
    fb.rect(0, 0, L.w, L.hdr, COL.hdr); fb.text(6, 7, 'ZEVORIX SIGNAL STATION', COL.txt, 1);
    fb.frame(L.sx - 1, L.sy - 1, L.sw + 2, L.sh + 2, COL.grid);
    fb.rect(0, L.stY, L.w, L.stH, COL.hdr);
    host.flush(fb, 0, 0, L.w, L.h);
  };
  TP.drawDynamic = function () {
    var L = this.layout(), fb = this.fb, host = this.host, m = this.model, cfg = this.cfg, self = this;
    var bytes0 = host.traffic(), cmds0 = this.dev.stats.cmds;
    /* time base */
    var Twin = m.f ? 2 / m.f : 0.01, rate = cfg.speed > 0 ? cfg.speed : Twin / 4;
    this.rate = rate; this.Twin = Twin;
    var t1 = this.simT, t0 = t1 - Twin, i, x;
    /* scope */
    var vmax = niceMax(Math.max(m.ch[0].peak, m.ch[1].peak) * 1.1);
    this.vmax = vmax;
    fb.rect(L.sx, L.sy, L.sw, L.sh, COL.scopeBg);
    for (i = 1; i < 4; i++) { var gy = L.sy + Math.round(i * L.sh / 4); for (x = L.sx; x < L.sx + L.sw; x += 3) fb.px(x, gy, COL.grid); var gx = L.sx + Math.round(i * L.sw / 4); for (var yy = L.sy; yy < L.sy + L.sh; yy += 3) fb.px(gx, yy, COL.grid); }
    var cols = [COL.ch1, COL.ch2];
    for (var c = 0; c < 2; c++) {
      var py = null;
      for (x = 0; x < L.sw; x++) {
        var v = wave(m.ch[c], t0 + (x / (L.sw - 1)) * Twin);
        var y = L.sy + L.sh - 1 - Math.round(clamp(v / vmax, 0, 1) * (L.sh - 1));
        if (py !== null) fb.line(L.sx + x - 1, py, L.sx + x, y, cols[c]); else fb.px(L.sx + x, y, cols[c]);
        py = y;
      }
    }
    fb.text(L.sx + 3, L.sy + 3, fmtV(vmax) + 'V FS  ' + fmtT(Twin / 4) + '/DIV', COL.dim, 1);
    host.flush(fb, L.sx, L.sy, L.sw, L.sh);
    /* readouts */
    var ty = L.ty, th = L.stY - ty - 2; fb.rect(0, ty, L.w, th, COL.bg);
    var big = m.f ? ('F=' + fmtF(m.f)) : 'F=--';
    fb.text(6, ty, big, COL.ch1, 2);
    var lh = 11, y0 = ty + 20;
    fb.text(6, y0, 'VCC ' + m.vcc.toFixed(2) + 'V', m.overV ? COL.bad : COL.ok, 1);
    fb.text(L.land ? 110 : 96, y0, 'GND ' + (m.gndOk ? 'OK' : 'OPEN'), m.gndOk ? COL.ok : COL.bad, 1);
    fb.text(L.land ? 190 : 150, y0, m.overV ? 'OVER-V!' : '3V3 OK', m.overV ? COL.bad : COL.dim, 1);
    fb.text(6, y0 + lh, 'CH1 CLK MEAN ' + m.ch[0].mean.toFixed(2) + 'V PK ' + m.ch[0].peak.toFixed(2) + 'V', COL.ch1, 1);
    fb.text(6, y0 + lh * 2, 'CH2 SIG MEAN ' + m.ch[1].mean.toFixed(2) + 'V PK ' + m.ch[1].peak.toFixed(2) + 'V', COL.ch2, 1);
    fb.text(6, y0 + lh * 3, 'T=' + (m.T ? fmtT(m.T) : '--') + ' DUTY ' + (m.f ? Math.round(m.duty * 100) + '%' : '--') + ' WIN ' + fmtT(Twin), COL.txt, 1);
    var by = y0 + lh * 4 + 3, bw = L.w - 12, fillw = Math.round(clamp(m.ch[1].mean / Math.max(m.vcc, 0.001), 0, 1) * bw);
    if (by + 8 < L.stY) { fb.frame(5, by, bw + 2, 8, COL.grid); fb.rect(6, by + 1, fillw, 6, COL.ch2); }
    host.flush(fb, 0, ty, L.w, th);
    /* status bar (uses the previous frame's bus statistics, as a real firmware would) */
    fb.rect(0, L.stY, L.w, L.stH, COL.hdr);
    fb.text(5, L.stY + 4, 'SPI ' + cfg.spiMHz + 'M ' + (this.frameBytes / 1024).toFixed(1) + 'KB/F ' + this.fps.toFixed(0) + 'FPS ' + (this.frameMs ? Math.min(999, 1000 / this.frameMs).toFixed(0) : '--') + 'MAX', COL.txt, 1);
    host.flush(fb, 0, L.stY, L.w, L.stH);
    this.frameBytes = host.traffic() - bytes0;
    this.frameMs = busMs(this.frameBytes, this.dev.stats.cmds - cmds0, cfg.spiMHz);
  };
  TP.drawPattern = function (k) {
    var d = this.dimsLogical(), fb = new Canvas16(d.w, d.h), w = d.w, h = d.h, x, y;
    if (k === 1) { var bars = [0xFFFF, 0xFFE0, 0x07FF, 0x07E0, 0xF81F, 0xF800, 0x001F, 0x0000]; for (x = 0; x < w; x++) for (y = 0; y < h; y++) fb.buf[y * w + x] = bars[Math.floor(x * 8 / w)]; }
    else if (k === 2) { for (x = 0; x < w; x++) for (y = 0; y < h; y++) { var g = Math.round(x * 255 / (w - 1)); fb.buf[y * w + x] = y < h / 3 ? c565(g, 0, 0) : y < 2 * h / 3 ? c565(0, g, 0) : c565(0, 0, g); } }
    else if (k === 3) { for (x = 0; x < w; x++) for (y = 0; y < h; y++) fb.buf[y * w + x] = (((x >> 3) + (y >> 3)) & 1) ? 0xFFFF : 0x0000; }
    else if (k === 4) { fb.fill(COL.black); for (x = 0; x < w; x += 20) fb.rect(x, 0, 1, h, COL.grid); for (y = 0; y < h; y += 20) fb.rect(0, y, w, 1, COL.grid); fb.frame(0, 0, w, h, 0xFFFF); fb.line(0, 0, w - 1, h - 1, 0xF800); fb.line(w - 1, 0, 0, h - 1, 0x07E0); fb.text(8, 8, 'ORIGIN (0,0)', 0xFFFF, 2); fb.text(w - 100, h - 16, (w) + 'X' + (h), 0xFFE0, 1); }
    this.host.flush(fb, 0, 0, w, h);
  };
  TP.tick = function (ms) {
    var dt = this.lastMs == null ? 0 : Math.max(0, ms - this.lastMs); this.lastMs = ms; this.ms = ms;
    var m = this.getModel(), cfg = this.cfg;
    if (!m.present) { if (this.state !== 'off') this.powerDown('display removed'); return this.state; }
    var wantPower = !!(m.ok && m.powered);
    if (cfg.strict && m.overV && m.powered) { this.damaged = true; wantPower = false; }
    if (!wantPower && this.state !== 'off') this.powerDown(this.damaged ? 'overvoltage' : (m.reason || 'no supply'));
    if (wantPower && this.state === 'off' && !this.damaged) this.schedulePowerUp(ms);
    if (this.state === 'boot') {
      var rel = ms - this.bootT0;
      while (this.steps.length && this.steps[0].at <= rel) { var st = this.steps.shift(); this.dev.advance(this.bootT0 + st.at); st.fn(); }
    }
    this.dev.advance(ms);
    if (this.state === 'ready' && cfg.run && ms >= this.nextFrame) {
      if (this.layoutKey !== String(cfg.rot)) this.reconfigure();
      this.simT += (dt / 1000) * (this.rate || 1);
      if (cfg.pattern > 0) { if (this._pat !== cfg.pattern) { this.drawPattern(cfg.pattern); this._pat = cfg.pattern; } }
      else { if (this._pat) { this._pat = 0; this.drawStatic(); } this.drawDynamic(); }
      this.frames++; this.fpsN++; if (ms - this.fpsT >= 1000) { this.fps = this.fpsN * 1000 / (ms - this.fpsT); this.fpsN = 0; this.fpsT = ms; }
      this.nextFrame = ms + 33;
    }
    return this.state;
  };
  TP.backlight = function () {
    var m = this.model; if (!m || !m.ok || !m.enabled) return 0;
    return clamp((m.vcc - 2.4) / 0.6, 0, 1) * this.cfg.backlight;
  };
  TP.renderTo = function (data) { return this.dev.render(data, { view: this.cfg.view, backlight: this.backlight(), ips: this.cfg.ips }); };

  /* =====================================================================================
     5) Page environment (live schematic) + public API
     ===================================================================================== */
  function pageEnv() {
    try { if (typeof comps !== 'undefined' && typeof nodeMap === 'function' && typeof isSource === 'function') return { comps: comps, wires: wires, sim: (typeof sim !== 'undefined' ? sim : null), nodeMap: nodeMap, isSource: isSource }; } catch (e) {}
    return null;
  }
  var api = { version: 98, W: W, H: H, ST7789: ST7789, Canvas16: Canvas16, Host: Host, Station: Station, buildModel: buildModel, wave: wave, busMs: busMs, c565: c565, conv565: conv565, FONT5: FONT5 };
  root.pxTft = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  /* =====================================================================================
     5b) Built-in self-test (runs in the page via the panel button, and in Node CI)
     ===================================================================================== */
  function mockEnv(opts) {
    opts = opts || {};
    var comps = [
      { id: 'B1', type: 'battery', val: opts.vbat || 9 }, { id: 'U1', type: 'cd4047', val: 'CD4047' }, { id: 'R1', type: 'resistor', val: 10000 }, { id: 'C1', type: 'capacitor', val: 100 },
      { id: 'U2', type: 'ic_74hc04', val: 'IDLE' }, { id: 'R2', type: 'resistor', val: 470 }, { id: 'D1', type: 'led', val: 'green' }, { id: 'U3', type: 'lf353', val: 10 },
      { id: 'R3', type: 'resistor', val: 1000 }, { id: 'C2', type: 'capacitor', val: 47 }, { id: 'U4', type: 'lf347', val: 10 }, { id: 'Q1', type: 'transistor', val: 'NPN' },
      { id: 'S1', type: 'switch' }, { id: 'DSP1', type: 'st7789', val: 'ON' }, { id: 'SP1', type: 'speaker', val: 8 }];
    var pairs = [['B1.a', 'U1.a'], ['B1.b', 'U1.b'], ['U1.c', 'R1.a'], ['R1.b', 'C1.a'], ['C1.b', 'B1.b'], ['U1.c', 'U2.a'], ['U2.b', 'R2.a'], ['R2.b', 'D1.a'], ['D1.b', 'B1.b'],
      ['U2.c', 'U3.a'], ['U3.c', 'R3.a'], ['R3.b', 'C2.a'], ['C2.b', 'B1.b'], ['U3.c', 'U4.a'], ['U4.c', 'Q1.c'], ['Q1.a', 'SP1.a'], ['SP1.b', 'B1.b'], ['S1.a', 'B1.a'], ['S1.b', 'Q1.b'],
      ['DSP1.a', 'U4.c'], ['DSP1.b', 'B1.b'], ['DSP1.c', 'U1.c']];
    var wires = pairs.filter(function (p) { return !(opts.noGnd && p[0] === 'DSP1.b'); }).map(function (p) { return { a: p[0], b: p[1] }; });
    var par = {};
    function f(k) { if (par[k] == null) par[k] = k; while (par[k] !== k) { par[k] = par[par[k]]; k = par[k]; } return k; }
    wires.forEach(function (w) { par[f(w.a)] = f(w.b); });
    var ids = {}, n = 0, node = {};
    wires.forEach(function (w) { [w.a, w.b].forEach(function (k) { var r = f(k); if (ids[r] == null) ids[r] = n++; node[k] = ids[r]; }); });
    var means = { 'B1.a': opts.vbat || 9, 'B1.b': 0, 'U1.c': 2.2497, 'U2.c': 1.6865, 'U3.c': 1.1238, 'U4.c': 0.5616 }, byNet = {};
    Object.keys(means).forEach(function (k) { byNet[node[k]] = means[k]; });
    var sim = { ok: true, nodeV: function (k) { var v = byNet[node[k]]; return v == null ? 0 : v; } };
    return { comps: comps, wires: wires, sim: sim, nodeMap: function () { return { node: node, count: n }; }, isSource: function (c) { return c.type === 'battery'; } };
  }
  function readyDev() {
    var d = new ST7789(), h = new Host(d);
    d.advance(130); h.cmd(0x11); d.advance(140); h.cmd(0x3A, [0x55]); h.cmd(0x29); d.advance(400);
    return { d: d, h: h };
  }
  function pxRGBA(buf, w, x, y) { var i = (y * w + x) * 4; return [buf[i], buf[i + 1], buf[i + 2]]; }
  api.mockEnv = mockEnv;
  api.selfTest = function () {
    var R = [];
    function T(name, fn) { var ok = false; try { ok = !!fn(); } catch (e) { name += ' [' + e.message + ']'; } R.push({ name: name, ok: ok }); }
    T('hardware reset: sleep-in, display off, not visible', function () { var d = new ST7789(); return d.sleep && !d.on && !d.visible(); });
    T('commands are dropped during the 120 ms reset window', function () { var d = new ST7789(); d.cmd(0x11); var a = d.sleep && d.stats.ignored === 1; d.advance(121); d.cmd(0x11); return a && !d.sleep; });
    T('visible only after SLPOUT + DISPON + 120 ms', function () {
      var d = new ST7789(), h = new Host(d); d.advance(130); h.cmd(0x11); d.advance(140); h.cmd(0x29);
      var early = d.visible(); d.advance(251); return !early && d.visible();
    });
    T('RGB565 window write lands at (column,row)', function () {
      var s = readyDev(); s.h.window(10, 20, 10, 20); s.d.data(0xF8); s.d.data(0x00);
      return s.d.vram[20 * W + 10] === conv565(0xF800) && s.d.stats.pixels === 1;
    });
    T('address pointer wraps inside a 3x2 window', function () {
      var s = readyDev(); s.h.window(5, 7, 7, 8); for (var i = 0; i < 6; i++) { s.d.data(0x00); s.d.data(i * 8); }
      return s.d.vram[7 * W + 5] === conv565(0) && s.d.vram[7 * W + 7] === conv565(16) && s.d.vram[8 * W + 5] === conv565(24) && s.d.vram[8 * W + 7] === conv565(40);
    });
    T('18-bit (COLMOD 0x66) and 16-bit paths agree on full-scale colours', function () {
      var a = readyDev(), b = readyDev(); b.h.cmd(0x3A, [0x66]);
      a.h.window(0, 0, 1, 0); a.d.data(0xF8); a.d.data(0x00); a.d.data(0x07); a.d.data(0xE0);
      b.h.window(0, 0, 1, 0); [0xFC, 0, 0, 0, 0xFC, 0].forEach(function (x) { b.d.data(x); });
      return a.d.vram[0] === b.d.vram[0] && a.d.vram[1] === b.d.vram[1];
    });
    T('12-bit (COLMOD 0x63) packs two pixels in 3 bytes', function () {
      var s = readyDev(); s.h.cmd(0x3A, [0x63]); s.h.window(0, 0, 1, 0); [0xF0, 0x00, 0x0F].forEach(function (x) { s.d.data(x); });
      return ((s.d.vram[0] >> 12) & 63) === 63 && (s.d.vram[0] & 4095) === 0 && (s.d.vram[1] & 63) === 63 && ((s.d.vram[1] >> 12) & 63) === 0;
    });
    T('fast stream path is identical to the byte-wise path', function () {
      var a = readyDev(), b = readyDev(), seed = 7, arr = new Uint16Array(64), i;
      for (i = 0; i < 64; i++) { seed = (seed * 1103515245 + 12345) & 0x7fffffff; arr[i] = seed & 0xFFFF; }
      a.h.window(3, 4, 10, 11); for (i = 0; i < 64; i++) { a.d.data(arr[i] >> 8); a.d.data(arr[i] & 255); }
      b.h.window(3, 4, 10, 11); b.d.streamRows565(arr, 0, 64);
      for (i = 0; i < W * H; i++) if (a.d.vram[i] !== b.d.vram[i]) return false;
      return a.d.stats.dataBytes - 0 === b.d.stats.dataBytes;
    });
    T('MADCTL: all 8 orientations round-trip logical (c,r) in the upright view', function () {
      var ms = [0, 0x40, 0x80, 0xC0, 0x20, 0x60, 0xA0, 0xE0];
      for (var k = 0; k < ms.length; k++) {
        var s = readyDev(); s.h.cmd(0x36, [ms[k]]); var d = s.d.dims('logical'), c2 = d.w - 1, r2 = d.h - 1;
        s.h.window(5, 9, 5, 9); s.d.data(0xF8); s.d.data(0x00); s.h.window(c2, r2, c2, r2); s.d.data(0x07); s.d.data(0xE0);
        var out = new Uint8ClampedArray(d.w * d.h * 4); s.d.render(out, { ips: false });
        var p1 = pxRGBA(out, d.w, 5, 9), p2 = pxRGBA(out, d.w, c2, r2);
        if (!(p1[0] > 240 && p1[1] < 10 && p2[1] > 240 && p2[0] < 10)) return false;
      }
      return true;
    });
    T('MADCTL 0xC0 (MX|MY): logical origin appears at the opposite physical corner', function () {
      var s = readyDev(); s.h.cmd(0x36, [0xC0]); s.h.window(0, 0, 0, 0); s.d.data(0xF8); s.d.data(0x00);
      return s.d.vram[(H - 1) * W + (W - 1)] === conv565(0xF800);
    });
    T('MADCTL BGR bit swaps red and blue', function () {
      var s = readyDev(); s.h.cmd(0x36, [0x08]); s.h.window(0, 0, 0, 0); s.d.data(0xF8); s.d.data(0x00);
      var out = new Uint8ClampedArray(W * H * 4); s.d.render(out, { ips: false }); var p = pxRGBA(out, W, 0, 0); return p[2] > 240 && p[0] < 10;
    });
    T('IPS profile: without INVON colours are inverted; with INVON they are correct', function () {
      var s = readyDev(); s.h.window(0, 0, 0, 0); s.d.data(0xFF); s.d.data(0xFF);
      var out = new Uint8ClampedArray(W * H * 4); s.d.render(out, { ips: true }); var a = pxRGBA(out, W, 0, 0);
      s.h.cmd(0x21); s.d.render(out, { ips: true }); var b = pxRGBA(out, W, 0, 0); return a[0] < 5 && b[0] > 250;
    });
    T('gamma curves GC0..GC3 are monotonic and distinct', function () {
      var vals = [];
      for (var g = 0; g < 4; g++) { var s = readyDev(); s.h.cmd(0x26, [[1, 2, 4, 8][g]]); s.h.window(0, 0, 0, 0); s.d.data(0x84); s.d.data(0x10); var o = new Uint8ClampedArray(W * H * 4); s.d.render(o, { ips: false }); vals.push(o[0]); }
      return vals[0] < vals[1] && vals[1] < vals[3] && vals[2] < vals[0];
    });
    T('writes outside the address space are clipped, not wrapped', function () {
      var s = readyDev(); s.h.cmd(0x2A, [0, 230, 1, 44]); s.h.cmd(0x2B, [0, 0, 0, 0]); s.d.cmd(0x2C); for (var i = 0; i < 40; i++) { s.d.data(0xFF); s.d.data(0xFF); }
      return s.d.stats.clipped > 0 && s.d.vram[0] === 0;
    });
    T('unknown command is counted and its data ignored', function () { var s = readyDev(); s.d.cmd(0xEE); s.d.data(1); return s.d.stats.unknown === 1; });
    T('SPI timing: one 240x320 RGB565 frame at 40 MHz = 30.7 ms', function () { var t = busMs(240 * 320 * 2, 0, 40); return Math.abs(t - 30.72) < 0.01; });
    var env = mockEnv(), M = buildModel(env);
    T('model: CD4047 frequency = 1/(4.4*R1*C1) from the schematic values', function () { return M.ok && Math.abs(M.f - 1 / (4.4 * 10000 * 100e-6)) < 1e-9 && M.ch[0].shape.kind === 'sq'; });
    T('model: CH2 follows 74HC04 inversion and the R3/C2 low-pass', function () { var s = M.ch[1].shape; return s.kind === 'sq' && s.inv === true && Math.abs(s.tau - 1000 * 47e-6) < 1e-12; });
    T('model: waveform time-average equals the solver DC voltage (<0.5%)', function () {
      for (var c = 0; c < 2; c++) { var sum = 0, N = 4000, T0 = M.T * 3; for (var i = 0; i < N; i++) sum += wave(M.ch[c], (i + 0.5) / N * T0); if (Math.abs(sum / N - M.ch[c].mean) / M.ch[c].mean > 0.005) return false; }
      return true;
    });
    T('model: closed-form RC low-pass matches numeric integration (<1%)', function () {
      var ch = { shape: { kind: 'sq', f: 1, duty: 0.5, inv: false, tau: 0.2 }, mean: 1, norm: 0.5 }, v = 0, dt = 1e-4, err = 0;
      for (var t = 0; t < 30; t += dt) { v += dt * ((((t % 1) < 0.5) ? 1 : 0) - v) / 0.2; if (t > 29 && Math.abs(2 * v - wave(ch, t)) > err) err = Math.abs(2 * v - wave(ch, t)); }
      return err < 0.02;
    });
    T('power: 9 V supply is flagged as over-voltage for a 3.3 V module', function () { return M.overV && M.warnings.some(function (w) { return w.k === 'overvoltage'; }); });
    T('power: unwired GND pin leaves the module unpowered', function () { var m = buildModel(mockEnv({ noGnd: true })); return m.ok && !m.powered && m.reason === 'nognd'; });
    T('station: boots through RESET/SWRESET/SLPOUT/COLMOD/DISPON and draws the monitor UI', function () {
      var st2 = new Station(); st2.env = mockEnv(); var n = 0;
      for (var ms = 0; ms < 1500; ms += 16) st2.tick(ms);
      if (st2.state !== 'ready' || !st2.dev.visible()) return false;
      var d = st2.dev.dims('logical'), o = new Uint8ClampedArray(d.w * d.h * 4); st2.renderTo(o);
      for (var i = 0; i < d.w * d.h; i++) if (o[i * 4] + o[i * 4 + 1] + o[i * 4 + 2] > 60) n++;
      var names = st2.dev.log.map(function (e) { return e.name; }).join(',');
      return n > 3000 && /SWRESET/.test(names) && /SLPOUT/.test(names) && /COLMOD/.test(names) && /DISPON/.test(names);
    });
    T('station: boot script never hits the BUSY window and leaves RGB565 mode active', function () {
      var st2 = new Station(); st2.env = mockEnv(); for (var ms = 0; ms < 1500; ms += 16) st2.tick(ms);
      return st2.dev.stats.ignored === 0 && (st2.dev.colmod & 7) === 5 && st2.dev.inv === true;
    });
    T('station: boot also works with a coarse 50 ms tick (commands keep their spacing)', function () {
      var st2 = new Station(); st2.env = mockEnv(); for (var ms = 0; ms < 2000; ms += 50) st2.tick(ms);
      return st2.state === 'ready' && st2.dev.stats.ignored === 0;
    });
    T('station: losing GND powers the controller down (screen black, state reset)', function () {
      var st2 = new Station(), e = mockEnv(); st2.env = e; for (var ms = 0; ms < 1500; ms += 16) st2.tick(ms);
      st2.env = mockEnv({ noGnd: true }); st2.tick(1600); var d = st2.dev.dims('logical'), o = new Uint8ClampedArray(d.w * d.h * 4); st2.renderTo(o);
      var lit = 0; for (var i = 0; i < d.w * d.h; i++) if (o[i * 4] > 0) lit++; return st2.state === 'off' && lit === 0;
    });
    T('station: strict mode damages the module at 9 V and keeps it dark', function () {
      var st2 = new Station(); st2.env = mockEnv(); st2.cfg.strict = true; for (var ms = 0; ms < 1500; ms += 16) st2.tick(ms);
      return st2.damaged && st2.state === 'off';
    });
    T('station: frame traffic is bounded by the dirty rectangles (< 1 full frame)', function () {
      var st2 = new Station(); st2.env = mockEnv(); for (var ms = 0; ms < 1500; ms += 16) st2.tick(ms);
      return st2.frameBytes > 20000 && st2.frameBytes < 240 * 320 * 2;
    });
    return R;
  };

  if (typeof document === 'undefined') return;

  /* =====================================================================================
     6) UI: bench panel, schematic thumbnail, button
     ===================================================================================== */
  var tr = function (a, b) { return (typeof window.AR !== 'undefined' && window.AR) ? a : b; };
  var st = new Station(), panel = null, cvs = null, g2 = null, img = null, thumb = document.createElement('canvas'), tg = thumb.getContext('2d'), timer = null, openNow = false, lastThumbDraw = 0;
  api.station = st;
  function ensureThumb() { var d = st.dev.dims(st.cfg.view); if (thumb.width !== d.w || thumb.height !== d.h) { thumb.width = d.w; thumb.height = d.h; img = null; } if (!img) img = tg.createImageData(thumb.width, thumb.height); }
  function paint() {
    ensureThumb(); st.renderTo(img.data); tg.putImageData(img, 0, 0);
    if (openNow && cvs) { if (cvs.width !== thumb.width || cvs.height !== thumb.height) { cvs.width = thumb.width; cvs.height = thumb.height; g2 = cvs.getContext('2d'); } g2.drawImage(thumb, 0, 0); }
  }
  function info() {
    var m = st.model, s = st.dev.stats, o = [];
    if (!m.present) return tr('لا توجد شاشة ST7789 في المخطط.', 'No ST7789 in the schematic.');
    o.push('DSP: ' + (m.id || '-') + '  state=' + st.state + (st.damaged ? ' (DAMAGED)' : ''));
    if (m.ok) {
      o.push('VCC=' + m.vcc.toFixed(2) + ' V  GND=' + (m.gndOk ? 'OK' : 'OPEN') + '  BL=' + Math.round(st.backlight() * 100) + '%  ' + (m.enabled ? 'ON' : 'OFF'));
      m.ch.forEach(function (c) { o.push(c.label + ' [' + c.key + '] mean=' + c.mean.toFixed(3) + 'V pk=' + c.peak.toFixed(2) + 'V  ' + (c.shape.src || 'DC')); });
      if (m.f) o.push('f=' + fmtF(m.f) + '  T=' + fmtT(m.T) + '  window=' + fmtT(st.Twin || 0) + '  rate=x' + (st.rate || 0).toExponential(1));
    } else o.push(tr('حالة المحلل: ', 'Solver: ') + m.reason);
    var r = st.dev.regs(); o.push('SLP=' + (r.sleep ? 1 : 0) + ' DISP=' + (r.displayOn ? 1 : 0) + ' INV=' + (r.inversion ? 1 : 0) + ' MADCTL=' + r.madctl + ' COLMOD=' + r.colmod + ' WIN c' + r.window.c + ' r' + r.window.r);
    o.push('cmds=' + s.cmds + ' data=' + s.dataBytes + 'B px=' + s.pixels + ' ignored=' + s.ignored + ' clipped=' + s.clipped);
    o.push('frame=' + (st.frameBytes / 1024).toFixed(1) + 'KB  bus=' + st.frameMs.toFixed(1) + 'ms @' + st.cfg.spiMHz + 'MHz  fps=' + st.fps.toFixed(0));
    m.warnings.forEach(function (w) { o.push('! ' + (tr(w.ar, w.en))); });
    return o.join('\n');
  }
  function logText() { return st.dev.log.slice(-28).map(function (e) { return (e.t.toFixed(0) + 'ms').padStart(8) + ' ' + (e.c >= 0 ? '0x' + hx(e.c) : '----') + ' ' + e.name + (e.p.length ? ' [' + e.p.map(hx).join(' ') + (e.n > e.p.length ? ' ..' + e.n + 'B' : '') + ']' : (e.n ? ' ' + e.n + 'B' : '')); }).join('\n'); }
  function ui() { if (!panel || !openNow) return; panel.querySelector('#px98-info').textContent = info(); panel.querySelector('#px98-log').textContent = logText(); panel.querySelector('#px98-ov').style.display = (st.state === 'ready' || st.state === 'boot') ? 'none' : 'flex'; var ov = st.damaged ? tr('الوحدة تضررت: جهد زائد', 'MODULE DAMAGED: OVERVOLTAGE') : !st.model.present ? tr('لا توجد شاشة ST7789', 'NO ST7789 IN SCHEMATIC') : tr('بلا طاقة: ', 'UNPOWERED: ') + (st.model.reason || '-'); panel.querySelector('#px98-ov').textContent = ov; }
  function loop() {
    var now = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    var prevFrames = st.frames; st.tick(now);
    var interval = openNow ? 33 : 250;
    if (st.frames !== prevFrames || now - lastThumbDraw > interval * 2) {
      paint(); ui(); lastThumbDraw = now;
      if (st.model.present && typeof scheduleDraw === 'function' && now - (loop._lastDraw || 0) > interval) { loop._lastDraw = now; try { scheduleDraw(); } catch (e) {} }
    }
    timer = setTimeout(loop, interval);
  }
  function download(name, mime, data) { var a = document.createElement('a'), u = data instanceof Blob ? URL.createObjectURL(data) : data; a.href = u; a.download = name; a.click(); if (data instanceof Blob) setTimeout(function () { URL.revokeObjectURL(u); }, 1000); }
  function make() {
    if (panel) return panel;
    panel = document.createElement('section'); panel.id = 'px98-panel';
    var opt = function (arr, cur) { return arr.map(function (a) { return '<option value="' + a[0] + '"' + (String(a[0]) === String(cur) ? ' selected' : '') + '>' + a[1] + '</option>'; }).join(''); };
    panel.innerHTML = '<header><b>▮ ' + tr('محرك محاكاة شاشة TFT ‏ST7789', 'ST7789 TFT Simulation Engine') + ' V98</b><button data-close>✕</button></header>' +
      '<div class="px98-screen"><canvas id="px98-cv" width="240" height="320"></canvas><div id="px98-ov"></div></div>' +
      '<div class="px98-grid">' +
      '<button data-run>⏸</button><button data-pat>' + tr('نمط اختبار', 'Test pattern') + '</button><button data-boot>' + tr('إعادة تشغيل', 'Power cycle') + '</button>' +
      '<label>' + tr('سرعة المحاكاة', 'Sim speed') + '<select data-speed>' + opt([[0, 'Auto'], [1, 'x1'], [10, 'x10'], [100, 'x100'], [1000, 'x1000']], 0) + '</select></label>' +
      '<label>' + tr('التدوير (MADCTL)', 'Rotation (MADCTL)') + '<select data-rot>' + opt([[0, '0°'], [1, '90°'], [2, '180°'], [3, '270°']], 0) + '</select></label>' +
      '<label>' + tr('العرض', 'View') + '<select data-view>' + opt([['logical', tr('معتدل (منطقي)', 'Upright (logical)')], ['physical', tr('اللوحة الفيزيائية', 'Physical panel')]], 'logical') + '</select></label>' +
      '<label>SPI<select data-spi>' + opt([[10, '10 MHz'], [20, '20 MHz'], [40, '40 MHz'], [62.5, '62.5 MHz']], 40) + '</select></label>' +
      '<label>' + tr('الإضاءة الخلفية', 'Backlight') + '<input type="range" data-bl min="0" max="100" value="100"></label>' +
      '<label class="chk"><input type="checkbox" data-invon checked> ' + tr('إرسال INVON في التهيئة', 'Send INVON at init') + '</label>' +
      '<label class="chk"><input type="checkbox" data-ips checked> ' + tr('لوحة IPS (تحتاج INVON)', 'IPS panel (needs INVON)') + '</label>' +
      '<label class="chk"><input type="checkbox" data-strict> ' + tr('فرض حدود الجهد (تلف عند >3.6V)', 'Enforce ratings (damage above 3.6V)') + '</label>' +
      '<button data-png>PNG</button><button data-json>JSON</button><button data-self>' + tr('اختبار ذاتي', 'Self-test') + '</button></div>' +
      '<pre id="px98-info"></pre><details><summary>' + tr('سجل أوامر ST7789', 'ST7789 command log') + '</summary><pre id="px98-log"></pre></details><pre id="px98-self" hidden></pre>' +
      '<p class="px98-foot">' + tr('النموذج الفيزيائي للإشارة مستنتج من قيم R/C في المخطط (4.4RC لـ CD4047، مرشح RC بعد المضخم)؛ متوسط كل موجة = جهد DC من المحلل. شاشة ST7789 في المخطط ثلاثية الأطراف بلا ناقل SPI، فيُشغَّل متحكمها بحركة أوامر حقيقية من برنامج مراقبة افتراضي.', 'Signal shapes are derived from the schematic R/C values (CD4047 4.4RC, RC filter after the op-amp); each waveform averages to the solver DC voltage. The schematic part has 3 pins and no SPI bus, so its controller is driven by real command traffic from a virtual monitor firmware.') + '</p>';
    document.body.appendChild(panel);
    cvs = panel.querySelector('#px98-cv'); g2 = cvs.getContext('2d');
    var q = function (s) { return panel.querySelector(s); };
    q('[data-close]').onclick = close;
    q('[data-run]').onclick = function () { st.cfg.run = !st.cfg.run; this.textContent = st.cfg.run ? '⏸' : '▶'; };
    q('[data-pat]').onclick = function () { st.cfg.pattern = (st.cfg.pattern + 1) % 5; this.textContent = tr('نمط اختبار', 'Test pattern') + (st.cfg.pattern ? ' ' + st.cfg.pattern + '/4' : ''); st.nextFrame = 0; };
    q('[data-boot]').onclick = function () { st.reboot(); st.lastMs = null; };
    q('[data-speed]').onchange = function () { st.cfg.speed = Number(this.value); };
    q('[data-rot]').onchange = function () { st.cfg.rot = Number(this.value); };
    q('[data-view]').onchange = function () { st.cfg.view = this.value; };
    q('[data-spi]').onchange = function () { st.cfg.spiMHz = Number(this.value); };
    q('[data-bl]').oninput = function () { st.cfg.backlight = Number(this.value) / 100; };
    q('[data-invon]').onchange = function () { st.cfg.sendInvon = this.checked; st.reboot(); };
    q('[data-ips]').onchange = function () { st.cfg.ips = this.checked; };
    q('[data-strict]').onchange = function () { st.cfg.strict = this.checked; st.damaged = false; };
    q('[data-png]').onclick = function () { download('tft-frame-v98.png', 'image/png', thumb.toDataURL('image/png')); };
    q('[data-json]').onclick = function () { download('tft-state-v98.json', 'application/json', new Blob([JSON.stringify({ version: 98, regs: st.dev.regs(), model: { id: st.model.id, vcc: st.model.vcc, f: st.model.f, channels: (st.model.ch || []).map(function (c) { return { label: c.label, key: c.key, mean: c.mean, peak: c.peak, shape: c.shape }; }), warnings: st.model.warnings }, cfg: st.cfg, log: st.dev.log.slice(-60) }, null, 2)], { type: 'application/json' })); };
    q('[data-self]').onclick = function () { var r = api.selfTest(), el = q('#px98-self'); el.hidden = false; el.textContent = r.map(function (x) { return (x.ok ? 'PASS ' : 'FAIL ') + x.name; }).join('\n') + '\n' + r.filter(function (x) { return x.ok; }).length + '/' + r.length; };
    return panel;
  }
  function open() { make(); panel.style.display = 'flex'; openNow = true; st.nextFrame = 0; paint(); ui(); }
  function close() { if (panel) panel.style.display = 'none'; openNow = false; }
  var style = document.createElement('style');
  style.textContent = '#px98-open{min-height:40px;padding:7px 11px;border:1px solid #0f766e;border-radius:9px;background:#134e4a;color:#ecfdf5;font-weight:800}' +
    '#px98-panel{margin:0;border:0;border-radius:0;display:none;position:fixed;inset:0;z-index:2147482993;background:#020617f7;color:#e2e8f0;overflow:auto;padding:10px;box-sizing:border-box;flex-direction:column;font:13px system-ui;gap:8px}' +
    '#px98-panel header{display:flex;justify-content:space-between;align-items:center;gap:8px}#px98-panel header button{min-height:40px;min-width:40px;border-radius:10px;border:1px solid #334155;background:#1e293b;color:#fff}' +
    '#px98-panel>*{flex:none;box-sizing:border-box;max-width:100%}.px98-screen{position:relative;align-self:center;width:fit-content;background:#000;padding:8px;border-radius:14px;border:2px solid #334155;box-shadow:0 0 28px #22d3ee33}#px98-panel #px98-cv{display:block;position:static!important;inset:auto!important;width:min(78vw,300px)!important;height:auto!important;max-height:none!important;margin:0!important;border:0!important;border-radius:0!important;image-rendering:pixelated;background:#000;touch-action:auto!important}' +
    '#px98-ov{position:absolute;inset:8px;display:none;align-items:center;justify-content:center;text-align:center;color:#f87171;font-weight:800;padding:12px;background:#000000b0}' +
    '.px98-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.px98-grid button,.px98-grid select{min-height:42px;border-radius:9px;border:1px solid #334155;background:#1e293b;color:#fff;font-size:13px;padding:0 8px}' +
    '.px98-grid label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:#93c5fd}.px98-grid label.chk{flex-direction:row;align-items:center;grid-column:1/-1;color:#e2e8f0}' +
    '#px98-panel pre{margin:0;padding:8px;border-radius:8px;background:#0b1220;color:#a7f3d0;font:11px/1.45 ui-monospace,monospace;white-space:pre-wrap;word-break:break-all}.px98-foot{font-size:11px;color:#7f93b0;margin:0}';
  document.head.appendChild(style);
  var btn = document.createElement('button'); btn.id = 'px98-open'; btn.type = 'button'; btn.textContent = '▮ ' + tr('محاكي شاشة TFT', 'TFT Engine'); btn.onclick = open;
  (function install() { var bar = document.getElementById('paletteBar'); if (!bar) { setTimeout(install, 350); return; } if (!document.getElementById('px98-open')) bar.appendChild(btn); })();
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && openNow) close(); });

  /* live thumbnail inside the schematic part */
  (function hookDraw() {
    if (typeof window.drawComp !== 'function' || window.drawComp.__px98) { if (typeof window.drawComp !== 'function') setTimeout(hookDraw, 400); return; }
    var orig = window.drawComp;
    var wrapped = function (c) {
      orig.apply(this, arguments);
      try {
        if (!c || c.type !== 'st7789' || !st.model || st.model.id !== c.id || !thumb.width) return;
        var ctx2 = (typeof ctx !== 'undefined') ? ctx : null; if (!ctx2) return;
        var bw = 40, bh = 30, s = Math.min((bw - 4) / thumb.width, (bh - 4) / thumb.height), dw = thumb.width * s, dh = thumb.height * s;
        ctx2.save(); ctx2.translate(c.x, c.y); if (c.rot) ctx2.rotate(Math.PI / 2);
        ctx2.fillStyle = '#020617'; ctx2.fillRect(-bw / 2, -bh / 2, bw, bh);
        ctx2.imageSmoothingEnabled = true; ctx2.drawImage(thumb, -dw / 2, -dh / 2, dw, dh);
        ctx2.strokeStyle = st.state === 'ready' ? '#22d3ee' : '#475569'; ctx2.lineWidth = 1; ctx2.strokeRect(-bw / 2, -bh / 2, bw, bh);
        ctx2.restore();
      } catch (e) {}
    };
    wrapped.__px98 = true; window.drawComp = wrapped;
  })();
  loop();
})();

'''


def apply_tft(text):
    """Append the TFT engine before the LAST </script> (after the tool hub, same as the old separate step)."""
    if MARK_TFT in text:
        return text, False
    missing = [x for x in TFT_REQUIRED if x not in text]
    if missing:
        die("TFT engine: anchors missing, file NOT written: " + ", ".join(missing))
    pos = text.rfind("</script>")
    out = text[:pos] + TFT_ENGINE_JS + "\n" + text[pos:]
    if MARK_TFT not in out:
        die("TFT engine: internal error, mark not present after patching")
    return out, True


TFT_STATION_JS_V1 = r'''
/*PROTEUS_TFT_STATION_V98*/
(function () {
  'use strict';
  if (window.zvLoadSignalStation) return;
  var ID = 'zv_signal_station';
  var tr = function (a, b) { return (typeof window.AR !== 'undefined' && window.AR) ? a : b; };

  /* Zevorix Signal Station: oscillator -> logic shaping -> analog conditioning -> driver + TFT monitor. */
  function build() {
    var W = Math.max(320, (typeof cssW !== 'undefined' && cssW) || 360), H = Math.max(520, (typeof cssH !== 'undefined' && cssH) || 720);
    var xL = Math.max(66, W * 0.24), xR = Math.min(W - 112, W * 0.70);
    var top = Math.max(62, H * 0.10), gap = Math.max(58, Math.min(78, (H - top - 72) / 7));
    var y = function (i) { return Math.round((top + i * gap) / 5) * 5; };
    return {
      comps: [
        { id: 'B1', type: 'battery', val: 9, x: xL, y: y(0) }, { id: 'U1', type: 'cd4047', val: 'CD4047', x: xR, y: y(0) },
        { id: 'R1', type: 'resistor', val: 10000, x: xL, y: y(1) }, { id: 'C1', type: 'capacitor', val: 100, x: xR, y: y(1) },
        { id: 'U2', type: 'ic_74hc04', val: 'IDLE', x: xL, y: y(2) }, { id: 'R2', type: 'resistor', val: 470, x: xR, y: y(2) },
        { id: 'D1', type: 'led', val: 'green', x: xL, y: y(3) }, { id: 'U3', type: 'lf353', val: 10, x: xR, y: y(3) },
        { id: 'R3', type: 'resistor', val: 1000, x: xL, y: y(4) }, { id: 'C2', type: 'capacitor', val: 47, x: xR, y: y(4) },
        { id: 'U4', type: 'lf347', val: 10, x: xL, y: y(5) }, { id: 'Q1', type: 'transistor', val: 'NPN', x: xR, y: y(5) },
        { id: 'S1', type: 'switch', closed: true, x: xL, y: y(6) }, { id: 'DSP1', type: 'st7789', val: 'ON', x: xR, y: y(6) },
        { id: 'SP1', type: 'speaker', val: 8, x: xL, y: y(7) }
      ],
      wires: [
        ['B1.a', 'U1.a'], ['B1.b', 'U1.b'], ['U1.c', 'R1.a'], ['R1.b', 'C1.a'], ['C1.b', 'B1.b'],
        ['U1.c', 'U2.a'], ['U2.b', 'R2.a'], ['R2.b', 'D1.a'], ['D1.b', 'B1.b'],
        ['U2.c', 'U3.a'], ['U3.c', 'R3.a'], ['R3.b', 'C2.a'], ['C2.b', 'B1.b'],
        ['U3.c', 'U4.a'], ['U4.c', 'Q1.c'], ['Q1.a', 'SP1.a'], ['SP1.b', 'B1.b'],
        ['S1.a', 'B1.a'], ['S1.b', 'Q1.b'],
        ['DSP1.a', 'U4.c'], ['DSP1.b', 'B1.b'], ['DSP1.c', 'U1.c']
      ]
    };
  }

  function load() {
    try {
      var g = document.getElementById('gallery'); if (g) g.style.display = 'none';
      loadState(build(), false);
      scope.visible = false; meter.visible = false;
      try { __hist.past.length = 0; __hist.future.length = 0; updateUndoBtns(); } catch (e1) {}
      recompute();
      var msg = tr('تم تحميل محطة إشارات Zevorix: CD4047 ← 74HC04 ← LF353/LF347 ← شاشة TFT ST7789 (DSP1). افتح «محاكي شاشة TFT» لعرضها.',
        'Zevorix Signal Station loaded: CD4047 > 74HC04 > LF353/LF347 > ST7789 TFT (DSP1). Open "TFT Engine" to view it.');
      if (typeof setStatus === 'function') setStatus('ok', msg);
      if (typeof window.pxToast === 'function') window.pxToast(msg);
      return true;
    } catch (e) {
      if (typeof setStatus === 'function') setStatus('bad', 'Signal Station: ' + (e && e.message || e));
      return false;
    }
  }
  window.zvLoadSignalStation = load;

  /* 1) Examples library entry (first item) */
  function ensureGallery() {
    try {
      if (typeof GALLERY === 'undefined' || !GALLERY || !GALLERY.unshift) return false;
      if (GALLERY.some(function (g) { return g && g.id === ID; })) return true;
      GALLERY.unshift({
        id: ID, ar: '⭐ محطة إشارات Zevorix (CD4047 + شاشة TFT ST7789)', en: '⭐ Zevorix Signal Station (CD4047 + ST7789 TFT)',
        get data() { return build(); }
      });
      return true;
    } catch (e) { return false; }
  }
  ensureGallery();
  var tries = 0, iv = setInterval(function () { ensureGallery(); if (++tries > 20) clearInterval(iv); }, 1000);
  document.addEventListener('click', function (e) {
    var t = e.target && e.target.closest ? e.target : null; if (!t) return;
    if (t.closest('#btnGallery')) { ensureGallery(); return; }
    var b = t.closest('#galleryList button');
    if (b && /Zevorix/.test(b.textContent || '') && /(Station|محطة)/.test(b.textContent || '')) { e.preventDefault(); e.stopImmediatePropagation(); load(); }
  }, true);

  /* 2) Toolbar button next to the TFT engine button */
  var st = document.createElement('style');
  st.textContent = '#zv-station-open{min-height:40px;padding:7px 11px;border:1px solid #b45309;border-radius:9px;background:#78350f;color:#fffbeb;font-weight:800}';
  document.head.appendChild(st);
  (function install() {
    var bar = document.getElementById('paletteBar'); if (!bar) { setTimeout(install, 350); return; }
    if (document.getElementById('zv-station-open')) return;
    var b = document.createElement('button'); b.id = 'zv-station-open'; b.type = 'button';
    b.textContent = '⭐ ' + tr('محطة إشارات Zevorix', 'Signal Station');
    b.onclick = load;
    var after = document.getElementById('px98-open');
    if (after && after.parentNode === bar && after.nextSibling) bar.insertBefore(b, after.nextSibling); else bar.appendChild(b);
  })();

  /* 3) Button inside the TFT engine panel */
  document.addEventListener('click', function (e) {
    if (!(e.target && e.target.closest && e.target.closest('#px98-open'))) return;
    setTimeout(function () {
      var grid = document.querySelector('#px98-panel .px98-grid');
      if (!grid || grid.querySelector('[data-station]')) return;
      var b = document.createElement('button'); b.setAttribute('data-station', ''); b.type = 'button'; b.style.gridColumn = '1/-1';
      b.textContent = '⭐ ' + tr('تحميل مخطط محطة إشارات Zevorix (يحوي DSP1)', 'Load Zevorix Signal Station schematic (contains DSP1)');
      b.onclick = function () { var p = document.getElementById('px98-panel'); if (p) p.style.display = 'none'; load(); };
      grid.insertBefore(b, grid.firstChild);
    }, 0);
  }, false);
})();
'''

TFT_STATION_JS = r'''
/*PROTEUS_TFT_STATION_V99*/
(function () {
  'use strict';
  if (window.zvLoadSignalStation) return;
  var tr = function (a, b) { return (typeof window.AR !== 'undefined' && window.AR) ? a : b; };

  /* Real component values (the stock lists stop at 10 uF / 10 kOhm and snap everything else). */
  (function extendValues() {
    try {
      function add(type, list) {
        var d = TYPES[type]; if (!d || !d.vals) return;
        list.forEach(function (v) { if (d.vals.indexOf(v) < 0) d.vals.push(v); });
        d.vals.sort(function (x, y) { return x - y; });
      }
      add('capacitor', [0.001, 0.01, 0.033, 0.047, 0.1, 1, 4.7]);
      add('resistor', [22, 33, 15000, 22000, 47000, 100000]);
      add('battery', [3.3]);
    } catch (e) {}
    try {
      if (typeof window.fmtC === 'function' && !window.fmtC.__zv99) {
        var o = window.fmtC; window.fmtC = function (v) { return v < 1 ? (Math.round(v * 10000) / 10) + 'nF' : o(v); }; window.fmtC.__zv99 = true;
      }
    } catch (e2) {}
  })();

  function geom() {
    var W = Math.max(320, (typeof cssW !== 'undefined' && cssW) || 360), H = Math.max(520, (typeof cssH !== 'undefined' && cssH) || 720);
    var xL = Math.max(66, W * 0.24), xR = Math.min(W - 112, W * 0.70);
    var top = Math.max(62, H * 0.10), gap = Math.max(58, Math.min(78, (H - top - 72) / 7));
    return { xL: xL, xR: xR, y: function (i) { return Math.round((top + i * gap) / 5) * 5; } };
  }

  /* v1 = the original concept board (behavioural parts, kept for reference). */
  function buildConcept() {
    var g = geom(), xL = g.xL, xR = g.xR, y = g.y;
    return {
      comps: [
        { id: 'B1', type: 'battery', val: 9, x: xL, y: y(0) }, { id: 'U1', type: 'cd4047', val: 'CD4047', x: xR, y: y(0) },
        { id: 'R1', type: 'resistor', val: 10000, x: xL, y: y(1) }, { id: 'C1', type: 'capacitor', val: 100, x: xR, y: y(1) },
        { id: 'U2', type: 'ic_74hc04', val: 'IDLE', x: xL, y: y(2) }, { id: 'R2', type: 'resistor', val: 470, x: xR, y: y(2) },
        { id: 'D1', type: 'led', val: 'green', x: xL, y: y(3) }, { id: 'U3', type: 'lf353', val: 10, x: xR, y: y(3) },
        { id: 'R3', type: 'resistor', val: 1000, x: xL, y: y(4) }, { id: 'C2', type: 'capacitor', val: 47, x: xR, y: y(4) },
        { id: 'U4', type: 'lf347', val: 10, x: xL, y: y(5) }, { id: 'Q1', type: 'transistor', val: 'NPN', x: xR, y: y(5) },
        { id: 'S1', type: 'switch', closed: true, x: xL, y: y(6) }, { id: 'DSP1', type: 'st7789', val: 'ON', x: xR, y: y(6) },
        { id: 'SP1', type: 'speaker', val: 8, x: xL, y: y(7) }
      ],
      wires: [
        ['B1.a', 'U1.a'], ['B1.b', 'U1.b'], ['U1.c', 'R1.a'], ['R1.b', 'C1.a'], ['C1.b', 'B1.b'],
        ['U1.c', 'U2.a'], ['U2.b', 'R2.a'], ['R2.b', 'D1.a'], ['D1.b', 'B1.b'],
        ['U2.c', 'U3.a'], ['U3.c', 'R3.a'], ['R3.b', 'C2.a'], ['C2.b', 'B1.b'],
        ['U3.c', 'U4.a'], ['U4.c', 'Q1.c'], ['Q1.a', 'SP1.a'], ['SP1.b', 'B1.b'],
        ['S1.a', 'B1.a'], ['S1.b', 'Q1.b'],
        ['DSP1.a', 'U4.c'], ['DSP1.b', 'B1.b'], ['DSP1.c', 'U1.c']
      ]
    };
  }

  /* v2 "Pro": single 3.3 V rail (what an ST7789 needs), ~1 kHz CD4047 tone, RC shaping, NPN speaker driver
     wired the right way round (emitter to ground, speaker on the collector), power LED, TFT monitor. */
  function buildPro() {
    var g = geom(), xL = g.xL, xR = g.xR, y = g.y;
    return {
      comps: [
        { id: 'B1', type: 'battery', val: 3.3, x: xL, y: y(0) },
        { id: 'S1', type: 'switch', closed: true, x: xL, y: y(1) },
        { id: 'U1', type: 'cd4047', val: 'CD4047', x: xR, y: y(0) },
        { id: 'R1', type: 'resistor', val: 22000, x: xR, y: y(1) },
        { id: 'C1', type: 'capacitor', val: 0.01, x: xR, y: y(2) },
        { id: 'R2', type: 'resistor', val: 330, x: xL, y: y(2) },
        { id: 'D1', type: 'led', val: 'green', x: xL, y: y(3) },
        { id: 'R3', type: 'resistor', val: 4700, x: xR, y: y(3) },
        { id: 'C2', type: 'capacitor', val: 0.047, x: xR, y: y(4) },
        { id: 'R4', type: 'resistor', val: 1000, x: xR, y: y(5) },
        { id: 'Q1', type: 'transistor', val: 'NPN', x: xL, y: y(6) },
        { id: 'R5', type: 'resistor', val: 47, x: xL, y: y(4) },
        { id: 'SP1', type: 'speaker', val: 8, x: xL, y: y(5) },
        { id: 'DSP1', type: 'st7789', val: 'ON', x: xR, y: y(6) }
      ],
      wires: [
        ['B1.a', 'S1.a'],
        ['S1.b', 'U1.a'], ['S1.b', 'R2.a'], ['S1.b', 'R5.a'],
        ['B1.b', 'U1.b'], ['B1.b', 'C1.b'], ['B1.b', 'C2.b'], ['B1.b', 'D1.b'], ['B1.b', 'Q1.b'], ['B1.b', 'DSP1.b'],
        ['R2.b', 'D1.a'],
        ['U1.c', 'R1.a'], ['R1.b', 'C1.a'],
        ['U1.c', 'R3.a'], ['R3.b', 'C2.a'],
        ['R3.b', 'R4.a'], ['R4.b', 'Q1.c'],
        ['R5.b', 'SP1.a'], ['SP1.b', 'Q1.a'],
        ['DSP1.a', 'R3.b'], ['DSP1.c', 'U1.c']
      ]
    };
  }

  function load(which) {
    try {
      var concept = which === 'concept';
      var g = document.getElementById('gallery'); if (g) g.style.display = 'none';
      loadState(concept ? buildConcept() : buildPro(), false);
      scope.visible = false; meter.visible = false;
      try { __hist.past.length = 0; __hist.future.length = 0; updateUndoBtns(); } catch (e1) {}
      recompute();
      var msg = concept
        ? tr('المخطط المفاهيمي الأصلي (أجزاء سلوكية، لا يُشغّل السماعة). للنسخة العاملة اختر «Zevorix Pro».',
             'Original concept board (behavioural parts, does not drive the speaker). Pick "Zevorix Pro" for the working version.')
        : tr('Zevorix Pro: تغذية 3.3V، نغمة ≈1kHz من CD4047، ترشيح RC، ترانزستور يقود السماعة، وشاشة TFT تعرض الساعة والإشارة. غيّر R1/C1 لترى التردد يتغير على الشاشة.',
             'Zevorix Pro: 3.3 V rail, ~1 kHz CD4047 tone, RC shaping, NPN speaker driver and a TFT showing clock and signal. Edit R1/C1 and watch the frequency change on the display.');
      if (typeof setStatus === 'function') setStatus('ok', msg);
      if (typeof window.pxToast === 'function') window.pxToast(msg);
      return true;
    } catch (e) {
      if (typeof setStatus === 'function') setStatus('bad', 'Signal Station: ' + (e && e.message || e));
      return false;
    }
  }
  window.zvLoadSignalStation = load;

  /* 1) Examples library entries (first two items) */
  function ensureGallery() {
    try {
      if (typeof GALLERY === 'undefined' || !GALLERY || !GALLERY.unshift) return false;
      if (GALLERY.some(function (g) { return g && g.id === 'zv_station_pro'; })) return true;
      GALLERY.unshift({ id: 'zv_station_concept', ar: 'محطة إشارات Zevorix — مخطط مفاهيمي (أجزاء سلوكية)', en: 'Zevorix Signal Station — concept board (behavioural parts)', get data() { return buildConcept(); } });
      GALLERY.unshift({ id: 'zv_station_pro', ar: '⭐ محطة إشارات Zevorix Pro (3.3V، تعمل: نغمة + سماعة + شاشة TFT)', en: '⭐ Zevorix Signal Station Pro (3.3 V, working: tone + speaker + TFT)', get data() { return buildPro(); } });
      return true;
    } catch (e) { return false; }
  }
  ensureGallery();
  var tries = 0, iv = setInterval(function () { ensureGallery(); if (++tries > 20) clearInterval(iv); }, 1000);
  document.addEventListener('click', function (e) {
    var t = e.target && e.target.closest ? e.target : null; if (!t) return;
    if (t.closest('#btnGallery')) { ensureGallery(); return; }
    var b = t.closest('#galleryList button'); if (!b) return;
    var tx = b.textContent || '';
    if (!/Zevorix/.test(tx) || !/(Station|محطة)/.test(tx)) return;
    e.preventDefault(); e.stopImmediatePropagation();
    load(/Pro/.test(tx) ? 'pro' : 'concept');
  }, true);

  /* 2) Toolbar button next to the TFT engine button */
  var st = document.createElement('style');
  st.textContent = '#zv-station-open{min-height:40px;padding:7px 11px;border:1px solid #b45309;border-radius:9px;background:#78350f;color:#fffbeb;font-weight:800}';
  document.head.appendChild(st);
  (function install() {
    var bar = document.getElementById('paletteBar'); if (!bar) { setTimeout(install, 350); return; }
    if (document.getElementById('zv-station-open')) return;
    var b = document.createElement('button'); b.id = 'zv-station-open'; b.type = 'button';
    b.textContent = '⭐ ' + tr('محطة إشارات Zevorix Pro', 'Signal Station Pro');
    b.onclick = function () { load('pro'); };
    var after = document.getElementById('px98-open');
    if (after && after.parentNode === bar && after.nextSibling) bar.insertBefore(b, after.nextSibling); else bar.appendChild(b);
  })();

  /* 3) Button inside the TFT engine panel */
  document.addEventListener('click', function (e) {
    if (!(e.target && e.target.closest && e.target.closest('#px98-open'))) return;
    setTimeout(function () {
      var grid = document.querySelector('#px98-panel .px98-grid');
      if (!grid || grid.querySelector('[data-station]')) return;
      var b = document.createElement('button'); b.setAttribute('data-station', ''); b.type = 'button'; b.style.gridColumn = '1/-1';
      b.textContent = '⭐ ' + tr('تحميل مخطط Zevorix Pro العامل (يحوي DSP1)', 'Load working Zevorix Pro schematic (contains DSP1)');
      b.onclick = function () { var p = document.getElementById('px98-panel'); if (p) p.style.display = 'none'; load('pro'); };
      grid.insertBefore(b, grid.firstChild);
    }, 0);
  }, false);
})();
'''

MARK_TFT_STATION = "/*PROTEUS_TFT_STATION_V99*/"


def apply_tft_station(text):
    """Signal Station loader (Pro + concept boards, examples-library entries, toolbar/panel buttons).
    Own mark, so files that already carry V98/V99 of the engine or the first loader get it/upgrade too."""
    if MARK_TFT_STATION in text:
        return text, False
    if MARK_TFT not in text:
        die("TFT station loader: TFT engine V98 is not present")
    if (TFT_STATION_JS_V1 + "\n") in text:           # first loader version -> replace in place
        return text.replace(TFT_STATION_JS_V1 + "\n", TFT_STATION_JS + "\n", 1), True
    pos = text.rfind("</script>")
    return text[:pos] + TFT_STATION_JS + "\n" + text[pos:], True


MARK_TFT_RC = "/*PX98_RC_LP*/"
TFT_RC_OLD = "      return { kind: 'dc' };\n    }\n    function chan(label, key) {"
TFT_RC_NEW = """      """ + MARK_TFT_RC + """
      /* passive RC low-pass hanging on a net that carries a square wave: R from the driven net, C from this net to GND */
      for (var ci = 0; ci < comps.length; ci++) {
        var cp2 = comps[ci]; if (cp2.type !== 'capacitor') continue;
        var cna = net(cp2.id + '.a'), cnb = net(cp2.id + '.b');
        if (!((cna === n && cnb === gnd) || (cnb === n && cna === gnd))) continue;
        for (var ri = 0; ri < comps.length; ri++) {
          var rr = comps[ri]; if (rr.type !== 'resistor') continue;
          var ra = net(rr.id + '.a'), rb = net(rr.id + '.b'), m2 = ra === n ? rb : (rb === n ? ra : undefined);
          if (m2 === undefined || m2 === n || m2 === gnd) continue;
          var s3 = shapeOf(m2, depth + 1); if (s3.kind !== 'sq') continue;
          var R3v = numVal(rr), C3v = numVal(cp2) * 1e-6; if (!(R3v > 0 && C3v > 0)) continue;
          var o3 = {}; for (var k3 in s3) o3[k3] = s3[k3];
          o3.tau = (o3.tau || 0) + R3v * C3v; o3.src = (s3.src || '') + ' > ' + rr.id + '+' + cp2.id + ' (RC LP)'; return o3;
        }
      }
      return { kind: 'dc' };
    }
    function chan(label, key) {"""


def apply_tft_rc(text):
    """V98.1: the signal model also recognises a plain R-C low-pass after a square-wave source (not only after an op-amp)."""
    if MARK_TFT_RC in text:
        return text, False
    if MARK_TFT not in text:
        die("TFT RC shaping: TFT engine V98 is not present")
    if text.count(TFT_RC_OLD) != 1:
        die("TFT RC shaping: engine anchor not found exactly once, file NOT written")
    return text.replace(TFT_RC_OLD, TFT_RC_NEW, 1), True


# ---------------------------------------------------------------------------
# V99 - built-in CI gate: runs the solver self-test (feature 35) in headless Chromium right after patching,
# so no build.yml change is needed.  PROTEUS_SELFTEST=0 disables it, =warn reports deviations without failing,
# =strict also fails when Playwright is missing.
# Without Playwright (or without a Chromium) it only prints a warning and the build continues.
# Page JavaScript errors are reported as warnings only (the app may expect the Android bridge); failed cases fail the run.
# ---------------------------------------------------------------------------
SELFTEST_RUN_JS = ("() => window.pxSelfTest ? window.pxSelfTest.run().map(r => ({name: r.name, status: r.status, note: r.note || '', "
                   "rows: r.rows.map(x => ({label: x.label, got: x.got, want: x.want, ok: x.ok}))})) : null")



# ---------------------------------------------------------------------------
# V100 - Engineering Validation Center
# Non-invasive dashboard for solver regression, PCB DRC, and subsystem readiness.
# It calls only public window APIs when present; no circuit data is modified.
# ---------------------------------------------------------------------------
MARK_VALIDATION_V100 = "/*PROTEUS_ENGINEERING_VALIDATION_CENTER_V100*/"
VALIDATION_V100_SCRIPT = r"""<script id="zvEngineeringValidationV100">
(function(){
 'use strict';
 if(window.__zvEngineeringValidationV100)return;
 window.__zvEngineeringValidationV100=true;
 var tr=function(a,b){return window.AR===false?b:a;};
 var css='position:fixed;right:14px;bottom:14px;z-index:2147483000;background:#172554;color:#fff;border:1px solid #60a5fa;border-radius:10px;padding:10px 14px;font:600 13px system-ui;box-shadow:0 5px 22px #0005;cursor:pointer';
 function el(tag,attrs,txt){var n=document.createElement(tag);Object.keys(attrs||{}).forEach(function(k){n.setAttribute(k,attrs[k]);});if(txt!==undefined)n.textContent=txt;return n;}
 function present(name,ok,detail){return{name:name,status:ok?'ready':'missing',detail:detail||''};}
 function inspect(){
  var rows=[];
  rows.push(present('Circuit solver',typeof window.simulate==='function','simulate()'));
  rows.push(present('Solver regression suite',!!(window.pxSelfTest&&typeof window.pxSelfTest.run==='function'),'pxSelfTest.run()'));
  rows.push(present('PCB design-rule checker',typeof window.pcbDrc==='function','pcbDrc()'));
  rows.push(present('Manual PCB routing',!!window.ZVPCBManualRouteV93,'ZVPCBManualRouteV93'));
  rows.push(present('Smart PCB rerouting',!!window.ZVPCBSmartRerouteV98,'ZVPCBSmartRerouteV98'));
  rows.push(present('TFT display engine',!!window.pxTft||!!window.PX98_TFT||!!window.px98||!!document.getElementById('px98-panel'),'ST7789 / TFT panel'));
  rows.push(present('Signal station',!!document.getElementById('px98-open')||!!document.getElementById('px98-panel'),'TFT signal station UI'));
  rows.push(present('Web export support',typeof Blob==='function'&&!!(window.URL&&URL.createObjectURL),'Blob + object URL'));
  return rows;
 }
 function runChecks(){
  var out={createdAt:new Date().toISOString(),version:'V101',checks:inspect(),solver:null,pcb:null};
  try{
   if(window.pxSelfTest&&typeof window.pxSelfTest.run==='function'){
    out.solver=window.pxSelfTest.run().map(function(r){return{name:r.name,status:r.status,note:r.note||'',rows:(r.rows||[]).map(function(x){return{label:x.label,got:x.got,want:x.want,ok:x.ok};})};});
   }else out.solver={status:'unavailable',note:'pxSelfTest.run() is not exposed'};
  }catch(e){out.solver={status:'error',note:String(e&&e.message||e)};}
  try{
   if(typeof PCB!=='undefined'&&!(PCB&&PCB.data)){
    out.pcb={status:'not_built',note:tr('أنشئ لوحة PCB أولاً ثم أعد الفحص','Create the PCB first, then run again')};
   }else if(typeof window.pcbDrc==='function'){
    var d=window.pcbDrc();
    out.pcb={status:'ran',badCount:d&&Array.isArray(d.bad)?d.bad.length:null,warningCount:d&&Array.isArray(d.warn)?d.warn.length:null};
   }else out.pcb={status:'unavailable'};
  }catch(e){out.pcb={status:'error',note:String(e&&e.message||e)};}
  return out;
 }
 function download(data){
  var blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});
  var url=URL.createObjectURL(blob),a=el('a',{href:url,download:'zevorix-v101-validation.json'});
  document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url);},1000);
 }
 function open(){
  var old=document.getElementById('zvValidationV100');if(old){old.remove();return;}
  var panel=el('section',{id:'zvValidationV100'});
  panel.style.cssText='position:fixed;inset:5% 4%;z-index:2147483001;background:#0f172a;color:#e2e8f0;border:1px solid #475569;border-radius:14px;padding:18px;overflow:auto;font:14px system-ui;box-shadow:0 15px 60px #0009';
  var head=el('div',{},tr('مركز التحقق الهندسي V101','Engineering Validation Center V101'));
  head.style.cssText='font-size:20px;font-weight:750;margin-bottom:8px';
  var desc=el('p',{},tr('فحص جاهزية الوحدات وتشغيل اختبارات المحاكي وقواعد PCB دون تغيير الدارة.','Check subsystem readiness and run solver/PCB checks without modifying the circuit.'));
  var list=el('div',{});list.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;margin:14px 0';
  inspect().forEach(function(r){var card=el('div',{});card.style.cssText='padding:10px;border:1px solid #334155;border-radius:9px;background:#1e293b';
   var title=el('b',{},r.name),status=el('div',{},(r.status==='ready'?'✓ ':'○ ')+r.status),detail=el('small',{},r.detail);
   status.style.color=r.status==='ready'?'#86efac':'#fbbf24';card.append(title,status,detail);list.appendChild(card);
  });
  var result=el('pre',{});result.style.cssText='white-space:pre-wrap;overflow:auto;max-height:38%;background:#020617;padding:12px;border-radius:8px;font-size:11px';
  var actions=el('div',{});actions.style.cssText='display:flex;gap:8px;flex-wrap:wrap;margin:12px 0';
  function btn(label,fn){var b=el('button',{type:'button'},label);b.style.cssText='padding:9px 12px;border:1px solid #64748b;border-radius:8px;background:#1d4ed8;color:white;font-weight:650';b.onclick=fn;actions.appendChild(b);}
  var last=null;
  btn(tr('تشغيل الفحوصات','Run validation'),function(){last=runChecks();result.textContent=JSON.stringify(last,null,2);});
  btn(tr('تصدير تقرير JSON','Export JSON report'),function(){if(!last)last=runChecks();download(last);});
  btn(tr('إغلاق','Close'),function(){panel.remove();});
  panel.append(head,desc,list,actions,result);document.body.appendChild(panel);
 }
 function install(){if(document.getElementById('zvValidationV100Button'))return;var b=el('button',{id:'zvValidationV100Button',type:'button'},'✓ V101 QA');b.style.cssText=css;b.addEventListener('click',open);document.body.appendChild(b);}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
 window.ZVEngineeringValidationV100={version:100,inspect:inspect,run:runChecks,open:open};
})();
</script>"""

def apply_validation_v100(text):
    if MARK_VALIDATION_V100 in text:
        return text, False
    if "</body>" not in text:
        die("V100 validation center: </body> anchor missing; file NOT written")
    return text.replace("</body>", VALIDATION_V100_SCRIPT + "\n" + MARK_VALIDATION_V100 + "\n</body>", 1), True



# ---------------------------------------------------------------------------
# V101 - Electronics Design Calculator Lab
# Standalone engineering calculators; no mutation of schematic or solver state.
# ---------------------------------------------------------------------------
MARK_CALCULATOR_V101 = "/*PROTEUS_ELECTRONICS_CALCULATOR_LAB_V101*/"
CALCULATOR_V101_SCRIPT = r"""<script id="zvElectronicsCalculatorV101">
(function(){
 'use strict';
 if(window.__zvElectronicsCalculatorV101)return;
 window.__zvElectronicsCalculatorV101=true;
 var cssButton='position:fixed;right:14px;bottom:58px;z-index:2147482999;background:#064e3b;color:#ecfdf5;border:1px solid #34d399;border-radius:10px;padding:10px 14px;font:650 13px system-ui;box-shadow:0 5px 22px #0005;cursor:pointer';
 function node(tag,attrs,text){var n=document.createElement(tag);Object.keys(attrs||{}).forEach(function(k){n.setAttribute(k,attrs[k]);});if(text!==undefined)n.textContent=text;return n;}
 var AR_TEXT={'Ohm law & power':'قانون أوم والقدرة','Resistor divider':'مجزّئ الجهد','RC filter':'مرشح RC','LED resistor sizing':'مقاومة الـ LED','Component tolerance':'تفاوت المكوّن',
  'Voltage (V)':'الجهد (V)','Current (A)':'التيار (A)','Input voltage (V)':'جهد الدخل (V)','Upper resistor (Ω)':'المقاومة العليا (Ω)','Lower resistor (Ω)':'المقاومة السفلى (Ω)','Resistance (Ω)':'المقاومة (Ω)','Capacitance (F)':'السعة (F)','Supply voltage (V)':'جهد التغذية (V)','LED forward voltage (V)':'جهد LED الأمامي (V)','LED current (mA)':'تيار LED (mA)','Nominal value':'القيمة الاسمية','Tolerance (%)':'التفاوت (%)',
  'Resistance':'المقاومة','Power':'القدرة','Output voltage':'جهد الخرج','R1 dissipation':'قدرة R1','R2 dissipation':'قدرة R2','Divider current':'تيار المجزّئ','Time constant τ':'ثابت الزمن τ','Cutoff frequency':'تردد القطع','Settling (≈5τ)':'زمن الاستقرار (≈5τ)','Minimum calculated resistance':'أقل مقاومة محسوبة','Resistor power':'قدرة المقاومة','Suggested next E12 value':'قيمة E12 المقترحة','Minimum value':'القيمة الدنيا','Maximum value':'القيمة القصوى',
  'Calculators are independent of the schematic. Confirm component ratings, tolerances and thermal margins before building hardware.':'الحاسبات مستقلة عن المخطط. تحقّق من مقننات المكوّنات وتفاوتها وهامش الحرارة قبل التنفيذ.',
  'Choose a standard resistor at or above the calculated value and verify LED current and resistor derating.':'اختر مقاومة قياسية تساوي القيمة المحسوبة أو أكبر، وتحقّق من تيار LED وقدرة المقاومة.',
  'Supply voltage must exceed LED forward voltage':'يجب أن يكون جهد التغذية أكبر من جهد LED','Tolerance must be less than 100 percent':'يجب أن يكون التفاوت أقل من 100%',
  'Input error: ':'خطأ في الإدخال: ','Calculate':'احسب','Export JSON':'تصدير JSON','Close':'إغلاق'};
 function tx(en){return window.AR===false?en:(AR_TEXT[en]||en);}
 function txErr(m){var g=/^(\w+) must be greater than zero$/.exec(m);return g&&window.AR!==false?'يجب أن تكون كل القيم أكبر من صفر':tx(m);}
 function fmt(v,u){if(!Number.isFinite(v))return '—';var a=Math.abs(v);var s=a>=1e6?(v/1e6).toPrecision(5)+' M':a>=1e3?(v/1e3).toPrecision(5)+' k':a>0&&a<1e-3?(v*1e6).toPrecision(5)+' µ':v.toPrecision(6);return s+(u||'');}
 function calc(kind,x){
  var r={kind:kind,inputs:x,results:[],warnings:[]},add=function(k,v,u){r.results.push({label:k,value:v,formatted:fmt(v,u)});};
  function pos(k){var v=Number(x[k]);if(!Number.isFinite(v)||v<=0)throw new Error(k+' must be greater than zero');return v;}
  if(kind==='ohm'){
   var v=pos('voltage'),i=pos('current');add('Resistance',v/i,' Ω');add('Power',v*i,' W');
  }else if(kind==='divider'){
   var vin=pos('vin'),rt=pos('r1'),rb=pos('r2'),vo=vin*rb/(rt+rb),p1=(vin-vo)*(vin-vo)/rt,p2=vo*vo/rb;
   add('Output voltage',vo,' V');add('R1 dissipation',p1,' W');add('R2 dissipation',p2,' W');add('Divider current',vin/(rt+rb),' A');
  }else if(kind==='rc'){
   var rr=pos('resistance'),c=pos('capacitance'),tau=rr*c,fc=1/(2*Math.PI*tau);
   add('Time constant τ',tau,' s');add('Cutoff frequency',fc,' Hz');add('Settling (≈5τ)',5*tau,' s');
  }else if(kind==='led'){
   var vs=pos('supply'),vf=pos('forward'),ma=pos('current_ma');
   if(vs<=vf)throw new Error('Supply voltage must exceed LED forward voltage');
   var res=(vs-vf)/(ma/1000),power=(vs-vf)*(ma/1000);
   add('Minimum calculated resistance',res,' Ω');add('Resistor power',power,' W');var decade=Math.pow(10,Math.floor(Math.log(res)/Math.LN10)),norm=res/decade,e12=[1,1.2,1.5,1.8,2.2,2.7,3.3,3.9,4.7,5.6,6.8,8.2],next=e12.find(function(a){return a>=norm;});add('Suggested next E12 value',(next===undefined?10:next)*decade,' Ω');
   r.warnings.push('Choose a standard resistor at or above the calculated value and verify LED current and resistor derating.');
  }else if(kind==='tolerance'){
   var nominal=pos('nominal'),tol=pos('tolerance');
   if(tol>=100)throw new Error('Tolerance must be less than 100 percent');
   add('Minimum value',nominal*(1-tol/100),'');add('Nominal value',nominal,'');add('Maximum value',nominal*(1+tol/100),'');
  }
  return r;
 }
 var definitions={
  ohm:{title:'Ohm law & power',fields:[['voltage','Voltage (V)',12],['current','Current (A)',0.02]]},
  divider:{title:'Resistor divider',fields:[['vin','Input voltage (V)',12],['r1','Upper resistor (Ω)',10000],['r2','Lower resistor (Ω)',10000]]},
  rc:{title:'RC filter',fields:[['resistance','Resistance (Ω)',10000],['capacitance','Capacitance (F)',0.000001]]},
  led:{title:'LED resistor sizing',fields:[['supply','Supply voltage (V)',5],['forward','LED forward voltage (V)',2],['current_ma','LED current (mA)',10]]},
  tolerance:{title:'Component tolerance',fields:[['nominal','Nominal value',1000],['tolerance','Tolerance (%)',5]]}
 };
 function open(){
  var prior=document.getElementById('zvCalculatorV101');if(prior){prior.remove();return;}
  var panel=node('section',{id:'zvCalculatorV101'});panel.dir=window.AR===false?'ltr':'rtl';panel.style.cssText='position:fixed;inset:5% 4%;z-index:2147483000;background:#0b1220;color:#e5e7eb;border:1px solid #34d399;border-radius:14px;padding:17px;overflow:auto;font:14px system-ui;box-shadow:0 15px 60px #000a';
  var title=node('h2',{},window.AR===false?'Engineering Calculator Lab V101':'مختبر الحسابات الهندسية V101');title.style.cssText='margin:0 0 6px;font-size:20px';
  var note=node('p',{},tx('Calculators are independent of the schematic. Confirm component ratings, tolerances and thermal margins before building hardware.'));note.style.color='#a7f3d0';
  var select=node('select',{});select.style.cssText='width:100%;padding:10px;border-radius:8px;background:#1e293b;color:white;border:1px solid #64748b';
  Object.keys(definitions).forEach(function(k){select.appendChild(node('option',{value:k},tx(definitions[k].title)));});
  var fields=node('div',{});fields.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:14px 0';
  var result=node('div',{});result.style.cssText='padding:12px;border:1px solid #334155;border-radius:9px;background:#111827;min-height:90px';
  var warning=node('p',{});warning.style.color='#fbbf24';
  var last=null,inputs={};
  function renderFields(){
   fields.textContent='';inputs={};
   definitions[select.value].fields.forEach(function(f){var wrap=node('label',{});wrap.style.cssText='display:flex;flex-direction:column;gap:5px;color:#cbd5e1';
    wrap.appendChild(node('span',{},tx(f[1])));var inp=node('input',{type:'number',step:'any',value:String(f[2])});inp.style.cssText='padding:9px;border-radius:7px;border:1px solid #475569;background:#1e293b;color:white';inputs[f[0]]=inp;wrap.appendChild(inp);fields.appendChild(wrap);
   });run();
  }
  function run(){
   try{var x={};Object.keys(inputs).forEach(function(k){x[k]=inputs[k].value;});last=calc(select.value,x);
    result.textContent='';last.results.forEach(function(it){var line=node('div',{},tx(it.label)+': '+it.formatted);line.style.cssText='padding:5px 0;border-bottom:1px solid #334155';result.appendChild(line);});
    warning.textContent=last.warnings.map(tx).join(' ');
   }catch(e){last=null;result.textContent=tx('Input error: ')+txErr(e.message);warning.textContent='';}
  }
  function button(label,fn){var b=node('button',{type:'button'},tx(label));b.style.cssText='padding:9px 12px;border:1px solid #64748b;border-radius:8px;background:#065f46;color:white;font-weight:650;cursor:pointer';b.onclick=fn;return b;}
  var actions=node('div',{});actions.style.cssText='display:flex;gap:8px;flex-wrap:wrap;margin:12px 0';
  actions.appendChild(button('Calculate',run));
  actions.appendChild(button('Export JSON',function(){if(!last){run();if(!last)return;}var blob=new Blob([JSON.stringify({version:'V101',createdAt:new Date().toISOString(),report:last},null,2)],{type:'application/json'});var u=URL.createObjectURL(blob),a=node('a',{href:u,download:'zevorix-v101-calculation.json'});document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u);},1000);}));
  actions.appendChild(button('Close',function(){panel.remove();}));
  select.addEventListener('change',renderFields);
  panel.append(title,note,select,fields,actions,result,warning);document.body.appendChild(panel);renderFields();
 }
 function install(){if(document.getElementById('zvCalculatorV101Button'))return;var b=node('button',{id:'zvCalculatorV101Button',type:'button'},'⚙ V101 LAB');b.style.cssText=cssButton;b.addEventListener('click',open);document.body.appendChild(b);}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
 window.ZVElectronicsCalculatorV101={version:101,calculate:calc,open:open};
})();
</script>"""
def apply_calculator_v101(text):
    if MARK_CALCULATOR_V101 in text:
        return text, False
    if "</body>" not in text:
        die("V101 calculator lab: </body> anchor missing; file NOT written")
    return text.replace("</body>", CALCULATOR_V101_SCRIPT + "\n" + MARK_CALCULATOR_V101 + "\n</body>", 1), True


def run_selftest(html_path):
    mode = os.environ.get("PROTEUS_SELFTEST", "auto").strip().lower()
    if mode in ("0", "off", "no", "false"):
        print(">> self-test: disabled (PROTEUS_SELFTEST=%s)" % mode)
        return 0
    strict = mode == "strict"
    warn_only = mode == "warn"      # report deviations but never fail the build
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("proteus_patch.py: %s: solver self-test skipped, Playwright not available (%s)\n" % ("ERROR" if strict else "WARNING", e))
        return 1 if strict else 0
    failed = skipped = total = 0
    page_errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for engine in ("MNA", "SPICE-DC"):
                page = browser.new_page()
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.goto("file://" + os.path.abspath(html_path))
                page.wait_for_function("() => !!window.pxSelfTest", timeout=20000)
                if engine == "SPICE-DC":
                    page.evaluate("() => { spiceMode = true; }")
                res = page.evaluate(SELFTEST_RUN_JS)
                page.close()
                if res is None:
                    raise RuntimeError("window.pxSelfTest is missing")
                for r in res:
                    total += 1
                    if r["status"] == "skip":
                        skipped += 1
                    elif r["status"] != "pass":
                        failed += 1
                        sys.stderr.write("proteus_patch.py: SELF-TEST FAIL [%s] %s %s\n" % (engine, r["name"], r["note"]))
                        for x in r["rows"]:
                            if not x["ok"]:
                                w = x["want"]
                                sys.stderr.write("    %s: got %.6g, expected %s\n" % (x["label"], x["got"], ("%s..%s" % tuple(w)) if isinstance(w, list) else "%.6g" % w))
            browser.close()
    except Exception as e:  # noqa: BLE001  (no Chromium, sandbox problems, timeouts ...)
        sys.stderr.write("proteus_patch.py: %s: solver self-test could not run (%s)\n" % ("ERROR" if strict else "WARNING", str(e).splitlines()[0] if str(e) else type(e).__name__))
        return 1 if strict else 0
    for e in page_errors[:3]:
        sys.stderr.write("proteus_patch.py: WARNING: page error during self-test: %s\n" % e)
    print(">> self-test: %d run (MNA + SPICE-DC), %d failed, %d skipped" % (total, failed, skipped))
    if failed and warn_only:
        sys.stderr.write("proteus_patch.py: WARNING: %d self-test case(s) deviate from the reference (PROTEUS_SELFTEST=warn, build continues)\n" % failed)
        return 0
    if failed or (strict and skipped):
        sys.stderr.write("proteus_patch.py: ERROR: solver self-test failed - the simulator no longer matches the reference circuits\n")
        return 1
    return 0


AVR_JS = r"""<script id="zvAvr">
/*CORE*/
function ZvAVR(prog, model){
 var big=model>=168, fw=model*512, F=new Uint16Array(fw), D=new Uint8Array(model==328?0x900:model==48?0x300:0x500), E=new Uint8Array(1024).fill(255);
 prog.forEach(function(b,i){F[i>>1]|=b<<((i&1)*8)});
 var pc=0,sleep=0,acc=[0,0,0],adc=0, S=this;
 S.D=D; S.cycles=0; S.ext=[0,0,0]; S.analog=[0,0,0,0,0,0,0,0]; S.tx=''; S.rx=[]; S.hi=new Float64Array(20);
 function sp(){return D[93]|D[94]<<8} function ssp(v){D[93]=v;D[94]=v>>8}
 function push(v){var s=sp();D[s]=v;ssp(s-1)} function pop(){var s=sp()+1;ssp(s);return D[s]}
 ssp(D.length-1);
 function rd(a){
  if(a==0x23||a==0x26||a==0x29){var p=(a-0x23)/3,d=D[a+1];return D[a+2]&d|S.ext[p]&~d&255}
  if(a==0xC0)return D[a]|0x20|(S.rx.length?0x80:0);
  if(a==0xC6)return S.rx.shift()||0;
  return D[a]}
 function wr(a,v){v&=255;
  if(a==0x23||a==0x26||a==0x29){D[a+2]^=v;return}
  if((a>=0x35&&a<=0x37)||a==0x3B||a==0x3C){D[a]&=~v;return}
  if(a==0xC6){S.tx=(S.tx+String.fromCharCode(v)).slice(-3000);D[0xC0]|=0x40;return}
  if(a==0x3F){var ad=(D[0x41]|D[0x42]<<8)&1023;if(v&1)D[0x40]=E[ad];if(v&2&&v&4)E[ad]=D[0x40];D[a]=v&8;return}
  if(a==0x7A){var f=D[a]&16&~v;if(v&64){var m=D[0x7C]&15,r=m<8?Math.round(S.analog[m]*1023):m==14?225:0;r=Math.max(0,Math.min(1023,r));if(D[0x7C]&32)r<<=6;D[0x78]=r;D[0x79]=r>>8;v&=~64;f=16}D[a]=v&~16|f;return}
  D[a]=v}
 function flags(r,c,v,h,keepZ){var n=r>>7&1,z=(r&255)?0:1;if(keepZ)z&=D[95]>>1;D[95]=D[95]&0xC0|c|z<<1|n<<2|v<<3|(n^v)<<4|h<<5}
 function add(a,b,c){var r=a+b+c&255,k=a&b|a&~r|b&~r;flags(r,k>>7&1,((a&b&~r|~a&~b&r)>>7)&1,k>>3&1);return r}
 function sub(a,b,c,kz){var r=a-b-c&255,k=~a&b|~a&r|b&r;flags(r,k>>7&1,((a&~b&~r|~a&b&r)>>7)&1,k>>3&1,kz);return r}
 function logic(r){flags(r,D[95]&1,0,D[95]>>5&1);return r}
 function skip(){var o=F[pc],two=(o&0xFC0F)==0x9000||(o&0xFE0C)==0x940C;pc+=two?2:1;return two?2:1}
 function step(){
  var o=F[pc];pc=(pc+1)%fw;
  var d=o>>4&31,r=o&15|o>>5&16,K=o&15|o>>4&0xF0,h=16+(o>>4&15),g=o>>12,a,v,b,p,t;
  if(o==0)return 1;
  if((o&0xFF00)==0x100){a=(o>>4&15)*2;b=(o&15)*2;D[a]=D[b];D[a+1]=D[b+1];return 1}
  if((o&0xFC00)==0x200||(o&0xFC00)==0x9C00){ /* MUL family */
   var x,y,fr=0;if(g==9){x=D[d];y=D[r]}else if((o&0xFF00)==0x200){x=D[h]<<24>>24;y=D[16+(o&15)]<<24>>24}else{x=D[16+(o>>4&7)];y=D[16+(o&7)];t=o&0x88;fr=t?1:0;if(t!=8)x=x<<24>>24;if(t==0||t==0x80)y=y<<24>>24;if(t==8){fr=1}}
   p=(x*y)&0xFFFF;var cy=p>>15;if(fr)p=p<<1&0xFFFF;D[0]=p;D[1]=p>>8;D[95]=D[95]&~3|cy|(p?0:2);return 2}
  if(g<3){t=o&0xFC00;a=D[d];b=D[r];
   if(t==0x400)sub(a,b,D[95]&1,1);else if(t==0x800)D[d]=sub(a,b,D[95]&1,1);else if(t==0xC00)D[d]=add(a,b,0);
   else if(t==0x1000){if(a==b)return 1+skip()}else if(t==0x1400)sub(a,b,0);else if(t==0x1800)D[d]=sub(a,b,0);else if(t==0x1C00)D[d]=add(a,b,D[95]&1);
   else if(t==0x2000)D[d]=logic(a&b);else if(t==0x2400)D[d]=logic(a^b);else if(t==0x2800)D[d]=logic(a|b);else D[d]=b;return 1}
  if(g==3){sub(D[h],K,0);return 1} if(g==4){D[h]=sub(D[h],K,D[95]&1,1);return 1} if(g==5){D[h]=sub(D[h],K,0);return 1}
  if(g==6){D[h]=logic(D[h]|K);return 1} if(g==7){D[h]=logic(D[h]&K);return 1} if(g==14){D[h]=K;return 1}
  if(g==12||g==13){t=o<<20>>20;if(g==13){push(pc&255);push(pc>>8)}pc=(pc+t+fw)%fw;return g==13?3:2}
  if(g==8||g==10){var q=o&7|o>>7&0x18|o>>8&0x20,base=o&8?28:30;a=D[base]+(D[base+1]<<8)+q;if(o&0x200)wr(a,D[d]);else D[d]=rd(a);return 2}
  if(g==11){a=(o&15|o>>5&0x30)+32;if(o&0x800)wr(a,D[d]);else D[d]=rd(a);return 1}
  if(g==15){if(!(o&0x800)){if((D[95]>>(o&7)&1)!=(o>>10&1)){pc+=(o<<22>>25);return 2}return 1}
   b=o&7;if((o&0x600)==0){D[d]=D[d]&~(1<<b)|(D[95]>>6&1)<<b;return 1}if((o&0x600)==0x200){D[95]=D[95]&~64|(D[d]>>b&1)<<6;return 1}
   if((D[d]>>b&1)==(o>>9&1))return 1+skip();return 1}
  /* g==9 */
  if((o&0xFC00)==0x9000){var s=o&0x200,m=o&15;
   if(m==0){a=F[pc++];if(s)wr(a,D[d]);else D[d]=rd(a);return 2}
   if(m==15){if(s)push(D[d]);else D[d]=pop();return 2}
   if(!s&&m>=4&&m<=7){a=D[30]|D[31]<<8;D[d]=F[a>>1]>>((a&1)*8);if(m&1){a++;D[30]=a;D[31]=a>>8}return 3}
   base=m>=12?26:m>=8?28:30;a=D[base]|D[base+1]<<8;if((m&3)==2)a--;if(s)wr(a,D[d]);else D[d]=rd(a);
   if((m&3)==1)a++;if(m&3){D[base]=a;D[base+1]=a>>8}return 2}
  if((o&0xFE00)==0x9600){d=24+(o>>3&6);K=o&15|o>>2&0x30;a=D[d]|D[d+1]<<8;var mi=o&0x100;v=(mi?a-K:a+K)&0xFFFF;D[d]=v;D[d+1]=v>>8;
   var n=v>>15,ov=(mi?a&~v:~a&v)>>15&1,c=(mi?v&~a:~v&a)>>15&1;D[95]=D[95]&0xE0|c|(v?0:2)|n<<2|ov<<3|(n^ov)<<4;return 2}
  if((o&0xFC00)==0x9800){a=32+(o>>3&31);b=1<<(o&7);t=o>>8&3;
   if(t==0){wr(a,(a==0x23||a==0x26||a==0x29||a<0x40&&a>=0x35)?0:D[a]&~b);return 2}
   if(t==2){wr(a,(a==0x23||a==0x26||a==0x29||a<0x40&&a>=0x35)?b:D[a]|b);return 2}
   if(!!(rd(a)&b)==(t==3))return 1+skip();return 1}
  if((o&0xFE0E)==0x940C||(o&0xFE0E)==0x940E){a=F[pc++];if(o&2){push(pc&255);push(pc>>8)}pc=a%fw;return 4}
  if((o&0xFF0F)==0x9408){b=1<<(o>>4&7);if(o&0x80)D[95]&=~b;else D[95]|=b;return 1}
  if(o==0x9508||o==0x9518){a=pop()<<8;pc=a|pop();if(o==0x9518)D[95]|=128;return 4}
  if(o==0x9409||o==0x9509){if(o&256){push(pc&255);push(pc>>8)}pc=D[30]|D[31]<<8;return 3}
  if(o==0x9588){sleep=1;return 1}
  if(o==0x95C8){a=D[30]|D[31]<<8;D[0]=F[a>>1]>>((a&1)*8);return 3}
  if(o==0x95A8||o==0x95E8)return 1;
  a=D[d];var C=D[95]&1;
  switch(o&15){
   case 0:v=255-a;flags(v,1,0,D[95]>>5&1);break;
   case 1:v=sub(0,a,0);break;
   case 2:v=(a<<4|a>>4)&255;break;
   case 3:v=a+1&255;flags(v,C,v==128?1:0,D[95]>>5&1);break;
   case 5:v=a>>1|a&128;flags(v,a&1,(v>>7)^(a&1),D[95]>>5&1);break;
   case 6:v=a>>1;flags(v,a&1,a&1,D[95]>>5&1);break;
   case 7:v=a>>1|C<<7;flags(v,a&1,C^(a&1),D[95]>>5&1);break;
   case 10:v=a-1&255;flags(v,C,v==127?1:0,D[95]>>5&1);break;
   default:throw new Error('opcode '+o.toString(16))}
  D[d]=v;return 1}
 var PS=[0,1,8,64,256,1024,0,0],PS2=[0,1,8,32,64,128,256,1024];
 function timer(i,cyc){
  var A=[0x44,0x80,0xB0][i],B=A+1,cs=D[B]&7,pre=(i==2?PS2:PS)[cs];if(!pre)return;
  var w=i==1,m=w?D[A]&3|(D[B]>>1&12):D[A]&3|(D[B]>>1&4),C=w?0x84:A+2,max=w?65535:255,top=max;
  function r16(x){return w?D[x]|D[x+1]<<8:D[x]}
  var oa=r16(w?0x88:A+3),ob=r16(w?0x8A:A+4),pcpwm=w?[1,2,3,8,9,10,11].indexOf(m)>=0:(m==1||m==5);
  if(w){if(m==1||m==5)top=255;else if(m==2||m==6)top=511;else if(m==3||m==7)top=1023;else if(m==4||m==9||m==11||m==15)top=oa;else if(m>=8)top=r16(0x86)}else if(m==2||m==5||m==7)top=oa;
  if(pcpwm)pre*=2;
  acc[i]+=cyc;var n=acc[i]/pre|0;if(!n)return;acc[i]-=n*pre;
  var x=r16(C),f=0;while(n--){x=x>=top?0:(x+1)&max;if(x==0)f|=1;if(x==oa)f|=2;if(x==ob)f|=4}
  D[C]=x;if(w)D[C+1]=x>>8;D[0x35+i]|=f}
 var IRQ=[[7,0x37,2,0x70],[8,0x37,4,0x70],[9,0x37,1,0x70],[11,0x36,2,0x6F],[12,0x36,4,0x6F],[13,0x36,1,0x6F],[14,0x35,2,0x6E],[15,0x35,4,0x6E],[16,0x35,1,0x6E]];
 function fire(vec){push(pc&255);push(pc>>8);D[95]&=127;pc=vec*(big?2:1);sleep=0}
 function irq(){
  var i,q;for(i=0;i<2;i++)if(D[0x3C]&D[0x3D]&1<<i){D[0x3C]&=~(1<<i);return fire(1+i)}
  for(i=0;i<3;i++)if(D[0x3B]&D[0x68]&1<<i){D[0x3B]&=~(1<<i);return fire(3+i)}
  for(i=0;i<9;i++){q=IRQ[i];if(D[q[1]]&D[q[3]]&q[2]){D[q[1]]&=~q[2];return fire(q[0])}}
  if(D[0xC1]&128&&S.rx.length)return fire(18);
  if(D[0xC1]&32)return fire(19);
  if(D[0xC1]&D[0xC0]&64){D[0xC0]&=~64;return fire(20)}
  if((D[0x7A]&24)==24){D[0x7A]&=~16;return fire(21)}}
 var prev=[0,0,0];
 S.input=function(ext){ /* حواف INT0/INT1 و PCINT */
  S.ext=ext;for(var p=0;p<3;p++){var now=rd(0x23+3*p),ch=now^prev[p];prev[p]=now;if(ch&D[0x6B+p])D[0x3B]|=1<<p;
   if(p==2)for(var i=0;i<2;i++){var mode=D[0x69]>>2*i&3,bit=now>>(2+i)&1;if((ch>>(2+i)&1&&(mode==1||mode==2+bit))||(mode==0&&!bit&&D[0x3D]>>i&1))D[0x3C]|=1<<i}}};
 var PWM={6:[0x44,128,0x47,0],5:[0x44,32,0x48,0],9:[0x80,128,0x88,1],10:[0x80,32,0x8A,1],11:[0xB0,128,0xB3,2],3:[0xB0,32,0xB4,2]};
 function port(n){return n<8?[0x29,n]:n<14?[0x23,n-8]:[0x26,n-14]}
 S.pin=function(n){var q=port(n),out=D[q[0]+1]>>q[1]&1,v=D[q[0]+2]>>q[1]&1,t=PWM[n];
  if(out&&t&&D[t[0]]&(t[1]|t[1]>>1*0)&&D[t[0]+1]&7){var top=255;if(t[3]==1){var m=D[0x80]&3|(D[0x81]>>1&12);top=m==14||m==10||m==8?D[0x86]|D[0x87]<<8:m==15||m==11||m==9?D[0x88]|D[0x89]<<8:m==3||m==7?1023:m==2||m==6?511:255}
   var oc=t[3]==1?D[t[2]]|D[t[2]+1]<<8:D[t[2]];v=Math.min(1,oc/(top||1));if(D[t[0]]&t[1]>>1)v=1-v}
  return{out:out,v:v}};
 S.run=function(n){var end=S.cycles+n;while(S.cycles<end){var c=sleep?16:step();S.cycles+=c;timer(0,c);timer(1,c);timer(2,c);if(D[95]&128)irq()}};
}
function zvHex(t){var out=[],base=0;t.split(/\r?\n/).forEach(function(l){l=l.trim();if(!l)return;if(l[0]!=':')throw new Error('ليس ملف Intel HEX');
 var b=l.slice(1).match(/../g).map(function(x){return parseInt(x,16)});if(b.reduce(function(a,c){return a+c},0)&255)throw new Error('checksum خاطئ');
 if(b[3]==2)base=(b[4]<<8|b[5])*16;if(b[3]==4)base=(b[4]<<8|b[5])*65536;if(b[3]==0)for(var i=0;i<b[0];i++){var a=base+(b[1]<<8|b[2])+i;if(a>=32768)throw new Error('البرنامج أكبر من الذاكرة');out[a]=b[4+i]}});return out}
/*END*/
(function(){
 var MODELS={atmega48:48,atmega88:88,atmega168:168,atmega328p:328},PINS=[2,3,4,5,6,7,8,9,10,11,12,13,14,15],L='abcdefghijklmnop',cpu={},duty={},running=false,last=0;
 var cat={id:'avr',ar:'متحكمات AVR',en:'AVR MCUs',types:[]};
 Object.keys(MODELS).forEach(function(k){var n='ATmega'+(MODELS[k]==328?'328P':MODELS[k]);TYPES[k]={prefix:'U',ar:n,en:n,vals:[5],def:5,pins:16,pinCount:16};DIP_PINOUTS[k]={count:16,labels:['D2','D3','D4','D5','D6','D7','D8','D9','D10','D11','D12','D13','A0','A1','VCC','GND']};cat.types.push(k);
  PALETTE_CATS.forEach(function(c){var i=c.types.indexOf(k);if(i>=0)c.types.splice(i,1)})});
 PALETTE_CATS.push(cat);
 var base=simulate;
 simulate=function(cs,ws,t,r){ /* كل رِجل = دارة مكافئة داخل حلّال MNA */
  var c2=[],w2=ws.slice(),mc=[];
  cs.forEach(function(c){if(!MODELS[c.type]){c2.push(c);return}mc.push(c)});
  if(!mc.length)return base(cs,ws,t,r);
  mc.forEach(function(c){
   function add(id,type,val,a,b){c2.push({id:id,type:type,val:val,x:0,y:0,rot:0,closed:true});w2.push({a:id+'.a',b:a},{a:id+'.b',b:b})}
   var vcc=c.id+'.o',gnd=c.id+'.p';c2.push(c);add(c.id+'_V','battery',5,vcc,gnd);
   PINS.forEach(function(n,i){var pin=c.id+'.'+L[i],id=c.id+'_'+n,s=cpu[c.id]?cpu[c.id].pin(n):{out:0,v:0};
    add(id+'s','resistor',1e8,pin,gnd);
    if(s.out){var d=duty[id]!==undefined?duty[id]:s.v;
     if(d<=0)add(id+'l','resistor',25,pin,gnd);else if(d>=1)add(id+'h','resistor',25,vcc,pin);
     else{add(id+'e','battery',5*d,id+'r.b',gnd);c2.push({id:id+'r',type:'resistor',val:25,x:0,y:0,rot:0,closed:true});w2.push({a:id+'r.a',b:pin})}}
    else if(s.v)add(id+'u','resistor',35000,vcc,pin)})});
  return base(c2,w2,t,r)};
 var ui=document.createElement('div');ui.dir='rtl';ui.style.cssText='position:fixed;left:8px;bottom:80px;z-index:9999;font:13px sans-serif';
 ui.innerHTML='<button id="avrT">AVR</button><div id="avrP" hidden style="background:#0f172a;color:#e2e8f0;padding:8px;border-radius:8px;width:260px"><input type="file" id="avrF" accept=".hex"><br><button id="avrR">تشغيل</button> <button id="avrS">إيقاف</button><pre id="avrO" dir="ltr" style="height:90px;overflow:auto;background:#000;color:#4ade80;white-space:pre-wrap"></pre><input id="avrI" placeholder="Serial ثم Enter" dir="ltr"></div>';
 document.body.appendChild(ui);
 function $(i){return document.getElementById(i)}
 function mcus(){return comps.filter(function(c){return MODELS[c.type]})}
 function say(m){$('avrO').textContent=m}
 function stop(){running=false;cpu={};duty={};recompute()}
 $('avrT').onclick=function(){$('avrP').hidden=!$('avrP').hidden};
 $('avrF').onchange=function(){var f=this.files[0],m=mcus(),c=m.filter(function(x){return x.id===(sel&&sel.id||sel)})[0]||m[0];if(!f)return;if(!c)return say('أضف شريحة ATmega أولاً');
  f.text().then(function(t){try{var p=zvHex(t);if(p.length>MODELS[c.type]*1024)throw new Error('البرنامج أكبر من Flash الشريحة');snap();c.hex=t;stop();say('حُمّل في '+c.id)}catch(e){say(e.message)}})};
 $('avrR').onclick=function(){stop();try{mcus().forEach(function(c){if(c.hex)cpu[c.id]=new ZvAVR(zvHex(c.hex),MODELS[c.type])})}catch(e){return say(e.message)}
  running=Object.keys(cpu).length>0;last=0;say(running?'':'حمّل ملف HEX أولاً');if(running)requestAnimationFrame(frame)};
 $('avrS').onclick=stop;
 $('avrI').onkeydown=function(e){if(e.key!=='Enter')return;var s=this.value+'\n';Object.keys(cpu).forEach(function(k){for(var i=0;i<s.length;i++)cpu[k].rx.push(s.charCodeAt(i)&255)});this.value=''};
 function frame(ts){if(!running)return;var dt=last?Math.min(.033,(ts-last)/1000):.016;last=ts;var text='';
  try{mcus().forEach(function(c){var m=cpu[c.id];if(!m)return;
   var ext=[0,0,0];PINS.forEach(function(n,i){var v=sim&&sim.V&&sim.V[c.id+'_'+n+'s'];v=isFinite(v)?v:0;var p=n<8?2:n<14?0:1,b=n<8?n:n<14?n-8:n-14;if(v>2.5)ext[p]|=1<<b;if(n>=14)m.analog[n-14]=v/5});
   m.input(ext);
   var sum={},k=0,t0=performance.now(),total=16e6*dt,done=0;
   while(done<total&&performance.now()-t0<12){m.run(4000);done+=4000;k++;PINS.forEach(function(n){sum[n]=(sum[n]||0)+m.pin(n).v})}
   PINS.forEach(function(n){duty[c.id+'_'+n]=Math.round(sum[n]/k*100)/100});text+=m.tx})}
  catch(e){running=false;return say('توقف المعالج: '+e.message)}
  if(text!==$('avrO').textContent){$('avrO').textContent=text;$('avrO').scrollTop=1e6}
  recompute(true);draw();requestAnimationFrame(frame)}
})();
</script>"""

def apply_avr(text):
    import re
    html = text
    html = re.sub(r'<script id="zvAvr">.*?</script>\n?', '', html, flags=re.S)
    # سطر الحالة يفترض وجود بطارية على اللوحة؛ الشريحة تغذّي نفسها
    html = html.replace('fmtI(sim.I[b.id]) + " عند " + b.val + "V"', 'fmtI(sim.I[(b||{}).id]||0) + " عند " + ((b||{}).val||5) + "V"')
    html = html.replace('fmtI(sim.I[b.id]) + " at " + b.val + "V"', 'fmtI(sim.I[(b||{}).id]||0) + " at " + ((b||{}).val||5) + "V"')
    i = html.rfind("</body>")
    if i < 0:
        die("AVR: لم أجد </body>")
    html = html[:i] + AVR_JS + "\n" + html[i:]
    return html, html != text


def main():
    dry = "--dry-run" in sys.argv or "--check" in sys.argv
    text = read(HTML_PATH)
    done, skipped = [], []
    for feat in FEATURES:
        text, changed = apply_feature(text, feat)
        (done if changed else skipped).append(feat[0])
    text, changed = apply_ui(text)
    (done if changed else skipped).append("UI tools sheet")
    text, changed = apply_hub(text)
    (done if changed else skipped).append("Unified tool center V28")
    text, changed = apply_tft(text)
    (done if changed else skipped).append("TFT ST7789 engine V98")
    text, changed = apply_tft_rc(text)
    (done if changed else skipped).append("TFT engine RC low-pass shaping V98.1")
    text, changed = apply_tft_station(text)
    (done if changed else skipped).append("Zevorix Signal Station loader (examples + buttons)")
    text, changed = apply_validation_v100(text)
    (done if changed else skipped).append("Engineering Validation Center V101")
    text, changed = apply_calculator_v101(text)
    (done if changed else skipped).append("Electronics Design Calculator Lab V101")
    text, changed = apply_avr(text)
    (done if changed else skipped).append("AVR ATmega48/88/168/328P")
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
    return run_selftest(HTML_PATH)


if __name__ == "__main__":
    sys.exit(main())
