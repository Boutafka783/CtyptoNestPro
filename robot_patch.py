#!/usr/bin/env python3
"""يقرأ robot_lab.html، يضغطه (zip) ويشفّره (base64)، ثم يولّد RobotStudioActivity.kt
ويضيف الزر في MainScreen.kt ويسجّل الـ Activity في AndroidManifest.xml."""
import base64, io, os, re, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(HERE, "robot_lab.html")
DEFAULT_PKG = "com.zevorix.assistant"
CHUNK = 8000  # مقاطع آمنة لـ Kotlin  # Robot Lab PRO V48 ADVANCED ENGINEERING  # حد ثابت النص في JVM هو 65535 بايت، فنقسم البيانات إلى قطع

# ---------- 1) قراءة HTML وضغطه وتشفيره ----------
if not os.path.isfile(HTML):
    sys.exit("ERROR: robot_lab.html غير موجود بجانب robot_patch.py")
raw = open(HTML, "rb").read()
if b"<html" not in raw.lower():
    sys.exit("ERROR: الملف لا يبدو صفحة HTML صالحة")

# تضمين three.js داخل الصفحة (يعمل دون إنترنت وبلا سكربت خارجي يصل إلى جسر Android)
THREE_TAG = b'<script src="three.min.js"></script>'
THREE_URL = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
if THREE_TAG in raw:
    three = None
    local = os.path.join(HERE, "three.min.js")
    try:
        if os.path.isfile(local):
            three = open(local, "rb").read()
        else:
            import urllib.request
            with urllib.request.urlopen(THREE_URL, timeout=60) as r:
                three = r.read()
    except Exception as e:
        print("تنبيه: تعذّر الحصول على three.js (%s)؛ ستبقى الصفحة تعتمد على CDN." % e)
    if three and b"REVISION" in three and len(three) > 200_000:
        three = three.replace(b"</script", b"<\\/script")
        raw = raw.replace(THREE_TAG, b"<script>" + three + b"</script>", 1)
        print("تم تضمين three.js داخل الصفحة (%d بايت)" % len(three))
    elif three:
        print("تنبيه: ملف three.js يبدو غير صالح؛ لم يُضمَّن.")

buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.writestr("robot_lab.html", raw)
b64 = base64.b64encode(buf.getvalue()).decode("ascii")

# تحقق ذاتي: فك التشفير والضغط ويجب أن يطابق الأصل بايتاً ببايت
with zipfile.ZipFile(io.BytesIO(base64.b64decode(b64))) as z:
    assert z.read("robot_lab.html") == raw, "فشل التحقق من الضغط/التشفير"
print(f"HTML {len(raw):,} B -> zip+b64 {len(b64):,} chars (تحقق ناجح)")

chunks = [b64[i:i + CHUNK] for i in range(0, len(b64), CHUNK)]
data_kt = ",\n".join('            "%s"' % c for c in chunks)

# ---------- 2) اكتشاف الحزمة (package) ----------
def detect_package():
    p = os.environ.get("APP_PACKAGE")
    if p:
        return p.strip()
    for g in ("app/build.gradle.kts", "app/build.gradle"):
        gp = os.path.join(HERE, g)
        if os.path.isfile(gp):
            t = open(gp, encoding="utf-8").read()
            m = re.search(r'namespace\s*=?\s*["\']([\w.]+)["\']', t) or \
                re.search(r'applicationId\s*=?\s*["\']([\w.]+)["\']', t)
            if m:
                return m.group(1)
    mf = os.path.join(HERE, "app/src/main/AndroidManifest.xml")
    if os.path.isfile(mf):
        m = re.search(r'package\s*=\s*"([\w.]+)"', open(mf, encoding="utf-8").read())
        if m:
            return m.group(1)
    return DEFAULT_PKG

PKG = detect_package()
print("الحزمة المعتمدة:", PKG)

# ---------- 3) قالب Kotlin ----------
KT = r'''package __PKG__

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.speech.RecognizerIntent
import android.util.Base64
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.util.zip.ZipInputStream
import java.util.concurrent.TimeUnit
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import __PKG__.BuildConfig
import __PKG__.data.LicenseManager
import __PKG__.data.CreditsManager
import __PKG__.data.AiSettings
import __PKG__.data.AiProvider
import __PKG__.service.UsbSerialManager
import __PKG__.service.UsbFlashResult
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

class RobotStudioActivity : Activity() {

    companion object {
        private const val REQ_VOICE = 7001

        // robot_lab.html مضغوط (zip) ومشفّر (base64)، وقد وُلّد تلقائياً أثناء البناء
        private val DATA = arrayOf(
__DATA__
        )

        private fun loadHtml(): String {
            val bytes = Base64.decode(DATA.joinToString(""), Base64.DEFAULT)
            ZipInputStream(ByteArrayInputStream(bytes)).use { zin ->
                zin.nextEntry ?: error("zip فارغ")
                return zin.readBytes().toString(Charsets.UTF_8)
            }
        }
    }

    private lateinit var web: WebView
    private var voiceId = ""
    @Volatile private var appLanguage = java.util.Locale.getDefault().language
    // Flashing an ESP32 over USB OTG (UsbSerialManager is a suspend API); cancelled with the screen.
    private val flashScope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(30, TimeUnit.SECONDS)
            .readTimeout(70, TimeUnit.SECONDS)
            .build()
    }

    @SuppressLint("SetJavaScriptEnabled", "AddJavascriptInterface")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val rootView = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#0A0F18"))
            fitsSystemWindows = true
        }
        web = WebView(this).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
            setBackgroundColor(Color.parseColor("#0A0F18"))
            overScrollMode = WebView.OVER_SCROLL_NEVER
            isVerticalScrollBarEnabled = false
            isHorizontalScrollBarEnabled = false
        }
        rootView.addView(web)
        setContentView(rootView)

        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mediaPlaybackRequiresUserGesture = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            useWideViewPort = true
            loadWithOverviewMode = true
            setSupportZoom(false)
        }
        web.webChromeClient = WebChromeClient()
        web.webViewClient = WebViewClient()
        web.addJavascriptInterface(Bridge(), "Android")

        web.loadDataWithBaseURL("https://appassets.local/", loadHtml(),
            "text/html", "UTF-8", null)
    }

    // ---- Bridge ----
    inner class Bridge {
        @JavascriptInterface
        fun askAi(id: String, tutor: String, prompt: String) {
            // Robot Lab -> POST /api/ai/lab (lab = robot). The page's own mode names
            // (humanoid_tutor, robot_workshop_engineer, robot_workshop_control, robot_builder)
            // are mapped by the server. Never throws into the page: on any failure the page falls back to its local answer.
            if (id.isBlank() || id.length > 80 || prompt.isBlank() || prompt.length > 20000) { reply(id, false, ""); return }
            Thread {
                try {
                    val base = BuildConfig.VIDEO_SERVER_URL.trim()
                        .replace("/api/generate-video", "")
                        .removeSuffix("/api")
                        .trimEnd('/')
                    val did = CreditsManager.currentDeviceId()
                    if (base.isEmpty() || did.isEmpty()) { reply(id, false, ""); return@Thread }
                    // An empty license is fine: the server treats /api/ai/lab as a free-mode route (free models);
                    // paid models still need a real license on the server side.
                    val key = LicenseManager.getBackendKey()
                    val selected = AiSettings.selectedProvider()
                    val ordered = if (AiSettings.fallbackEnabled()) listOf(selected) + AiProvider.values().filter { it != selected } else listOf(selected)
                    val names = ordered.map { it.name.lowercase() }
                    val body = JSONObject()
                        .put("licenseKey", key)
                        .put("deviceId", did)
                        .put("provider", names.first())
                        .put("providers", JSONArray(names))
                        .put("lab", "robot")
                        .put("mode", tutor)
                        .put("prompt", prompt)
                        .put("lang", if (appLanguage == "en") "en" else "ar")
                        .put("cost", 1)
                    val req = Request.Builder()
                        .url("$base/api/ai/lab")
                        .post(body.toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
                        .build()

                    client.newCall(req).execute().use { r ->
                        val raw = r.body?.string() ?: "{}"
                        val json = try { JSONObject(raw) } catch (e: Exception) { null }
                        val text = json?.optString("text", "") ?: ""
                        if (r.isSuccessful && text.isNotEmpty()) {
                            reply(id, true, text)
                        } else {
                            reply(id, false, "")
                        }
                    }
                } catch (e: Exception) {
                    reply(id, false, "")
                }
            }.start()
        }

        @JavascriptInterface
        fun flashEsp32(code: String) {
            flashScope.launch {
                val outcome = try {
                    UsbSerialManager.flashSource(applicationContext, code)
                } catch (e: Exception) {
                    UsbFlashResult.OPEN_FAILED
                }
                js("window.onFlashResult && window.onFlashResult(${outcome == UsbFlashResult.OK},${JSONObject.quote(outcome.ar)})")
            }
        }

        @JavascriptInterface
        fun setAppLanguage(language: String) {
            appLanguage = if (language == "en") "en" else "ar"
        }

        @JavascriptInterface
        fun startVoice(id: String) {
            runOnUiThread {
                voiceId = id
                try {
                    val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                            RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                        val speechLocale = if (appLanguage == "en") java.util.Locale.ENGLISH
                            else java.util.Locale("ar")
                        putExtra(RecognizerIntent.EXTRA_LANGUAGE, speechLocale.toLanguageTag())
                        putExtra(RecognizerIntent.EXTRA_PROMPT,
                            if (appLanguage == "ar") "تحدّث الآن" else "Speak now")
                    }
                    startActivityForResult(i, REQ_VOICE)
                } catch (e: Exception) {
                    val message = if (appLanguage == "ar")
                        "التعرف على الصوت غير متاح" else "Speech recognition is unavailable"
                    Toast.makeText(this@RobotStudioActivity,
                        message, Toast.LENGTH_SHORT).show()
                    voiceResult(id, false, "")
                }
            }
        }
    }

    private fun js(code: String) = runOnUiThread { web.evaluateJavascript(code, null) }

    private fun reply(id: String, ok: Boolean, text: String) =
        js("window.onAiResult && window.onAiResult(${JSONObject.quote(id)},$ok,${JSONObject.quote(text)})")

    private fun voiceResult(id: String, ok: Boolean, text: String) =
        js("window.onVoiceResult && window.onVoiceResult(${JSONObject.quote(id)},$ok,${JSONObject.quote(text)})")

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQ_VOICE) return
        val t = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        voiceResult(voiceId, resultCode == RESULT_OK && !t.isNullOrBlank(), t ?: "")
    }

    override fun onPause() { web.onPause(); super.onPause() }
    override fun onResume() { super.onResume(); web.onResume() }
    override fun onDestroy() {
        flashScope.cancel()
        (web.parent as? ViewGroup)?.removeView(web)
        web.destroy()
        super.onDestroy()
    }
}
'''

kt = KT.replace("__PKG__", PKG).replace("__DATA__", data_kt)

out_dir = os.path.join(HERE, "app/src/main/java", *PKG.split("."))
os.makedirs(out_dir, exist_ok=True)
out = os.path.join(out_dir, "RobotStudioActivity.kt")
open(out, "w", encoding="utf-8").write(kt)
print("كُتب:", out)

# ---------- 4) تسجيل الـ Activity في المانيفست ----------
mf = os.path.join(HERE, "app/src/main/AndroidManifest.xml")
if os.path.isfile(mf):
    t = open(mf, encoding="utf-8").read()
    if "RobotStudioActivity" not in t:
        act = ('    <activity android:name=".RobotStudioActivity" android:exported="false"\n'
               '        android:configChanges="orientation|screenSize|keyboardHidden|smallestScreenSize|screenLayout"\n'
               '        android:windowSoftInputMode="adjustResize" />\n')
        t = t.replace("</application>", act + "</application>", 1)
        open(mf, "w", encoding="utf-8").write(t)
        print("سُجّلت RobotStudioActivity في AndroidManifest.xml")
else:
    print("تنبيه: AndroidManifest.xml غير موجود، سجّل الـ Activity يدوياً")

# ---------- 5) إضافة زر الروبوتات في الواجهة ----------
MAIN_SCREEN = os.path.join(HERE, "app/src/main/java", *PKG.split("."), "ui/MainScreen.kt")
if not os.path.isfile(MAIN_SCREEN):
    MAIN_SCREEN = os.path.join(HERE, "app/src/main/java", *PKG.split("."), "MainScreen.kt")

def find_matching_delimiter(s, open_idx, open_ch="(", close_ch=")"):
    if open_idx < 0 or open_idx >= len(s) or s[open_idx] != open_ch:
        return -1
    depth = 0
    in_str = False
    in_char = False
    j = open_idx
    while j < len(s):
        c = s[j]
        if in_str:
            if c == "\\":
                j += 2
                continue
            if c == '"':
                in_str = False
        elif in_char:
            if c == "\\":
                j += 2
                continue
            if c == "'":
                in_char = False
        else:
            if c == '"':
                in_str = True
            elif c == "'":
                in_char = True
            elif c == open_ch:
                depth += 1
            elif c == close_ch:
                depth -= 1
                if depth == 0:
                    return j
        j += 1
    return -1

def find_dropdown_item_end(s, open_paren_idx):
    paren_end = find_matching_delimiter(s, open_paren_idx, "(", ")")
    if paren_end < 0:
        return -1
    k = paren_end + 1
    while k < len(s) and s[k].isspace():
        k += 1
    if k < len(s) and s[k] == "{":
        brace_end = find_matching_delimiter(s, k, "{", "}")
        if brace_end >= 0:
            return brace_end
    return paren_end

if os.path.isfile(MAIN_SCREEN):
    text = open(MAIN_SCREEN, encoding="utf-8").read()
    if "RobotStudioActivity" not in text:
        target_act = "MechSimulatorActivity"
        pos = text.find(target_act)
        if pos < 0:
            target_act = "CircuitSimulatorActivity"
            pos = text.find(target_act)

        if pos >= 0:
            start = text.rfind("DropdownMenuItem(", 0, pos)
            open_paren = start + len("DropdownMenuItem") if start >= 0 else -1
            end = find_dropdown_item_end(text, open_paren)
            if start >= 0 and end >= 0:
                block = text[start:end + 1]

                new_block = block.replace(target_act, "RobotStudioActivity")
                new_block = new_block.replace("المختبر الميكانيكي", "مختبر الروبوتات")
                new_block = new_block.replace("Mechanical Lab", "مختبر الروبوتات")
                new_block = new_block.replace("مختبر الإلكترونيات", "مختبر الروبوتات")
                new_block = new_block.replace("Electronics Lab", "مختبر الروبوتات")

                new_block = re.sub(r'stringResource\([^)]*\)', '"مختبر الروبوتات"', new_block)
                new_block = re.sub(r'"Mechanical Lab"', '"مختبر الروبوتات"', new_block)
                new_block = re.sub(r'"المختبر الميكانيكي"', '"مختبر الروبوتات"', new_block)

                # اسم القائمة يتبع لغة الهاتف: العربية أو الإنجليزية.
                new_block = new_block.replace(
                    '"مختبر الروبوتات"',
                    '(if (java.util.Locale.getDefault().language.startsWith("ar")) '
                    '"مختبر الروبوتات" else "Robot Lab")'
                )

                new_block = re.sub(r'Icons\.(Filled|Default|Outlined|Rounded)\.[A-Za-z]+', 'Icons.Filled.Build', new_block)

                line_start = text.rfind("\n", 0, start) + 1
                indent = re.match(r"[ \t]*", text[line_start:]).group(0)
                text = text[:end + 1] + "\n" + indent + new_block + text[end + 1:]

                if "Icons.Filled.Build" in new_block and "import androidx.compose.material.icons.filled.Build" not in text:
                    m = re.search(r"^import .*$", text, re.M)
                    if m:
                        text = text[:m.start()] + "import androidx.compose.material.icons.filled.Build\n" + text[m.start():]

                imp = "import %s.RobotStudioActivity" % PKG
                pm = re.search(r"^package\s+([\w.]+)", text, re.M)
                if pm and pm.group(1) != PKG and imp not in text:
                    text = text[:pm.end()] + "\n\n" + imp + text[pm.end():]
                open(MAIN_SCREEN, "w", encoding="utf-8").write(text)
                print("تمت إضافة زر مختبر الروبوتات بنجاح (وتغيير اسمه).")
            else:
                print("تنبيه: لم يتم العثور على قوس الإغلاق للزر.")
        else:
            print("تنبيه: لم يتم العثور على MechSimulatorActivity أو CircuitSimulatorActivity.")
    else:
        print("زر مختبر الروبوتات موجود مسبقاً في MainScreen.kt")
else:
    print("تنبيه: ملف MainScreen.kt غير موجود.")
