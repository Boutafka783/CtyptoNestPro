#!/usr/bin/env python3
"""AGENT V1: وضع الوكيل لورشة الدوائر. يُشغَّل بعد circuit_patch.py و proteus_patch.py."""
import glob, sys

def one(pattern):
    p = glob.glob(pattern, recursive=True)
    if len(p) != 1: sys.exit("circuit_agent_patch: %s -> %d ملف" % (pattern, len(p)))
    return p[0]

def read(p):
    with open(p, encoding="utf-8") as f: return f.read()

def swap(text, old, new, label):
    if text.count(old) != 1: sys.exit("circuit_agent_patch: لم أجد موضع %s (%d)" % (label, text.count(old)))
    return text.replace(old, new)

JS = r'''<script>
/* AGENT V1 */
(function () {
  var MAX = 5, running = false, stop = false;
  var ref = document.getElementById("btnCode");
  if (!ref) return;
  var btn = document.createElement("button");
  btn.id = "btnAgent"; btn.className = "code";
  function label() { btn.textContent = running ? t("إيقاف ⏹", "Stop ⏹") : t("وكيل 🤖", "Agent 🤖"); }
  label(); ref.parentNode.insertBefore(btn, ref.nextSibling);
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  /* قياس لمدة 3 ثوانٍ: أدنى وأعلى تيار لكل عنصر وعدد مرات التشغيل/الإطفاء */
  async function measure() {
    var m = {}, warn = [];
    for (var i = 0; i < 60; i++) {
      recompute();
      if (sim && sim.ok) {
        comps.forEach(function (c) {
          var I = sim.I[c.id], V = sim.V[c.id];
          if (typeof I !== "number") return;
          var r = m[c.id] || (m[c.id] = { Imin: I, Imax: I, V: 0, toggles: 0, on: null });
          r.Imin = Math.min(r.Imin, I); r.Imax = Math.max(r.Imax, I); r.V = +(+V).toFixed(3);
          var on = Math.abs(I) > 0.001;
          if (r.on !== null && on !== r.on) r.toggles++;
          r.on = on;
        });
        warn = (sim.warnings || []).map(function (w) { return w.k; });
      } else warn = [sim ? sim.reason : "nosim"];
      await sleep(50);
    }
    Object.keys(m).forEach(function (k) { var r = m[k]; delete r.on; r.Imin = +r.Imin.toFixed(5); r.Imax = +r.Imax.toFixed(5); });
    return { seconds: 3, parts: m, warnings: warn };
  }
  function show(lines, before) {
    var box = document.getElementById("answerText");
    box.textContent = lines.join("\n");
    if (before !== null) {
      var u = document.createElement("button");
      u.textContent = t("↩ تراجع عن كل ما فعله الوكيل", "↩ Undo everything the agent did");
      u.onclick = function () { if (running) return; snap(); restoreSnap(before); updateUndoBtns(); u.remove(); };
      box.appendChild(document.createElement("br")); box.appendChild(u);
    }
    document.getElementById("answer").className = "show";
  }
  btn.onclick = async function () {
    if (running) { stop = true; return; }
    var goal = document.getElementById("aiText").value.trim();
    if (!goal) { setStatus("warn", t("اكتب الهدف أولاً.", "Write the goal first.")); return; }
    running = true; stop = false; label(); setBusy(true); btn.disabled = false;
    var before = snapStr(), log = [t("الهدف: ", "Goal: ") + goal], readings = null, done = false;
    try {
      for (var round = 1; round <= MAX && !stop && !done; round++) {
        setStatus("warn", t("الوكيل: الجولة ", "Agent: round ") + round + "/" + MAX);
        var payload = JSON.stringify({ goal: goal, round: round, maxRounds: MAX,
          comps: comps.map(function (c) { var o = { id: c.id, type: c.type, val: c.val }; if (c.type === "switch" || c.type === "ldr") o.closed = c.closed; return o; }),
          wires: wires.map(function (w) { return [w.a, w.b]; }), measurements: readings });
        var obj = extractJson(await askAi("agent", payload));
        if (stop) break;
        if (!obj) throw new Error(t("رد غير مفهوم.", "Unreadable reply."));
        log.push(round + ") " + String(obj.report || "").slice(0, 300));
        /* لا يُقبل "تم" قبل أن يرى النموذج قياسات فعلية */
        if (obj.done === true && readings && !(readings.warnings || []).length) { done = true; break; } /* لا قبول مع تحذيرات المحاكي (احتراق LED، قصر...) */
        if (!Array.isArray(obj.comps)) { readings = await measure(); continue; } /* "تم" قبل أي قياس: قس أولاً ثم أعد السؤال */
        if (!loadState(obj, true)) throw new Error(t("الدائرة المقترحة غير صالحة.", "Invalid proposed circuit."));
        readings = await measure();
      }
      log.push(done ? t("✅ الوكيل يرى أن الهدف تحقق. تأكد من النتيجة بنفسك.", "✅ The agent reports the goal is met. Please verify.")
                    : t("⚠ توقف دون تأكيد تحقق الهدف.", "⚠ Stopped without confirming the goal."));
    } catch (e) { log.push("⚠ " + (e.message || e)); }
    running = false; label(); setBusy(false); recompute();
    show(log, before);
  };
})();
</script>
</body>'''

html = one("**/assets/circuit_sim.html")
kt = one("**/CircuitSimulatorActivity.kt")
h, k = read(html), read(kt)
if "/* AGENT V1 */" not in h:
    i = h.rfind("</body>")
    if i < 0: sys.exit("circuit_agent_patch: لا يوجد </body>")
    h = h[:i] + JS + h[i + 7:]
if 'mode != "agent"' not in k:
    k = swap(k, 'mode != "arduino_code") {', 'mode != "arduino_code" && mode != "agent") {', "Kotlin askAi")
for p, v in ((html, h), (kt, k)):
    with open(p, "w", encoding="utf-8", newline="\n") as f: f.write(v)
print(">> AGENT V1 applied")
