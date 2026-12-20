#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
website_patch.py  (WEBSITE_PATCH_V1)
====================================
يضيف وضع «موقع ويب» إلى صانع التطبيقات (App Builder) في Zevorix:

  تطبيق الأندرويد (يُشغَّل في Build.yml بعد app_builder_patch.py):
    1) بطاقة رابعة «Website» في اختيار النظام المستهدف.
    2) قواعد وكيل البرمجة تتبدّل إلى «موقع ثابت» (صفحات HTML متعددة + SEO + استجابة للجوال، بدون window.AB ولا libs/).
    3) المعاينة داخل التطبيق تسمح بالتنقل بين صفحات الموقع.
    4) أزرار جديدة في شاشة المشروع: «ZIP» (يُصدَّر محليًا بلا خادم) و«نشر الموقع» برابط حي (الخادم يجرّب Cloudflare أولًا ثم Netlify تلقائيًا).
    5) الرابط المنشور يُحفظ مع المشروع (فتح / نسخ) وإعادة النشر تحدّث نفس الموقع.
  الخادم (index.js، يُشغَّل مرة واحدة محليًا ثم يُرفع إلى GitHub/Render):
    6) المسار POST /api/site/deploy: يتحقق من الملفات، يخصم كريدت (إن وُجد ترخيص)، وينشر على Netlify أو Cloudflare Pages
       بمفاتيح محفوظة في متغيرات Render فقط. إضافة dependency اختيارية "blake3" في package.json لهاش Cloudflare.

الاستخدام:
    python website_patch.py [مسار_المشروع]              # الاثنان معًا إن وُجدت الملفات
    python website_patch.py --android [مسار_المشروع]    # الأندرويد فقط (هذا ما يحتاجه Build.yml)
    python website_patch.py --server  [مسار_المشروع]    # index.js و package.json فقط

آمن للتشغيل أكثر من مرة (علامة WEBSITE_PATCH_V1)، ويحفظ نسخة .website.bak لكل ملف قبل أول تعديل.
"""
import json
import os
import re
import shutil
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

MARK = 'WEBSITE_PATCH_V1'
PKG = 'app/src/main/java/com/zevorix/assistant'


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
    bak = path + '.website.bak'
    if os.path.exists(path) and not os.path.exists(bak):
        shutil.copyfile(path, bak)


def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        fail('anchor "%s" found %d times (expected 1). app_builder_patch.py changed? Send me that file and I will adapt the patch.' % (label, n))
    return text.replace(old, new, 1)


def regex_once(text, pattern, repl_fn, label):
    ms = list(re.finditer(pattern, text, re.S))
    if len(ms) != 1:
        fail('pattern "%s" found %d times (expected 1).' % (label, len(ms)))
    m = ms[0]
    return text[:m.start()] + repl_fn(m) + text[m.end():]


# ───────────────────────── Kotlin: new helper file ─────────────────────────
SITE_DEPLOY_CLIENT_KT = r'''package com.zevorix.assistant.service

import android.content.Context
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

// WEBSITE_PATCH_V1 - website mode for the App Builder: detection, ZIP export, one-tap publishing (Netlify / Cloudflare Pages).

/** The screen writes "Target platform: Website" (or its Arabic twin) into the saved prompt of every website project. */
fun abIsSite(prompt: String): Boolean =
    Regex("(?:Target platform|\u0627\u0644\u0646\u0638\u0627\u0645 \u0627\u0644\u0645\u0633\u062a\u0647\u062f\u0641)\\s*:\\s*Website", RegexOption.IGNORE_CASE).containsMatchIn(prompt)

/** All project files in one .zip (paths kept, UTF-8), ready to drag into Netlify Drop or any static host. */
fun abSiteZip(files: Map<String, String>): ByteArray {
    val bos = ByteArrayOutputStream()
    ZipOutputStream(bos).use { zip ->
        val ordered = files.entries.sortedBy { if (it.key == "index.html") 0 else 1 }
        for ((path, text) in ordered) {
            zip.putNextEntry(ZipEntry(path))
            zip.write(text.toByteArray(Charsets.UTF_8))
            zip.closeEntry()
        }
    }
    return bos.toByteArray()
}

sealed class SiteDeployResult {
    class Success(val url: String, val provider: String) : SiteDeployResult()
    class Failure(val code: String, val message: String) : SiteDeployResult()
}

/** Server candidates for one request: the last address that worked goes first, then the configured one. */
object ServerFailover {
    @Volatile private var lastGood: String? = null

    fun order(baseUrl: String): List<String> {
        val base = baseUrl.trim().trimEnd('/')
        val good = lastGood
        return if (good != null && good != base) listOf(good, base) else listOf(base)
    }

    /** 502/503/504 = the host's gateway is up but the app behind it is not (cold start / redeploy). */
    fun isGatewayDown(status: Int): Boolean = status == 502 || status == 503 || status == 504

    fun markGood(baseUrl: String) { lastGood = baseUrl.trim().trimEnd('/') }
}

/** POST {server}/api/site/deploy - the server holds the Netlify / Cloudflare tokens; the app never sees them. */
object SiteDeployClient {
    private const val DEPLOY_TIMEOUT_MS = 150_000
    private const val FREE_MODE_KEY = "FREE_MODE"

    suspend fun deploy(
        baseUrl: String,
        deviceId: String,
        appId: String,
        title: String,
        provider: String,
        files: Map<String, String>
    ): SiteDeployResult = withContext(Dispatchers.IO) {
        try {
            val filesJson = JSONObject()
            for ((k, v) in files) filesJson.put(k, v)
            val body = JSONObject()
                .put("licenseKey", FREE_MODE_KEY)
                .put("deviceId", deviceId)
                .put("provider", provider)
                .put("appId", appId)
                .put("title", title)
                .put("files", filesJson)
            val cands = ServerFailover.order(baseUrl)
            var last: IOException? = null
            var result: SiteDeployResult? = null
            for ((i, cand) in cands.withIndex()) {
                val isLast = i == cands.lastIndex
                try {
                    val r = postOnce(cand, body)
                    if (!isLast && ServerFailover.isGatewayDown(r.first)) continue
                    ServerFailover.markGood(cand)
                    result = parse(r.first, r.second, provider)
                    break
                } catch (e: IOException) {
                    last = e
                    if (isLast) throw e
                }
            }
            result ?: throw (last ?: IOException("No server available"))
        } catch (e: CancellationException) {
            throw e
        } catch (e: SocketTimeoutException) {
            SiteDeployResult.Failure("NET_TIMEOUT", "")
        } catch (e: IOException) {
            SiteDeployResult.Failure("NET_ERROR", e.message ?: "")
        } catch (e: OutOfMemoryError) {
            SiteDeployResult.Failure("OUT_OF_MEMORY", "")
        } catch (e: Throwable) {
            SiteDeployResult.Failure("CLIENT_ERROR", e.message ?: "")
        }
    }

    private fun parse(status: Int, json: JSONObject, provider: String): SiteDeployResult {
        val url = json.optString("url")
        if (status in 200..299 && json.optBoolean("ok", false) && url.startsWith("https://")) {
            return SiteDeployResult.Success(url, json.optString("provider").ifBlank { provider })
        }
        val code = json.optString("error").ifBlank { "HTTP_$status" }
        return SiteDeployResult.Failure(code, json.optString("message"))
    }

    private fun postOnce(baseUrl: String, body: JSONObject): Pair<Int, JSONObject> {
        var conn: HttpURLConnection? = null
        try {
            val url = URL(baseUrl.trim().trimEnd('/') + "/api/site/deploy")
            val bytes = body.toString().toByteArray(Charsets.UTF_8)
            conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 30_000
                readTimeout = DEPLOY_TIMEOUT_MS
                doOutput = true
                setFixedLengthStreamingMode(bytes.size)
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                setRequestProperty("Accept", "application/json")
            }
            conn.outputStream.use { it.write(bytes) }
            val status = conn.responseCode
            val stream = if (status in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            val json = try { JSONObject(text.trim()) } catch (e: Exception) { JSONObject() }
            return Pair(status, json)
        } finally {
            try { conn?.disconnect() } catch (ignored: Exception) { }
        }
    }
}

/** Remembers the published address of each website project (one tiny json file per project). */
object AbSiteStore {
    private fun file(ctx: Context, id: String): File {
        val dir = File(ctx.filesDir, "appbuilder_sites").also { it.mkdirs() }
        return File(dir, id.filter { it.isLetterOrDigit() } + ".json")
    }

    fun load(ctx: Context, id: String): Map<String, String> {
        return try {
            val f = file(ctx, id)
            if (!f.exists()) return emptyMap()
            val j = JSONObject(f.readText(Charsets.UTF_8))
            val out = LinkedHashMap<String, String>()
            for (k in j.keys()) out[k] = j.optString(k)
            out
        } catch (e: Throwable) {
            emptyMap()
        }
    }

    fun save(ctx: Context, id: String, provider: String, url: String) {
        val f = file(ctx, id)
        val j = try { if (f.exists()) JSONObject(f.readText(Charsets.UTF_8)) else JSONObject() } catch (e: Throwable) { JSONObject() }
        j.put(provider, url)
        f.writeText(j.toString(), Charsets.UTF_8)
    }
}
'''

# ───────────────────────── Kotlin: edits of existing generated files ─────────────────────────
CLIENT_SITE_BLOCK = r'''    private fun tr(lang: String, ar: String, en: String): String = if (lang == "en") en else ar

    // WEBSITE_PATCH_V1: true while the current request belongs to a "Website" project (set by generateProject / editProject).
    @Volatile private var siteMode = false

    private fun siteRules(lang: String): String =
        "WEBSITE MODE (this overrides every other rule about Android, WebView, offline apps, window.AB and libs/): you are building a real STATIC WEBSITE " +
            "that will be published on Netlify or Cloudflare Pages, for visitors on phones and computers. It is a website, not an app. " +
            "FILES: index.html is the home page; extra pages live in the SAME root folder (about.html, services.html, contact.html ...); optional css/style.css and js/main.js; " +
            "at most 5 files in total; never put html pages in sub-folders; never use libs/. " +
            "LINKS: pages link to each other with plain relative links like href='about.html' (single quotes, no leading slash, no absolute URLs, no window.open). " +
            "Every page repeats the same header navigation (the current page highlighted) and the same footer. " +
            "SEO AND QUALITY: every page has <!DOCTYPE html>, <html lang dir>, <meta charset>, <meta name='viewport' content='width=device-width, initial-scale=1'>, " +
            "a unique <title>, a <meta name='description'>, Open Graph tags (og:title, og:description, og:type) and an inline SVG favicon " +
            "(<link rel='icon' href='data:image/svg+xml,...'>). Use semantic landmarks (header, nav, main, section, footer), one h1 per page, a skip link, visible focus styles, " +
            "good color contrast and aria-labels on icon-only buttons. " +
            "DESIGN: mobile-first responsive CSS (Flexbox and Grid, clamp() for type sizes, a max content width, a hamburger menu that works without any library), " +
            "a deliberate color palette with CSS variables, generous spacing, subtle hover and scroll effects, and prefers-reduced-motion respected. " +
            "NO EXTERNAL RESOURCES: no CDN, no web fonts (use a system font stack), no remote images, scripts or stylesheets, no tracking. " +
            "There are no image files: draw logos, icons, illustrations and backgrounds with inline SVG, CSS gradients and shapes. " +
            "CONTENT: write real, specific, useful content for the described business or topic (no lorem ipsum, no placeholders like 'Your text here'). " +
            "JAVASCRIPT is optional and only for progressive enhancement (menu, tabs, FAQ accordion, small calculators, form validation); the pages must read well without it; " +
            "no ES modules (no type=module, no import/export). A contact form has no server: use a mailto: link or validate and show a friendly confirmation message in the page; " +
            "never build a password or login form. fetch() is allowed only for a public API the user asked for, inside try/catch with a visible fallback. " +
            "Write all visible text in " + (if (lang == "en") "English" else "Arabic (html dir=rtl, with an Arabic-friendly system font stack)") + ". "
'''

CLIENT_SHARED_OLD = '''    private fun sharedRules(lang: String): String =
        "RULES: the app runs offline'''
CLIENT_SHARED_NEW = '''    private fun sharedRules(lang: String): String =
        if (siteMode) siteRules(lang) else
        "RULES: the app runs offline'''

WEBVIEW_NAV_NEW = r'''private var abCurrent = "index.html"   // WEBSITE_PATCH_V1: page shown now (website previews can follow links between their own pages)

                    override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                        if (request == null || view == null) return true
                        val u = request.url
                        if (!u.host.equals("app-$appId.zevorix.invalid", ignoreCase = true)) return true
                        var p = (u.path ?: "").trimStart('/')
                        if (p.isEmpty() || p.endsWith("/")) p += "index.html"
                        if (!p.endsWith(".html", ignoreCase = true)) return true
                        val target = files[p] ?: return true
                        if (u.fragment != null && p == abCurrent) return false
                        abCurrent = p
                        view.loadDataWithBaseURL("https://app-$appId.zevorix.invalid/", abWithPreviewStub(target), "text/html", "UTF-8", null)
                        return true
                    }'''

SCREEN_STATE_NEW = r'''    var savedFile by remember { mutableStateOf<AbSavedFile?>(null) }
    // WEBSITE_PATCH_V1: published addresses of the open website project ("netlify" / "cloudflare" -> https url)
    var siteLinks by remember { mutableStateOf<Map<String, String>>(emptyMap()) }
    val siteOpenId = openApp?.id
    LaunchedEffect(siteOpenId) {
        siteLinks = if (siteOpenId == null) emptyMap() else withContext(Dispatchers.IO) { AbSiteStore.load(context, siteOpenId) }
    }
'''

SCREEN_FUNCS = r'''    // WEBSITE_PATCH_V1 ---------------------------------------------------------------------------------------------
    fun siteErrorText(f: SiteDeployResult.Failure): String = when {
        f.code == "SITE_NOT_CONFIGURED" -> tr("تعذّر النشر: لم تُضبط مفاتيح Cloudflare أو Netlify على الخادم بعد", "Could not publish: no Cloudflare or Netlify keys are set on the server yet")
        f.code == "BAD_SITE" -> tr("تعذّر النشر: ملفات الموقع غير صالحة. ", "Could not publish: invalid site files. ") + f.message.take(160)
        f.code == "SITE_TOO_LARGE" -> tr("تعذّر النشر: حجم الموقع كبير جداً", "Could not publish: the site is too large")
        f.code == "SITE_BLOCKED" -> tr("تعذّر النشر: الصفحات التي فيها حقل كلمة مرور غير مسموحة", "Could not publish: pages with a password field are not allowed")
        f.code == "RATE_LIMIT" -> tr("طلبات كثيرة، انتظر قليلاً", "Too many requests, wait a moment")
        f.code == "DAILY_LIMIT" -> tr("تعذّر النشر: بلغت الحد اليومي لعمليات النشر", "Could not publish: you reached today's publishing limit")
        f.code == "DEPLOY_FAILED" -> tr("تعذّر النشر: ", "Could not publish: ") + f.message.take(200)
        f.code == "NET_TIMEOUT" -> tr("تعذّر النشر: السيرفر لم يرد في الوقت المناسب", "Could not publish: the server did not answer in time")
        f.code == "NET_ERROR" -> tr("تعذّر الاتصال بالسيرفر", "Could not reach the server")
        f.code == "OUT_OF_MEMORY" -> tr("ذاكرة الجهاز غير كافية لهذا الطلب", "Not enough device memory for this request")
        f.code.startsWith("INSUFFICIENT") || f.code == "PAYMENT_REQUIRED" -> tr("تعذّر النشر: الرصيد غير كافٍ", "Could not publish: not enough credits")
        else -> tr("خطأ من السيرفر: ", "Server error: ") + f.code
    }

    fun exportSiteZip() {
        if (busy) return
        val current = openApp ?: return
        val files = openFiles
        if (files.isEmpty()) return
        busy = true
        savedFile = null
        scope.launch {
            try {
                val bytes = withContext(Dispatchers.IO) { abSiteZip(files) }
                val name = current.title.ifBlank { "site" } + "_website.zip"
                val where = withContext(Dispatchers.IO) {
                    try {
                        abSaveBuiltFile(context, name, bytes)
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Throwable) {
                        null
                    }
                }
                savedFile = where
                status = if (where != null) tr("تم حفظ الموقع (ZIP) في: ", "Website ZIP saved to: ") + where.where
                else tr("تعذّر حفظ الملف على الجهاز (المساحة ممتلئة؟)", "Could not save the file on this device (storage full?)")
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                status = tr("حدث خطأ: ", "Error: ") + (e.message ?: e.javaClass.simpleName)
            } finally {
                busy = false
            }
        }
    }

    fun deploySite(provider: String) {
        if (busy) return
        val current = openApp ?: return
        val files = openFiles
        if (files.isEmpty()) return
        if (AB_SERVER_URL.isBlank()) {
            status = tr("عنوان السيرفر غير مضبوط", "The server URL is not configured")
            return
        }
        busy = true
        savedFile = null
        status = tr("جارٍ نشر الموقع... قد يستغرق دقيقة", "Publishing the website... this can take a minute")
        scope.launch {
            try {
                val r = SiteDeployClient.deploy(AB_SERVER_URL, deviceId, current.id, current.title, provider, files)
                when (r) {
                    is SiteDeployResult.Success -> {
                        withContext(Dispatchers.IO) {
                            try {
                                AbSiteStore.save(context, current.id, r.provider, r.url)
                            } catch (e: Throwable) {
                                // the link is still shown below; it just will not survive closing the project
                            }
                        }
                        siteLinks = siteLinks + (r.provider to r.url)
                        status = tr("تم نشر الموقع: ", "Website published: ") + r.url
                    }
                    is SiteDeployResult.Failure -> status = siteErrorText(r)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                status = tr("حدث خطأ: ", "Error: ") + (e.message ?: e.javaClass.simpleName)
            } finally {
                busy = false
            }
        }
    }
    // /WEBSITE_PATCH_V1 --------------------------------------------------------------------------------------------

    fun applyEdit() {'''

SCREEN_SITE_ROW = r'''            if (abIsSite(cur.prompt)) {
                // WEBSITE_PATCH_V1: export + publish actions of a website project
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    OutlinedButton(enabled = !busy, onClick = { exportSiteZip() }) { Text("\uD83D\uDCE6 ZIP") }
                    Button(enabled = !busy, onClick = { deploySite("auto") }) { Text("\uD83C\uDF10 " + tr("نشر الموقع", "Publish")) }
                }
                siteLinks.forEach { (provider, link) ->
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            (if (provider == "netlify") "Netlify" else "Cloudflare") + ": " + link.removePrefix("https://"),
                            modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis,
                            style = MaterialTheme.typography.bodySmall
                        )
                        TextButton(onClick = {
                            try {
                                context.startActivity(
                                    android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(link))
                                        .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)
                                )
                            } catch (e: Throwable) {
                                status = tr("تعذّر فتح الرابط", "Could not open the link")
                            }
                        }) { Text(tr("فتح", "Open")) }
                        TextButton(onClick = {
                            try {
                                val cm = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                                cm.setPrimaryClip(android.content.ClipData.newPlainText("url", link))
                                status = tr("تم نسخ الرابط", "Link copied")
                            } catch (e: Throwable) {
                                status = tr("تعذّر نسخ الرابط", "Could not copy the link")
                            }
                        }) { Text(tr("نسخ", "Copy")) }
                    }
                }
            }
            if (showEdit) {
                Column(modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {'''


def patch_android(root):
    client = os.path.join(root, PKG, 'service', 'AppBuilderClient.kt')
    screen = os.path.join(root, PKG, 'ui', 'screens', 'AppBuilderScreen.kt')
    activity = os.path.join(root, PKG, 'AppBuilderActivity.kt')
    for p in (client, screen, activity):
        if not os.path.exists(p):
            fail('%s not found. Run app_builder_patch.py first (this patch edits the files it generates).' % p)

    helper = os.path.join(root, PKG, 'service', 'SiteDeployClient.kt')
    write(helper, SITE_DEPLOY_CLIENT_KT)
    print('✅ SiteDeployClient.kt written')

    # ---- AppBuilderClient.kt ----
    t = read(client)
    if MARK in t:
        print('↩ AppBuilderClient.kt already patched')
    else:
        backup_once(client)
        t = replace_once(t, '    private fun tr(lang: String, ar: String, en: String): String = if (lang == "en") en else ar\n',
                         CLIENT_SITE_BLOCK, 'AppBuilderClient.tr')
        t = replace_once(t, CLIENT_SHARED_OLD, CLIENT_SHARED_NEW, 'AppBuilderClient.sharedRules')
        t = replace_once(t, '        val made = planAndWrite(baseUrl, deviceId, prompt, lang, onProgress)\n',
                         '        siteMode = abIsSite(prompt)\n        val made = planAndWrite(baseUrl, deviceId, prompt, lang, onProgress)\n', 'generateProject')
        t = replace_once(t, '        val made = planEdit(baseUrl, deviceId, instruction, original, files, lang, onProgress)\n',
                         '        siteMode = abIsSite(original)\n        val made = planEdit(baseUrl, deviceId, instruction, original, files, lang, onProgress)\n', 'editProject')
        write(client, t)
        print('✅ AppBuilderClient.kt: website rules + mode switch')

    # ---- AppBuilderActivity.kt (preview navigation between pages) ----
    t = read(activity)
    if MARK in t:
        print('↩ AppBuilderActivity.kt already patched')
    else:
        backup_once(activity)
        old = 'override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean = true'
        t = replace_once(t, old, WEBVIEW_NAV_NEW, 'AbWebView.shouldOverrideUrlLoading')
        write(activity, t)
        print('✅ AppBuilderActivity.kt: preview follows links between pages')

    # ---- AppBuilderScreen.kt ----
    t = read(screen)
    if MARK in t:
        print('↩ AppBuilderScreen.kt already patched')
    else:
        backup_once(screen)
        imp = 'import com.zevorix.assistant.service.AppBuilderResult\n'
        t = replace_once(t, imp, imp +
                         'import com.zevorix.assistant.service.AbSiteStore\n'
                         'import com.zevorix.assistant.service.SiteDeployClient\n'
                         'import com.zevorix.assistant.service.SiteDeployResult\n'
                         'import com.zevorix.assistant.service.abIsSite\n'
                         'import com.zevorix.assistant.service.abSiteZip\n', 'Screen imports')
        t = replace_once(t, '    var savedFile by remember { mutableStateOf<AbSavedFile?>(null) }\n', SCREEN_STATE_NEW, 'Screen state')
        t = replace_once(t, '    fun applyEdit() {', SCREEN_FUNCS, 'Screen functions')
        t = replace_once(t, '            if (showEdit) {\n                Column(modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {',
                         SCREEN_SITE_ROW, 'Screen site row')
        # the APK button makes no sense for a website: hide it
        t = regex_once(t, r'OutlinedButton\(enabled = !busy, onClick = \{ buildApk\(\) \}\) \{\s*Text\("[^\n]*APK"\)\s*\}',
                       lambda m: 'if (!abIsSite(cur.prompt)) {\n                    ' + m.group(0) + '\n                }', 'APK button')
        t = replace_once(t, '                    Triple("Windows", "ZIP", "▰")\n',
                         '                    Triple("Windows", "ZIP", "▰"),\n                    Triple("Website", "WEB", "🌐")\n', 'platform list')
        t = replace_once(t, 'Text(platform, style = MaterialTheme.typography.titleMedium,',
                         'Text(platform, style = MaterialTheme.typography.titleSmall, maxLines = 1,', 'platform title style')
        t = replace_once(t, '            if (selectedPlatform == "iOS") Text(',
                         '            if (selectedPlatform == "Website") Text(\n'
                         '                tr("موقع ويب: صفحات HTML/CSS/JS ثابتة، تُنشر برابط حي على Netlify أو Cloudflare Pages أو تُصدَّر ZIP.",\n'
                         '                    "Website: static HTML/CSS/JS pages, published to a live link on Netlify or Cloudflare Pages, or exported as a ZIP."),\n'
                         '                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant\n'
                         '            )\n'
                         '            if (selectedPlatform == "iOS") Text(', 'iOS note')
        t = replace_once(t, 'else tr("الملفات جاهزة. جرّب المعاينة ثم اضغط «APK» لبناء الملف", "The files are ready. Try the preview, then tap APK to build the file")',
                         'else if (selectedPlatform == "Website") tr("الموقع جاهز. جرّب المعاينة ثم انشره بزر «نشر الموقع» أو صدّره ZIP", "The website is ready. Preview it, then publish it with the Publish button, or export a ZIP")\n'
                         '                        else tr("الملفات جاهزة. جرّب المعاينة ثم اضغط «APK» لبناء الملف", "The files are ready. Try the preview, then tap APK to build the file")',
                         'ready message')
        write(screen, t)
        print('✅ AppBuilderScreen.kt: Website card, ZIP / Netlify / Cloudflare buttons, saved links')

# ───────────────────────── Server (index.js) ─────────────────────────
SERVER_BLOCK_JS = r'''// ============================================================================
// WEBSITE_PATCH_V1 (server) — publish generated websites to Netlify / Cloudflare Pages
//   POST /api/site/deploy { licenseKey, deviceId, provider:'netlify'|'cloudflare', appId, title, files:{ 'index.html': '...' } }
//        -> { ok:true, url, provider, siteName }
//   Env: NETLIFY_TOKEN (or NETLIFY_AUTH_TOKEN)                         -> enables provider "netlify"
//        CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID                  -> enables provider "cloudflare" (token needs Pages:Edit)
//        SITE_PROVIDER_ORDER (default "cloudflare,netlify"): provider "auto" tries them in this order and falls back to the next one on failure
//        SITE_DEPLOY_COST (2) · SITE_MAX_DEPLOYS_PER_DAY (10) · SITE_MAX_FILES (12) · SITE_MAX_BYTES (5242880)
//        SITE_ALLOW_PASSWORD_FORMS=1 (default: pages with a password field are refused, to stop phishing pages on your account)
//        NETLIFY_API_BASE / CLOUDFLARE_API_BASE (tests only)
// ============================================================================
const SITE_NETLIFY_TOKEN = (process.env.NETLIFY_TOKEN || process.env.NETLIFY_AUTH_TOKEN || '').trim();
const SITE_CF_TOKEN      = (process.env.CLOUDFLARE_API_TOKEN || '').trim();
const SITE_CF_ACCOUNT    = (process.env.CLOUDFLARE_ACCOUNT_ID || '').trim();
const SITE_NL_BASE       = (process.env.NETLIFY_API_BASE || 'https://api.netlify.com/api/v1').replace(/\/+$/, '');
const SITE_CF_BASE       = (process.env.CLOUDFLARE_API_BASE || 'https://api.cloudflare.com/client/v4').replace(/\/+$/, '');
const SITE_DEPLOY_COST   = Math.min(2000, Math.max(1, parseInt(process.env.SITE_DEPLOY_COST || '', 10) || 2));
const SITE_MAX_PER_DAY   = Math.max(1, parseInt(process.env.SITE_MAX_DEPLOYS_PER_DAY || '', 10) || 10);
const SITE_MAX_FILES     = Math.max(1, parseInt(process.env.SITE_MAX_FILES || '', 10) || 12);
const SITE_MAX_BYTES     = Math.max(10_000, parseInt(process.env.SITE_MAX_BYTES || '', 10) || 5 * 1024 * 1024);
const SITE_ALLOW_PW      = process.env.SITE_ALLOW_PASSWORD_FORMS === '1';
const SITE_ORDER = (process.env.SITE_PROVIDER_ORDER || 'cloudflare,netlify').split(',').map(x => x.trim().toLowerCase()).filter((x, i, a) => (x === 'netlify' || x === 'cloudflare') && a.indexOf(x) === i);
if (!SITE_ORDER.length) SITE_ORDER.push('cloudflare', 'netlify');
const siteDeployLimiter  = new RateLimiter(4, 60_000, 'sitedeploy');
const siteDailyCount     = new Map();   // deviceId -> { day, n }
const SITE_EXT_OK = new Set(['html', 'htm', 'css', 'js', 'json', 'svg', 'txt', 'xml', 'webmanifest']);
const SITE_MIME = { html: 'text/html; charset=utf-8', htm: 'text/html; charset=utf-8', css: 'text/css; charset=utf-8',
    js: 'application/javascript; charset=utf-8', json: 'application/json; charset=utf-8', svg: 'image/svg+xml',
    txt: 'text/plain; charset=utf-8', xml: 'application/xml; charset=utf-8', webmanifest: 'application/manifest+json; charset=utf-8' };
let siteBlake3 = null;
try { siteBlake3 = require('blake3'); } catch (_) { siteBlake3 = null; }

class SiteError extends Error {
    constructor(code, message, status) { super(message || code); this.code = code; this.httpStatus = status || 400; }
}

function siteProviderReady(p) {
    if (p === 'netlify') return !!SITE_NETLIFY_TOKEN;
    if (p === 'cloudflare') return !!(SITE_CF_TOKEN && SITE_CF_ACCOUNT);
    return false;
}

// Stable, unique-per-app project name: <slug of the title>-<6 hex of sha1(deviceId:appId)>. Same app => same site on every deploy.
function siteProjectName(title, deviceId, appId) {
    let slug = String(title || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 30).replace(/-+$/g, '');
    if (!slug) slug = 'site';
    const h = crypto.createHash('sha1').update(`${deviceId}:${appId}`).digest('hex').slice(0, 6);
    return `zx-${slug}-${h}`.slice(0, 58);
}

// Validates the project and returns [{ path, buf, ext }] (index.html guaranteed). Throws SiteError.
function siteNormalizeFiles(raw) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw new SiteError('BAD_SITE', 'files is required');
    const out = [];
    let total = 0;
    for (const [k, v] of Object.entries(raw)) {
        if (typeof v !== 'string') throw new SiteError('BAD_SITE', `file ${String(k).slice(0, 40)} is not text`);
        const p = String(k).replace(/\\/g, '/').replace(/^\.?\//, '');
        if (!/^[A-Za-z0-9_][A-Za-z0-9_.-]*(\/[A-Za-z0-9_][A-Za-z0-9_.-]*){0,3}$/.test(p) || p.length > 100 || p.includes('..')) {
            throw new SiteError('BAD_SITE', `unsafe path: ${p.slice(0, 60)}`);
        }
        const ext = (p.split('.').pop() || '').toLowerCase();
        if (!SITE_EXT_OK.has(ext)) throw new SiteError('BAD_SITE', `file type not allowed: ${p}`);
        if (p.toLowerCase().startsWith('libs/')) throw new SiteError('BAD_SITE', 'libs/ is not allowed in a website');
        if (!v.trim()) throw new SiteError('BAD_SITE', `empty file: ${p}`);
        const buf = Buffer.from(v, 'utf8');
        total += buf.length;
        if (total > SITE_MAX_BYTES) throw new SiteError('SITE_TOO_LARGE', 'site is too large', 413);
        if (!SITE_ALLOW_PW && (ext === 'html' || ext === 'htm' || ext === 'js') && /type\s*=\s*["']?password/i.test(v)) {
            throw new SiteError('SITE_BLOCKED', 'password fields are not allowed in published sites');
        }
        if (out.some(f => f.path === p)) continue;
        out.push({ path: p, buf, ext });
    }
    if (out.length === 0 || out.length > SITE_MAX_FILES) throw new SiteError('BAD_SITE', `a site needs 1-${SITE_MAX_FILES} files`);
    if (!out.some(f => f.path === 'index.html')) throw new SiteError('BAD_SITE', 'index.html is missing');
    return out;
}

async function siteJson(r) {
    const t = await r.text();
    try { return t ? JSON.parse(t) : {}; } catch (_) { return { _raw: t.slice(0, 300) }; }
}
function siteMsg(j, status) {
    if (j && Array.isArray(j.errors) && j.errors[0]) return String(j.errors[0].message || j.errors[0].code).slice(0, 200);
    if (j && j.message) return String(j.message).slice(0, 200);
    if (j && j.error) return String(j.error).slice(0, 200);
    return `HTTP ${status}`;
}

// ───────── Netlify: file-digest deploy (create site if needed -> declare sha1 digests -> upload only what is required) ─────────
async function siteDeployNetlify(name, files) {
    const H = { 'Authorization': `Bearer ${SITE_NETLIFY_TOKEN}`, 'User-Agent': 'zevorix-server' };
    const call = async (method, path, body, extra) => {
        const r = await fetch(`${SITE_NL_BASE}${path}`, {
            method, headers: Object.assign({}, H, body !== undefined && !(body instanceof Buffer) ? { 'Content-Type': 'application/json' } : {}, extra || {}),
            body: body === undefined ? undefined : (body instanceof Buffer ? body : JSON.stringify(body)),
            signal: AbortSignal.timeout(60_000)
        });
        return { status: r.status, json: await siteJson(r) };
    };
    let siteRes = await call('GET', `/sites/${name}.netlify.app`);
    let site = siteRes.status === 200 ? siteRes.json : null;
    let finalName = name;
    if (!site) {
        let c = await call('POST', '/sites', { name });
        if (c.status === 422) {                                   // name taken by somebody else: add a random suffix
            finalName = `${name}-${crypto.randomBytes(2).toString('hex')}`.slice(0, 63);
            c = await call('POST', '/sites', { name: finalName });
        }
        if (c.status < 200 || c.status >= 300 || !c.json.id) throw new SiteError('DEPLOY_FAILED', `Netlify: ${siteMsg(c.json, c.status)}`, 502);
        site = c.json;
    }
    const digests = {};
    const byDigest = new Map();
    for (const f of files) {
        const sha = crypto.createHash('sha1').update(f.buf).digest('hex');
        digests['/' + f.path] = sha;
        if (!byDigest.has(sha)) byDigest.set(sha, []);
        byDigest.get(sha).push(f);
    }
    const d = await call('POST', `/sites/${site.id}/deploys`, { files: digests });
    if (d.status < 200 || d.status >= 300 || !d.json.id) throw new SiteError('DEPLOY_FAILED', `Netlify: ${siteMsg(d.json, d.status)}`, 502);
    const required = Array.isArray(d.json.required) ? d.json.required : [];
    for (const sha of required) {
        for (const f of (byDigest.get(sha) || [])) {
            const u = await call('PUT', `/deploys/${d.json.id}/files/${f.path.split('/').map(encodeURIComponent).join('/')}`, f.buf, { 'Content-Type': 'application/octet-stream' });
            if (u.status < 200 || u.status >= 300) throw new SiteError('DEPLOY_FAILED', `Netlify upload ${f.path}: ${siteMsg(u.json, u.status)}`, 502);
        }
    }
    let state = d.json.state || '';
    for (let i = 0; i < 30 && state !== 'ready'; i++) {          // up to ~60 s
        if (state === 'error') break;
        await new Promise(r => setTimeout(r, 2000));
        const g = await call('GET', `/deploys/${d.json.id}`);
        if (g.status === 200) state = g.json.state || state;
    }
    if (state === 'error') throw new SiteError('DEPLOY_FAILED', 'Netlify: the deploy ended with an error', 502);
    if (state !== 'ready') throw new SiteError('DEPLOY_FAILED', 'Netlify: the deploy did not finish in time', 504);
    const url = String(site.ssl_url || site.url || `https://${finalName}.netlify.app`).replace(/^http:\/\//, 'https://');
    return { url, siteName: finalName, deployId: d.json.id };
}

// ───────── Cloudflare Pages: direct upload (project -> upload JWT -> missing hashes -> upload -> upsert -> deployment) ─────────
function siteCfHash(buf, ext) {
    const b64 = buf.toString('base64');
    if (siteBlake3 && typeof siteBlake3.hash === 'function') {
        return Buffer.from(siteBlake3.hash(Buffer.from(b64 + ext))).toString('hex').slice(0, 32);   // same scheme as wrangler
    }
    return crypto.createHash('sha256').update(b64 + ext).digest('hex').slice(0, 32);                 // fallback if "blake3" is not installed
}
async function siteDeployCloudflare(name, files) {
    const acct = SITE_CF_ACCOUNT;
    const api = async (method, path, opts) => {
        opts = opts || {};
        const headers = { 'Authorization': `Bearer ${opts.token || SITE_CF_TOKEN}`, 'User-Agent': 'zevorix-server' };
        let body;
        if (opts.form) body = opts.form;
        else if (opts.json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.json); }
        const r = await fetch(`${SITE_CF_BASE}${path}`, { method, headers, body, signal: AbortSignal.timeout(60_000) });
        return { status: r.status, json: await siteJson(r) };
    };
    const fail = (what, r) => new SiteError('DEPLOY_FAILED', `Cloudflare ${what}: ${siteMsg(r.json, r.status)}`, 502);
    let proj = await api('GET', `/accounts/${acct}/pages/projects/${name}`);
    if (proj.status === 404) {
        proj = await api('POST', `/accounts/${acct}/pages/projects`, { json: { name, production_branch: 'main' } });
        if (proj.status < 200 || proj.status >= 300) throw fail('create project', proj);
    } else if (proj.status < 200 || proj.status >= 300) throw fail('project', proj);
    const subdomain = (proj.json.result && proj.json.result.subdomain) || `${name}.pages.dev`;
    const tk = await api('GET', `/accounts/${acct}/pages/projects/${name}/upload-token`);
    const jwt = tk.json && tk.json.result && tk.json.result.jwt;
    if (tk.status !== 200 || !jwt) throw fail('upload token', tk);
    const manifest = {};
    const entries = files.map(f => ({ f, hash: siteCfHash(f.buf, f.ext) }));
    for (const e of entries) manifest['/' + e.f.path] = e.hash;
    const hashes = [...new Set(entries.map(e => e.hash))];
    const miss = await api('POST', '/pages/assets/check-missing', { token: jwt, json: { hashes } });
    if (miss.status !== 200) throw fail('check-missing', miss);
    const missing = new Set(Array.isArray(miss.json.result) ? miss.json.result : hashes);
    const payload = [];
    for (const e of entries) {
        if (!missing.has(e.hash)) continue;
        missing.delete(e.hash);                                                // one upload per unique hash
        payload.push({ key: e.hash, value: e.f.buf.toString('base64'), metadata: { contentType: SITE_MIME[e.f.ext] || 'application/octet-stream' }, base64: true });
    }
    if (payload.length) {
        const up = await api('POST', '/pages/assets/upload', { token: jwt, json: payload });
        if (up.status < 200 || up.status >= 300) throw fail('upload', up);
    }
    const ups = await api('POST', '/pages/assets/upsert-hashes', { token: jwt, json: { hashes } });
    if (ups.status < 200 || ups.status >= 300) throw fail('upsert-hashes', ups);
    const form = new FormData();
    form.append('manifest', JSON.stringify(manifest));
    form.append('branch', 'main');
    const dep = await api('POST', `/accounts/${acct}/pages/projects/${name}/deployments`, { form });
    if (dep.status < 200 || dep.status >= 300) throw fail('deployment', dep);
    return { url: `https://${subdomain}`, siteName: name, deployId: (dep.json.result && dep.json.result.id) || '' };
}

function siteDailyOk(deviceId) {
    const day = new Date().toISOString().slice(0, 10);
    const cur = siteDailyCount.get(deviceId);
    if (!cur || cur.day !== day) { siteDailyCount.set(deviceId, { day, n: 0 }); return true; }
    return cur.n < SITE_MAX_PER_DAY;
}
function siteDailyBump(deviceId) {
    const day = new Date().toISOString().slice(0, 10);
    const cur = siteDailyCount.get(deviceId);
    if (!cur || cur.day !== day) siteDailyCount.set(deviceId, { day, n: 1 }); else cur.n++;
    if (siteDailyCount.size > 20000) siteDailyCount.clear();
}

app.post('/api/site/deploy', async (req, res) => {
    const b = req.body || {};
    const { licenseKey, deviceId } = b;
    if (!isValidDeviceId(deviceId)) return res.status(400).json({ error: 'Invalid device' });
    if (!isAcceptedKey(licenseKey)) return res.status(401).json({ error: 'INVALID_LICENSE', reason: 'bad_key_signature' });
    const wanted = typeof b.provider === 'string' && b.provider.trim() ? b.provider.trim().toLowerCase() : 'auto';
    if (wanted !== 'netlify' && wanted !== 'cloudflare' && wanted !== 'auto') return res.status(400).json({ error: 'BAD_PROVIDER' });
    const candidates = wanted === 'auto' ? SITE_ORDER.filter(siteProviderReady) : (siteProviderReady(wanted) ? [wanted] : []);
    if (!candidates.length) return res.status(503).json({ error: 'SITE_NOT_CONFIGURED', provider: wanted });
    const appId = typeof b.appId === 'string' ? b.appId.trim() : '';
    if (!/^[A-Za-z0-9]{3,30}$/.test(appId)) return res.status(400).json({ error: 'BAD_SITE', message: 'bad appId' });
    let files;
    try { files = siteNormalizeFiles(b.files); }
    catch (e) { return res.status(e.httpStatus || 400).json({ error: e.code || 'BAD_SITE', message: e.message }); }

    const rl = limitCheck(siteDeployLimiter, licenseKey, deviceId, req.ip);
    if (!rl.allowed) return res.status(429).json({ error: 'RATE_LIMIT', retryAfter: Math.ceil((rl.resetAt - Date.now()) / 1000) });
    if (!siteDailyOk(deviceId)) return res.status(429).json({ error: 'DAILY_LIMIT', limit: SITE_MAX_PER_DAY });

    const name = siteProjectName(b.title, deviceId, appId);
    let charge;
    try {
        charge = await deductCredits(licenseKey, deviceId, SITE_DEPLOY_COST, 'sitedeploy', `${candidates[0]}: ${name}`.slice(0, 100));
    } catch (e) {
        return sendTtsChargeError(res, e);
    }
    const creditJobId = (charge && charge.jobId) || null;
    let lastErr = null;
    for (const provider of candidates) {                 // "auto": Cloudflare first, then Netlify (SITE_PROVIDER_ORDER)
        try {
            const r = provider === 'netlify' ? await siteDeployNetlify(name, files) : await siteDeployCloudflare(name, files);
            siteDailyBump(deviceId);
            console.log(`[site] ${provider} ${r.siteName} deployed (${files.length} files)`);
            return res.set('Cache-Control', 'no-store').json({ ok: true, url: r.url, provider, siteName: r.siteName });
        } catch (e) {
            lastErr = e;
            console.error(`[site] ${provider} ${name} failed:`, e && e.message ? e.message : e);
        }
    }
    if (creditJobId) failJob(creditJobId, `sitedeploy failed (${candidates.join('>')})`).catch(() => {});
    const e = lastErr;
    res.status((e && e.httpStatus) || 502).json({ error: (e && e.code) || 'DEPLOY_FAILED', message: String((e && e.message) || '').slice(0, 300), refunded: !!creditJobId });
});
// ============================================================================
// /WEBSITE_PATCH_V1 (server)
// ============================================================================
'''


def patch_server(root):
    idx = os.path.join(root, 'index.js')
    pkg = os.path.join(root, 'package.json')
    if not os.path.exists(idx):
        print('⚠️ index.js not found in %s: server part skipped' % root)
        return
    t = read(idx)
    if MARK in t:
        print('↩ index.js already patched')
    else:
        backup_once(idx)
        anchor = "app.get('/api/appbuilder/gh/bundle/:jobId'"
        t = replace_once(t, anchor, SERVER_BLOCK_JS + '\n' + anchor, 'index.js insertion point')
        t = replace_once(t, "'/api/esp32/ai', '/api/appbuilder/build',", "'/api/esp32/ai', '/api/appbuilder/build', '/api/site/deploy',", 'FREE_MODE_ROUTES')
        write(idx, t)
        print('✅ index.js: POST /api/site/deploy added (Netlify + Cloudflare Pages)')
    if os.path.exists(pkg):
        try:
            data = json.loads(read(pkg))
            deps = data.setdefault('dependencies', {})
            if 'blake3' not in deps:
                backup_once(pkg)
                deps['blake3'] = '^2.1.7'
                data['dependencies'] = dict(sorted(deps.items()))
                write(pkg, json.dumps(data, indent=2, ensure_ascii=False) + '\n')
                print('✅ package.json: dependency "blake3" added (exact Cloudflare Pages hashes, same as wrangler)')
        except Exception as e:
            print('⚠️ could not edit package.json (%s): add "blake3" yourself' % e)
    if shutil.which('node'):
        r = subprocess.run(['node', '--check', idx], capture_output=True, text=True)
        if r.returncode != 0:
            fail('node --check index.js failed after the patch:\n' + r.stderr[:800])
        print('✅ node --check index.js passed')


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('--')]
    flags = [a for a in argv[1:] if a.startswith('--')]
    root = os.path.abspath(args[0] if args else os.getcwd())
    do_android = '--server' not in flags
    do_server = '--android' not in flags
    if do_android:
        has_android = os.path.exists(os.path.join(root, PKG, 'service', 'AppBuilderClient.kt'))
        if has_android or '--android' in flags:
            patch_android(root)
        else:
            print('ℹ️ Android sources not generated yet: Android part skipped (run it in Build.yml after app_builder_patch.py)')
    if do_server:
        patch_server(root)
    print('Done.')


if __name__ == '__main__':
    main(sys.argv)
