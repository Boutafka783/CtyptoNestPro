# -*- coding: utf-8 -*-
"""
App Builder patch (v6 - Zevorix Coding Agent core, structured planning, multi-file generation/editing, preview and build).

v6: adds a Coding Agent core that analyzes intent, returns a structured JSON plan, defines acceptance criteria, executes files in dependency order,
validates generated project structure and preserves a legacy-plan fallback. Existing projects are analyzed before multi-file edits; unrelated files are preserved.
v4: the AI plans a small project (index.html + css/js files) and writes it file by file; games and apps may use the
local libraries phaser / three / chart.js / matter (copied into the APK by appbuilder_export_patch.py, no CDN); projects are saved
on the phone with all their files, previewed in the app, edited with a request (only the affected files are rewritten) and the
APK is built on demand with the "APK" button. Run appbuilder_export_patch.py v4 together with this file.

v5 (native features): the AI knows window.AB (Bluetooth classic/BLE, Wi-Fi, location, speech, vibration, flashlight, notifications, file save)
which exists only in the built APK (appbuilder_export_patch.py v5); the in-app preview gets a harmless stub (AB.available = false).
The AI may now use fetch/WebSocket when an app needs the internet or a local device.

v3.2 (kept): completely free version, no payment logic.

v3.1: also generates data/repository/AppBuilderRepository.kt (package com.zevorix.assistant.data.repository), which the
workflow checks for; it is the single access point to the phone storage and the server endpoints.

v3 additions: the screen now lives in its own file ui/screens/AppBuilderScreen.kt (package com.zevorix.assistant.ui.screens,
public fun AppBuilderScreen(onClose: () -> Unit = {})), which the CI workflow checks for after the patch. AppBuilderActivity.kt
only hosts it. The shared helpers (AbApp, AbStore, AbWebView, abDeviceId, AB_SERVER_URL) stay in
AppBuilderActivity.kt as `internal` declarations and are imported by the screen, so there are no duplicate names.

v2 additions: postJson also sends x-license-key / x-device-id as HTTP headers (they stay in the JSON body too), and
large-HTML / storage / WebView work is guarded against OutOfMemoryError and other Throwables (CancellationException is
always re-thrown), so low-memory devices do not crash.

Adds an "App Builder" screen: the user describes an app, the Coding Agent plans and writes a multi-file HTML/CSS/JS project,
and it runs inside a locked-down WebView. Apps are stored on the phone and can be edited through the existing /api/ai/chat route.
The existing build API then starts GitHub Actions; the client polls /api/appbuilder/status/:jobId and downloads
/api/appbuilder/download/:jobId. No separate /api/appbuilder/edit route is required.
FREE VERSION: the client has no payment, credits, license or free-trial logic; it always talks to the server in free mode.

Run it AFTER code_studio_patch.py (it reuses its server URL and puts the menu item next to it). It also works without
Code Studio: the menu item then goes to the top of the settings menu.

Never deletes existing project files. New files: service/AppBuilderClient.kt, AppBuilderActivity.kt,
ui/screens/AppBuilderScreen.kt, data/repository/AppBuilderRepository.kt (if a previous run of this patch left an older copy, it is refreshed and the old one is
kept next to it as .bak).
Also creates res/xml/appbuilder_file_paths.xml (FileProvider paths).
Edits: AndroidManifest.xml (activity + INTERNET if missing, REQUEST_INSTALL_PACKAGES, FileProvider) and ui/MainScreen.kt (one menu item, marker
APP_BUILDER_MENU_V1). A one-time .bak backup of both is written before the first edit. Running the patch twice is safe.

Server URL order: env var APPBUILDER_SERVER_URL -> DEFAULT_SERVER_URL in CodeStudioActivity.kt -> any *.onrender.com
URL found in the app sources -> built-in default https://voiceassistantfinal-1.onrender.com
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

# Windows consoles often use a legacy code page; make the emoji in the messages below safe to print.
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

PKG = 'app/src/main/java/com/zevorix/assistant'
SERVICE_DIR = os.path.join(PKG, 'service')
SCREENS_DIR = os.path.join(PKG, 'ui', 'screens')
REPO_DIR = os.path.join(PKG, 'data', 'repository')
MANIFEST = 'app/src/main/AndroidManifest.xml'
MAIN_SCREEN = os.path.join(PKG, 'ui', 'MainScreen.kt')
MENU_MARKER = 'APP_BUILDER_MENU_V1'
CS_MENU_MARKER = 'CODE_STUDIO_MENU_V1'
MCU_MENU_MARKER = 'MCU_FLASH_MENU_V3'
DEFAULT_SERVER_URL = 'https://voiceassistantfinal-1.onrender.com'
URL_PATTERN = re.compile(r'^https?://[A-Za-z0-9._:-]+(/[A-Za-z0-9._~/-]*)?$')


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


def backup_once(path):
    """Keep a one-time copy of a file before this patch edits it."""
    bak = path + '.bak'
    if os.path.exists(path) and not os.path.exists(bak):
        write(bak, read(path))


def write_generated(path, text):
    """Write one of this patch's own source files; keep the previous different version as .bak."""
    if os.path.exists(path):
        old = read(path)
        if old == text:
            return 'unchanged'
        write(path + '.bak', old)
        write(path, text)
        return 'updated'
    write(path, text)
    return 'created'


# ───────────────────────── 1. server URL ─────────────────────────
def clean_url(raw):
    """Turn whatever was found into a plain URL: strips Markdown links, brackets, quotes and trailing slashes."""
    s = (raw or '').strip()
    md = re.match(r'^\[([^\]]*)\]\(([^)]*)\)$', s)
    if md:
        s = (md.group(2) or md.group(1)).strip()
    s = s.strip('<>"\'` \t\r\n')
    s = s.strip('[]()')
    return s.rstrip('/')


def valid_url(url):
    return bool(url) and bool(URL_PATTERN.match(url))


def migrate_legacy(url):
    """A legacy Enzonic URL (*.enzonic.dev) is replaced by the current Render server URL."""
    if url and re.match(r'^https?://[A-Za-z0-9-]+\.enzonic\.dev', url):
        return DEFAULT_SERVER_URL
    return url


def detect_server_url():
    env = migrate_legacy(clean_url(os.environ.get('APPBUILDER_SERVER_URL')))
    if valid_url(env):
        return env
    cs = os.path.join(PKG, 'CodeStudioActivity.kt')
    if os.path.exists(cs):
        try:
            m = re.search(r'DEFAULT_SERVER_URL\s*=\s*"([^"]+)"', read(cs))
        except Exception:
            m = None
        if m:
            found = migrate_legacy(clean_url(m.group(1)))
            if valid_url(found):
                return found
    pat = re.compile(r'https://[A-Za-z0-9-]+\.onrender\.com')
    for root, _dirs, files in os.walk('app/src/main'):
        for fn in files:
            if not fn.endswith(('.kt', '.xml', '.json', '.properties')):
                continue
            if fn in ('AppBuilderActivity.kt', 'AppBuilderActivity.kt.bak', 'AppBuilderScreen.kt', 'AppBuilderScreen.kt.bak',
                      'AppBuilderRepository.kt', 'AppBuilderRepository.kt.bak'):
                continue
            try:
                m = pat.search(read(os.path.join(root, fn)))
            except Exception:
                continue
            if m and valid_url(m.group(0)):
                return m.group(0)
    return DEFAULT_SERVER_URL


if not os.path.isdir(PKG):
    fail(PKG + ' not found - run this script from the project root (the folder that contains "app").')

SERVER_URL = detect_server_url()
print('ℹ️ App Builder server URL: ' + SERVER_URL)

# ───────────────────────── 2. Kotlin sources ─────────────────────────
APP_BUILDER_CLIENT = r'''package com.zevorix.assistant.service

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import com.zevorix.assistant.AbLibs

sealed class AppBuilderResult {
    class Success(
        val html: String,
        val title: String,
        val platform: String,
        val file: ByteArray? = null,
        val fileName: String = "",
        val files: Map<String, String> = emptyMap()
    ) : AppBuilderResult()

    class Failure(
        val code: String,
        val reason: String,
        val message: String
    ) : AppBuilderResult()
}

/**
 * Calls the server's App Builder routes:
 *   POST {baseUrl}/api/appbuilder/build            -> { ok, jobId }   (starts the GitHub Actions build, build_app.yml)
 *   GET  {baseUrl}/api/appbuilder/status/:jobId    -> { ok, status: queued|building|ok|failed, fileName, error }
 *   GET  {baseUrl}/api/appbuilder/download/:jobId  -> the built file (when status is ok)
 * The status/download requests send x-license-key / x-device-id as headers (the server also accepts them as query values).
 * The build is started once and never repeated automatically; only the read-only status
 * polling tolerates a few transient errors in a row.
 */
object AppBuilderClient {

    private class Reply(val status: Int, val json: JSONObject)
    private class RawReply(val status: Int, val bytes: ByteArray)

    // A GitHub Actions build (queue + runner start + build + upload) takes minutes, not seconds.
    // The server keeps a finished job for 30 minutes after it was created, so the wait must end before that.
    private const val BUILD_START_TIMEOUT_MS = 60_000          // POST /build only dispatches the workflow
    private const val POLL_INTERVAL_MS = 5_000L                // GET /status/:jobId every 5 seconds
    private const val POLL_REQUEST_TIMEOUT_MS = 30_000         // one status request
    private const val POLL_MAX_ERRORS_IN_A_ROW = 6             // transient network errors tolerated while polling
    private const val BUILD_MAX_WAIT_MS = 25 * 60_000L         // total wait for queued/building (25 minutes)
    private const val DOWNLOAD_TIMEOUT_MS = 5 * 60_000         // GET /download/:jobId (file up to 150 MB)
    private const val AI_HTML_TIMEOUT_MS = 240_000             // POST /api/ai/chat (the AI writes the app page)

    /** The server's free-mode marker: the app has no license and never pays for anything. */
    private const val FREE_MODE_KEY = "FREE_MODE"

    private const val MAX_PROJECT_FILES = 5
    private const val MAX_PROJECT_CONTEXT_CHARS = 40_000
    private const val MAX_SINGLE_FILE_CONTEXT_CHARS = 12_000
    private const val MAX_AGENT_REQUIREMENTS = 12

    private class AgentPlan(
        val goal: String,
        val taskType: String,
        val files: List<PlanItem>,
        val acceptanceCriteria: List<String>,
        val notes: String
    )

    private fun tr(lang: String, ar: String, en: String): String = if (lang == "en") en else ar

    /** Runs [block] on the IO thread and turns every failure into an AppBuilderResult.Failure (cancellation is re-thrown). */
    private suspend fun guarded(block: suspend () -> AppBuilderResult): AppBuilderResult =
        withContext<AppBuilderResult>(Dispatchers.IO) {
            try {
                block()
            } catch (e: CancellationException) {
                throw e
            } catch (e: SocketTimeoutException) {
                AppBuilderResult.Failure("NET_TIMEOUT", "", "")
            } catch (e: IOException) {
                AppBuilderResult.Failure("NET_ERROR", "", e.message ?: "")
            } catch (e: Exception) {
                AppBuilderResult.Failure("CLIENT_ERROR", "", e.message ?: "")
            } catch (e: OutOfMemoryError) {
                AppBuilderResult.Failure("OUT_OF_MEMORY", "", "")
            } catch (e: Throwable) {
                AppBuilderResult.Failure("CLIENT_ERROR", "", e.message ?: "")
            }
        }

    /**
     * Old one-call entry point: "generate" = write the project, then build it; "edit" = change the project (no build).
     * The screen uses generateProject / editProject / buildApk separately.
     */
    suspend fun run(
        baseUrl: String,
        deviceId: String,
        mode: String,
        prompt: String,
        html: String,
        lang: String,
        appName: String = "",
        platform: String = ""
    ): AppBuilderResult {
        if (mode == "edit") {
            return editProject(baseUrl, deviceId, prompt, "", mapOf("index.html" to html), lang)
        }
        val made = generateProject(baseUrl, deviceId, prompt, lang, appName)
        if (made !is AppBuilderResult.Success) return made
        return buildApk(baseUrl, deviceId, made.files, prompt, lang, appName, platform)
    }

    /** The AI plans 1-5 files and writes them one by one. Success.files holds the project (index.html first). Nothing is built here. */
    suspend fun generateProject(
        baseUrl: String,
        deviceId: String,
        prompt: String,
        lang: String,
        appName: String,
        onProgress: (String) -> Unit = {}
    ): AppBuilderResult = guarded {
        val made = planAndWrite(baseUrl, deviceId, prompt, lang, onProgress)
        val files = made.files
        if (files == null) {
            made.failure ?: AppBuilderResult.Failure("AI_BAD_REPLY", "", "")
        } else {
            AppBuilderResult.Success("", appName.trim().ifBlank { "App" }, "", null, "", files)
        }
    }

    /** Changes an existing project as [instruction] says: the AI picks the files to touch and rewrites only those. */
    suspend fun editProject(
        baseUrl: String,
        deviceId: String,
        instruction: String,
        original: String,
        files: Map<String, String>,
        lang: String,
        onProgress: (String) -> Unit = {}
    ): AppBuilderResult = guarded {
        val made = planEdit(baseUrl, deviceId, instruction, original, files, lang, onProgress)
        val out = made.files
        if (out == null) {
            made.failure ?: AppBuilderResult.Failure("AI_BAD_REPLY", "", "")
        } else {
            AppBuilderResult.Success("", "", "", null, "", out)
        }
    }

    /** POST /api/appbuilder/build with the project files, then wait for the GitHub Actions build and download the file. */
    suspend fun buildApk(
        baseUrl: String,
        deviceId: String,
        files: Map<String, String>,
        prompt: String,
        lang: String,
        appName: String,
        platform: String
    ): AppBuilderResult = guarded {
        var started = postJson(
            baseUrl, "/api/appbuilder/build",
            buildRequestBody(deviceId, prompt, lang, appName, platform, files), BUILD_START_TIMEOUT_MS
        )
        // An older server may accept only one page: retry once with the css/js files inlined into index.html.
        val rejected = !started.json.optBoolean("ok", false) && files.size > 1 &&
            (started.status == 400 || started.status == 413 || started.json.optString("error") == "BAD_PROJECT")
        if (rejected) {
            started = postJson(
                baseUrl, "/api/appbuilder/build",
                buildRequestBody(deviceId, prompt, lang, appName, platform, inlineProject(files)), BUILD_START_TIMEOUT_MS
            )
        }
        waitForBuild(baseUrl, deviceId, started)
    }

    // ───────────── project planning / writing ─────────────

    private class ProjectReply(val files: Map<String, String>?, val failure: AppBuilderResult.Failure?)
    private class PlanItem(val path: String, val purpose: String)
    private class ChatReply(val text: String?, val failure: AppBuilderResult.Failure?)
    private class FileReply(val text: String?, val failure: AppBuilderResult.Failure?)

    private fun planAndWrite(
        baseUrl: String, deviceId: String, prompt: String, lang: String, onProgress: (String) -> Unit
    ): ProjectReply {
        onProgress(tr(lang, "جارٍ تحليل الطلب ووضع خطة التنفيذ...", "Analyzing the request and preparing an implementation plan..."))
        val planReply = chat(baseUrl, deviceId, planSystemPrompt(lang), prompt, lang)
        val planText = planReply.text
        val agentPlan = if (planText != null) parseAgentPlan(planText, MAX_PROJECT_FILES) else null
        var plan: List<PlanItem> = (agentPlan?.files ?: if (planText != null) parsePlan(planText, MAX_PROJECT_FILES) else emptyList())
            .sortedBy { if (it.path == "index.html") 0 else 1 }
        if (plan.isEmpty() || plan[0].path != "index.html") {
            // Compatibility fallback for older models: retain the existing one-page generator.
            onProgress(tr(lang, "تعذّر اعتماد الخطة متعددة الملفات؛ جارٍ استخدام وضع الصفحة الواحدة...", "The multi-file plan was unusable; falling back to the single-page generator..."))
            val gen = generateHtml(baseUrl, deviceId, prompt, lang)
            val page = gen.html
            return if (page != null) {
                val single = linkedMapOf("index.html" to page)
                val validation = validateGeneratedProject(single)
                if (validation.isEmpty()) ProjectReply(single, null)
                else ProjectReply(null, AppBuilderResult.Failure("AI_PROJECT_VALIDATION", "", validation.joinToString("; ")))
            } else {
                ProjectReply(null, gen.failure ?: planReply.failure ?: AppBuilderResult.Failure("AI_BAD_REPLY", "", ""))
            }
        }
        val done = LinkedHashMap<String, String>()
        val goal = agentPlan?.goal?.take(1200).orEmpty()
        val criteria = agentPlan?.acceptanceCriteria.orEmpty()
        var n = 0
        for (item in plan) {
            n++
            onProgress(tr(lang, "جارٍ تنفيذ ", "Implementing ") + item.path + " (" + n + "/" + plan.size + ")...")
            val system = fileSystemPrompt(lang, plan, item.path, goal, criteria)
            val user = fileUserMessage(prompt, done, goal, criteria)
            val w = writeFile(baseUrl, deviceId, system, user, item.path, lang)
            val content = w.text ?: return ProjectReply(null, w.failure ?: AppBuilderResult.Failure("AI_BAD_REPLY", "", ""))
            done[item.path] = content
        }
        val completed = ensureReferences(done)
        val validation = validateGeneratedProject(completed)
        if (validation.isNotEmpty()) {
            return ProjectReply(null, AppBuilderResult.Failure("AI_PROJECT_VALIDATION", "", validation.joinToString("; ")))
        }
        return ProjectReply(completed, null)
    }

    private fun planEdit(
        baseUrl: String, deviceId: String, instruction: String, original: String,
        files: Map<String, String>, lang: String, onProgress: (String) -> Unit
    ): ProjectReply {
        onProgress(tr(lang, "جارٍ تحليل المشروع وطلب التعديل...", "Analyzing the project and requested change..."))
        var targets: List<PlanItem> = listOf(PlanItem("index.html", ""))
        var criteria: List<String> = emptyList()
        if (files.size > 1) {
            val code = StringBuilder()
            var budget = MAX_PROJECT_CONTEXT_CHARS
            for ((p, c) in files) {
                if (budget <= 0) break
                val part = c.take(minOf(MAX_SINGLE_FILE_CONTEXT_CHARS, budget))
                budget -= part.length
                code.append("=== FILE: ").append(p).append(" ===\n").append(part).append("\n\n")
            }
            val r = chat(baseUrl, deviceId, editPlanSystemPrompt(lang), "EXISTING PROJECT FILES:\n" + code + "\nREQUESTED CHANGE:\n" + instruction, lang)
            val text = r.text ?: return ProjectReply(null, r.failure ?: AppBuilderResult.Failure("AI_BAD_REPLY", "", ""))
            val parsed = parseAgentPlan(text, MAX_PROJECT_FILES)
            targets = parsed?.files ?: parsePlan(text, MAX_PROJECT_FILES)
            criteria = parsed?.acceptanceCriteria.orEmpty()
            if (targets.isEmpty()) return ProjectReply(null, AppBuilderResult.Failure("AI_BAD_REPLY", "", ""))
        }
        val merged = LinkedHashMap<String, String>(files)
        var n = 0
        for (t in targets) {
            n++
            onProgress(tr(lang, "جارٍ تعديل ", "Updating ") + t.path + " (" + n + "/" + targets.size + ")...")
            val current = merged[t.path]
            val w = writeFile(
                baseUrl, deviceId, editFileSystemPrompt(lang, t.path, criteria),
                editFileUserMessage(original, instruction, t.path, current, merged), t.path, lang
            )
            val content = w.text ?: return ProjectReply(null, w.failure ?: AppBuilderResult.Failure("AI_BAD_REPLY", "", ""))
            merged[t.path] = content
        }
        val completed = ensureReferences(merged)
        val validation = validateGeneratedProject(completed)
        if (validation.isNotEmpty()) {
            return ProjectReply(null, AppBuilderResult.Failure("AI_PROJECT_VALIDATION", "", validation.joinToString("; ")))
        }
        return ProjectReply(completed, null)
    }

    /** Local libraries the AI may use; the names must match AB_LIBS (AbLibs) and LIB_CATALOG in appbuilder_export_patch.py. */
    /** window.AB exists only in the built APK; keep this list in sync with ab_native.js in appbuilder_export_patch.py. */
    private fun nativeRules(): String =
        "NATIVE FEATURES (use ONLY when the app really needs them): the built APK defines window.AB; in the preview AB exists but AB.available is false, " +
            "so ALWAYS guard with if (window.AB && AB.available) { ... } else { show a short message or a manual fallback } and never let the app break without it. " +
            "Every AB call returns a Promise: use .then/.catch (no async/await). Ask first: AB.permissions.request(['bluetooth','location','wifi','camera','microphone','notifications']). " +
            "AB.bluetooth: isEnabled(), enable(), paired() gives [{id,name}], scan({timeout:8000}) gives BLE devices [{id,name,rssi}], " +
            "connect(id,{mode:'classic'|'ble',uuid}) (classic is the default and is serial SPP for HC-05 and Arduino; ble resolves {services:[{uuid,characteristics}]}), " +
            "send(id,text,{encoding:'text'|'base64',service,characteristic}), read(id,{service,characteristic}), subscribe(id,{service,characteristic}), disconnect(id). " +
            "Incoming data arrives with AB.on('bluetooth:data',function(e){ e.id, e.text, e.base64 }) and AB.on('bluetooth:disconnected',fn). " +
            "AB.wifi: info() gives {enabled,connected,ssid,rssi,ip}, scan() gives [{ssid,rssi,secured}], connect(ssid,password), openSettings(). " +
            "AB.location.get() gives {latitude,longitude,accuracy}. AB.speech: speak(text,{lang,rate}), stopSpeaking(), listen({lang}) resolves the recognized text. " +
            "AB.device: info() gives {model,android,battery,charging}, vibrate(ms or [pattern]), keepScreenOn(true), flashlight(true), copy(text), toast(text), openUrl(url), " +
            "share(text,title), orientation('portrait'|'landscape'|'auto'). AB.notify.show(title,text). AB.file.save(name,data,{mime,encoding}) saves into the Downloads folder. " +
            "Camera and microphone work with navigator.mediaDevices.getUserMedia, and <input type=file> opens the phone file picker. "

    private fun sharedRules(lang: String): String =
        "RULES: the app runs offline inside an Android WebView that may be OLD, opened from file://. " +
            "No CDN, no external fonts, images, scripts or stylesheets, no ES modules (no type=module, no import/export). " +
            "Network calls (fetch, WebSocket) are allowed ONLY when the app really needs an internet service or a device on the local network; " +
            "wrap them in try/catch and show a friendly offline message. " +
            "Use only ES2015-level JavaScript (var/let/const, functions, arrow functions, template strings); NEVER use optional chaining (?.), " +
            "nullish coalescing (??), top-level await or any newer syntax, because old WebViews fail on it and show a blank page. " +
            "Local libraries you MAY use, loaded in index.html with <script src=\"libs/NAME\"></script> before your own scripts (never invent other names): " +
            AbLibs.help() + ". " +
            nativeRules() +
            "Use a library only when it clearly helps (Phaser for 2D games with sprites, physics and scenes; Three.js for 3D; Matter.js for physics; Chart.js for charts); " +
            "otherwise use plain HTML, CSS, JavaScript or Canvas. " +
            "There are no image or audio files: draw every graphic with code (Canvas, SVG, CSS, Phaser Graphics, Three.js geometry) and make sounds with WebAudio. " +
            "Save data with localStorage ONLY through two helper functions load(key, fallback) and save(key, value) that wrap every access in try/catch " +
            "and fall back to an in-memory object; never touch localStorage anywhere else. " +
            "Make it responsive for phones with touch controls, a clean modern design and working buttons; the first screen shows real content immediately. " +
            "Write all visible text in " + (if (lang == "en") "English" else "Arabic (dir=rtl)") + ". "

    private fun planSystemPrompt(lang: String): String =
        "You are Zevorix Coding Agent, a senior software architect focused on small offline-first HTML/CSS/JavaScript apps. " +
            "Analyze the user's intent, identify the smallest safe implementation, and plan a SMALL project of 1 to 5 files: index.html first, then optional " +
            "css/*.css and js/*.js files (only .html, .css and .js files; lowercase paths; never under libs/). " +
            "Do not invent unnecessary files. A simple app should use index.html alone. Split files only when it improves maintainability. " +
            "Identify the app's core goal, task type, and 3-12 concrete acceptance criteria that can be checked from the generated project. " +
            "If requirements are ambiguous, make conservative assumptions and record them in notes; do not ask questions. " +
            sharedRules(lang) +
            "Reply with ONLY valid JSON, no markdown fences, using this exact schema: " +
            "{\"goal\":\"short implementation goal\",\"task_type\":\"new_app|game|dashboard|utility|edit\",\"files\":[{\"path\":\"index.html\",\"purpose\":\"what it contains\"}],\"acceptance_criteria\":[\"checkable requirement\"],\"notes\":\"assumptions or risks\"}. " +
            "The first file MUST be index.html. Include no more than 5 files and no more than 12 acceptance criteria."

    private fun fileSystemPrompt(lang: String, plan: List<PlanItem>, path: String, goal: String, criteria: List<String>): String =
        "You are Zevorix Coding Agent, an expert front-end developer writing ONE file of a planned project. " + sharedRules(lang) +
            "IMPLEMENTATION GOAL:\n" + goal + "\n" +
            "ACCEPTANCE CRITERIA:\n" + criteria.take(MAX_AGENT_REQUIREMENTS).joinToString("\n") { "- " + it } + "\n" +
            "PROJECT PLAN:\n" + plan.joinToString("\n") { "- " + it.path + (if (it.purpose.isNotEmpty()) " : " + it.purpose else "") } + "\n" +
            "index.html loads the other files with relative paths, for example <link rel=\"stylesheet\" href=\"css/style.css\"> in the head and " +
            "<script src=\"js/game.js\"></script> at the end of the body, in dependency order, after any libs/ scripts. If index.html is the only file, " +
            "put all CSS and JavaScript inline in it. Keep function, class and element names consistent with the files already written (shown in the user message). " +
            "Implement the requested behavior, not just a visual mockup. Every visible control must work. " +
            "Keep the file compact (under about 500 lines, no comments, no duplicated code) so the reply is never cut off. " +
            "The app starts by calling init() once inside try/catch that prints any error into the page. " +
            "Return ONLY the full content of " + path + " - no markdown fences and no explanations" +
            (if (path.endsWith(".html")) ", starting with <!DOCTYPE html> and ending with </html>." else ".")

    private fun fileUserMessage(prompt: String, done: Map<String, String>, goal: String, criteria: List<String>): String {
        val sb = StringBuilder()
        sb.append("APP REQUEST:\n").append(prompt.take(8_000)).append("\n\n")
        if (goal.isNotBlank()) sb.append("IMPLEMENTATION GOAL:\n").append(goal).append("\n\n")
        if (criteria.isNotEmpty()) {
            sb.append("ACCEPTANCE CRITERIA:\n")
            for (item in criteria.take(MAX_AGENT_REQUIREMENTS)) sb.append("- ").append(item).append("\n")
            sb.append("\n")
        }
        var budget = MAX_PROJECT_CONTEXT_CHARS
        for ((p, c) in done) {
            if (budget <= 0) break
            val part = c.take(minOf(MAX_SINGLE_FILE_CONTEXT_CHARS, budget))
            budget -= part.length
            sb.append("=== COMPLETED PROJECT FILE: ").append(p).append(" ===\n").append(part).append("\n\n")
        }
        sb.append("Now implement this file consistently with the complete project plan and all acceptance criteria.")
        return sb.toString()
    }

    private fun editPlanSystemPrompt(lang: String): String =
        "You are Zevorix Coding Agent, a senior front-end engineer. Analyze the supplied existing project and requested change. " +
            "Choose the smallest set of existing files to CHANGE and, only when essential, NEW files to add. " +
            "Never remove or rename an existing file. New paths must be lowercase .html/.css/.js and never under libs/. " +
            "Do not include files unrelated to the request. Provide a short goal and 3-12 checkable acceptance criteria. " +
            "Reply with ONLY valid JSON: {\"goal\":\"change goal\",\"task_type\":\"edit\",\"files\":[{\"path\":\"js/app.js\",\"purpose\":\"why this file changes\"}],\"acceptance_criteria\":[\"checkable result\"],\"notes\":\"assumptions\"}. " +
            "Use no more than 5 files. " +
            "Local libraries available: " + AbLibs.help() + "."

    private fun editFileSystemPrompt(lang: String, path: String, criteria: List<String>): String =
        "You are Zevorix Coding Agent changing ONE file of an existing project. Apply the requested change and return the COMPLETE updated file " +
            "(every unchanged part included). " + sharedRules(lang) +
            "ACCEPTANCE CRITERIA:\n" + criteria.take(MAX_AGENT_REQUIREMENTS).joinToString("\n") { "- " + it } + "\n" +
            "Preserve existing behavior and unrelated features. Never silently remove functionality. " +
            "Keep names, ids and functions used by the other files unchanged unless the change requires otherwise, and keep the <script> and <link> tags " +
            "that load the other files. Every changed control must work. Keep the file compact so the reply is never cut off. " +
            "Return ONLY the full content of " + path + " - no markdown fences and no explanations" +
            (if (path.endsWith(".html")) ", starting with <!DOCTYPE html> and ending with </html>." else ".")

    private fun editFileUserMessage(original: String, instruction: String, path: String, current: String?, all: Map<String, String>): String {
        val sb = StringBuilder()
        if (original.isNotBlank()) sb.append("ORIGINAL APP REQUEST:\n").append(original.take(3000)).append("\n\n")
        sb.append("REQUESTED CHANGE:\n").append(instruction).append("\n\n")
        var budget = 24_000
        for ((p, c) in all) {
            if (p == path || budget <= 0) continue
            val part = c.take(minOf(6_000, budget))
            budget -= part.length
            sb.append("=== OTHER FILE: ").append(p).append(" ===\n").append(part).append("\n\n")
        }
        if (current != null) sb.append("=== CURRENT CONTENT OF ").append(path).append(" ===\n").append(current).append("\n\n")
        sb.append("Write the COMPLETE updated ").append(path).append(" now.")
        return sb.toString()
    }

    /** One AI call (POST /api/ai/chat) with the user's engine/model choice. */
    private fun chat(baseUrl: String, deviceId: String, system: String, user: String, lang: String): ChatReply {
        val body = JSONObject()
            .put("licenseKey", FREE_MODE_KEY)
            .put("deviceId", deviceId)
            .put("messages", JSONArray().put(JSONObject().put("role", "user").put("content", user)))
            .put("systemPrompt", system)
            .put("keepAlive", true)
            .put("lang", lang)
        val sel = selection()
        val names = sel.keys()
        while (names.hasNext()) {
            val k = names.next()
            body.put(k, sel.get(k))
        }
        val r = postJson(baseUrl, "/api/ai/chat", body, AI_HTML_TIMEOUT_MS)
        val text = r.json.optString("text")
        if (r.json.optString("error").isNotEmpty() || text.isBlank()) {
            return ChatReply(null, failureFrom(r, if (r.status in 200..299) "AI_BAD_REPLY" else "HTTP_" + r.status))
        }
        return ChatReply(text, null)
    }

    /** Asks the AI for one file (two attempts). A cut-off HTML page is rejected; css/js that look unbalanced are kept after the second try (CI re-checks them). */
    private fun writeFile(baseUrl: String, deviceId: String, system: String, user: String, path: String, lang: String): FileReply {
        var lastFailure: AppBuilderResult.Failure? = null
        var fallback: String? = null
        for (attempt in 1..2) {
            val r = chat(baseUrl, deviceId, system, user, lang)
            val reply = r.text
            if (reply == null) {
                lastFailure = r.failure
                continue
            }
            val code = extractFile(path, reply)
            if (code != null) {
                if (isComplete(path, code)) return FileReply(code, null)
                if (!path.endsWith(".html")) fallback = code
            }
            lastFailure = AppBuilderResult.Failure("AI_BAD_REPLY", "", "")
        }
        if (fallback != null) return FileReply(fallback, null)
        return FileReply(null, lastFailure ?: AppBuilderResult.Failure("AI_BAD_REPLY", "", ""))
    }

    private fun extractFile(path: String, reply: String): String? {
        if (path.endsWith(".html")) return extractHtml(reply)
        var t = reply.trim()
        val open = t.indexOf("```")
        if (open >= 0) {
            val nl = t.indexOf('\n', open)
            if (nl >= 0) {
                t = t.substring(nl + 1)
                val close = t.lastIndexOf("```")
                if (close >= 0) t = t.substring(0, close)
                t = t.trim()
            }
        }
        return if (t.length >= 10) t else null
    }

    /** Cheap truncation check for css/js: strings and comments are skipped, then {} () [] must balance. HTML is checked by extractHtml. */
    private fun isComplete(path: String, code: String): Boolean {
        if (path.endsWith(".html")) return true
        val isJs = path.endsWith(".js")
        var curly = 0
        var paren = 0
        var square = 0
        var quote = '\u0000'
        var i = 0
        val n = code.length
        while (i < n) {
            val c = code[i]
            if (quote != '\u0000') {
                if (c == '\\') {
                    i += 2
                    continue
                }
                if (c == quote) quote = '\u0000'
                i++
                continue
            }
            if (isJs && c == '/' && i + 1 < n && code[i + 1] == '/') {
                val e = code.indexOf('\n', i)
                i = if (e < 0) n else e
                continue
            }
            if (c == '/' && i + 1 < n && code[i + 1] == '*') {
                val e = code.indexOf("*/", i + 2)
                if (e < 0) return false
                i = e + 2
                continue
            }
            when (c) {
                '"', '\u0027', '`' -> quote = c
                '{' -> curly++
                '}' -> curly--
                '(' -> paren++
                ')' -> paren--
                '[' -> square++
                ']' -> square--
                else -> { }
            }
            i++
        }
        return quote == '\u0000' && curly == 0 && paren == 0 && square == 0
    }

    private fun cleanPath(raw: String): String? {
        val p = raw.trim().trim('`', '"').replace('\\', '/').removePrefix("./").trimStart('/')
        if (p.contains("..") || p.startsWith("libs/")) return null
        if (!Regex("[A-Za-z0-9_][A-Za-z0-9_./-]{0,60}\\.(html|css|js)").matches(p)) return null
        return p
    }

    /**
     * Parses the agent's structured plan. Legacy FILE:/CHANGE: plans remain supported for older models.
     * Paths are normalized and validated before any model-generated file is accepted.
     */
    private fun parseAgentPlan(text: String, maxFiles: Int): AgentPlan? {
        val raw = text.trim()
        val start = raw.indexOf('{')
        val end = raw.lastIndexOf('}')
        if (start < 0 || end <= start) return null
        return try {
            val json = JSONObject(raw.substring(start, end + 1))
            val filesJson = json.optJSONArray("files") ?: return null
            val files = ArrayList<PlanItem>()
            for (i in 0 until minOf(filesJson.length(), maxFiles)) {
                val item = filesJson.optJSONObject(i) ?: continue
                val path = cleanPath(item.optString("path")) ?: continue
                if (files.none { it.path == path }) {
                    files.add(PlanItem(path, item.optString("purpose").take(500)))
                }
            }
            if (files.isEmpty()) return null
            val criteria = ArrayList<String>()
            val criteriaJson = json.optJSONArray("acceptance_criteria")
            if (criteriaJson != null) {
                for (i in 0 until minOf(criteriaJson.length(), MAX_AGENT_REQUIREMENTS)) {
                    val value = criteriaJson.optString(i).trim().take(500)
                    if (value.isNotBlank()) criteria.add(value)
                }
            }
            AgentPlan(
                json.optString("goal").trim().take(1200),
                json.optString("task_type").trim().take(40),
                files,
                criteria,
                json.optString("notes").trim().take(1000)
            )
        } catch (_: Exception) {
            null
        }
    }

    /** Reject incomplete projects and references to missing generated files before saving them. */
    private fun validateGeneratedProject(files: Map<String, String>): List<String> {
        val errors = ArrayList<String>()
        val page = files["index.html"]
        if (page.isNullOrBlank()) {
            errors.add("index.html is missing or empty")
            return errors
        }
        if (files.size > MAX_PROJECT_FILES) errors.add("project exceeds the $MAX_PROJECT_FILES-file limit")
        for ((path, content) in files) {
            if (cleanPath(path) == null) errors.add("unsafe project path: $path")
            if (content.isBlank()) errors.add("empty project file: $path")
            if (path.endsWith(".html", true)) {
                val opens = Regex("<script\\b", RegexOption.IGNORE_CASE).findAll(content).count()
                val closes = Regex("</script>", RegexOption.IGNORE_CASE).findAll(content).count()
                if (opens != closes) errors.add("unbalanced script tags in $path")
                if (Regex("<script\\b[^>]*\\btype\\s*=\\s*['\"]module['\"]", RegexOption.IGNORE_CASE).containsMatchIn(content)) {
                    errors.add("ES modules are not supported in $path")
                }
            } else if ((path.endsWith(".js", true) || path.endsWith(".css", true)) && !isComplete(path, content)) {
                errors.add("file appears truncated or has unbalanced delimiters: $path")
            }
        }
        return errors.distinct()
    }

    /** Reads lines like "FILE: js/game.js - purpose" (also NEW: / CHANGE:). */
    private fun parsePlan(text: String, maxFiles: Int): List<PlanItem> {
        val out = ArrayList<PlanItem>()
        val line = Regex("^(?:[-*]\\s*)?(?:FILE|NEW|CHANGE)\\s*:\\s*`?([A-Za-z0-9_./-]+)`?\\s*(?:[-:]\\s*(.*))?\$", RegexOption.IGNORE_CASE)
        for (raw in text.lines()) {
            val m = line.find(raw.trim()) ?: continue
            val path = cleanPath(m.groupValues[1]) ?: continue
            if (out.any { it.path == path }) continue
            out.add(PlanItem(path, m.groupValues[2].trim()))
            if (out.size >= maxFiles) break
        }
        return out
    }

    /** A planned css/js file that index.html forgot to load gets its tag added, so no written code is silently ignored. */
    private fun ensureReferences(files: Map<String, String>): Map<String, String> {
        var page = files["index.html"] ?: return files
        for (path in files.keys) {
            if (path == "index.html" || page.contains(path)) continue
            if (path.endsWith(".css")) {
                val tag = "<link rel=\"stylesheet\" href=\"" + path + "\">\n"
                val i = page.indexOf("</head>", ignoreCase = true)
                page = if (i >= 0) page.substring(0, i) + tag + page.substring(i) else tag + page
            } else if (path.endsWith(".js")) {
                val tag = "<script src=\"" + path + "\"></script>\n"
                val i = page.lastIndexOf("</body>", ignoreCase = true)
                page = if (i >= 0) page.substring(0, i) + tag + page.substring(i) else page + tag
            }
        }
        val out = LinkedHashMap<String, String>(files)
        out["index.html"] = page
        return out
    }

    /** Fallback for a server that takes one page only: css/js files are written into index.html (libs/ tags stay, the build resolves them). */
    private fun inlineProject(files: Map<String, String>): Map<String, String> {
        var page = files["index.html"] ?: return files
        for ((path, content) in files) {
            if (path == "index.html") continue
            val q = Regex.escape(path)
            if (path.endsWith(".js")) {
                val re = Regex("<script\\b[^>]*\\bsrc\\s*=\\s*[\"']\\.?/?" + q + "[\"'][^>]*>\\s*</script>", RegexOption.IGNORE_CASE)
                val code = content.replace("</script", "<\\/script")
                page = re.replace(page) { "<script>\n" + code + "\n</script>" }
            } else if (path.endsWith(".css")) {
                val re = Regex("<link\\b[^>]*\\bhref\\s*=\\s*[\"']\\.?/?" + q + "[\"'][^>]*>", RegexOption.IGNORE_CASE)
                page = re.replace(page) { "<style>\n" + content + "\n</style>" }
            }
        }
        return mapOf("index.html" to page)
    }

    /**
     * Body of POST /api/appbuilder/build. The server requires appName, packageName (a valid Java-style id),
     * platform (apk | ipa | windows), versionName, versionCode and a config (or files) object.
     */
    private fun buildRequestBody(
        deviceId: String,
        prompt: String,
        lang: String,
        appName: String,
        platform: String,
        files: Map<String, String>
    ): JSONObject {
        val name = appName.trim().ifEmpty { "App" }.take(80)
        val platformId = when (platform.trim().lowercase()) {
            "ios", "ipa" -> "ipa"
            "windows", "exe" -> "windows"
            else -> "apk"
        }
        val filesJson = JSONObject()
        for ((k, v) in files) filesJson.put(k, v)
        val config = JSONObject()
            .put("appName", name)
            .put("platform", platformId)
            .put("description", prompt)
            .put("lang", lang)
        return JSONObject()
            .put("licenseKey", FREE_MODE_KEY)
            .put("deviceId", deviceId)
            .put("appName", name)
            .put("packageName", packageNameFor(name))
            .put("platform", platformId)
            .put("versionName", "1.0.0")
            .put("versionCode", 1)
            .put("config", config)
            .put("files", filesJson)
    }

    /**
     * com.zevorix.generated.app<name>: every segment starts with a letter and has only letters/digits (server rule).
     * The fixed "app" prefix also keeps the last segment from being a Java keyword (class, new, int ...).
     */
    private fun packageNameFor(name: String): String {
        val slug = name.lowercase().filter { it in 'a'..'z' || it in '0'..'9' }.take(30)
        return "com.zevorix.generated.app" + slug.ifEmpty { System.currentTimeMillis().toString(36) }
    }

    private class GenReply(val html: String?, val failure: AppBuilderResult.Failure?)

    private fun htmlSystemPrompt(lang: String): String =
        "You are an expert front-end developer. Build the app the user describes as ONE complete, self-contained HTML file " +
            "(inline CSS and JavaScript). It runs offline inside an Android WebView that may be OLD, opened from a file:// page. " +
            "STRICT RULES: no CDN, no external fonts, images, scripts or stylesheets, no fetch or XMLHttpRequest, no ES modules " +
            "(no type=module, no import/export) and no libraries - draw any chart yourself with inline SVG or canvas. " +
            "Use only ES2015-level JavaScript: var/let/const, function and arrow functions, template strings; NEVER use optional chaining (?.), " +
            "nullish coalescing (??), top-level await, or other very new syntax, because old WebViews fail on it and show a blank page. " +
            "Save data with localStorage ONLY through two helper functions load(key, fallback) and save(key, value) that wrap every access in try/catch " +
            "and fall back to an in-memory object; never touch localStorage anywhere else. " +
            "Keep the whole file compact (under about 600 lines): short CSS, no comments, no duplicated code, so the reply is never cut off. " +
            "Put one script at the end of the body and start the app by calling a single init() inside try/catch that prints any error into the page. " +
            "The main screen must show real content immediately, even when there is no saved data yet. " +
            "Make it responsive for phones, with every screen the user asked for, working buttons and a clean modern design. " +
            "Use the app name as the page title. Write all visible text in " + (if (lang == "en") "English" else "Arabic (dir=rtl)") + ". " +
            "Return ONLY the HTML code starting with <!DOCTYPE html> and ending with </html> - no markdown fences and no explanations."

    /** Asks the AI chat route for the app page. Same engine/model choice as the rest of the app (selection()). */
    private fun generateHtml(baseUrl: String, deviceId: String, prompt: String, lang: String): GenReply {
        val body = JSONObject()
            .put("licenseKey", FREE_MODE_KEY)
            .put("deviceId", deviceId)
            .put("messages", JSONArray().put(JSONObject().put("role", "user").put("content", prompt)))
            .put("systemPrompt", htmlSystemPrompt(lang))
            .put("keepAlive", true)
            .put("lang", lang)
        val sel = selection()
        val names = sel.keys()
        while (names.hasNext()) {
            val k = names.next()
            body.put(k, sel.get(k))
        }
        // A reply that was cut off (no </html>) or has unbalanced <script> tags is rejected; one retry is allowed.
        var lastFailure: AppBuilderResult.Failure? = null
        for (attempt in 1..2) {
            val r = postJson(baseUrl, "/api/ai/chat", body, AI_HTML_TIMEOUT_MS)
            val text = r.json.optString("text")
            if (r.json.optString("error").isNotEmpty() || text.isBlank()) {
                return GenReply(null, failureFrom(r, if (r.status in 200..299) "AI_BAD_REPLY" else "HTTP_" + r.status))
            }
            val page = extractHtml(text)
            if (page != null) return GenReply(page, null)
            lastFailure = AppBuilderResult.Failure("AI_BAD_REPLY", "", "")
        }
        return GenReply(null, lastFailure)
    }

    /** Takes the HTML out of the model's reply (drops markdown fences and any text around the page). */
    private fun extractHtml(text: String): String? {
        var t = text.trim()
        val fence = Regex("```(?:html)?\\s*([\\s\\S]*?)```", RegexOption.IGNORE_CASE).find(t)
        if (fence != null) t = fence.groupValues[1].trim()
        var start = t.indexOf("<!doctype", ignoreCase = true)
        if (start < 0) start = t.indexOf("<html", ignoreCase = true)
        if (start < 0) return null
        val end = t.lastIndexOf("</html>", ignoreCase = true)
        if (end < 0) return null   // cut off before the end: the script is broken and the page would stay blank
        val out = t.substring(start, end + 7)
        val opens = Regex("<script\\b", RegexOption.IGNORE_CASE).findAll(out).count()
        val closes = Regex("</script>", RegexOption.IGNORE_CASE).findAll(out).count()
        if (opens != closes) return null
        return if (out.length > 200) out else null
    }

    private fun failureFrom(r: Reply, fallbackCode: String = "HTTP_" + r.status): AppBuilderResult.Failure =
        AppBuilderResult.Failure(
            r.json.optString("error").ifEmpty { fallbackCode },
            r.json.optString("reason"),
            r.json.optString("message")
        )

    /** After POST /build answered: poll the job until the workflow finishes, then download the built file. */
    private suspend fun waitForBuild(baseUrl: String, deviceId: String, started: Reply): AppBuilderResult {
        val jobId = started.json.optString("jobId")
        if (!started.json.optBoolean("ok", false) || jobId.isEmpty() || started.json.optString("error").isNotEmpty()) {
            return failureFrom(started)
        }
        val deadline = System.currentTimeMillis() + BUILD_MAX_WAIT_MS
        var errorsInARow = 0
        // The server stores free-mode jobs under the key "FREE_MODE".
        val ownerKey = FREE_MODE_KEY
        while (System.currentTimeMillis() < deadline) {
            delay(POLL_INTERVAL_MS)
            val s = try {
                getJson(baseUrl, "/api/appbuilder/status/$jobId", ownerKey, deviceId, POLL_REQUEST_TIMEOUT_MS)
            } catch (e: CancellationException) {
                throw e
            } catch (e: IOException) {
                errorsInARow++
                if (errorsInARow >= POLL_MAX_ERRORS_IN_A_ROW) throw e
                continue
            }
            errorsInARow = 0
            if (s.status == 404) {
                return AppBuilderResult.Failure("JOB_NOT_FOUND", "", "")
            }
            if (s.status !in 200..299) {
                // 5xx / proxy page while the server wakes up or restarts: keep waiting, count it as a transient error.
                errorsInARow++
                if (errorsInARow >= POLL_MAX_ERRORS_IN_A_ROW) return failureFrom(s)
                continue
            }
            errorsInARow = 0
            when (s.json.optString("status")) {
                "ok" -> {
                    val file = downloadFile(baseUrl, "/api/appbuilder/download/$jobId", ownerKey, deviceId)
                    if (file.status !in 200..299 || file.bytes.isEmpty()) {
                        return AppBuilderResult.Failure("HTTP_" + file.status, "", "")
                    }
                    return AppBuilderResult.Success(
                        "", s.json.optString("fileName"), s.json.optString("platform"),
                        file.bytes, s.json.optString("fileName")
                    )
                }
                "failed" -> return AppBuilderResult.Failure("BUILD_FAILED", "", s.json.optString("error"))
                // "queued" / "building": keep polling
            }
        }
        return AppBuilderResult.Failure("NET_TIMEOUT", "", "")
    }

    private fun authedGet(baseUrl: String, path: String, licenseKey: String, deviceId: String, readTimeoutMs: Int, accept: String): HttpURLConnection {
        val url = URL(baseUrl.trim().trimEnd('/') + path)
        val licenseHeader = headerSafe(licenseKey)
        val deviceHeader = headerSafe(deviceId)
        return (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 30_000
            readTimeout = readTimeoutMs
            setRequestProperty("Accept", accept)
            if (licenseHeader.isNotEmpty()) setRequestProperty("x-license-key", licenseHeader)
            if (deviceHeader.isNotEmpty()) setRequestProperty("x-device-id", deviceHeader)
        }
    }

    private fun getJson(baseUrl: String, path: String, licenseKey: String, deviceId: String, readTimeoutMs: Int): Reply {
        var conn: HttpURLConnection? = null
        try {
            conn = authedGet(baseUrl, path, licenseKey, deviceId, readTimeoutMs, "application/json")
            val status = conn.responseCode
            val stream = if (status in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            val json = try { JSONObject(text.trim()) } catch (e: Exception) { JSONObject() }
            return Reply(status, json)
        } finally {
            try { conn?.disconnect() } catch (ignored: Exception) { }
        }
    }

    private fun downloadFile(baseUrl: String, path: String, licenseKey: String, deviceId: String): RawReply {
        var conn: HttpURLConnection? = null
        try {
            conn = authedGet(baseUrl, path, licenseKey, deviceId, DOWNLOAD_TIMEOUT_MS, "*/*")
            val status = conn.responseCode
            val stream = if (status in 200..299) conn.inputStream else conn.errorStream
            val bytes = stream?.use { it.readBytes() } ?: ByteArray(0)
            return RawReply(status, bytes)
        } finally {
            try { conn?.disconnect() } catch (ignored: Exception) { }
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
            // AI settings not available: send nothing, the server uses its default engine.
        }
        return out
    }

    /** HTTP header values must be printable ASCII on one line; anything else is dropped. */
    private fun headerSafe(v: String): String = v.filter { it.code in 0x20..0x7E }.trim()

    private fun postJson(baseUrl: String, path: String, body: JSONObject, readTimeoutMs: Int): Reply {
        var conn: HttpURLConnection? = null
        try {
            val url = URL(baseUrl.trim().trimEnd('/') + path)
            val bytes = body.toString().toByteArray(Charsets.UTF_8)
            // The same two values also travel in the JSON body; the headers serve servers that read them from there.
            val licenseHeader = headerSafe(body.optString("licenseKey"))
            val deviceHeader = headerSafe(body.optString("deviceId"))
            conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 30_000
                readTimeout = readTimeoutMs
                doOutput = true
                setFixedLengthStreamingMode(bytes.size)
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                setRequestProperty("Accept", "application/json")
                if (licenseHeader.isNotEmpty()) setRequestProperty("x-license-key", licenseHeader)
                if (deviceHeader.isNotEmpty()) setRequestProperty("x-device-id", deviceHeader)
            }
            conn.outputStream.use { it.write(bytes) }
            val status = conn.responseCode
            val stream = if (status in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            // Blank keep-alive bytes may precede the JSON; a non-JSON reply (proxy error page) becomes an empty object.
            val json = try { JSONObject(text.trim()) } catch (e: Exception) { JSONObject() }
            return Reply(status, json)
        } finally {
            try { conn?.disconnect() } catch (ignored: Exception) { }
        }
    }
}
'''

APP_BUILDER_ACTIVITY = r'''package com.zevorix.assistant

import android.annotation.SuppressLint
import android.content.Context
import android.os.Bundle
import android.provider.Settings
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import com.zevorix.assistant.ui.screens.AppBuilderScreen
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale

internal const val AB_SERVER_URL = "__SERVER_URL__"

/**
 * Offline libraries a generated app may load with <script src="libs/NAME"></script>.
 * The APK build copies them into assets/libs/ (appbuilder_export_patch.py, LIB_CATALOG: keep both tables equal);
 * the in-app preview downloads them once from jsDelivr into filesDir/appbuilder_libs.
 */
internal object AbLibs {
    // name -> (npm package@version, file inside the package, description shown to the AI)
    val CATALOG: Map<String, Triple<String, String, String>> = linkedMapOf(
        "phaser.min.js" to Triple("phaser@3.80.1", "dist/phaser.min.js", "Phaser 3 (2D game framework: scenes, sprites, arcade physics, tweens, input; global Phaser)"),
        "three.min.js" to Triple("three@0.149.0", "build/three.min.js", "Three.js r149 (3D graphics; global THREE)"),
        "chart.min.js" to Triple("chart.js@3.9.1", "dist/chart.min.js", "Chart.js 3 (charts on a canvas; global Chart)"),
        "matter.min.js" to Triple("matter-js@0.19.0", "build/matter.min.js", "Matter.js (2D rigid-body physics; global Matter)")
    )
    private const val CDN = "https://cdn.jsdelivr.net/npm"

    fun help(): String = CATALOG.entries.joinToString("; ") { it.key + " = " + it.value.third }

    private fun dir(ctx: Context): File = File(ctx.filesDir, "appbuilder_libs").also { it.mkdirs() }

    fun cached(ctx: Context, name: String): File? {
        if (!CATALOG.containsKey(name)) return null
        val f = File(dir(ctx), name)
        return if (f.isFile && f.length() > 5000) f else null
    }

    /** Downloads (once) every library the project files refer to; returns the names that are still missing. Call on Dispatchers.IO. */
    fun ensure(ctx: Context, files: Map<String, String>): List<String> {
        val wanted = LinkedHashSet<String>()
        val ref = Regex("(?<![A-Za-z0-9_./-])libs/([A-Za-z0-9._-]+\\.js)")
        for ((_, text) in files) {
            ref.findAll(text).forEach { wanted.add(it.groupValues[1]) }
        }
        val missing = ArrayList<String>()
        for (name in wanted) {
            if (cached(ctx, name) != null) continue
            val spec = CATALOG[name]
            if (spec == null || !download(ctx, name, spec.first, spec.second)) missing.add(name)
        }
        return missing
    }

    private fun download(ctx: Context, name: String, pkg: String, path: String): Boolean {
        var conn: HttpURLConnection? = null
        try {
            conn = URL(CDN + "/" + pkg + "/" + path).openConnection() as HttpURLConnection
            conn.connectTimeout = 20_000
            conn.readTimeout = 60_000
            if (conn.responseCode !in 200..299) return false
            val bytes = conn.inputStream.use { it.readBytes() }
            if (bytes.size < 5000) return false
            val target = File(dir(ctx), name)
            val tmp = File(dir(ctx), name + ".tmp")
            tmp.writeBytes(bytes)
            if (!tmp.renameTo(target)) {
                target.writeBytes(bytes)
                tmp.delete()
            }
            return true
        } catch (e: Throwable) {
            return false
        } finally {
            try { conn?.disconnect() } catch (ignored: Throwable) { }
        }
    }
}

private fun abMime(path: String): String = when {
    path.endsWith(".js") -> "application/javascript"
    path.endsWith(".css") -> "text/css"
    path.endsWith(".html") || path.endsWith(".htm") -> "text/html"
    path.endsWith(".json") -> "application/json"
    else -> "text/plain"
}

/** A plain device id derived from ANDROID_ID; the server only uses it to identify the request. */
internal fun abDeviceId(context: Context): String {
    val androidId = Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID) ?: "device"
    return ("ab_" + androidId).replace(Regex("[^A-Za-z0-9_-]"), "").take(64).padEnd(8, '0')
}

internal data class AbApp(val id: String, val title: String, val prompt: String, val updated: Long)

/** Apps live on the phone: filesDir/appbuilder/<id>.html plus index.json. The server keeps nothing. */
internal object AbStore {
    private val ID_PATTERN = Regex("[A-Za-z0-9]{1,32}")

    private fun dir(ctx: Context): File = File(ctx.filesDir, "appbuilder").also { it.mkdirs() }
    private fun indexFile(ctx: Context): File = File(dir(ctx), "index.json")

    /** Write to a temp file first, so a crash in the middle never leaves a half-written app or index. */
    private fun writeAtomic(target: File, text: String) {
        val tmp = File(target.parentFile, target.name + ".tmp")
        try {
            tmp.writeText(text, Charsets.UTF_8)
            if (!tmp.renameTo(target)) {
                target.writeText(text, Charsets.UTF_8)
                tmp.delete()
            }
        } catch (t: Throwable) {
            // Out of memory or disk full: do not leave a half-written temp file behind, let the caller report the failure.
            try { tmp.delete() } catch (ignored: Throwable) { }
            throw t
        }
    }

    fun list(ctx: Context): List<AbApp> {
        val f = indexFile(ctx)
        if (!f.exists()) return emptyList()
        val arr = try {
            JSONArray(f.readText(Charsets.UTF_8))
        } catch (e: Exception) {
            try {
                f.renameTo(File(f.parentFile, "index.corrupt.json"))
            } catch (ignored: Exception) {
                // nothing more to do
            }
            return emptyList()
        } catch (e: Throwable) {
            // Out of memory while reading: show nothing now, but keep the index file untouched.
            return emptyList()
        }
        val out = ArrayList<AbApp>()
        for (i in 0 until arr.length()) {
            try {
                val o = arr.getJSONObject(i)
                val id = o.getString("id")
                if (ID_PATTERN.matches(id) && File(dir(ctx), "$id.html").exists()) {
                    out.add(AbApp(id, o.optString("title").ifBlank { id }, o.optString("prompt"), o.optLong("updated")))
                }
            } catch (e: Exception) {
                // skip one damaged entry, keep the others
            }
        }
        return out.sortedByDescending { it.updated }
    }

    private fun writeIndex(ctx: Context, apps: List<AbApp>) {
        val arr = JSONArray()
        apps.forEach {
            arr.put(JSONObject().put("id", it.id).put("title", it.title).put("prompt", it.prompt).put("updated", it.updated))
        }
        writeAtomic(indexFile(ctx), arr.toString())
    }

    fun load(ctx: Context, id: String): String? {
        if (!ID_PATTERN.matches(id)) return null
        return try {
            File(dir(ctx), "$id.html").readText(Charsets.UTF_8)
        } catch (e: Throwable) {
            null
        }
    }

    fun save(ctx: Context, app: AbApp, html: String) {
        if (!ID_PATTERN.matches(app.id)) throw IllegalArgumentException("bad app id")
        writeAtomic(File(dir(ctx), app.id + ".html"), html)
        val others = list(ctx).filter { it.id != app.id }
        writeIndex(ctx, listOf(app) + others)
    }

    /** Saves a multi-file project: every file in <id>.files.json, and index.html as <id>.html (the list and old code use that one). */
    fun saveFiles(ctx: Context, app: AbApp, files: Map<String, String>) {
        if (!ID_PATTERN.matches(app.id)) throw IllegalArgumentException("bad app id")
        val obj = JSONObject()
        for ((k, v) in files) obj.put(k, v)
        writeAtomic(File(dir(ctx), app.id + ".files.json"), obj.toString())
        save(ctx, app, files["index.html"] ?: "")
    }

    /** All files of a project; an app saved by an older version comes back as just index.html. */
    fun loadFiles(ctx: Context, id: String): Map<String, String>? {
        if (!ID_PATTERN.matches(id)) return null
        return try {
            val f = File(dir(ctx), id + ".files.json")
            val out = LinkedHashMap<String, String>()
            if (f.exists()) {
                val o = JSONObject(f.readText(Charsets.UTF_8))
                val keys = o.keys()
                while (keys.hasNext()) {
                    val k = keys.next()
                    out[k] = o.getString(k)
                }
            }
            if (out.isEmpty()) {
                out["index.html"] = File(dir(ctx), "$id.html").readText(Charsets.UTF_8)
            }
            out
        } catch (e: Throwable) {
            null
        }
    }

    fun delete(ctx: Context, id: String) {
        if (!ID_PATTERN.matches(id)) return
        File(dir(ctx), "$id.files.json").delete()
        File(dir(ctx), "$id.html").delete()
        writeIndex(ctx, list(ctx).filter { it.id != id })
    }
}

class AppBuilderActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize().systemBarsPadding()) {
                    AppBuilderScreen(onClose = { finish() })
                }
            }
        }
    }
}

/**
 * Runs a generated app in a locked-down WebView: no JavaScript bridge to the app, no file or content access,
 * every sub-resource request answered with an empty reply (the page also carries a no-network CSP from the server),
 * navigation blocked, and a private origin per app so two apps never share localStorage.
 */
/** In the preview window.AB exists but is inactive (AB.available = false); the real one lives in the built APK. Same method names as ab_native.js. */
private const val AB_PREVIEW_STUB = "<script>(function(){var m={permissions:['request','check'],bluetooth:['isEnabled','enable','paired','scan','connect','send','read','subscribe','disconnect']," +
    "wifi:['info','scan','connect','openSettings'],location:['get'],speech:['speak','stopSpeaking','listen']," +
    "device:['info','vibrate','keepScreenOn','flashlight','copy','toast','openUrl','share','orientation'],notify:['show'],file:['save']};" +
    "var AB={available:false,preview:true,version:1,on:function(){},off:function(){}};" +
    "function rej(){return Promise.reject(new Error('Native features work only in the installed APK'));}" +
    "for(var k in m){AB[k]={};for(var i=0;i<m[k].length;i++){AB[k][m[k][i]]=rej;}}window.AB=AB;})();</script>"

internal fun abWithPreviewStub(html: String): String {
    val m = Regex("<head\\b[^>]*>", RegexOption.IGNORE_CASE).find(html)
    return if (m != null) html.substring(0, m.range.last + 1) + AB_PREVIEW_STUB + html.substring(m.range.last + 1) else AB_PREVIEW_STUB + html
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
internal fun AbWebView(html: String, appId: String, modifier: Modifier, files: Map<String, String> = emptyMap()) {
    val context = LocalContext.current
    val webView = remember(html, appId, files) {
        try {
            WebView(context).apply {
                settings.javaScriptEnabled = true
                settings.domStorageEnabled = true
                settings.allowFileAccess = false
                settings.allowContentAccess = false
                settings.javaScriptCanOpenWindowsAutomatically = false
                settings.setSupportMultipleWindows(false)
                settings.setGeolocationEnabled(false)
                settings.mediaPlaybackRequiresUserGesture = true
                webChromeClient = WebChromeClient()
                webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean = true

                    // Only this app's own files (and the cached local libraries) are served; everything else gets an empty reply.
                    override fun shouldInterceptRequest(view: WebView?, request: WebResourceRequest?): WebResourceResponse? {
                        if (request == null || request.isForMainFrame) return null
                        val empty = WebResourceResponse("text/plain", "utf-8", ByteArrayInputStream(ByteArray(0)))
                        return try {
                            if (!request.url.host.equals("app-$appId.zevorix.invalid", ignoreCase = true)) {
                                empty
                            } else {
                                val path = (request.url.path ?: "").trimStart('/')
                                if (path.startsWith("libs/")) {
                                    val lib = AbLibs.cached(context, path.removePrefix("libs/"))
                                    if (lib != null) WebResourceResponse("application/javascript", "utf-8", lib.inputStream()) else empty
                                } else {
                                    val text = files[path]
                                    if (text != null) {
                                        WebResourceResponse(abMime(path), "utf-8", ByteArrayInputStream(text.toByteArray(Charsets.UTF_8)))
                                    } else {
                                        empty
                                    }
                                }
                            }
                        } catch (e: Throwable) {
                            empty
                        }
                    }
                }
                loadDataWithBaseURL("https://app-$appId.zevorix.invalid/", abWithPreviewStub(html), "text/html", "UTF-8", null)
            }
        } catch (e: Throwable) {
            // No WebView on this device, or not enough memory for this page: show a message instead of crashing.
            null
        }
    }
    DisposableEffect(webView) {
        onDispose {
            try {
                if (webView != null) {
                    (webView.parent as? ViewGroup)?.removeView(webView)
                    webView.stopLoading()
                    webView.destroy()
                }
            } catch (e: Throwable) {
                // already gone
            }
        }
    }
    if (webView != null) {
        AndroidView(factory = { webView }, modifier = modifier)
    } else {
        Box(modifier = modifier, contentAlignment = Alignment.Center) {
            Text(
                if (Locale.getDefault().language == "ar") "تعذّر عرض التطبيق (الذاكرة أو WebView غير متاح)"
                else "Could not display the app (low memory or WebView unavailable)"
            )
        }
    }
}
'''.replace('__SERVER_URL__', SERVER_URL)

APP_BUILDER_SCREEN = r'''package com.zevorix.assistant.ui.screens

import android.content.ActivityNotFoundException
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.provider.Settings
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import com.zevorix.assistant.AB_SERVER_URL
import com.zevorix.assistant.AbApp
import com.zevorix.assistant.AbLibs
import com.zevorix.assistant.AbStore
import com.zevorix.assistant.AbWebView
import com.zevorix.assistant.abDeviceId
import com.zevorix.assistant.service.AppBuilderClient
import com.zevorix.assistant.service.AppBuilderResult
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.util.Locale

/** A saved build: [where] is shown to the user, [uri] opens it (null if no safe Uri could be made), [mime] is its type. */
private class AbSavedFile(val where: String, val uri: Uri?, val mime: String)

/**
 * Opens a saved file. APK: asks for the "install unknown apps" permission first when it is missing (returns 1), then
 * starts the installer. Other files open with a matching app. Returns 0 = opened, 1 = permission screen shown,
 * 2 = no app can open this file, 3 = could not open it. Never throws.
 */
private fun abOpenSavedFile(context: Context, saved: AbSavedFile): Int {
    val uri = saved.uri ?: return 3
    return try {
        val isApk = saved.mime == "application/vnd.android.package-archive"
        if (isApk && Build.VERSION.SDK_INT >= 26 && !context.packageManager.canRequestPackageInstalls()) {
            val settings = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + context.packageName))
            settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(settings)
            1
        } else {
            val view = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, saved.mime)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(view)
            0
        }
    } catch (e: ActivityNotFoundException) {
        2
    } catch (e: Throwable) {
        3
    }
}

/** Saves the built file (APK / IPA / zip) in the public Downloads folder; returns where it went. Call from Dispatchers.IO. */
private fun abSaveBuiltFile(context: Context, fileName: String, bytes: ByteArray): AbSavedFile {
    val safe = fileName.replace(Regex("[^A-Za-z0-9._-]"), "_").ifBlank { "app.bin" }
    val mime = when {
        safe.endsWith(".apk", ignoreCase = true) -> "application/vnd.android.package-archive"
        safe.endsWith(".zip", ignoreCase = true) -> "application/zip"
        else -> "application/octet-stream"
    }
    if (Build.VERSION.SDK_INT >= 29) {
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, safe)
            put(MediaStore.Downloads.MIME_TYPE, mime)
            put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
        }
        val uri = context.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
            ?: throw IllegalStateException("could not create the download entry")
        val out = context.contentResolver.openOutputStream(uri)
            ?: throw IllegalStateException("could not open the download entry")
        out.use { it.write(bytes) }
        // Android 10+: the entry we just created in Downloads; our own Uri, opened with a read grant.
        return AbSavedFile(Environment.DIRECTORY_DOWNLOADS + "/" + safe, uri, mime)
    }
    val dir = context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: context.filesDir
    dir.mkdirs()
    val target = File(dir, safe)
    target.writeBytes(bytes)
    // Older Android: the file is in the app's own Downloads folder, shared through the FileProvider declared in the manifest.
    val shared = try {
        FileProvider.getUriForFile(context, context.packageName + ".appbuilder.fileprovider", target)
    } catch (e: Throwable) {
        null
    }
    return AbSavedFile(target.absolutePath, shared, mime)
}

/**
 * The App Builder screen: describe an app, build it through the server (/api/appbuilder/build), run it in AbWebView,
 * and edit it when the server supports it. Apps are stored on the phone (AbStore). Completely free: no payment or credits.
 * Hosted by com.zevorix.assistant.AppBuilderActivity.
 */
@Composable
fun AppBuilderScreen(onClose: () -> Unit = {}) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val ar = remember { Locale.getDefault().language == "ar" }
    val lang = if (ar) "ar" else "en"
    fun tr(a: String, e: String) = if (ar) a else e

    val deviceId = remember { abDeviceId(context) }

    val apps = remember { mutableStateListOf<AbApp>() }
    var appName by remember { mutableStateOf("") }
    var selectedPlatform by remember { mutableStateOf("Android") }
    var prompt by remember { mutableStateOf("") }
    var editText by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var openApp by remember { mutableStateOf<AbApp?>(null) }
    var openHtml by remember { mutableStateOf("") }
    var openFiles by remember { mutableStateOf<Map<String, String>>(emptyMap()) }
    var showEdit by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf<AbApp?>(null) }
    var savedFile by remember { mutableStateOf<AbSavedFile?>(null) }

    fun errorText(f: AppBuilderResult.Failure): String {
        val c = f.code
        val text = when {
            c == "BAD_APP_NAME" -> tr("اسم التطبيق غير صالح", "Invalid app name")
            c == "BAD_PACKAGE_NAME" -> tr("معرّف الحزمة غير صالح", "Invalid package name")
            c == "BAD_PLATFORM" -> tr("نظام التشغيل غير صالح", "Invalid target platform")
            c == "BAD_PROJECT" -> tr("بيانات المشروع غير صالحة", "Invalid project data")
            c == "APPBUILDER_NOT_AVAILABLE" ->
                tr("خدمة البناء غير متاحة على الخادم حالياً", "The build service is unavailable on the server")
            c == "BUILDER_BUSY" ->
                tr("تعذّر البدء: خادم البناء مشغول، أعد المحاولة بعد قليل", "Could not start: the build server is busy, try again shortly")
            c == "DISPATCH_FAILED" ->
                tr("تعذّر بدء البناء على GitHub، أعد المحاولة", "Could not start the build on GitHub, try again")
            c == "JOB_NOT_FOUND" ->
                tr("تعذّر العثور على عملية البناء (ربما أُعيد تشغيل الخادم)", "Could not find the build job (the server may have restarted)")
            c == "BUILD_FAILED" ->
                tr("تعذّر بناء التطبيق: ", "Could not build the app: ") + f.message.trim().takeLast(300)
            c == "RATE_LIMIT" -> tr("طلبات كثيرة، انتظر قليلاً", "Too many requests, wait a moment")
            c == "BAD_PROMPT" -> tr("الوصف فارغ أو طويل جداً", "The description is empty or too long")
            c == "BAD_APP" -> tr("ملف التطبيق غير صالح للتعديل", "The app file cannot be edited")
            c == "EDIT_NOT_SUPPORTED" -> tr("تعديل التطبيق غير متاح على الخادم حالياً", "Editing is unavailable on the server right now")
            c == "AI_BAD_REPLY" -> tr("لم ينتج الذكاء الاصطناعي تطبيقاً صالحاً، أعد المحاولة", "The AI did not produce a valid app, try again")
            c.startsWith("AI_FAILED") || c == "AI_ERROR" -> tr("تعذّر على الذكاء الاصطناعي الرد الآن، أعد المحاولة", "The AI could not answer right now, try again")
            c == "NET_TIMEOUT" -> tr("السيرفر لم يرد في الوقت المناسب", "The server did not answer in time")
            c == "NET_ERROR" -> tr("تعذّر الاتصال بالسيرفر", "Could not reach the server")
            c == "OUT_OF_MEMORY" -> tr("ذاكرة الجهاز غير كافية لهذا الطلب، أغلق التطبيقات الأخرى وأعد المحاولة", "Not enough device memory for this request, close other apps and try again")
            c == "CLIENT_ERROR" -> tr("حدث خطأ غير متوقع في التطبيق، أعد المحاولة", "Unexpected error in the app, try again")
            c.startsWith("HTTP_") ->
                tr("السيرفر غير متاح الآن (" + c.removePrefix("HTTP_") + ")، أعد المحاولة بعد قليل",
                    "The server is unavailable right now (" + c.removePrefix("HTTP_") + "), try again shortly")
            else -> tr("خطأ من السيرفر: ", "Server error: ") + c
        }
        return text
    }

    LaunchedEffect(Unit) {
        val stored = withContext(Dispatchers.IO) { AbStore.list(context) }
        apps.clear()
        apps.addAll(stored)
    }

    fun libsNote(missing: List<String>): String =
        if (missing.isEmpty()) "" else tr("تعذّر تنزيل مكتبة المعاينة: ", "Could not download the preview library: ") + missing.joinToString(", ")

    fun openSaved(saved: AbSavedFile) {
        status = when (abOpenSavedFile(context, saved)) {
            0 -> ""
            1 -> tr("اسمح للتطبيق بتثبيت التطبيقات من هذا المصدر ثم اضغط «فتح / تثبيت» مرة أخرى",
                "Allow installing apps from this source, then tap Open / Install again")
            2 -> tr("تعذّر العثور على تطبيق يفتح هذا الملف، ستجده في التنزيلات",
                "Could not find an app to open this file; it is in Downloads")
            else -> tr("تعذّر فتح الملف", "Could not open the file")
        }
    }

    fun openExisting(app: AbApp) {
        scope.launch {
            val files = withContext(Dispatchers.IO) { AbStore.loadFiles(context, app.id) }
            if (files == null) {
                status = tr("تعذّر فتح التطبيق", "Could not open the app")
            } else {
                val missing = withContext(Dispatchers.IO) {
                    try {
                        AbLibs.ensure(context, files)
                    } catch (e: Throwable) {
                        emptyList<String>()
                    }
                }
                openFiles = files
                openHtml = files["index.html"] ?: ""
                openApp = app
                showEdit = false
                editText = ""
                status = libsNote(missing)
            }
        }
    }

    fun generate() {
        if (busy) return
        if (AB_SERVER_URL.isBlank()) {
            status = tr("عنوان السيرفر غير مضبوط", "The server URL is not configured")
            return
        }
        val description = prompt.trim()
        if (appName.trim().isEmpty()) {
            status = tr("اكتب اسم التطبيق أولاً", "Enter the app name first")
            return
        }
        if (description.isEmpty()) {
            status = tr("اكتب وصف التطبيق أولاً", "Describe the app first")
            return
        }
        val text = tr("اسم التطبيق: ", "App name: ") + appName.trim() +
            "\n" + tr("النظام المستهدف: ", "Target platform: ") + selectedPlatform +
            "\n" + tr("وصف التطبيق: ", "App description: ") + description
        busy = true
        savedFile = null
        status = tr("الذكاء الاصطناعي يخطط ويكتب ملفات تطبيقك... قد يستغرق عدة دقائق", "The AI is planning and writing your app files... this can take several minutes")
        scope.launch {
            try {
                val r = AppBuilderClient.generateProject(AB_SERVER_URL, deviceId, text, lang, appName.trim()) { m -> status = m }
                when (r) {
                    is AppBuilderResult.Success -> {
                        val now = System.currentTimeMillis()
                        val app = AbApp(now.toString(36), r.title.ifBlank { text.take(40) }, text, now)
                        val saved = withContext(Dispatchers.IO) {
                            try {
                                AbStore.saveFiles(context, app, r.files)
                                true
                            } catch (e: CancellationException) {
                                throw e
                            } catch (e: Throwable) {
                                false
                            }
                        }
                        val missing = withContext(Dispatchers.IO) {
                            try {
                                AbLibs.ensure(context, r.files)
                            } catch (e: Throwable) {
                                emptyList<String>()
                            }
                        }
                        if (saved) {
                            apps.removeAll { it.id == app.id }
                            apps.add(0, app)
                        }
                        prompt = ""
                        openFiles = r.files
                        openHtml = r.files["index.html"] ?: ""
                        openApp = app
                        showEdit = false
                        status = if (!saved) tr("تعذّر حفظ التطبيق على الجهاز (المساحة ممتلئة؟)", "Could not save the app on this device (storage full?)")
                        else if (missing.isNotEmpty()) libsNote(missing)
                        else tr("الملفات جاهزة. جرّب المعاينة ثم اضغط «APK» لبناء الملف", "The files are ready. Try the preview, then tap APK to build the file")
                    }
                    is AppBuilderResult.Failure -> status = errorText(r)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: OutOfMemoryError) {
                status = tr("ذاكرة الجهاز غير كافية لهذا الطلب، أغلق التطبيقات الأخرى وأعد المحاولة", "Not enough device memory for this request, close other apps and try again")
            } catch (e: Throwable) {
                status = tr("حدث خطأ: ", "Error: ") + (e.message ?: e.javaClass.simpleName)
            } finally {
                busy = false
            }
        }
    }

    fun buildApk() {
        if (busy) return
        val current = openApp ?: return
        val files = openFiles
        if (files.isEmpty()) return
        busy = true
        savedFile = null
        status = tr("جارٍ بناء ملف التطبيق على GitHub... قد يستغرق عدة دقائق", "Building the app file on GitHub... this can take several minutes")
        scope.launch {
            try {
                val r = AppBuilderClient.buildApk(AB_SERVER_URL, deviceId, files, current.prompt, lang, current.title, selectedPlatform)
                when (r) {
                    is AppBuilderResult.Success -> {
                        // The server built a real app file (APK / IPA / zip): save it to Downloads.
                        val fileBytes: ByteArray = r.file ?: ByteArray(0)
                        val saveName = r.fileName.ifBlank { current.title.ifBlank { "app" } }
                        val where = withContext(Dispatchers.IO) {
                            try {
                                abSaveBuiltFile(context, saveName, fileBytes)
                            } catch (e: CancellationException) {
                                throw e
                            } catch (e: Throwable) {
                                null
                            }
                        }
                        savedFile = where
                        status = if (where != null) tr("تم حفظ الملف في: ", "File saved to: ") + where.where
                        else tr("تعذّر حفظ الملف على الجهاز (المساحة ممتلئة؟)", "Could not save the file on this device (storage full?)")
                    }
                    is AppBuilderResult.Failure -> status = errorText(r)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: OutOfMemoryError) {
                status = tr("ذاكرة الجهاز غير كافية لهذا الطلب، أغلق التطبيقات الأخرى وأعد المحاولة", "Not enough device memory for this request, close other apps and try again")
            } catch (e: Throwable) {
                status = tr("حدث خطأ: ", "Error: ") + (e.message ?: e.javaClass.simpleName)
            } finally {
                busy = false
            }
        }
    }

    fun applyEdit() {
        if (busy) return
        val current = openApp ?: return
        val text = editText.trim()
        if (text.isEmpty()) {
            status = tr("اكتب ما تريد تغييره", "Write what should change")
            return
        }
        busy = true
        status = tr("جارٍ تعديل التطبيق...", "Updating the app...")
        scope.launch {
            try {
                val r = AppBuilderClient.editProject(AB_SERVER_URL, deviceId, text, current.prompt, openFiles, lang) { m -> status = m }
                when (r) {
                    is AppBuilderResult.Success -> {
                        val updatedApp = current.copy(
                            title = if (r.title.isNotBlank()) r.title else current.title,
                            updated = System.currentTimeMillis()
                        )
                        val saved = withContext(Dispatchers.IO) {
                            try {
                                AbStore.saveFiles(context, updatedApp, r.files)
                                true
                            } catch (e: CancellationException) {
                                throw e
                            } catch (e: Throwable) {
                                false
                            }
                        }
                        val missing = withContext(Dispatchers.IO) {
                            try {
                                AbLibs.ensure(context, r.files)
                            } catch (e: Throwable) {
                                emptyList<String>()
                            }
                        }
                        if (saved) {
                            apps.removeAll { it.id == updatedApp.id }
                            apps.add(0, updatedApp)
                        }
                        openApp = updatedApp
                        openFiles = r.files
                        openHtml = r.files["index.html"] ?: ""
                        editText = ""
                        showEdit = false
                        status = if (!saved) tr("تم التعديل لكن تعذّر حفظه على الجهاز", "The change was applied but could not be saved on this device")
                        else if (missing.isNotEmpty()) libsNote(missing)
                        else tr("تم تطبيق التعديل. اضغط «APK» لبناء ملف جديد", "Change applied. Tap APK to build a new file")
                    }
                    is AppBuilderResult.Failure -> status = errorText(r)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: OutOfMemoryError) {
                status = tr("ذاكرة الجهاز غير كافية لهذا الطلب، أغلق التطبيقات الأخرى وأعد المحاولة", "Not enough device memory for this request, close other apps and try again")
            } catch (e: Throwable) {
                status = tr("حدث خطأ: ", "Error: ") + (e.message ?: e.javaClass.simpleName)
            } finally {
                busy = false
            }
        }
    }

    BackHandler(enabled = openApp != null) {
        openApp = null
        showEdit = false
        status = ""
    }
    // Leaving while a request is running would lose a result that may already be built: keep the user here.
    BackHandler(enabled = busy) {
        status = tr("انتظر حتى ينتهي الطلب الحالي", "Please wait until the current request finishes")
    }

    val cur = openApp
    if (cur != null) {
        Column(modifier = Modifier.fillMaxSize()) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                TextButton(enabled = !busy, onClick = {
                    openApp = null
                    showEdit = false
                    status = ""
                }) { Text(tr("رجوع", "Back")) }
                Text(cur.title, modifier = Modifier.weight(1f), maxLines = 1,
                    overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleMedium)
                OutlinedButton(enabled = !busy, onClick = { buildApk() }) {
                    Text("\uD83D\uDCE6 APK")
                }
                OutlinedButton(enabled = !busy, onClick = { showEdit = !showEdit }) {
                    Text("✏️ " + tr("تعديل", "Edit"))
                }
            }
            if (showEdit) {
                Column(modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {
                    OutlinedTextField(
                        value = editText, onValueChange = { editText = it },
                        modifier = Modifier.fillMaxWidth(), minLines = 2, maxLines = 4,
                        enabled = !busy,
                        label = { Text(tr("ماذا تريد أن تغيّر؟", "What should change?")) }
                    )
                    Spacer(Modifier.height(6.dp))
                    Button(enabled = !busy, onClick = { applyEdit() }) {
                        Text(tr("طبّق التعديل", "Apply change"))
                    }
                    Spacer(Modifier.height(6.dp))
                }
            }
            if (status.isNotBlank()) Text(
                status,
                color = if (status.contains("خطأ") || status.contains("تعذّر") || status.contains("طلبات كثيرة") || status.contains("فارغ") ||
                    status.contains("غير صالح") || status.contains("غير متاح") || status.contains("Error") ||
                    status.contains("Could not") || status.contains("Not enough") || status.contains("Invalid") ||
                    status.contains("unavailable") ||
                    status.contains("too many") || status.contains("empty") || status.contains("cannot be")
                ) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp)
            )
            if (busy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            val savedHere = savedFile
            if (savedHere != null && savedHere.uri != null) {
                OutlinedButton(
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                    onClick = { openSaved(savedHere) }
                ) { Text("\uD83D\uDCC2  " + tr("فتح / تثبيت", "Open / Install")) }
            }
            AbWebView(openHtml, cur.id, Modifier.fillMaxWidth().weight(1f), openFiles)
        }
    } else {
        Column(
            modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(tr("صانع التطبيقات الذكي", "Smart App Builder"), style = MaterialTheme.typography.headlineSmall)
                    Text("Zevorix App Studio", style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                TextButton(enabled = !busy, onClick = onClose) { Text("➜  " + tr("رجوع", "Back")) }
            }

            Text(tr("1. اختر نظام التشغيل المستهدف", "1. Choose the target operating system"),
                style = MaterialTheme.typography.titleMedium)
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val platforms = listOf(
                    Triple("Android", "APK", "☄"),
                    Triple("iOS", "IPA", "▯"),
                    Triple("Windows", "ZIP", "▰")
                )
                platforms.forEach { (platform, extension, symbol) ->
                    val selected = selectedPlatform == platform
                    Card(
                        modifier = Modifier.weight(1f).clickable(enabled = !busy) { selectedPlatform = platform },
                        colors = CardDefaults.cardColors(
                            containerColor = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface
                        )
                    ) {
                        Column(
                            modifier = Modifier.fillMaxWidth().padding(vertical = 16.dp, horizontal = 4.dp),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.spacedBy(5.dp)
                        ) {
                            Text(symbol, style = MaterialTheme.typography.headlineMedium,
                                color = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.primary)
                            Text(platform, style = MaterialTheme.typography.titleMedium,
                                color = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface)
                            Text(extension, style = MaterialTheme.typography.bodyMedium,
                                color = if (selected) MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.8f)
                                    else MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }

            if (selectedPlatform == "iOS") Text(
                tr("تنبيه: ملف IPA الناتج هيكل تجريبي غير قابل للتشغيل على الآيفون حالياً.",
                    "Note: the generated IPA is an experimental package and cannot run on an iPhone yet."),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(tr("2. تفاصيل ومواصفات التطبيق", "2. App details and specifications"),
                style = MaterialTheme.typography.titleMedium)
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(
                        value = appName, onValueChange = { appName = it },
                        modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = !busy,
                        label = { Text(tr("اسم التطبيق", "App name")) },
                        placeholder = { Text(tr("مثال: متجري الذكي", "e.g. My Smart Store")) }
                    )
                    OutlinedTextField(
                        value = prompt, onValueChange = { prompt = it },
                        modifier = Modifier.fillMaxWidth(), minLines = 4, maxLines = 7, enabled = !busy,
                        label = { Text(tr("شرح فكرة التطبيق والشاشات المطلوبة...", "Describe the app idea and required screens...")) },
                        placeholder = { Text(tr("اكتب ما الذي يفعله التطبيق وما الشاشات التي تحتاجها",
                            "Describe what the app does and which screens you need")) }
                    )
                    Text(tr("أفكار سريعة للتجربة:", "Quick ideas to try:"),
                        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Button(
                        enabled = !busy,
                        modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp),
                        shape = RoundedCornerShape(28.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color(0xFF0B0F2A),
                            contentColor = Color(0xFF00F0FF),
                            disabledContainerColor = Color(0xFF3A3F5A),
                            disabledContentColor = Color(0xFF8A90A8)
                        ),
                        border = BorderStroke(2.dp, Color(0xFFFF2BD6)),
                        onClick = {
                            appName = tr("تحدي النيون السريع", "Neon Dodge Challenge")
                            prompt = tr(
                                "لعبة أركيد مصغرة بعنوان تحدي النيون السريع، تعمل بالكامل داخل ملف HTML واحد مستقل بدون إنترنت وبدون أي مكتبات خارجية أو CDN، وباستخدام عنصر HTML5 Canvas فقط للرسم، بتصميم نيون متوهج (ألوان سماوي وبنفسجي ووردي وأخضر مضيئة مع تأثير توهج) على خلفية داكنة في وضع ليلي. فكرة اللعبة: يتحكم اللاعب بمركبة أو كرة نيون مضيئة أسفل الشاشة عن طريق اللمس أو السحب يميناً ويساراً (ويدعم أيضاً الماوس وأسهم لوحة المفاتيح)، ويجب عليه تفادي أشعة الليزر والنيازك الساقطة من أعلى الشاشة وجمع بلورات الطاقة المضيئة التي تزيد النقاط وتضاعف السرعة تدريجياً. مؤثرات: انفجار جسيمات ملونة عند جمع كل بلورة وانفجار أكبر عند الاصطدام، وذيل مضيء خلف المركبة، ونجوم خلفية متحركة. عداد النقاط الحالي وأعلى نتيجة ظاهران أعلى الشاشة، وتُحفظ أعلى نتيجة عبر دالتي load(key, fallback) وsave(key, value) الآمنتين. مستويات صعوبة تتصاعد تلقائياً: كلما زادت النقاط تزداد سرعة السقوط وعدد الأشعة والنيازك. تبدأ اللعبة فوراً عند فتح التطبيق بشاشة بداية جذابة وواضحة فيها اسم اللعبة وأعلى نتيجة وزر ابدأ كبير، وعند الخسارة تظهر شاشة نهاية فيها النتيجة وزر إعادة اللعب الفوري بضغطة واحدة. تصميم متجاوب لشاشات الهاتف وبدون أي تعقيد، وبدون نصوص أو عناصر خارج الشاشة.",
                                "A tiny arcade game called Neon Dodge Challenge that runs entirely inside ONE standalone HTML file, offline, with no external libraries or CDN, drawn only with the HTML5 Canvas, with glowing neon graphics (bright cyan, purple, pink and green with a glow effect) on a dark night-mode background. Gameplay: the player controls a glowing neon ship or ball at the bottom of the screen by touch or by dragging left and right (mouse and keyboard arrow keys also work), and must dodge laser beams and meteors falling from the top while collecting glowing energy crystals that add points and gradually increase the speed. Effects: a burst of colorful particles when a crystal is collected and a bigger explosion on collision, a glowing trail behind the ship, and moving background stars. The current score and the best score are shown at the top, and the best score is saved through the safe load(key, fallback) and save(key, value) functions. Difficulty rises automatically: as the score grows, objects fall faster and more beams and meteors appear. The game starts immediately when opened with an attractive, clear start screen showing the game title, the best score and a big start button, and after a loss a game over screen shows the score and a one-tap instant replay button. Responsive for phone screens and simple, with nothing outside the screen."
                            )
                        }
                    ) { Text("\uD83C\uDFAE  " + tr("لعبة تحدي النيون", "Neon Dodge Game"), style = MaterialTheme.typography.titleMedium) }
                    OutlinedButton(
                        enabled = !busy,
                        modifier = Modifier.fillMaxWidth(),
                        onClick = {
                            appName = tr("قفز النجوم", "Star Hopper")
                            prompt = tr(
                                "لعبة منصات ثنائية الأبعاد باسم قفز النجوم باستخدام مكتبة Phaser: لاعب يقفز بين منصات متحركة ويجمع نجوماً ويتجنب الأعداء، مع نقاط وثلاث أرواح وثلاثة مستويات تزداد صعوبة، وأزرار لمس كبيرة (يسار ويمين وقفز)، وشاشة بداية وشاشة نهاية، وأعلى نتيجة محفوظة.",
                                "A 2D platformer called Star Hopper using the Phaser library: the player jumps between moving platforms, collects stars and avoids enemies, with score, three lives and three levels that get harder, big touch buttons (left, right, jump), a start screen and a game over screen, and a saved best score."
                            )
                        }
                    ) { Text("\uD83D\uDE80  " + tr("لعبة Phaser (ملفات متعددة)", "Phaser game (multi-file)")) }
                    OutlinedButton(
                        enabled = !busy,
                        modifier = Modifier.fillMaxWidth(),
                        onClick = {
                            appName = tr("راصد أهم الأخبار", "Top News Radar")
                            prompt = tr(
                                "تطبيق أخبار متجاوب للهواتف باسم راصد أهم الأخبار، يعمل داخل ملف HTML واحد مستقل بدون CDN وبدون أي مكتبات خارجية، بصياغة JavaScript بمستوى ES2015 فقط (var وlet وconst والدوال والدوال السهمية وقوالب النصوص) وبدون ?. أو ?? أو async/await أو أي صياغة حديثة غير مدعومة في المتصفحات القديمة، ويستخدم Promise مع then وcatch بدلاً من async/await. يجلب الأخبار الحية عبر fetch داخل try/catch من واجهة Hacker News العامة: أولاً https://hacker-news.firebaseio.com/v0/topstories.json لأخذ أول 12 معرّفاً فقط، ثم لكل معرّف يجلب https://hacker-news.firebaseio.com/v0/item/ متبوعاً بالمعرّف ثم .json للحصول على العنوان (title) والرابط (url) والوقت (time بالثواني) والناشر (by). يعرض كل خبر في بطاقة واضحة فيها العنوان والناشر والوقت النسبي (مثل منذ ساعتين) وزر نجمة للمفضلة وزر فتح الخبر. فيه تبويبان بسيطان في الأعلى: الكل والمفضلة، مع تمييز التبويب النشط، وزر تحديث لإعادة الجلب، ورسالة فارغة لطيفة في المفضلة عندما لا توجد عناصر. يمكن حفظ الخبر في المفضلة أو إزالته منها بضغطة واحدة، وتُحفظ المفضلة (بنسخة كاملة من العنوان والرابط والوقت والناشر) عبر دالتي load(key, fallback) وsave(key, value) الآمنتين فقط، وتبقى المفضلة ظاهرة حتى دون إنترنت. لفتح رابط الخبر يستخدم الشرط (window.AB && AB.available) ? AB.device.openUrl(url) : window.open(url, '_blank') داخل try/catch، ومع معالجة الحالة التي لا يوجد فيها رابط خارجي للخبر (مثل منشورات Ask HN) بفتح رابط https://news.ycombinator.com/item?id= متبوعاً بالمعرّف أو بإظهار رسالة قصيرة بدل أن يتعطل الزر. إذا فشل الاتصال أو لم تتوفر شبكة أو كان التطبيق في المعاينة المعزولة، يعرض تلقائياً قائمة من 8 أخبار تجريبية محلية واضحة مكتوبة داخل الكود مع شريط رسالة توضيحية ظاهر مثل: تعذّر الاتصال بالإنترنت، هذه أخبار تجريبية للعرض فقط، مع زر إعادة المحاولة، ودون أي تعطل أو صفحة بيضاء، وإذا فشل خبر واحد فقط يتم تجاهله ويكمل عرض البقية. تظهر حالة تحميل (جارٍ تحميل الأخبار...) أثناء الجلب. تصميم داكن أنيق ومتجاوب لشاشات الهاتف مع أزرار كبيرة سهلة اللمس، وكل النصوص المرئية بالعربية (dir=rtl)، ويجب أن تظهر الشاشة الأولى محتوى حقيقياً فوراً.",
                                "A phone-responsive news app called Top News Radar that runs inside ONE standalone HTML file with no CDN and no external libraries, written in ES2015-level JavaScript only (var, let, const, functions, arrow functions, template strings) with NO optional chaining (?.), NO nullish coalescing (??), NO async/await or any newer syntax unsupported by old browsers; use Promises with then and catch instead of async/await. It fetches live news with fetch inside try/catch from the public Hacker News API: first https://hacker-news.firebaseio.com/v0/topstories.json to take only the first 12 ids, then for each id it fetches https://hacker-news.firebaseio.com/v0/item/ followed by the id and .json to get the title, url, time (in seconds) and author (by). Each story is shown in a clear card with the title, the author, the relative time (such as 2 hours ago), a star button for favorites and an open button. It has two simple tabs at the top, All and Favorites, with the active tab highlighted, a refresh button that fetches again, and a friendly empty message in Favorites when there are no items. A story can be saved to favorites or removed with one tap, and the favorites (a full copy of the title, url, time and author) are saved ONLY through the safe load(key, fallback) and save(key, value) functions, so favorites stay visible even offline. To open a story link it uses (window.AB && AB.available) ? AB.device.openUrl(url) : window.open(url, '_blank') inside try/catch, and it handles stories that have no external link (such as Ask HN posts) by opening https://news.ycombinator.com/item?id= followed by the id or by showing a short message instead of a broken button. If the connection fails, no network is available or the app runs in the isolated preview, it automatically shows a list of 8 clear local sample stories written inside the code together with a visible explanatory banner such as: Could not connect to the internet, these are sample stories for demo only, plus a retry button, with no crash and no blank page; if only one story fails to load it is skipped and the rest are still shown. A loading state (Loading news...) is shown while fetching. Elegant dark responsive design for phone screens with big touch-friendly buttons, all visible text in English, and the first screen shows real content immediately."
                            )
                        }
                    ) { Text("📰  " + tr("تطبيق أهم الأخبار (إنترنت)", "Top News App (Internet)")) }
                }
            }

            Button(enabled = !busy, onClick = { generate() },
                modifier = Modifier.fillMaxWidth().heightIn(min = 58.dp)) {
                Text(if (busy) tr("جارٍ العمل...", "Working...")
                    else "🚀  " + tr("اكتب التطبيق وافتح المعاينة", "Write the app and open the preview"),
                    style = MaterialTheme.typography.titleMedium)
            }
            if (busy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            if (status.isNotBlank()) Text(
                status,
                color = if (status.contains("خطأ") || status.contains("تعذّر") || status.contains("طلبات كثيرة") || status.contains("فارغ") ||
                    status.contains("غير صالح") || status.contains("غير متاح") || status.contains("Error") ||
                    status.contains("Could not") || status.contains("Not enough") || status.contains("Invalid") ||
                    status.contains("unavailable") ||
                    status.contains("too many") || status.contains("empty") || status.contains("cannot be")
                ) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant
            )

            val saved = savedFile
            if (saved != null && saved.uri != null) {
                OutlinedButton(
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        status = when (abOpenSavedFile(context, saved)) {
                            0 -> ""
                            1 -> tr("اسمح للتطبيق بتثبيت التطبيقات من هذا المصدر ثم اضغط «فتح / تثبيت» مرة أخرى",
                                "Allow installing apps from this source, then tap Open / Install again")
                            2 -> tr("تعذّر العثور على تطبيق يفتح هذا الملف، ستجده في التنزيلات",
                                "Could not find an app to open this file; it is in Downloads")
                            else -> tr("تعذّر فتح الملف", "Could not open the file")
                        }
                    }
                ) { Text("📂  " + tr("فتح / تثبيت", "Open / Install")) }
            }

            if (apps.isNotEmpty()) {
                Spacer(Modifier.height(4.dp))
                Text(tr("تطبيقاتي", "My apps"), style = MaterialTheme.typography.titleMedium)
                apps.forEach { app ->
                    key(app.id) {
                        Card(modifier = Modifier.fillMaxWidth().clickable(enabled = !busy) { openExisting(app) }) {
                            Row(modifier = Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(app.title, style = MaterialTheme.typography.titleSmall,
                                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text(app.prompt, style = MaterialTheme.typography.bodySmall,
                                        maxLines = 2, overflow = TextOverflow.Ellipsis)
                                }
                                TextButton(enabled = !busy, onClick = { confirmDelete = app }) { Text("🗑") }
                            }
                        }
                    }
                }
            }
        }
    }

    val toDelete = confirmDelete
    if (toDelete != null) {
        AlertDialog(
            onDismissRequest = { confirmDelete = null },
            title = { Text(toDelete.title) },
            text = { Text(tr("حذف هذا التطبيق من جهازك؟", "Delete this app from your device?")) },
            confirmButton = {
                TextButton(onClick = {
                    val id = toDelete.id
                    confirmDelete = null
                    scope.launch {
                        val ok = withContext(Dispatchers.IO) {
                            try {
                                AbStore.delete(context, id)
                                true
                            } catch (e: CancellationException) {
                                throw e
                            } catch (e: Throwable) {
                                false
                            }
                        }
                        if (ok) {
                            apps.removeAll { it.id == id }
                        } else {
                            status = tr("تعذّر حذف التطبيق", "Could not delete the app")
                        }
                    }
                }) { Text(tr("حذف", "Delete")) }
            },
            dismissButton = {
                TextButton(onClick = { confirmDelete = null }) { Text(tr("إلغاء", "Cancel")) }
            }
        )
    }
}
'''

APP_BUILDER_REPOSITORY = r'''package com.zevorix.assistant.data.repository

import android.content.Context
import com.zevorix.assistant.AB_SERVER_URL
import com.zevorix.assistant.AbApp
import com.zevorix.assistant.AbStore
import com.zevorix.assistant.abDeviceId
import com.zevorix.assistant.service.AppBuilderClient
import com.zevorix.assistant.service.AppBuilderResult

/**
 * One place for everything App Builder talks to: the phone storage (AbStore) and the server
 * (/api/appbuilder/build, /status/:jobId, /download/:jobId, /edit through AppBuilderClient).
 * The storage functions touch the disk: call them from Dispatchers.IO. The server functions are suspend functions
 * that already switch to Dispatchers.IO themselves, and they re-throw CancellationException.
 */
internal object AppBuilderRepository {

    val serverUrl: String get() = AB_SERVER_URL

    fun deviceId(context: Context): String = abDeviceId(context)

    fun listApps(context: Context): List<AbApp> = AbStore.list(context)

    fun loadHtml(context: Context, id: String): String? = AbStore.load(context, id)

    fun saveApp(context: Context, app: AbApp, html: String) = AbStore.save(context, app, html)

    fun deleteApp(context: Context, id: String) = AbStore.delete(context, id)

    suspend fun generate(deviceId: String, prompt: String, lang: String): AppBuilderResult =
        AppBuilderClient.run(AB_SERVER_URL, deviceId, "generate", prompt, "", lang)

    suspend fun edit(deviceId: String, prompt: String, html: String, lang: String): AppBuilderResult =
        AppBuilderClient.run(AB_SERVER_URL, deviceId, "edit", prompt, html, lang)
}
'''

res = write_generated(os.path.join(SERVICE_DIR, 'AppBuilderClient.kt'), APP_BUILDER_CLIENT)
print('✅ AppBuilderClient.kt ' + res)
res = write_generated(os.path.join(PKG, 'AppBuilderActivity.kt'), APP_BUILDER_ACTIVITY)
print('✅ AppBuilderActivity.kt ' + res)
res = write_generated(os.path.join(SCREENS_DIR, 'AppBuilderScreen.kt'), APP_BUILDER_SCREEN)
print('✅ ui/screens/AppBuilderScreen.kt ' + res)
res = write_generated(os.path.join(REPO_DIR, 'AppBuilderRepository.kt'), APP_BUILDER_REPOSITORY)
print('✅ data/repository/AppBuilderRepository.kt ' + res)

# FileProvider paths: only the app's own Downloads folder (getExternalFilesDir(DIRECTORY_DOWNLOADS)) and appbuilder/ in filesDir.
APP_BUILDER_FILE_PATHS = r'''<?xml version="1.0" encoding="utf-8"?>
<paths>
    <external-files-path name="appbuilder_downloads" path="Download/" />
    <files-path name="appbuilder_files" path="appbuilder/" />
</paths>
'''
res = write_generated('app/src/main/res/xml/appbuilder_file_paths.xml', APP_BUILDER_FILE_PATHS)
print('✅ res/xml/appbuilder_file_paths.xml ' + res)
for _f in (os.path.join(PKG, 'AppBuilderActivity.kt'),
           os.path.join(SCREENS_DIR, 'AppBuilderScreen.kt'),
           os.path.join(REPO_DIR, 'AppBuilderRepository.kt')):
    if not os.path.exists(_f):
        fail(_f + ' was not created')

# ───────────────────────── 3. AndroidManifest.xml ─────────────────────────
if not os.path.exists(MANIFEST):
    fail(MANIFEST + ' not found')
m = read(MANIFEST)
m_original = m

if 'android.permission.INTERNET' not in m:
    m, n = re.subn(
        r'<application\b',
        '<uses-permission android:name="android.permission.INTERNET" />\n\n    <application',
        m,
        count=1
    )
    if n == 0:
        fail('<application> not found in manifest')

if 'AppBuilderActivity' not in m:
    if '</application>' not in m:
        fail('</application> not found in manifest')
    # Reuse the theme of the application tag; fall back to Theme.VoiceAssistant only if it really exists.
    theme = None
    app_tag = re.search(r'<application\b[^>]*>', m, re.S)
    if app_tag:
        tm = re.search(r'android:theme\s*=\s*"([^"]+)"', app_tag.group(0))
        if tm:
            theme = tm.group(1)
    if theme is None and os.path.isdir('app/src/main/res'):
        for root, _dirs, files in os.walk('app/src/main/res'):
            for fn in files:
                if fn.endswith('.xml') and root.replace('\\', '/').split('/')[-1].startswith('values'):
                    try:
                        if 'name="Theme.VoiceAssistant"' in read(os.path.join(root, fn)):
                            theme = '@style/Theme.VoiceAssistant'
                    except Exception:
                        pass
    act = ('        <activity\n'
           '            android:name=".AppBuilderActivity"\n'
           '            android:exported="false"\n'
           '            android:windowSoftInputMode="adjustResize"\n'
           '            android:configChanges="orientation|screenSize|keyboardHidden|screenLayout|smallestScreenSize|uiMode"')
    if theme:
        act += '\n            android:theme="' + theme + '"'
    act += ' />\n'
    m = m.replace('</application>', act + '    </application>', 1)

# Installing the built APK: permission to ask for the install + a FileProvider that shares only the paths above.
if 'android.permission.REQUEST_INSTALL_PACKAGES' not in m:
    m, n = re.subn(
        r'<application\b',
        '<uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />\n\n    <application',
        m,
        count=1
    )
    if n == 0:
        fail('<application> not found in manifest')

if 'appbuilder.fileprovider' not in m:
    if '</application>' not in m:
        fail('</application> not found in manifest')
    provider = ('        <provider\n'
                '            android:name="androidx.core.content.FileProvider"\n'
                '            android:authorities="${applicationId}.appbuilder.fileprovider"\n'
                '            android:exported="false"\n'
                '            android:grantUriPermissions="true">\n'
                '            <meta-data\n'
                '                android:name="android.support.FILE_PROVIDER_PATHS"\n'
                '                android:resource="@xml/appbuilder_file_paths" />\n'
                '        </provider>\n')
    m = m.replace('</application>', provider + '    </application>', 1)

if m != m_original:
    try:
        ET.fromstring(m.encode('utf-8'))
    except ET.ParseError as ex:
        fail('the manifest would be invalid after patching (' + str(ex) + '); nothing was written')
    backup_once(MANIFEST)
    write(MANIFEST, m)
    print('✅ Updated AndroidManifest.xml')
else:
    print('✅ AndroidManifest.xml already up to date')

# ───────────────────────── 4. Menu item ─────────────────────────
if not os.path.exists(MAIN_SCREEN):
    fail(MAIN_SCREEN + ' not found')
s = read(MAIN_SCREEN)

ITEM = (
    '                                // ' + MENU_MARKER + '\n'
    '                                val abCtx = androidx.compose.ui.platform.LocalContext.current\n'
    '                                DropdownMenuItem(\n'
    '                                    text = { Text(state.language.tr("صانع التطبيقات", "App Builder")) },\n'
    '                                    leadingIcon = { Text("🧩") },\n'
    '                                    onClick = {\n'
    '                                        showSettingsMenu = false\n'
    '                                        try {\n'
    '                                            abCtx.startActivity(\n'
    '                                                android.content.Intent(abCtx, com.zevorix.assistant.AppBuilderActivity::class.java)\n'
    '                                            )\n'
    '                                        } catch (e: Exception) {\n'
    '                                            android.widget.Toast.makeText(abCtx, "App Builder unavailable", android.widget.Toast.LENGTH_SHORT).show()\n'
    '                                        }\n'
    '                                    }\n'
    '                                )\n'
)

# The divider composable depends on the Material3 version used by the project.
if 'HorizontalDivider(' in s:
    DIVIDER = '                                HorizontalDivider()\n'
elif 'Divider(' in s:
    DIVIDER = '                                Divider()\n'
else:
    DIVIDER = ''

if MENU_MARKER in s or 'AppBuilderActivity::class.java' in s:
    print('✅ App Builder menu item already present')
else:
    anchor = None
    for mk in (CS_MENU_MARKER, MCU_MENU_MARKER):
        k = s.find('// ' + mk)
        if k != -1:
            anchor = (k, mk)
            break
    if anchor:
        line_start = s.rfind('\n', 0, anchor[0]) + 1
        s = s[:line_start] + ITEM + s[line_start:]
        how = 'above the ' + anchor[1] + ' item'
    else:
        pat = re.compile(
            r'DropdownMenu\(\s*expanded\s*=\s*showSettingsMenu\s*,\s*'
            r'onDismissRequest\s*=\s*\{\s*showSettingsMenu\s*=\s*false\s*\}\s*\)\s*\{[ \t]*\n'
        )
        mm = pat.search(s)
        if not mm:
            fail('could not find the settings DropdownMenu in MainScreen.kt')
        s = s[:mm.end()] + ITEM + DIVIDER + s[mm.end():]
        how = 'top of the settings menu'
    backup_once(MAIN_SCREEN)
    write(MAIN_SCREEN, s)
    print('✅ Injected App Builder menu item (' + how + ')')

print('🎉 App Builder patch v6 (Zevorix Coding Agent core) integrated!')
