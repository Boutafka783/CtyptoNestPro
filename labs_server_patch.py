#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
labs_server_patch.py
--------------------
يربط ورش: الروبوت / الطيران / العمارة / الميكانيكا / الجسور / المخططات
بالمسار الجديد POST /api/ai/lab في index.js (نفس نمط ورشة الإلكترونيات).

ما يفعله (كله idempotent، آمن للتشغيل أكثر من مرة):
  1) ينشئ LabServerAi.kt  : عميل HTTP يرسل licenseKey/deviceId/المزوّد إلى /api/ai/lab
  2) يحقن askLab(...) داخل `inner class Bridge` في Activity كل ورشة
     (نتيجته تصل عبر window.onAiResult نفسها فلا تتغير واجهات الورش)
  3) يحقن JS في صفحة كل ورشة يحوّل نداءات askAi (generate/explain/fix/code)
     إلى askLab عند الوضع السحابي، ويترك الذكاء المحلي كما هو.

الاستخدام:   python labs_server_patch.py [مسار_المشروع]
يُشغَّل مرتين في Build.yml: بعد Local AI pass 1 (قبل robot_patch لأن صفحة الروبوت
تُضغط داخل Kotlin)، وبعد Local AI pass 2 (حين تكون كل الـActivities قد وُلدت).
"""
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.getcwd())
MARK = "/*LAB_SERVER*/"
HTML_MARK = "<!--LAB_SERVER-->"
APP_PKG = "com.zevorix.assistant"
SKIP_DIRS = {".git", "build", ".gradle", "node_modules", ".idea", ".circuit_patch_backup"}

# كلمة في اسم الملف  ->  اسم الورشة في الخادم
LAB_KEYWORDS = [
    ("robot", "robot"),
    ("architect", "architecture"),
    ("flight", "aerospace"),
    ("aero", "aerospace"),
    ("mech", "mechanical"),
    ("bridge", "bridge"),
    ("blueprint", "blueprint"),
]
EXCLUDE = ("circuit", "proteus", "usb", "bridgeadapter")

LOG, FAILED = [], []


def log(status, msg):
    LOG.append((status, msg))
    print("[%s] %s" % (status, msg))


def read(p):
    with open(p, "r", encoding="utf-8") as f:
        return f.read()


def write(p, s):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def rel(p):
    return os.path.relpath(p, ROOT)


def walk(ext):
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for fn in files:
            if fn.endswith(ext):
                yield os.path.join(d, fn)


def lab_of(filename):
    low = filename.lower()
    if any(x in low for x in EXCLUDE):
        return None
    for kw, lab in LAB_KEYWORDS:
        if kw in low:
            return lab
    return None


def package_of(s):
    m = re.search(r"^\s*package\s+([\w.]+)\s*$", s, re.M)
    return m.group(1) if m else None


# ---------------------------------------------------------------- Kotlin
KT_CLIENT = '''package com.zevorix.assistant

import com.zevorix.assistant.BuildConfig
import com.zevorix.assistant.data.AiProvider
import com.zevorix.assistant.data.AiSettings
import com.zevorix.assistant.data.CreditsManager
import com.zevorix.assistant.data.LicenseManager
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

/** عميل موحّد لورش الروبوت/الطيران/العمارة/الميكانيكا/الجسور/المخططات → POST /api/ai/lab */
object LabServerAi {
    private val http: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(30, TimeUnit.SECONDS)
            .readTimeout(120, TimeUnit.SECONDS)
            .writeTimeout(60, TimeUnit.SECONDS)
            .callTimeout(130, TimeUnit.SECONDS)
            .build()
    }

    @Volatile private var busy = false

    private fun backendBase(): String {
        val raw = BuildConfig.VIDEO_SERVER_URL.trim()
        if (raw.isBlank()) return ""
        val withScheme = if (raw.startsWith("http://") || raw.startsWith("https://")) raw else "https://" + raw
        return withScheme.replace("/api/generate-video", "").removeSuffix("/api").trimEnd('/')
    }

    private val labs = setOf("aerospace", "architecture", "robot", "mechanical", "bridge", "blueprint")
    private val modes = setOf("generate", "explain", "fix", "code", "ask", "build",
        "humanoid_tutor", "robot_workshop_engineer", "robot_workshop_control", "robot_builder")

    fun ask(lab: String, mode: String, payload: String, lang: String): Pair<Boolean, String> {
        val ar = lang != "en"
        fun m(a: String, e: String) = if (ar) a else e
        if (lab !in labs || mode !in modes) return false to m("طلب غير صالح.", "Invalid request.")
        if (payload.isBlank() || payload.length > 20_000) return false to m("النص فارغ أو طويل جداً.", "The text is empty or too long.")
        val base = backendBase()
        if (base.isEmpty()) return false to m("عنوان السيرفر غير مضبوط.", "Server URL is not configured.")
        // Same fallback as the normal chat: without a license the server still decides (free mode / free models / 401),
        // instead of the lab refusing locally with "No active license".
        val key = LicenseManager.getBackendKey().ifBlank {
            if (!com.zevorix.assistant.data.PaymentConfigManager.isPaymentEnabled.value) "FREE_MODE" else "POINTS_MODE"
        }
        val did = CreditsManager.currentDeviceId()
        if (did.isEmpty()) return false to m("معرّف الجهاز غير جاهز بعد.", "Device id is not ready yet.")
        if (busy) return false to m("هناك طلب قيد التنفيذ، انتظر قليلاً.", "A request is already running.")
        busy = true
        try {
            val selected = AiSettings.selectedProvider()
            val ordered = if (AiSettings.fallbackEnabled()) listOf(selected) + AiProvider.values().filter { it != selected } else listOf(selected)
            val names = ordered.map { it.name.lowercase() }
            val body = JSONObject()
                .put("licenseKey", key).put("deviceId", did)
                .put("provider", names.first()).put("providers", JSONArray(names))
                .put("lab", lab).put("mode", mode).put("prompt", payload)
                .put("lang", if (ar) "ar" else "en")
            val req = Request.Builder().url(base + "/api/ai/lab")
                .post(body.toString().toRequestBody("application/json; charset=utf-8".toMediaType())).build()
            http.newCall(req).execute().use { r ->
                val text = r.body?.string().orEmpty()
                if (r.code !in 200..299) {
                    return false to when (r.code) {
                        402 -> m("رصيدك غير كافٍ.", "Not enough credits.")
                        401, 403 -> m("الترخيص غير صالح.", "License is not valid.")
                        404 -> m("السيرفر لا يدعم هذه الميزة بعد، حدّثه.", "The server does not support this yet — update it.")
                        422 -> m("لم ينتج الذكاء الاصطناعي تصميماً صالحاً، أعد المحاولة.", "The AI did not return a valid design, try again.")
                        429 -> m("طلبات كثيرة، حاول بعد قليل.", "Too many requests, try again shortly.")
                        else -> m("خطأ من السيرفر (", "Server error (") + r.code + ")"
                    }
                }
                val out = JSONObject(text).optString("text", "").trim()
                return if (out.isEmpty()) false to m("وصل رد فارغ من الذكاء الاصطناعي.", "The AI returned an empty reply.") else true to out
            }
        } catch (e: IOException) {
            return false to m("تعذّر الاتصال بالسيرفر، تحقق من الإنترنت.", "Could not reach the server — check your connection.")
        } catch (e: Exception) {
            return false to m("رد غير مفهوم من السيرفر.", "Unreadable server reply.")
        } finally {
            busy = false
        }
    }
}
'''

KT_BRIDGE = '''
    __MARK__
    @JavascriptInterface
    fun askLab(requestId: String, lab: String, mode: String, payload: String, lang: String) {
        Thread {
            var ok = false
            var text = ""
            try {
                val r = LabServerAi.ask(lab, mode, payload, lang)
                ok = r.first
                text = r.second
            } catch (e: Throwable) {
                text = "Unexpected error."
            }
            val js = "window.onAiResult(" + org.json.JSONObject.quote(requestId) + "," + ok + "," + org.json.JSONObject.quote(text) + ")"
            runOnUiThread { __WV__?.evaluateJavascript(js, null) }
        }.start()
    }
'''


def detect_webview_name(s):
    m = re.search(r"(?:var|val)\s+(\w+)\s*(?::\s*WebView\??|=\s*WebView\(|=\s*findViewById<WebView>)", s)
    return m.group(1) if m else "webView"


def ensure_import(s, imp):
    if ("import " + imp) in s:
        return s
    pm = re.search(r"^\s*package\s+[\w.]+\s*$", s, re.M)
    return (s[:pm.end()] + "\n\nimport " + imp + s[pm.end():]) if pm else ("import " + imp + "\n" + s)


def create_client(kt_files):
    # نضع الملف بجانب CircuitSimulatorActivity.kt (حزمة التطبيق الأساسية)
    target_dir = None
    for p in kt_files:
        if os.path.basename(p) == "CircuitSimulatorActivity.kt":
            target_dir = os.path.dirname(p)
            break
    if target_dir is None:
        for p in kt_files:
            if package_of(read(p)) == APP_PKG:
                target_dir = os.path.dirname(p)
                break
    if target_dir is None:
        target_dir = os.path.join(ROOT, "app", "src", "main", "java", *APP_PKG.split("."))
        os.makedirs(target_dir, exist_ok=True)
    path = os.path.join(target_dir, "LabServerAi.kt")
    if os.path.isfile(path) and "object LabServerAi" in read(path):
        return path
    write(path, KT_CLIENT)
    log("OK", "created %s" % rel(path))
    return path


def patch_activities():
    kt_files = list(walk(".kt"))
    cands = []
    for p in kt_files:
        name = os.path.basename(p)
        lab = lab_of(name)
        if not lab:
            continue
        s = read(p)
        if re.search(r"inner\s+class\s+Bridge\b", s):
            cands.append(p)
    if not cands:
        log("SKIP", "no lab Activity with `inner class Bridge` found yet (will be picked up on a later run)")
        return
    create_client(kt_files)
    for p in cands:
        s = read(p)
        if MARK in s or "fun askLab(" in s:
            continue
        m = re.search(r"inner\s+class\s+Bridge\b[^{]*\{", s)
        block = KT_BRIDGE.replace("__MARK__", MARK).replace("__WV__", detect_webview_name(s))
        s = s[:m.end()] + block + s[m.end():]
        s = ensure_import(s, "android.webkit.JavascriptInterface")
        if package_of(s) != APP_PKG:
            s = ensure_import(s, APP_PKG + ".LabServerAi")
        write(p, s)
        log("OK", "askLab injected into %s" % rel(p))


# ---------------------------------------------------------------- HTML
JS_BLOCK = r'''
<script>
__MARK__
(function () {
  var LAB = '__LAB__', BR = '__BRIDGE__';
  var MAP = { generate: 'generate', explain: 'explain', fix: 'fix', code: 'code',
              arduino_code: 'code', generate_mechanical: 'generate', explain_mechanical: 'explain',
              ask: 'ask', build: 'build', humanoid_tutor: 'humanoid_tutor', robot_workshop_engineer: 'robot_workshop_engineer',
              robot_workshop_control: 'robot_workshop_control', robot_builder: 'robot_builder' };
  function lang() {
    try { var b = window[BR]; if (b && typeof b.isArabic !== 'undefined') return b.isArabic() ? 'ar' : 'en'; } catch (e) {}
    return (document.documentElement.lang || 'ar').toLowerCase().indexOf('en') === 0 ? 'en' : 'ar';
  }
  function install() {
    if (window.__labServerInstalled) return;
    window.__labServerInstalled = true;
    var prev = window.__aiRoute;
    window.__aiRoute = function () {
      var a = Array.prototype.slice.call(arguments);
      var b = window[BR];
      var local = false;
      try { local = localStorage.getItem('ai_mode') === 'local'; } catch (e) {}
      if (!local && b && typeof b.askLab !== 'undefined' && a.length >= 3 && MAP[String(a[1])]) {
        return b.askLab(String(a[0]), LAB, MAP[String(a[1])], String(a[2]), lang());
      }
      if (prev) return prev.apply(window, a);
      return b.askAi.apply(b, a);
    };
  }
  /* بعد تحميل كل السكربتات، حتى لو عرّف Local AI نفس الدالة لاحقاً */
  if (document.readyState === 'complete') install();
  else window.addEventListener('load', install);
  window.LAB_NAME = LAB;
})();
</script>
'''


def patch_html():
    for p in walk(".html"):
        name = os.path.basename(p)
        lab = lab_of(name)
        if not lab:
            continue
        s = read(p)
        if MARK in s or HTML_MARK in s:
            continue
        if "askAi" not in s and "__aiRoute" not in s:
            log("SKIP", "%s has no AI calls (askAi) — nothing to redirect" % rel(p))
            continue
        bridge = "Android"
        mb = re.search(r"\b([A-Za-z_]\w*)\.askAi\s*\(", s)
        if mb and mb.group(1) != "window":
            bridge = mb.group(1)
        # صفحات لم يمسّها Local AI: نحوّل النداء المباشر إلى __aiRoute كي يعمل التحويل
        s = re.sub(r"(?:window\.)?\b%s\.askAi\s*\(" % re.escape(bridge), "window.__aiRoute(", s)
        js = JS_BLOCK.replace("__MARK__", MARK).replace("__LAB__", lab).replace("__BRIDGE__", bridge)
        s = s.replace("</body>", js + "</body>", 1) if "</body>" in s else s + js
        write(p, s)
        log("OK", "%s -> lab '%s' patched" % (rel(p), lab))


def main():
    print("Project root:", ROOT)
    patch_activities()
    patch_html()
    print("\n==== SUMMARY ====")
    if FAILED:
        print("Failed:", ", ".join(sorted(set(FAILED))))
        sys.exit(1)


if __name__ == "__main__":
    main()
