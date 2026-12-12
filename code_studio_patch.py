# -*- coding: utf-8 -*-
"""
Code Studio patch (v2: + AI code generation and auto-fix).

Adds a "Code Studio" screen to the app: describe a project (AI writes the code) or write Arduino C/C++ yourself
-> compile on the server
(POST /api/esp32/compile) -> flash the returned firmware straight to the board over USB OTG,
using the McuFlashManager that esp32_patch.py already installs.

Run it AFTER esp32_patch.py (it needs McuChip / McuFlashManager / McuUf2Writer).
Never deletes or overwrites existing project files. New classes: McuBoard, McuCompileClient, McuAiClient,
CodeStudioActivity. Server side: POST /api/esp32/compile and POST /api/esp32/ai.

v3 (compatible with the new payment system and the current server):
  - Code Studio is a FREE feature on the server (/api/esp32/compile and /api/esp32/ai are free routes): no points, no credit text.
  - Same device id as the rest of the app (CreditsManager.currentDeviceId()) and the real license key when the user has one
    (LicenseManager.getBackendKey()), otherwise "FREE_MODE". The old manual license / device-id fields are gone.
  - The AI (generate / fix) follows the engine, models and automatic-fallback switch the user chose in the app; if that choice is a
    paid model the server answers 402 PAYMENT_REQUIRED and the request is retried once with the server's free default.
  - The server keeps the connection alive during the long GitHub compile (blank bytes), so the app no longer waits for its timeout.

Optional env var:  CODE_STUDIO_SERVER_URL  -> default server URL baked into the screen.
If it is empty, the patch looks for an https://<name>.onrender.com URL inside the app sources.
The user can always change it from the screen's "Server settings" section.
"""
import os
import re
import sys

PKG = 'app/src/main/java/com/zevorix/assistant'
SERVICE_DIR = os.path.join(PKG, 'service')
MANIFEST = 'app/src/main/AndroidManifest.xml'
MAIN_SCREEN = os.path.join(PKG, 'ui', 'MainScreen.kt')
MENU_MARKER = 'CODE_STUDIO_MENU_V1'
MCU_MENU_MARKER = 'MCU_FLASH_MENU_V3'


def read(path):
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def write(path, text):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def fail(msg):
    print('❌ ERROR: ' + msg)
    sys.exit(1)


# ───────────────────────── 0. prerequisites ─────────────────────────
for need in (
    os.path.join(SERVICE_DIR, 'McuChip.kt'),
    os.path.join(SERVICE_DIR, 'McuFlashManager.kt'),
    os.path.join(SERVICE_DIR, 'McuUf2Writer.kt'),
):
    if not os.path.exists(need):
        fail(need + ' not found - run esp32_patch.py before code_studio_patch.py')

# ───────────────────────── 1. default server URL ─────────────────────────
FIXED_SERVER_URL = 'https://voiceassistantfinal.enzonic.dev'


def detect_server_url():
    # الرابط الصحيح مثبت دائماً (يتجاهل السر والرابط القديم داخل الشيفرة)
    return FIXED_SERVER_URL
    env = (os.environ.get('CODE_STUDIO_SERVER_URL') or '').strip().rstrip('/')
    if re.match(r'^https?://[A-Za-z0-9._:-]+(/[A-Za-z0-9._~/-]*)?$', env):
        return env
    pat = re.compile(r'https://[A-Za-z0-9-]+\.onrender\.com')
    for root, _dirs, files in os.walk('app/src/main'):
        for fn in files:
            if not fn.endswith(('.kt', '.xml', '.json', '.properties')):
                continue
            try:
                m = pat.search(read(os.path.join(root, fn)))
            except Exception:
                continue
            if m:
                return m.group(0)
    for fn in ('app/build.gradle.kts', 'gradle.properties'):
        if os.path.exists(fn):
            m = pat.search(read(fn))
            if m:
                return m.group(0)
    return ''


DEFAULT_URL = detect_server_url()
print('ℹ️ Default server URL: ' + (DEFAULT_URL or '(none - the user types it once in the screen)'))

# ───────────────────────── 2. Kotlin sources ─────────────────────────
MCU_BOARD = r'''package com.zevorix.assistant.service

/**
 * Boards offered by Code Studio. [id] is what the server expects in "board".
 * Several boards share one compile target (the old/new Nano bootloaders produce the same .hex).
 */
enum class McuBoard(
    val id: String,
    val serverId: String,
    val title: String,
    val chip: McuChip,
    val ext: String
) {
    ESP32("esp32", "esp32", "ESP32", McuChip.ESP32, ".bin"),
    ESP32_S2("esp32s2", "esp32s2", "ESP32-S2", McuChip.ESP32_S2, ".bin"),
    ESP32_S3("esp32s3", "esp32s3", "ESP32-S3", McuChip.ESP32_S3, ".bin"),
    ESP32_C3("esp32c3", "esp32c3", "ESP32-C3", McuChip.ESP32_C3, ".bin"),
    UNO("uno", "uno", "Arduino Uno", McuChip.ARDUINO_UNO, ".hex"),
    NANO("nano", "nano", "Arduino Nano (new bootloader)", McuChip.ARDUINO_UNO, ".hex"),
    NANO_OLD("nano_old", "nano", "Arduino Nano (old bootloader)", McuChip.ARDUINO_NANO_OLD, ".hex"),
    ESP8266("esp8266", "esp8266", "ESP8266 NodeMCU", McuChip.ESP8266, ".bin"),
    STM32("stm32", "stm32", "STM32 Blue Pill", McuChip.STM32, ".bin"),
    PICO("pico", "pico", "Raspberry Pi Pico", McuChip.PICO, ".uf2");

    companion object {
        fun fromId(id: String?): McuBoard? = entries.firstOrNull { it.id == id }
    }
}
'''

MCU_COMPILE_CLIENT = r'''package com.zevorix.assistant.service

import android.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

sealed class McuCompileResult {
    class Success(
        val bytes: ByteArray,
        val flashOffset: Long,
        val remaining: Int?,
        val log: String
    ) : McuCompileResult()

    class Failure(
        val code: String,
        val message: String,
        val log: String,
        val refunded: Boolean
    ) : McuCompileResult()
}

/** Calls POST {baseUrl}/api/esp32/compile and decodes the firmware image from the JSON reply. */
object McuCompileClient {

    private const val START_READ_MS = 30_000
    private const val POLL_READ_MS = 60_000
    private const val POLL_EVERY_MS = 4_000L
    private const val MAX_WAIT_MS = 420_000L
    private const val MAX_POLL_FAILURES = 8

    /** One short HTTP call. Returns (status, body). */
    private fun call(method: String, url: String, body: String?, readMs: Int): Pair<Int, String> {
        var conn: HttpURLConnection? = null
        try {
            conn = (URL(url).openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = 15_000
                readTimeout = readMs
                setRequestProperty("Accept", "application/json")
                if (body != null) {
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                }
            }
            if (body != null) conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            val stream = if (status in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            return Pair(status, text)
        } finally {
            try { conn?.disconnect() } catch (ignored: Exception) { }
        }
    }

    private fun parseResult(status: Int, text: String): McuCompileResult {
        val json = try { JSONObject(text) } catch (e: Exception) { JSONObject() }
        if (status in 200..299 && json.optString("status") == "ok") {
            val b64 = json.optString("bin")
            if (b64.isEmpty()) {
                return McuCompileResult.Failure("EMPTY_REPLY", "The server sent no firmware", "", false)
            }
            val bytes = Base64.decode(b64, Base64.DEFAULT)
            val expected = json.optString("sha256")
            if (expected.isNotEmpty()) {
                val actual = MessageDigest.getInstance("SHA-256").digest(bytes)
                    .joinToString("") { "%02x".format(it) }
                if (!actual.equals(expected, ignoreCase = true)) {
                    return McuCompileResult.Failure("BAD_CHECKSUM", "Firmware checksum mismatch - try again", "", false)
                }
            }
            val remaining = if (json.has("remaining") && !json.isNull("remaining")) json.optInt("remaining") else null
            return McuCompileResult.Success(bytes, json.optLong("flashOffset", 0L), remaining, json.optString("log"))
        }
        val code = json.optString("error").ifEmpty { "HTTP_" + status }
        return McuCompileResult.Failure(
            code,
            json.optString("message"),
            json.optString("log"),
            json.optBoolean("refunded", false)
        )
    }

    /**
     * Background mode: the sketch is sent in one short request (the server answers 202 + a job id), then the app
     * asks for the result every few seconds. A dropped connection while waiting no longer loses the compile.
     * An older server that answers the first request directly is still understood.
     */
    suspend fun compile(
        baseUrl: String,
        licenseKey: String,
        deviceId: String,
        board: String,
        code: String
    ): McuCompileResult = withContext(Dispatchers.IO) {
        val base = baseUrl.trim().trimEnd('/')
        val body = JSONObject()
            .put("licenseKey", licenseKey)
            .put("deviceId", deviceId)
            .put("board", board)
            .put("code", code)
            .put("async", true)
            .toString()

        var startStatus = 0
        var startText = ""
        try {
            val r = call("POST", base + "/api/esp32/compile", body, START_READ_MS)
            startStatus = r.first
            startText = r.second
        } catch (e: java.net.SocketTimeoutException) {
            return@withContext McuCompileResult.Failure("NET_TIMEOUT", "The server did not answer in time", "", false)
        } catch (e: java.io.IOException) {
            return@withContext McuCompileResult.Failure("NET_ERROR", e.message ?: "Network error", "", false)
        }

        val startJson = try { JSONObject(startText) } catch (e: Exception) { JSONObject() }
        val jobId = startJson.optString("id")
        if (startStatus != 202 || jobId.isEmpty()) {
            return@withContext parseResult(startStatus, startText)
        }

        val statusUrl = base + "/api/esp32/compile/status/" + jobId +
            "?deviceId=" + java.net.URLEncoder.encode(deviceId, "UTF-8")
        val deadline = System.currentTimeMillis() + MAX_WAIT_MS
        var failures = 0
        while (System.currentTimeMillis() < deadline) {
            kotlinx.coroutines.delay(POLL_EVERY_MS)
            try {
                val r = call("GET", statusUrl, null, POLL_READ_MS)
                failures = 0
                if (r.first == 202) continue
                return@withContext parseResult(r.first, r.second)
            } catch (e: java.io.IOException) {
                failures++
                if (failures >= MAX_POLL_FAILURES) {
                    return@withContext McuCompileResult.Failure("NET_ERROR", e.message ?: "Network error", "", false)
                }
            }
        }
        McuCompileResult.Failure("NET_TIMEOUT", "The server did not answer in time", "", false)
    }
}
'''

MCU_AI_CLIENT = r'''package com.zevorix.assistant.service

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

sealed class McuAiResult {
    class Success(val code: String) : McuAiResult()
    class Failure(val code: String, val message: String) : McuAiResult()
}

/**
 * Calls POST {baseUrl}/api/esp32/ai: "generate" writes a sketch from a description, "fix" repairs it from the compiler log.
 * The engine / models / automatic-fallback switch are the ones the user chose in the app (the server follows them). If that
 * choice is a paid model the server answers 402 PAYMENT_REQUIRED and the call is repeated once with the server's free default.
 */
object McuAiClient {

    suspend fun ask(
        baseUrl: String,
        licenseKey: String,
        deviceId: String,
        mode: String,
        board: String,
        prompt: String,
        code: String,
        log: String,
        lang: String
    ): McuAiResult = withContext(Dispatchers.IO) {
        val first = post(baseUrl, licenseKey, deviceId, mode, board, prompt, code, log, lang, true)
        if (first is McuAiResult.Failure && first.code == "PAYMENT_REQUIRED") {
            post(baseUrl, licenseKey, deviceId, mode, board, prompt, code, log, lang, false)
        } else {
            first
        }
    }

    /** What the user picked in the app: engine, per-engine models, and whether another engine may take over on failure. */
    private fun selection(): JSONObject {
        val out = JSONObject()
        try {
            val selected = com.zevorix.assistant.data.AiSettings.selectedProvider().name.lowercase()
            val fallback = com.zevorix.assistant.data.AiSettings.fallbackEnabled()
            val all = com.zevorix.assistant.data.AiProvider.values().map { it.name.lowercase() }
            val providers = if (fallback) listOf(selected) + all.filter { it != selected } else listOf(selected)
            out.put("provider", selected)
            out.put("providers", JSONArray(providers))
            out.put("models", com.zevorix.assistant.data.AiSettings.modelsJson())
            out.put("fallback", fallback)
        } catch (e: Throwable) {
            // AI settings not available: send nothing, the server uses its free default engine.
        }
        return out
    }

    private fun post(
        baseUrl: String,
        licenseKey: String,
        deviceId: String,
        mode: String,
        board: String,
        prompt: String,
        code: String,
        log: String,
        lang: String,
        withSelection: Boolean
    ): McuAiResult {
        var conn: HttpURLConnection? = null
        try {
            val url = URL(baseUrl.trim().trimEnd('/') + "/api/esp32/ai")
            conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 15_000
                readTimeout = 150_000
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                setRequestProperty("Accept", "application/json")
            }
            val body = JSONObject()
                .put("licenseKey", licenseKey)
                .put("deviceId", deviceId)
                .put("mode", mode)
                .put("board", board)
                .put("prompt", prompt)
                .put("code", code)
                .put("log", log)
                .put("lang", lang)
            if (withSelection) {
                val sel = selection()
                val names = sel.keys()
                while (names.hasNext()) {
                    val k = names.next()
                    body.put(k, sel.get(k))
                }
            }
            conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }

            val status = conn.responseCode
            val stream = if (status in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            val json = try { JSONObject(text) } catch (e: Exception) { JSONObject() }

            val out = json.optString("code")
            return if (status in 200..299 && out.isNotBlank()) {
                McuAiResult.Success(out)
            } else {
                McuAiResult.Failure(json.optString("error").ifEmpty { "HTTP_$status" }, json.optString("message"))
            }
        } catch (e: java.net.SocketTimeoutException) {
            return McuAiResult.Failure("NET_TIMEOUT", "The server did not answer in time")
        } catch (e: java.io.IOException) {
            return McuAiResult.Failure("NET_ERROR", e.message ?: "Network error")
        } finally {
            try { conn?.disconnect() } catch (ignored: Exception) { }
        }
    }
}
'''

CODE_STUDIO_ACTIVITY = r'''package com.zevorix.assistant

import android.content.Context
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.zevorix.assistant.service.McuAiClient
import com.zevorix.assistant.service.McuAiResult
import com.zevorix.assistant.service.McuBoard
import com.zevorix.assistant.service.McuChip
import com.zevorix.assistant.service.McuCompileClient
import com.zevorix.assistant.service.McuCompileResult
import com.zevorix.assistant.service.McuFamily
import com.zevorix.assistant.service.McuFlashManager
import com.zevorix.assistant.service.McuUf2Writer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

private const val DEFAULT_SERVER_URL = "__DEFAULT_SERVER_URL__"

/** Same device id the rest of the app uses (the server wallet / subscription is keyed by it); local fallback if not ready. */
private fun csDeviceId(fallback: String): String = try {
    com.zevorix.assistant.data.CreditsManager.currentDeviceId().trim().ifBlank { fallback }
} catch (e: Throwable) {
    fallback
}

/** The user's real license when there is one, otherwise the free-mode marker (Code Studio is free on the current server). */
private fun csLicenseKey(): String = try {
    com.zevorix.assistant.data.LicenseManager.getBackendKey().trim().ifBlank { "FREE_MODE" }
} catch (e: Throwable) {
    "FREE_MODE"
}
private const val PREFS = "code_studio"
private const val MAX_AUTO_FIX = 2

private val BLINK_TEMPLATE = """
#ifndef LED_BUILTIN
#define LED_BUILTIN 2
#endif

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
}

void loop() {
  digitalWrite(LED_BUILTIN, HIGH);
  delay(500);
  digitalWrite(LED_BUILTIN, LOW);
  delay(500);
}
""".trimIndent()

/**
 * Other screens can open Code Studio with code already filled in:
 *   intent.putExtra("code", "...") and intent.putExtra("board", "uno")
 */
class CodeStudioActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val code = intent.getStringExtra("code")
        val board = intent.getStringExtra("board")
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) { CodeStudioScreen(code, board) }
            }
        }
    }
}

@Composable
fun CodeStudioScreen(initialCode: String?, initialBoard: String?) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val manager = remember { McuFlashManager(context) }
    val prefs = remember { context.getSharedPreferences(PREFS, Context.MODE_PRIVATE) }
    val ar = remember { Locale.getDefault().language == "ar" }
    val lang = if (ar) "ar" else "en"
    fun tr(a: String, e: String) = if (ar) a else e

    val defaultDeviceId = remember {
        val androidId = Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID) ?: "device"
        ("cs_" + androidId).replace(Regex("[^A-Za-z0-9_-]"), "").take(64).padEnd(8, '0')
    }

    var board by remember {
        mutableStateOf(
            McuBoard.fromId(initialBoard) ?: McuBoard.fromId(prefs.getString("board", null)) ?: McuBoard.ESP32
        )
    }
    var code by remember { mutableStateOf(initialCode ?: prefs.getString("code", null) ?: BLINK_TEMPLATE) }
    var aiPrompt by remember { mutableStateOf(prefs.getString("ai_prompt", null) ?: "") }
    var autoFix by remember { mutableStateOf(prefs.getBoolean("auto_fix", true)) }
    var serverUrl by remember {
        mutableStateOf(prefs.getString("server_url", null)?.takeIf { it.isNotBlank() && !it.contains("voiceassistantfinal.onrender.com") && !it.contains("voiceassistantfinal-1.onrender.com") } ?: DEFAULT_SERVER_URL)
    }
    val licenseKey = remember { csLicenseKey() }
    val deviceId = remember { csDeviceId(defaultDeviceId) }
    var showSettings by remember { mutableStateOf(DEFAULT_SERVER_URL.isEmpty() && serverUrl.isEmpty()) }
    var menuOpen by remember { mutableStateOf(false) }

    var busy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var percent by remember { mutableIntStateOf(0) }
    var log by remember { mutableStateOf("") }
    var firmware by remember { mutableStateOf<ByteArray?>(null) }
    var firmwareOffset by remember { mutableLongStateOf(0L) }

    fun save() {
        prefs.edit()
            .putString("board", board.id)
            .putString("code", code)
            .putString("ai_prompt", aiPrompt)
            .putBoolean("auto_fix", autoFix)
            .putString("server_url", serverUrl.trim())
            .putString("license_key", licenseKey.trim())
            .putString("device_id", deviceId.trim())
            .apply()
    }

    fun boardNote(b: McuBoard): String = when (b.chip.family) {
        McuFamily.ESP32, McuFamily.ESP_NEW ->
            tr("تُحرق الصورة المدمجة عند 0x0 تلقائياً. إن لم تتصل اللوحة: اضغط BOOT ثم RESET.",
                "The merged image is flashed at 0x0 automatically. If the board does not connect: hold BOOT, tap RESET.")
        McuFamily.ESP8266 ->
            tr("يُحرق ملف .bin عند 0x0 عبر USB.", "The .bin is flashed at 0x0 over USB.")
        McuFamily.AVR ->
            tr("يُحرق ملف .hex عبر USB (Uno / Nano).", "The .hex is flashed over USB (Uno / Nano).")
        McuFamily.STM32 ->
            tr("ضع BOOT0=1 ثم اضغط RESET قبل الحرق.", "Set BOOT0=1 and press RESET before flashing.")
        McuFamily.UF2 ->
            tr("اضغط BOOTSEL أثناء التوصيل ثم احفظ الملف على قرص RPI-RP2.",
                "Hold BOOTSEL while plugging in, then save the file onto the RPI-RP2 drive.")
    }

    fun errorText(c: String, refunded: Boolean): String {
        val refundNote = if (refunded) tr(" (تم ردّ الرصيد)", " (credits refunded)") else ""
        return when (c) {
            "COMPILE_FAILED" -> tr("فشلت الترجمة — راجع السجل", "Compile failed - see the log") + refundNote
            "COMPILE_TIMEOUT" -> tr("انتهت مهلة الترجمة", "Compile timed out") + refundNote
            "INVALID_LICENSE" -> tr("الترخيص غير صالح — راجع إعدادات السيرفر", "Invalid license - check server settings")
            "INSUFFICIENT_CREDITS" -> tr("الرصيد غير كافٍ", "Not enough credits")
            "RATE_LIMIT" -> tr("طلبات كثيرة، انتظر قليلاً", "Too many requests, wait a moment")
            "COMPILER_BUSY" -> tr("المترجم مشغول، أعد المحاولة بعد لحظات", "Compiler is busy, try again shortly")
            "COMPILER_NOT_AVAILABLE" -> tr("المترجم غير متوفر على السيرفر", "Compiler is not available on the server")
            "BAD_BOARD" -> tr("هذه اللوحة غير مدعومة على السيرفر", "This board is not supported by the server")
            "BAD_CODE" -> tr("الكود غير مقبول (فارغ أو طويل أو يحتوي أمراً ممنوعاً)", "Code rejected (empty, too long, or forbidden directive)")
            "BAD_PROMPT" -> tr("الوصف فارغ أو طويل جداً", "The description is empty or too long")
            "AI_BAD_REPLY" -> tr("لم ينتج الذكاء الاصطناعي كوداً صالحاً، أعد المحاولة", "The AI did not produce valid code, try again")
            "BIN_TOO_LARGE" -> tr("الملف الناتج كبير جداً", "The firmware is too large") + refundNote
            "PAYMENT_REQUIRED" -> tr("هذا النموذج أو الميزة مدفوعة — اختر نموذجاً مجانياً من الإعدادات أو اشترك", "This model or feature is paid - pick a free model in Settings or subscribe")
            "GH_DISPATCH_FAILED" -> tr("تعذّر بدء الترجمة على GitHub، أعد المحاولة", "Could not start the GitHub compile, try again")
            "NET_TIMEOUT" -> tr("السيرفر لم يرد في الوقت المناسب", "The server did not answer in time")
            "NET_ERROR" -> tr("تعذّر الاتصال بالسيرفر", "Could not reach the server")
            "BAD_CHECKSUM" -> tr("الملف وصل تالفاً، أعد الترجمة", "Firmware arrived corrupted, compile again")
            else -> tr("خطأ من السيرفر: ", "Server error: ") + c + refundNote
        }
    }

    /**
     * Compiles [code]. On a compile error and when [maxFix] > 0, asks the AI to repair the code from the
     * compiler log and tries again (at most [maxFix] repairs). Returns true when a firmware image is ready.
     */
    suspend fun doCompile(maxFix: Int): Boolean {
        for (attempt in 0..maxFix) {
            status = if (attempt == 0) {
                tr("جارٍ الترجمة على السيرفر... قد تستغرق دقيقة أو دقيقتين", "Compiling on the server... this can take 1-2 minutes")
            } else {
                tr("إعادة الترجمة بعد الإصلاح ($attempt/$maxFix)...", "Recompiling after the fix ($attempt/$maxFix)...")
            }
            val r = McuCompileClient.compile(serverUrl, licenseKey.trim(), deviceId.trim(), board.serverId, code)
            if (r is McuCompileResult.Success) {
                firmware = r.bytes
                firmwareOffset = r.flashOffset
                log = r.log
                val left = ""
                val fixed = if (attempt > 0) tr(" (بعد إصلاح الكود بالذكاء الاصطناعي)", " (after an AI fix)") else ""
                status = tr("تمت الترجمة ✅ الحجم ", "Compiled ✅ size ") + (r.bytes.size / 1024) + " KB" + left + fixed
                return true
            }
            val fail = r as McuCompileResult.Failure
            log = fail.log.ifBlank { fail.message }
            if (fail.code != "COMPILE_FAILED" || attempt >= maxFix) {
                status = errorText(fail.code, fail.refunded)
                return false
            }
            status = tr("فشلت الترجمة — الذكاء الاصطناعي يصلح الكود (${attempt + 1}/$maxFix)...",
                "Compile failed - the AI is fixing the code (${attempt + 1}/$maxFix)...")
            val f = McuAiClient.ask(serverUrl, licenseKey.trim(), deviceId.trim(), "fix", board.serverId, aiPrompt, code, fail.log, lang)
            if (f is McuAiResult.Success) {
                code = f.code
            } else {
                status = errorText((f as McuAiResult.Failure).code, false)
                return false
            }
        }
        return false
    }

    fun checkServer(): Boolean {
        if (serverUrl.isBlank()) {
            status = tr("أدخل عنوان السيرفر أولاً", "Enter the server URL first")
            showSettings = true
            return false
        }
        return true
    }

    val saver = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/octet-stream")
    ) { dest ->
        val fw = firmware
        if (dest == null || fw == null) {
            status = tr("تم الإلغاء", "Cancelled")
        } else {
            scope.launch {
                busy = true
                status = tr("جارٍ النسخ إلى اللوحة...", "Copying to the board...")
                try {
                    withContext(Dispatchers.IO) { McuUf2Writer.write(context, dest, fw) }
                    percent = 100
                    status = tr("تم النسخ ✅ ستعيد اللوحة التشغيل تلقائياً", "Copied ✅ the board reboots by itself")
                } catch (e: Exception) {
                    status = "Error: ${e.message}"
                } finally {
                    busy = false
                }
            }
        }
    }

    /** Name suggested in the save dialog: esp32 images are merged (bootloader+partitions+app) -> flash at 0x0. */
    fun suggestedFileName(): String {
        val merged = if (board.chip.family == McuFamily.ESP32 || board.chip.family == McuFamily.ESP_NEW) "_merged" else ""
        return "firmware_" + board.id + merged + board.ext
    }

    val fileSaver = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/octet-stream")
    ) { dest ->
        val fw = firmware
        if (dest == null || fw == null) {
            status = tr("تم الإلغاء", "Cancelled")
        } else {
            scope.launch {
                busy = true
                status = tr("جارٍ حفظ الملف...", "Saving the file...")
                try {
                    withContext(Dispatchers.IO) {
                        context.contentResolver.openOutputStream(dest, "w")?.use { os ->
                            os.write(fw)
                            os.flush()
                        } ?: throw IllegalStateException("Could not open the destination")
                    }
                    status = tr("تم حفظ الملف ✅ ", "File saved ✅ ") + (fw.size / 1024) + " KB"
                } catch (e: Exception) {
                    status = "Error: ${e.message}"
                } finally {
                    busy = false
                }
            }
        }
    }

    fun saveFirmware() {
        if (firmware == null) {
            status = tr("ترجم الكود أولاً", "Compile the code first")
            return
        }
        fileSaver.launch(suggestedFileName())
    }

    fun compile() {
        if (!checkServer()) return
        if (code.isBlank()) {
            status = tr("الكود فارغ", "The code is empty")
            return
        }
        save()
        busy = true
        firmware = null
        log = ""
        percent = 0
        scope.launch {
            try {
                doCompile(if (autoFix) MAX_AUTO_FIX else 0)
            } catch (e: Exception) {
                status = "Error: ${e.message}"
            } finally {
                busy = false
                save()
            }
        }
    }

    fun generateAndCompile() {
        if (!checkServer()) return
        if (aiPrompt.isBlank()) {
            status = tr("اكتب وصف المشروع أولاً", "Describe the project first")
            return
        }
        save()
        busy = true
        firmware = null
        log = ""
        percent = 0
        status = tr("الذكاء الاصطناعي يكتب الكود...", "The AI is writing the code...")
        scope.launch {
            try {
                val g = McuAiClient.ask(serverUrl, licenseKey.trim(), deviceId.trim(), "generate", board.serverId, aiPrompt, "", "", lang)
                if (g is McuAiResult.Success) {
                    code = g.code
                    doCompile(if (autoFix) MAX_AUTO_FIX else 0)
                } else {
                    status = errorText((g as McuAiResult.Failure).code, false)
                }
            } catch (e: Exception) {
                status = "Error: ${e.message}"
            } finally {
                busy = false
                save()
            }
        }
    }

    fun flash() {
        val fw = firmware
        if (fw == null) {
            status = tr("ترجم الكود أولاً", "Compile the code first")
            return
        }
        if (board.chip.family == McuFamily.UF2) {
            status = tr("اختر قرص RPI-RP2 واضغط حفظ", "Pick the RPI-RP2 drive and tap Save")
            saver.launch("firmware.uf2")
            return
        }
        busy = true
        percent = 0
        scope.launch {
            try {
                manager.flash(board.chip, fw, firmwareOffset.toInt()) { msg, pct ->
                    status = msg
                    if (pct >= 0) percent = pct
                }
            } catch (e: Exception) {
                status = "Error: ${e.message}"
            } finally {
                busy = false
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text("💻 " + tr("استوديو الكود", "Code Studio"), style = MaterialTheme.typography.headlineSmall)
        Spacer(Modifier.height(12.dp))

        Box {
            OutlinedButton(onClick = { menuOpen = true }, enabled = !busy) {
                Text(board.title + "  ▾")
            }
            DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                McuBoard.entries.forEach { b ->
                    DropdownMenuItem(
                        text = { Text(b.title) },
                        onClick = {
                            board = b
                            firmware = null
                            menuOpen = false
                        }
                    )
                }
            }
        }
        Spacer(Modifier.height(4.dp))
        Text(boardNote(board), style = MaterialTheme.typography.bodySmall)

        Spacer(Modifier.height(12.dp))
        OutlinedTextField(
            value = aiPrompt,
            onValueChange = { aiPrompt = it },
            modifier = Modifier.fillMaxWidth(),
            minLines = 2,
            maxLines = 4,
            enabled = !busy,
            label = { Text(tr("صف ما تريد أن يفعله المشروع", "Describe what the project should do")) },
            placeholder = { Text(tr("مثال: اجعل LED يومض كل ثانية، وزر يغيّر السرعة", "e.g. blink an LED every second, a button changes the speed")) }
        )
        Spacer(Modifier.height(8.dp))
        Button(enabled = !busy, onClick = { generateAndCompile() }) {
            Text("✨ " + tr("ولّد الكود وترجمه", "Generate & compile"))
        }

        Spacer(Modifier.height(12.dp))
        CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
            OutlinedTextField(
                value = code,
                onValueChange = { code = it; firmware = null },
                modifier = Modifier.fillMaxWidth(),
                textStyle = TextStyle(
                    fontFamily = FontFamily.Monospace,
                    fontSize = 13.sp,
                    textDirection = TextDirection.Ltr
                ),
                minLines = 12,
                maxLines = 24,
                enabled = !busy,
                label = { Text("sketch.ino (C / C++)") }
            )
        }

        Spacer(Modifier.height(12.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Button(enabled = !busy, onClick = { compile() }) {
                Text(if (busy && firmware == null) tr("جارٍ العمل...", "Working...") else tr("ترجمة", "Compile"))
            }
            Button(enabled = !busy && firmware != null, onClick = { flash() }) {
                Text(if (board.chip.family == McuFamily.UF2) tr("نسخ إلى Pico", "Copy to Pico") else tr("حرق على اللوحة", "Flash"))
            }
        }
        Spacer(Modifier.height(8.dp))
        OutlinedButton(enabled = !busy && firmware != null, onClick = { saveFirmware() }) {
            Text("💾 " + tr("حفظ الملف (", "Save file (") + board.ext + ")")
        }
        if (firmware != null && (board.chip.family == McuFamily.ESP32 || board.chip.family == McuFamily.ESP_NEW)) {
            Text(
                tr("الملف المحفوظ مدمج: يُحرق عند العنوان 0x0.", "The saved file is a merged image: flash it at address 0x0."),
                style = MaterialTheme.typography.bodySmall
            )
        }
        Spacer(Modifier.height(4.dp))
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.clickable(enabled = !busy) { autoFix = !autoFix }
        ) {
            Checkbox(checked = autoFix, onCheckedChange = { autoFix = it }, enabled = !busy)
            Text(
                tr("إصلاح تلقائي بالذكاء الاصطناعي عند فشل الترجمة (حتى مرتين)",
                    "Auto-fix with AI when compiling fails (up to 2 times)"),
                style = MaterialTheme.typography.bodySmall
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(enabled = !busy, onClick = { code = BLINK_TEMPLATE; firmware = null }) {
                Text(tr("مثال Blink", "Blink example"))
            }
            TextButton(onClick = { showSettings = !showSettings }) {
                Text(tr("إعدادات السيرفر", "Server settings"))
            }
        }

        if (showSettings) {
            Spacer(Modifier.height(4.dp))
            OutlinedTextField(
                value = serverUrl,
                onValueChange = { serverUrl = it.trim() },
                label = { Text(tr("عنوان السيرفر", "Server URL")) },
                placeholder = { Text("https://your-app.onrender.com") },
                singleLine = true,
                enabled = !busy,
                modifier = Modifier.fillMaxWidth()
            )
        }

        Spacer(Modifier.height(16.dp))
        if (busy || percent > 0) {
            LinearProgressIndicator(progress = { percent / 100f }, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(8.dp))
        }
        Text(status)

        if (log.isNotBlank()) {
            Spacer(Modifier.height(12.dp))
            Surface(
                tonalElevation = 2.dp,
                shape = MaterialTheme.shapes.small,
                modifier = Modifier.fillMaxWidth()
            ) {
                CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                    Text(
                        text = log,
                        style = TextStyle(fontFamily = FontFamily.Monospace, fontSize = 11.sp),
                        modifier = Modifier
                            .padding(8.dp)
                            .horizontalScroll(rememberScrollState())
                    )
                }
            }
        }
    }
}
'''

CODE_STUDIO_ACTIVITY = CODE_STUDIO_ACTIVITY.replace('__DEFAULT_SERVER_URL__', DEFAULT_URL)

write(os.path.join(SERVICE_DIR, 'McuBoard.kt'), MCU_BOARD)
write(os.path.join(SERVICE_DIR, 'McuCompileClient.kt'), MCU_COMPILE_CLIENT)
write(os.path.join(SERVICE_DIR, 'McuAiClient.kt'), MCU_AI_CLIENT)
write(os.path.join(PKG, 'CodeStudioActivity.kt'), CODE_STUDIO_ACTIVITY)
print('✅ Wrote McuBoard.kt, McuCompileClient.kt, McuAiClient.kt, CodeStudioActivity.kt (no existing file touched)')

# ───────────────────────── 3. AndroidManifest.xml ─────────────────────────
if not os.path.exists(MANIFEST):
    fail(MANIFEST + ' not found')
m = read(MANIFEST)
if 'android.permission.INTERNET' not in m:
    m = m.replace('<application', '<uses-permission android:name="android.permission.INTERNET" />\n\n    <application', 1)
if 'CodeStudioActivity' not in m:
    act = ('        <activity\n'
           '            android:name=".CodeStudioActivity"\n'
           '            android:exported="false"\n'
           '            android:windowSoftInputMode="adjustResize"\n'
           '            android:configChanges="orientation|screenSize|keyboardHidden|screenLayout|smallestScreenSize|uiMode"\n'
           '            android:theme="@style/Theme.VoiceAssistant" />\n')
    if '</application>' not in m:
        fail('</application> not found in manifest')
    m = m.replace('</application>', act + '    </application>', 1)
write(MANIFEST, m)
print('✅ Updated AndroidManifest.xml')

# ───────────────────────── 4. Menu item ─────────────────────────
if not os.path.exists(MAIN_SCREEN):
    fail(MAIN_SCREEN + ' not found')
s = read(MAIN_SCREEN)

ITEM = (
    '                                // ' + MENU_MARKER + '\n'
    '                                val csCtx = androidx.compose.ui.platform.LocalContext.current\n'
    '                                DropdownMenuItem(\n'
    '                                    text = { Text(state.language.tr("استوديو الكود (C/C++)", "Code Studio (C/C++)")) },\n'
    '                                    leadingIcon = { Text("💻") },\n'
    '                                    onClick = {\n'
    '                                        showSettingsMenu = false\n'
    '                                        csCtx.startActivity(\n'
    '                                            android.content.Intent(csCtx, com.zevorix.assistant.CodeStudioActivity::class.java)\n'
    '                                        )\n'
    '                                    }\n'
    '                                )\n'
)

if MENU_MARKER in s or 'CodeStudioActivity::class.java' in s:
    print('✅ Code Studio menu item already present')
else:
    k = s.find('// ' + MCU_MENU_MARKER)
    if k != -1:
        line_start = s.rfind('\n', 0, k) + 1
        s = s[:line_start] + ITEM + s[line_start:]
        how = 'above the MCU Flasher item'
    else:
        pat = re.compile(
            r'DropdownMenu\(\s*expanded\s*=\s*showSettingsMenu\s*,\s*'
            r'onDismissRequest\s*=\s*\{\s*showSettingsMenu\s*=\s*false\s*\}\s*\)\s*\{[ \t]*\n'
        )
        mm = pat.search(s)
        if not mm:
            fail('could not find the settings DropdownMenu in MainScreen.kt')
        s = s[:mm.end()] + ITEM + '                                HorizontalDivider()\n' + s[mm.end():]
        how = 'top of the settings menu'
    write(MAIN_SCREEN, s)
    print('✅ Injected Code Studio menu item (' + how + ')')

print('🎉 Code Studio patch v2 integrated!')
