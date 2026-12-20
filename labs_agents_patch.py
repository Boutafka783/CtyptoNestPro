#!/usr/bin/env python3
"""AGENTS V1: وكيل ذكاء اصطناعي للورش الأربع (الميكانيكا، العمارة، الطيران، الروبوتات).
يُشغَّل من جذر المشروع بعد: mech_patch.py و architecture_patch.py و blueprint_patch.py.
ورشة الروبوت: يعدّل ملف robot_lab.html (في المجلد الحالي أو بجانب هذا الملف) ثم أعد تشغيل robot_patch.py.
آمن لإعادة التشغيل (لا يكرر شيئاً)."""
import glob, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = r'''/* ZV-AGENT-CORE V1 */
if (!window.ZVAgentCore) (function () {
  function L(a, e) { return String(document.documentElement.lang || "ar").toLowerCase().indexOf("en") === 0 ? e : a; }
  function extractJson(t) {
    t = String(t || "").replace(/```json|```/g, "");
    var a = t.indexOf("{"), b = t.lastIndexOf("}");
    if (a < 0 || b <= a) return null;
    try { return JSON.parse(t.slice(a, b + 1)); } catch (e) { return null; }
  }
  var pend = {}, seq = 0;
  function hook() {
    var cur = window.onAiResult;
    if (cur && cur.__zvAg) return;
    var orig = cur;
    var w = function (id, ok, text) {
      var p = pend[id];
      if (p) { delete pend[id]; clearTimeout(p.t); if (ok) p.res(String(text)); else p.rej(new Error(String(text))); return; }
      if (orig) return orig.apply(this, arguments);
    };
    w.__zvAg = 1; window.onAiResult = w;
  }
  function send(cfg, prompt, tries) {
    return new Promise(function (res, rej) {
      if (!(window.Android && Android.askAi)) { rej(new Error(L("الذكاء الاصطناعي متاح داخل التطبيق فقط.", "AI is only available inside the app."))); return; }
      hook();
      var id = "zv_agent_" + (++seq);
      pend[id] = { res: res, rej: rej, t: setTimeout(function () { delete pend[id]; rej(new Error(L("انتهت المهلة.", "Timed out."))); }, 130000) };
      try { cfg.transport(id, prompt); } catch (e) { delete pend[id]; rej(e); }
    }).catch(function (e) {
      if (tries > 0 && /قيد التنفيذ|already running|busy/i.test(String(e && e.message || e)))
        return new Promise(function (r) { setTimeout(r, 600); }).then(function () { return send(cfg, prompt, tries - 1); });
      throw e;
    });
  }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function el(tag, css, txt) { var e = document.createElement(tag); if (css) e.style.cssText = css; if (txt) e.textContent = txt; return e; }

  window.ZVAgentCore = {
    sleep: sleep, extractJson: extractJson, L: L,
    install: function (cfg) {
      if (document.getElementById("zvAgentFab")) return;
      var MAX = cfg.max || 5, running = false, stop = false, before = null;
      var fab = el("button", "position:fixed;left:10px;bottom:calc(env(safe-area-inset-bottom,0px) + 78px);z-index:2147483000;width:46px;height:46px;border-radius:50%;border:1px solid #14b8a6;background:#0f766e;color:#fff;font-size:22px;box-shadow:0 2px 10px #0008;padding:0", "🤖");
      fab.id = "zvAgentFab"; fab.type = "button";
      var box = el("div", "position:fixed;left:8px;right:8px;bottom:calc(env(safe-area-inset-bottom,0px) + 8px);z-index:2147483001;display:none;max-height:62vh;overflow:auto;background:#0b1220;color:#e2e8f0;border:1px solid #14b8a6;border-radius:12px;padding:10px;font:13px/1.5 system-ui,sans-serif");
      box.id = "zvAgentBox"; box.setAttribute("dir", String(document.documentElement.lang || "ar").indexOf("en") === 0 ? "ltr" : "rtl");
      var head = el("div", "font-weight:700;margin-bottom:6px", "🤖 " + cfg.title());
      var goal = el("textarea", "width:100%;box-sizing:border-box;min-height:58px;border-radius:8px;border:1px solid #475569;background:#111827;color:#fff;padding:6px;font:inherit");
      goal.id = "zvAgentGoal"; goal.placeholder = cfg.hint();
      var row = el("div", "display:flex;gap:6px;margin:6px 0;flex-wrap:wrap");
      function btn(t, bg) { var b = el("button", "flex:1 1 70px;padding:8px;border-radius:8px;border:0;color:#fff;background:" + bg, t); b.type = "button"; return b; }
      var bRun = btn(L("تشغيل", "Run"), "#0f766e"), bUndo = btn(L("↩ تراجع", "↩ Undo"), "#7c3aed"), bClose = btn("✕", "#475569");
      bUndo.disabled = true; bUndo.style.opacity = ".5";
      var log = el("div", "white-space:pre-wrap;word-break:break-word;font-size:12px;opacity:.95");
      log.id = "zvAgentLog";
      row.appendChild(bRun); row.appendChild(bUndo); row.appendChild(bClose);
      box.appendChild(head); box.appendChild(goal); box.appendChild(row); box.appendChild(log);
      document.body.appendChild(fab); document.body.appendChild(box);
      fab.onclick = function () { box.style.display = box.style.display === "none" ? "block" : "none"; };
      bClose.onclick = function () { box.style.display = "none"; };
      function say(lines) { log.textContent = lines.join("\n"); }
      function label() { bRun.textContent = running ? L("إيقاف ⏹", "Stop ⏹") : L("تشغيل", "Run"); bRun.style.background = running ? "#b91c1c" : "#0f766e"; }
      bUndo.onclick = function () {
        if (running || before === null) return;
        try { cfg.restore(before); say([L("↩ تم التراجع عن كل ما فعله الوكيل.", "↩ Undid everything the agent did.")]); } catch (e) { say(["⚠ " + (e.message || e)]); }
        before = null; bUndo.disabled = true; bUndo.style.opacity = ".5";
      };
      bRun.onclick = async function () {
        if (running) { stop = true; return; }
        var g = goal.value.trim();
        if (!g) { say([L("اكتب الهدف أولاً.", "Write the goal first.")]); return; }
        running = true; stop = false; label();
        var lines = [L("الهدف: ", "Goal: ") + g], readings = null, done = false, hist = [];
        try { before = cfg.snapshot(); } catch (e) { before = null; }
        try {
          for (var round = 1; round <= MAX && !stop && !done; round++) {
            say(lines.concat([L("⏳ الجولة ", "⏳ Round ") + round + "/" + MAX]));
            var prompt = cfg.prompt(g, round, MAX, readings, hist);
            if (cfg.maxPrompt && prompt.length > cfg.maxPrompt) throw new Error(L("الطلب كبير جداً على الخادم (المشهد ضخم). قلّل العناصر.", "Request too large for the server (scene too big). Reduce the parts."));
            var obj = extractJson(await send(cfg, prompt, 4));
            if (stop) break;
            if (!obj) throw new Error(L("رد غير مفهوم من الذكاء الاصطناعي.", "Unreadable AI reply."));
            var rep = String(obj.report || obj.say || "").slice(0, 300);
            lines.push(round + ") " + rep); hist.push(rep); hist = hist.slice(-4);
            if (obj.done === true && readings && !(readings.warnings || []).length) { done = true; break; }
            if (!cfg.hasState(obj)) { readings = await cfg.measure(); continue; }
            var r = cfg.apply(obj);
            if (r !== true) throw new Error(typeof r === "string" ? r : L("التصميم المقترح غير صالح.", "The proposed design is invalid."));
            readings = await cfg.measure();
            lines.push("   " + cfg.brief(readings));
          }
          lines.push(stop ? L("⏹ أوقفه المستخدم.", "⏹ Stopped by the user.") :
            done ? L("✅ الوكيل يرى أن الهدف تحقق، فتأكد بنفسك.", "✅ The agent says the goal is met — please verify.") :
                   L("⚠ توقف دون تأكيد تحقق الهدف.", "⚠ Stopped without confirming the goal."));
        } catch (e) { lines.push("⚠ " + (e && e.message || e)); }
        running = false; label();
        say(lines);
        if (before !== null) { bUndo.disabled = false; bUndo.style.opacity = "1"; }
      };
    }
  };
})();
'''
MECH = r'''/* ZV-AGENT-MECH V1 */
(function () {
  var C = window.ZVAgentCore, L = C.L;
  function compact(o) {
    var out = {};
    Object.keys(o).forEach(function (k) { var v = o[k]; if (v === undefined || v === null || v === false || (typeof v === "number" && !isFinite(v))) return; out[k] = v; });
    return out;
  }
  function allowedTypes() {
    var seen = {}, out = [];
    TYPES.slice(0, 45).concat(bodies.map(function (b) { return b.type; })).forEach(function (t) { if (t && !seen[t]) { seen[t] = 1; out.push(t); } });
    return out;
  }
  function scene() { var s = serialize(); s.bodies = s.bodies.map(compact); return s; }
  async function measure() {
    var n = bodies.length, rec = [], i, k;
    for (i = 0; i < n; i++) rec.push({ i: i, type: bodies[i].type, x0: bodies[i].x, y0: bodies[i].y, mx: 0, my: 0, ws: 0, wm: 0, c: 0, sf: null });
    for (k = 0; k < 15; k++) {
      await C.sleep(200);
      if (bodies.length !== n) break;
      for (i = 0; i < n; i++) {
        var b = bodies[i], r = rec[i], w = Math.abs(b.w || 0);
        r.mx = Math.max(r.mx, Math.abs(b.x - r.x0)); r.my = Math.max(r.my, Math.abs(b.y - r.y0));
        r.ws += w; r.wm = Math.max(r.wm, w); r.c++;
        if (b.str && isFinite(b.str.sf)) r.sf = r.sf === null ? b.str.sf : Math.min(r.sf, b.str.sf);
      }
    }
    var warnings = [], parts = [];
    rec.forEach(function (r) {
      var b = bodies[r.i]; if (!b) return;
      var avg = r.c ? r.ws / r.c : 0, rpm = avg * 60 / (2 * Math.PI);
      var p = { i: r.i, type: r.type, avg_rpm: +rpm.toFixed(1), max_rpm: +(r.wm * 60 / (2 * Math.PI)).toFixed(1), moved_px: +Math.max(r.mx, r.my).toFixed(0) };
      if (r.sf !== null) p.safety_factor = +r.sf.toFixed(2);
      parts.push(p);
      if (!isFinite(b.x) || !isFinite(b.y)) warnings.push("nan_position:" + r.i + ":" + r.type);
      else if (b.x < -60 || b.x > W + 60 || b.y < -60 || b.y > H + 60) warnings.push("off_screen:" + r.i + ":" + r.type);
      if ((r.type === "motor" || r.type === "dc_motor") && (b.rpm || b.volt) && r.c && avg < 0.01) warnings.push("motor_not_turning:" + r.i);
      if (r.sf !== null && r.sf < 1) warnings.push("overloaded:" + r.i + ":" + r.type + ":sf=" + r.sf.toFixed(2));
    });
    return { seconds: 3, parts: parts, warnings: warnings };
  }
  C.install({
    title: function () { return L("وكيل المختبر الميكانيكي", "Mechanical lab agent"); },
    hint: function () { return L("مثال: محرك يدير ترساً يحرّك جريدة بسرعة معقولة", "e.g. a motor driving a gear that moves a rack at a sensible speed"); },
    max: 5, maxPrompt: 19000,
    transport: function (id, p) { Android.askAi(id, "agent_mechanical", p); },
    snapshot: function () { return JSON.stringify(serialize()); },
    restore: function (s) {
      var o = JSON.parse(s);
      if (!o.bodies || !o.bodies.length) { bodies = []; sel = null; try { hideProps(); } catch (e) {} } else loadScene(o);
    },
    hasState: function (o) { return !!(o && Array.isArray(o.bodies) && o.bodies.length); },
    apply: function (o) { try { pushUndo(); } catch (e) {} return loadScene(o) ? true : L("المشهد المقترح غير صالح.", "The proposed scene is invalid."); },
    measure: measure,
    brief: function (r) {
      return r.warnings.length ? "⚠ " + r.warnings.slice(0, 4).join(" · ") : "✔ " + r.parts.length + " " + L("عناصر تعمل بلا تحذيرات", "parts, no warnings");
    },
    prompt: function (goal, round, max, readings, hist) {
      var s = JSON.stringify(scene());
      return "You are an autonomous mechanical-engineering agent inside a 2D mechanics simulator. Think in the user's language.\n" +
        "GOAL: " + goal + "\nRound " + round + " of " + max + ".\n" +
        "Reply with ONE JSON object and nothing else (no markdown): {\"done\":true|false,\"report\":\"one short sentence\",\"v\":5,\"g\":9.8,\"bodies\":[...]}.\n" +
        "\"bodies\" is the COMPLETE scene in exactly the same schema as the CURRENT SCENE below (keep that schema: x,y,size,rpm,k,rest,len,th,fixed,ex,ey and link attachments at/bt as {i:index,d,a} where i is the index in the bodies array). Keep working parts and indices; change only what the goal or the warnings require.\n" +
        "If the measurements prove the goal is met, reply {\"done\":true,\"report\":\"...\"} without bodies. Never say done before you have measurements.\n" +
        "Allowed types: " + allowedTypes().join("|") + ". Canvas " + Math.round(W) + "x" + Math.round(H) + " px (x right, y down). Meshing gears: centre distance about the sum of both radii + 8. Only motors set rpm. fixed=true pins a part. Rods (rod/belt/chain) run from (x,y) to (ex,ey) and attach to a part when their end lies inside it.\n" +
        "MEASUREMENTS of the current scene over 3 seconds (null on round 1): " + JSON.stringify(readings) + "\n" +
        "PREVIOUS REPORTS: " + JSON.stringify(hist) + "\n" +
        "CURRENT SCENE: " + s;
    }
  });
})();
'''
ARCH = r'''/* ZV-AGENT-ARCH V1 */
(function () {
  var C = window.ZVAgentCore, L = C.L;
  function ov(a, b) { var w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x), h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y); return w > 0.05 && h > 0.05 ? w * h : 0; }
  function adj(a, b) {
    var E = 0.06, sx = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x), sy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
    if ((Math.abs(a.x + a.w - b.x) < E || Math.abs(b.x + b.w - a.x) < E) && sy >= 0.8) return true;
    if ((Math.abs(a.y + a.h - b.y) < E || Math.abs(b.y + b.h - a.y) < E) && sx >= 0.8) return true;
    return false;
  }
  function check(Ly) {
    var R = Ly.rooms, warnings = [], total = 0, i, j, bad = 0;
    R.forEach(function (r) { total += r.w * r.h; });
    var box = Ly.w * Ly.h, cov = box ? total / box : 0;
    for (i = 0; i < R.length; i++) for (j = i + 1; j < R.length; j++) { var o = ov(R[i], R[j]); if (o > 0) warnings.push("overlap:" + R[i].n + "/" + R[j].n + ":" + o.toFixed(1) + "m2"); }
    if (cov < 0.97) warnings.push("gaps:coverage=" + (cov * 100).toFixed(0) + "%");
    R.forEach(function (r) {
      var a = r.w * r.h, mn = Math.min(r.w, r.h);
      if (r.t !== "corridor" && r.t !== "stairs" && mn < 1.5) warnings.push("narrow:" + r.n);
      if ((r.t === "bed" || r.t === "master") && a < 9) warnings.push("bedroom_small:" + r.n + ":" + a.toFixed(1));
      if (r.t === "bath" && (a < 3 || a > 6)) warnings.push("bath_size:" + r.n + ":" + a.toFixed(1));
    });
    var entry = R.filter(function (r) { return r.entry; })[0];
    if (!entry) warnings.push("no_entry_room"); else if (Math.abs(entry.y + entry.h - Ly.h) > 0.06) warnings.push("entry_not_on_bottom_edge:" + entry.n);
    var start = entry || R[0], seen = {}, q = [start]; seen[R.indexOf(start)] = 1;
    while (q.length) { var c = q.shift(); R.forEach(function (r, k) { if (!seen[k] && adj(c, r)) { seen[k] = 1; q.push(r); } }); }
    R.forEach(function (r, k) { if (!seen[k]) warnings.push("disconnected:" + r.n); });
    R.forEach(function (r) {
      if (r.t !== "bath") return;
      var ok = R.some(function (o2) { return o2 !== r && /bed|master|corridor|hall|living/.test(o2.t) && adj(r, o2); });
      if (!ok) warnings.push("bath_isolated:" + r.n);
    });
    return { size: Ly.w + "x" + Ly.h + " m", coverage: +(cov * 100).toFixed(0) + "%", rooms: R.map(function (r) { return { n: r.n, t: r.t, area_m2: +(r.w * r.h).toFixed(1) }; }), warnings: warnings };
  }
  C.install({
    title: function () { return L("وكيل المخططات المعمارية", "Architecture agent"); },
    hint: function () { return L("مثال: شقة 3 غرف نوم بصالة واسعة وحمامين", "e.g. a 3-bedroom flat with a large living room and two baths"); },
    max: 4,
    transport: function (id, p) { Android.askAi(id, "architecture", p); },
    snapshot: function () { return JSON.stringify(plan ? { layout: plan.layout, type: plan.type } : null); },
    restore: function (s) { var o = JSON.parse(s); if (o) { plan = o; redraw(); setEdit(true); } else { $("new-btn").onclick(); } },
    hasState: function (o) { return !!(o && Array.isArray(o.rooms)); },
    apply: function (o) {
      var Ly = normalizeLayout(o);
      if (!Ly) return L("مخطط غير صالح (أبعاد أو غرف خارج الحدود).", "Invalid layout (sizes or rooms out of range).");
      setPlan(Ly, (plan && plan.type) || $("o-type").value, "agent"); return true;
    },
    measure: async function () { await C.sleep(150); return check(plan.layout); },
    brief: function (r) { return r.warnings.length ? "⚠ " + r.warnings.slice(0, 4).join(" · ") : "✔ " + r.rooms.length + " " + L("غرف، فحص آلي سليم", "rooms, checks pass"); },
    prompt: function (goal, round, max, readings, hist) {
      var fix = readings && readings.warnings.length ? " — أصلح هذه الملاحظات الآلية: " + readings.warnings.join("; ") : "";
      var base = aiPrompt(goal + fix, readOpts(goal), !!plan);
      return base + "\n\nوضع الوكيل (يلغي صيغة الإخراج أعلاه): الجولة " + round + " من " + max + ". أعد كائن JSON واحداً فقط: " +
        "{\"done\":true|false,\"report\":\"جملة قصيرة بلغة الطلب\",\"w\":..,\"h\":..,\"rooms\":[...]} حيث w وh وrooms هي المخطط الكامل بنفس الصيغة أعلاه. " +
        "إن كان المخطط الحالي يحقق الطلب ونتائج الفحص الآلي سليمة فأعد {\"done\":true,\"report\":\"...\"} فقط.\n" +
        "نتائج الفحص الآلي للمخطط الحالي (null في الجولة الأولى): " + JSON.stringify(readings) + "\nتقارير سابقة: " + JSON.stringify(hist);
    }
  });
})();
'''
FLIGHT = r'''/* ZV-AGENT-FLIGHT V1 */
(function () {
  var C = window.ZVAgentCore, L = C.L;
  function vals() {
    var o = { parts: {} };
    SLOTS.forEach(function (s) { var e = $("sel-" + s[0]); if (e) o.parts[s[0]] = e.value; });
    var b = $("sel-body"); if (b) o.body = b.value;
    return o;
  }
  function setVals(o) {
    var f = $("sel-frame"); if (f && o.parts && o.parts.frame) f.value = o.parts.frame;
    syncMode();
    SLOTS.forEach(function (s) { var k = s[0], e = $("sel-" + k); if (k !== "frame" && e && o.parts && o.parts[k] !== undefined) { e.value = o.parts[k]; try { saved[curMode][k] = o.parts[k]; } catch (x) {} } });
    var b = $("sel-body"); if (b && o.body !== undefined) b.value = o.body;
    updatePlane();
  }
  var invalid = [];
  function catalog() {
    var out = {};
    SLOTS.forEach(function (s) {
      var k = s[0], cat = k === "frame" ? PARTS.frame : partsFor(k);
      if (!cat) return;
      out[k] = Object.keys(cat).map(function (key) { return key + "=" + String((cat[key] && cat[key].n) || "").slice(0, 26); }).join(", ");
    });
    return out;
  }
  C.install({
    title: function () { return L("وكيل مهندس الطيران", "Flight engineer agent"); },
    hint: function () { return L("مثال: طائرة تدريب تطير 15 دقيقة بتيار آمن", "e.g. a trainer plane that flies 15 minutes within safe current"); },
    max: 5,
    transport: function (id, p) { Android.askAi(id, p); },
    snapshot: function () { return JSON.stringify(vals()); },
    restore: function (s) { setVals(JSON.parse(s)); },
    hasState: function (o) { return !!(o && o.parts && typeof o.parts === "object"); },
    apply: function (o) {
      invalid = [];
      var fv = o.parts.frame;
      if (fv && !PARTS.frame[fv]) { invalid.push("frame:" + fv); }
      var f = $("sel-frame"); if (fv && PARTS.frame[fv]) f.value = fv;
      syncMode();
      var bd = +(o.body || o.parts.body), bs = $("sel-body");
      if (bs && bd >= 40 && bd <= 150) {
        var best = bs.options[0].value, dmin = 1e9;
        Array.prototype.forEach.call(bs.options, function (op) { var d = Math.abs(+op.value - bd); if (d < dmin) { dmin = d; best = op.value; } });
        bs.value = best;
      }
      SLOTS.forEach(function (s) {
        var k = s[0], v = o.parts[k], cat = partsFor(k);
        if (k === "frame" || !v) return;
        if (cat && cat[v]) { $("sel-" + k).value = v; try { saved[curMode][k] = v; } catch (x) {} } else invalid.push(k + ":" + v);
      });
      updatePlane(); return true;
    },
    measure: async function () {
      await C.sleep(200);
      var r = compute(), out = {}, warnings = [], notes = [];
      Object.keys(r).forEach(function (k) { var v = r[k]; if (typeof v === "number" && isFinite(v)) out[k] = +v.toFixed(3); });
      (r.warnings || []).forEach(function (w) { if (w.k === "bad") warnings.push(w.t); else if (w.k === "meh") notes.push(w.t); });
      invalid.forEach(function (x) { warnings.push("invalid_part_key:" + x); });
      out.type = r.type; out.warnings = warnings; out.notes = notes.slice(0, 6);
      return out;
    },
    brief: function (r) {
      var core = "twr=" + (r.twr !== undefined ? r.twr : "?") + " · " + (r.timeMin !== undefined ? r.timeMin + "min" : "");
      return r.warnings.length ? "⚠ " + r.warnings.slice(0, 3).join(" · ") : "✔ " + core;
    },
    prompt: function (goal, round, max, readings, hist) {
      return "أنت مهندس طيران وكيل يعمل داخل ورشة تصميم الطائرات المسيّرة. الهدف: " + goal + "\nالجولة " + round + " من " + max + ".\n" +
        "اختر القطع بالمفاتيح الإنجليزية فقط من الكتالوج الحالي (المفتاح=الاسم). إذا غيّرت frame فستتبدل قوائم القطع الأخرى في الجولة التالية، فاختر frame أولاً ثم صحّح بقية القطع بعد رؤية القوائم الجديدة.\n" +
        "الكتالوج الحالي: " + JSON.stringify(catalog()) + "\n" +
        "قواعد: ESC أكبر من تيار المحرك بـ20%، والبطارية تتحمل التيار، وعدد خلايا البطارية ضمن المسموح للمحرك، وTWR للطائرة ≥ 0.5 وللكوادكوبتر ≥ 1.5. لو frame=human أضف body بوزن الشخص بالكغ.\n" +
        "القطع المختارة حالياً: " + JSON.stringify(vals()) + "\n" +
        "قياسات الحساب الهندسي للتصميم الحالي (null في الجولة الأولى): " + JSON.stringify(readings) + "\nتقارير سابقة: " + JSON.stringify(hist) + "\n" +
        "أعد كائن JSON واحداً فقط بلا markdown: {\"done\":true|false,\"report\":\"جملة قصيرة\",\"parts\":{\"frame\":\"...\",\"wing\":\"...\",...},\"body\":75}. " +
        "إن كانت القياسات تثبت تحقق الهدف بلا تحذيرات فأعد {\"done\":true,\"report\":\"...\"} بدون parts. لا تقل done قبل أن ترى قياسات.";
    }
  });
})();
'''
ROBOT = r'''/* ZV-AGENT-ROBOT V1 */
(function () {
  var C = window.ZVAgentCore, L = C.L;
  function snap() {
    return JSON.stringify({ frame: FRC, parts: stack.map(function (id) { var p = S[id].pos; return [id, instV[id].id, [p.x, p.y, p.z]]; }), code: ($("code") || {}).value || "" });
  }
  function catalog() {
    var by = {};
    VS.forEach(function (o) { o.st.forEach(function (t) { (by[t] = by[t] || []).push(o.id + "=" + String(o.n).replace(/\s+[A-Za-z].*$/, "").slice(0, 22)); }); });
    return by;
  }
  C.install({
    title: function () { return L("وكيل ورشة الروبوتات", "Robot workshop agent"); },
    hint: function () { return L("مثال: روبوت بعجلات يحمل صندوقاً ويمشي بثبات", "e.g. a wheeled robot that carries a box steadily"); },
    max: 4, maxPrompt: 19000,
    transport: function (id, p) { Android.askAi(id, "robot_workshop_engineer", p); },
    snapshot: snap,
    restore: function (s) {
      var d = JSON.parse(s);
      if (!d.frame || !SLF[d.frame]) { clearAll(); return; }
      switchFrame(d.frame); d.parts.forEach(function (p) { put(p[0], p[1], p[2]); });
      if ($("code")) $("code").value = d.code || "";
      updateUI(); autoWireSoon();
    },
    hasState: function (o) { return !!(o && (o.frame || Array.isArray(o.parts) || o.script)); },
    apply: function (o) {
      if (o.frame || Array.isArray(o.parts)) aiServerBuild({ frame: o.frame, parts: o.parts || [], message: o.report || "" });
      if (o.script && String(o.script).trim()) { $("code").value = String(o.script); aiParts(String(o.script)); updateUI(); }
      return true;
    },
    measure: async function () {
      for (var w = 0; w < 34 && flights.length; w++) await C.sleep(300);
      await C.sleep(1200);
      var r = analyze(), out = { frame: FRC, installed: stack.length, errors: r.e.slice(0, 8), notes: r.w.slice(0, 6) };
      if (r.ph) { out.mass_kg = +r.ph.M.toFixed(2); out.balance_margin_cm = +(Math.min(r.ph.mx, r.ph.mz) * 30).toFixed(0); }
      out.warnings = r.e.slice(0, 8);
      return out;
    },
    brief: function (r) { return r.warnings.length ? "⚠ " + r.warnings.slice(0, 3).join(" · ") : "✔ " + r.installed + " " + L("قطعة، بلا أخطاء", "parts, no errors"); },
    prompt: function (goal, round, max, readings, hist) {
      return "أنت مهندس روبوتات وكيل داخل ورشة تصنيع الروبوتات. الهدف: " + goal + "\nالجولة " + round + " من " + max + ".\n" +
        "الهياكل المتاحة frame: wheel (بعجلات) | drone (درون) | quad (رباعي الأرجل) | human (بشري) | arm (ذراع صناعية).\n" +
        "parts: مصفوفة معرّفات قطع من الكتالوج (المعرّف=الاسم) مجمّعة حسب نوع الخانة؛ اختر قطعة واحدة لكل نوع خانة، والخانات الأساسية الناقصة تُملأ افتراضياً.\n" +
        "الكتالوج: " + JSON.stringify(catalog()) + "\n" +
        "script (اختياري): برنامج بأسلوب Arduino داخل void setup(){} و void loop(){} بأوامر walk(n) turn(deg) wave() nod() look() talk(\"..\") led() fly(n) land() delay(ms) listen().\n" +
        "التصميم الحالي: " + snap() + "\n" +
        "قياسات التحليل الهندسي للتصميم الحالي (null في الجولة الأولى): " + JSON.stringify(readings) + "\nتقارير سابقة: " + JSON.stringify(hist) + "\n" +
        "أعد كائن JSON واحداً فقط بلا markdown: {\"done\":true|false,\"report\":\"جملة قصيرة\",\"frame\":\"wheel\",\"parts\":[\"id\",...],\"script\":\"...\"}. " +
        "إن أثبتت القياسات خلوّ التصميم من الأخطاء وتحقق الهدف فأعد {\"done\":true,\"report\":\"...\"} فقط. لا تقل done قبل أن ترى قياسات.";
    }
  });
})();
'''

def find_one(pattern):
    p = glob.glob(pattern, recursive=True)
    return p[0] if len(p) == 1 else None

def read(p):
    with open(p, encoding="utf-8") as f: return f.read()

def write(p, t):
    with open(p, "w", encoding="utf-8", newline="\n") as f: f.write(t)

done, skipped = [], []

def patch(label, path, mark, fn, optional=False):
    if not path:
        skipped.append(label + ": الملف غير موجود"); return
    t = read(path)
    if mark in t:
        skipped.append(label + ": مطبّق مسبقاً"); return
    n = fn(t)
    if n is None and optional:
        skipped.append(label + ": موضع الحقن غير موجود (تُرك كما هو)"); return
    if n is None:
        sys.exit("labs_agents_patch: لم أجد موضع الحقن في " + label + " (تغيّر هيكل الملف؟) — أوقفت بأمان.")
    write(path, n); done.append(label)

# 1) المختبر الميكانيكي
def mech(t):
    i = t.rfind("</body>")
    if i < 0: return None
    return t[:i] + "<script>\n" + CORE + "\n" + MECH + "\n</script>\n" + t[i:]
patch("المختبر الميكانيكي (mech_sim.html)", find_one("**/assets/mech_sim.html"), "ZV-AGENT-MECH V1", mech)

# 1b) إصلاح جسر Kotlin للمختبر الميكانيكي: الخادم يشترط deviceId
KT_OLD = """                    val body = JSONObject()
                        .put("licenseKey", key)
                        .put("mode", mode)
                        .put("prompt", payload)
                        .put("cost", 1)"""
KT_NEW = """                    val zvSel = com.zevorix.assistant.data.AiSettings.selectedProvider()
                    val zvOrd = if (com.zevorix.assistant.data.AiSettings.fallbackEnabled()) listOf(zvSel) + com.zevorix.assistant.data.AiProvider.values().filter { it != zvSel } else listOf(zvSel)
                    val zvNames = zvOrd.map { it.name.lowercase() }
                    val body = JSONObject()
                        .put("licenseKey", key)
                        .put("deviceId", com.zevorix.assistant.data.CreditsManager.currentDeviceId())
                        .put("provider", zvNames.first())
                        .put("providers", org.json.JSONArray(zvNames))
                        .put("mode", mode)
                        .put("prompt", payload)
                        .put("cost", 1)"""
def mech_kt(t):
    return t.replace(KT_OLD, KT_NEW) if t.count(KT_OLD) == 1 else None
patch("جسر Kotlin للميكانيكا (deviceId)", find_one("**/MechSimulatorActivity.kt"), "zvSel = com.zevorix", mech_kt, optional=True)

# 2) العمارة
def arch(t):
    i = t.rfind("})();")
    if i < 0: return None
    return t[:i] + "\n" + CORE + "\n" + ARCH + "\n" + t[i:]
patch("ورشة العمارة (architecture_lab.js)", find_one("**/assets/architecture_lab.js"), "ZV-AGENT-ARCH V1", arch)

# 3) الطيران
def flight(t):
    m = None
    for m in re.finditer(r"\nloop\(\);\s*\n\}\s*\n</script>", t): pass
    if not m: return None
    i = m.start() + len("\nloop();")
    return t[:i] + "\n" + CORE + "\n" + FLIGHT + "\n" + t[i:]
patch("ورشة الطيران (flight_sim.html)", find_one("**/assets/flight_sim.html"), "ZV-AGENT-FLIGHT V1", flight)

# 4) الروبوتات
def robot(t):
    a = "  Array.prototype.forEach.call(document.querySelectorAll('.chip')"
    if t.count(a) != 1: return None
    return t.replace(a, CORE + "\n" + ROBOT + "\n" + a)
rp = None
for c in (os.path.join(os.getcwd(), "robot_lab.html"), os.path.join(HERE, "robot_lab.html")):
    if os.path.isfile(c): rp = c; break
patch("ورشة الروبوتات (robot_lab.html)", rp, "ZV-AGENT-ROBOT V1", robot)

print(">> AGENTS V1")
for d in done: print("   + " + d)
for s in skipped: print("   = " + s)
if any("robot_lab" in d for d in done):
    print("   ! أعد تشغيل robot_patch.py الآن ليُضمَّن الوكيل في تطبيق الروبوت.")
