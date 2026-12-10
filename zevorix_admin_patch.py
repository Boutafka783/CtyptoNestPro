#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ==============================================================================
# zevorix_admin_patch.py — شاشة إحصاءات المشرف داخل تطبيق Zevorix
#
#   python zevorix_admin_patch.py [مجلد المشروع]
#
# ماذا يضيف:
#   1) AdminStatsActivity.kt : شاشة تعرض عدد المستخدمين (Zevorix: التثبيتات، Gradiometer: المستخدمون)
#      من الخادم: GET /api/admin/stats  (يلزم نشر index.js المحدَّث + ADMIN_TOKEN في Render)
#   2) AndroidManifest.xml   : تسجيل الشاشة (غير مصدَّرة)
#   3) MainScreen.kt : ربط الإيماءة بعنوان "Zevorix AI" في الشريط العلوي
#      الدخول مخفي: اضغط 7 مرات خلال 5 ثوانٍ على عنوان "Zevorix AI" في أعلى الشاشة، ثم أدخل رمز المشرف.
# بدون ADMIN_TOKEN الصحيح لا يرى أحد أي رقم (الخادم يرفض). آمن للتكرار.
# ==============================================================================
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
PKG_DIR = os.path.join(ROOT, "app", "src", "main", "java", "com", "zevorix", "assistant")
MANIFEST = os.path.join(ROOT, "app", "src", "main", "AndroidManifest.xml")


def _read(p):
    with open(p, "r", encoding="utf-8") as f:
        return f.read()


def _write(p, t):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)


def replace_once(path, old, new, marker):
    if not os.path.exists(path):
        raise SystemExit("ADMIN: file not found: {}".format(path))
    text = _read(path)
    if marker in text:
        print("   = already applied: {}".format(os.path.relpath(path, ROOT)))
        return
    n = text.count(old)
    if n != 1:
        raise SystemExit("ADMIN: expected exactly one match in {}: {!r} (found {})".format(path, old[:70], n))
    _write(path, text.replace(old, new, 1))
    print("   + patched: {}".format(os.path.relpath(path, ROOT)))


KOTLIN = r'''package com.zevorix.assistant

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.PointerEventType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * ADMIN_STATS_V1 — owner-only statistics screen.
 * Hidden entry: tap 7 times within 5 seconds (see adminSecretTapModifier). Nothing is shown without the
 * server's ADMIN_TOKEN: the app only calls GET /api/admin/stats with "Authorization: Bearer <token>".
 * The token is kept in memory unless "remember on this device" is ticked (then in private app storage).
 */
class AdminStatsActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()) {
                Surface(Modifier.fillMaxSize()) {
                    AdminStatsScreen(onClose = { finish() })
                }
            }
        }
    }
}

/** Hidden gesture: 7 presses within 5 s (optionally only in the top [topOnlyDp] of the element) open the admin screen. */
@Composable
fun adminSecretTapModifier(topOnlyDp: Int = 0): Modifier {
    val ctx = LocalContext.current
    return Modifier.pointerInput(Unit) {
        val limit = if (topOnlyDp > 0) topOnlyDp.dp.toPx() else Float.MAX_VALUE
        var count = 0
        var first = 0L
        awaitPointerEventScope {
            while (true) {
                val ev = awaitPointerEvent(PointerEventPass.Initial)
                val ch = ev.changes.firstOrNull() ?: continue
                if (ev.type == PointerEventType.Press && ch.position.y <= limit) {
                    val now = System.currentTimeMillis()
                    if (count == 0 || now - first > 5000L) { count = 0; first = now }
                    count++
                    if (count >= 7) {
                        count = 0
                        runCatching { ctx.startActivity(Intent(ctx, AdminStatsActivity::class.java)) }
                    }
                }
            }
        }
    }
}

private data class AdminSection(val title: String, val error: String?, val numbers: List<Pair<String, Int>>, val daily: List<Pair<String, Int>>)

private fun parseAdminSection(title: String, o: JSONObject?): AdminSection {
    if (o == null) return AdminSection(title, "لا توجد بيانات", emptyList(), emptyList())
    if (o.has("error")) return AdminSection(title, o.optString("error"), emptyList(), emptyList())
    val nums = ArrayList<Pair<String, Int>>()
    nums.add("الإجمالي" to o.optInt("total"))
    nums.add("آخر 24 ساعة" to o.optInt("last24h"))
    nums.add("آخر 7 أيام" to o.optInt("last7d"))
    nums.add("آخر 30 يوماً" to o.optInt("last30d"))
    if (o.has("active24h")) {
        nums.add("نشطون خلال 24 ساعة" to o.optInt("active24h"))
        nums.add("نشطون خلال 7 أيام" to o.optInt("active7d"))
        nums.add("نشطون خلال 30 يوماً" to o.optInt("active30d"))
    }
    val daily = ArrayList<Pair<String, Int>>()
    val arr = o.optJSONArray("daily")
    if (arr != null) for (i in 0 until arr.length()) {
        val d = arr.getJSONObject(i)
        daily.add(d.optString("date") to d.optInt("count"))
    }
    return AdminSection(title, null, nums, daily)
}

private fun fetchAdminStats(base: String, token: String, onDone: (Result<List<AdminSection>>) -> Unit) {
    Thread {
        val r = runCatching {
            val conn = URL(base.trim().trimEnd('/') + "/api/admin/stats").openConnection() as HttpURLConnection
            conn.connectTimeout = 20000
            conn.readTimeout = 70000 // Render free instances can need ~1 minute to wake up
            conn.setRequestProperty("Authorization", "Bearer " + token.trim())
            val code = conn.responseCode
            val body = (if (code in 200..299) conn.inputStream else conn.errorStream)?.bufferedReader()?.readText().orEmpty()
            conn.disconnect()
            if (code == 401) error("رمز المشرف غير صحيح")
            if (code == 429) error("محاولات كثيرة، انتظر دقيقة ثم أعد المحاولة")
            if (code == 503) error("ADMIN_TOKEN غير مضبوط في الخادم (Render > Environment)")
            if (code == 404) error("المسار غير موجود: انشر index.js المحدَّث على الخادم")
            if (code !in 200..299) error("خطأ من الخادم ($code)")
            val j = JSONObject(body)
            listOf(
                parseAdminSection("Zevorix — تثبيتات التطبيق", j.optJSONObject("zevorix")),
                parseAdminSection("Gradiometer — المستخدمون", j.optJSONObject("gradiometer"))
            )
        }
        Handler(Looper.getMainLooper()).post { onDone(r) }
    }.start()
}

@Composable
private fun AdminStatsScreen(onClose: () -> Unit) {
    val ctx = LocalContext.current
    val prefs = remember { ctx.getSharedPreferences("admin_stats", android.content.Context.MODE_PRIVATE) }
    var base by remember { mutableStateOf(prefs.getString("base", null) ?: (BuildConfig.VIDEO_SERVER_URL.ifBlank { "https://voiceassistantfinal-1.onrender.com/api/generate-video" }.replace("/api/generate-video", "").trimEnd('/'))) }
    var token by remember { mutableStateOf(prefs.getString("token", "") ?: "") }
    var keepToken by remember { mutableStateOf(prefs.contains("token")) }
    var loading by remember { mutableStateOf(false) }
    var errMsg by remember { mutableStateOf<String?>(null) }
    var sections by remember { mutableStateOf<List<AdminSection>>(emptyList()) }

    fun load() {
        if (token.isBlank() || loading) return
        loading = true
        errMsg = null
        fetchAdminStats(base, token) { res ->
            loading = false
            res.onSuccess { list ->
                sections = list
                prefs.edit().putString("base", base.trim()).apply()
                if (keepToken) prefs.edit().putString("token", token.trim()).apply() else prefs.edit().remove("token").apply()
            }.onFailure { e -> errMsg = e.message ?: "تعذّر الاتصال بالخادم" }
        }
    }
    LaunchedEffect(Unit) { if (token.isNotBlank()) load() }

    Column(
        Modifier.fillMaxSize().statusBarsPadding().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text("إحصاءات المشرف", style = MaterialTheme.typography.headlineSmall)
        OutlinedTextField(
            value = base, onValueChange = { base = it }, singleLine = true,
            label = { Text("عنوان الخادم") }, modifier = Modifier.fillMaxWidth()
        )
        OutlinedTextField(
            value = token, onValueChange = { token = it }, singleLine = true,
            label = { Text("رمز المشرف (ADMIN_TOKEN)") }, visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth()
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = keepToken, onCheckedChange = { keepToken = it })
            Text("تذكّر الرمز على هذا الجهاز")
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { load() }, enabled = token.isNotBlank() && !loading) {
                Text(if (loading) "جارٍ التحميل…" else "عرض الإحصاءات")
            }
            OutlinedButton(onClick = onClose) { Text("إغلاق") }
        }
        errMsg?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        sections.forEach { sec ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(sec.title, style = MaterialTheme.typography.titleMedium)
                    if (sec.error != null) {
                        Text(sec.error, color = MaterialTheme.colorScheme.error)
                    } else {
                        sec.numbers.forEachIndexed { i, (label, v) ->
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                Text(label, fontSize = if (i == 0) 16.sp else 14.sp)
                                Text(v.toString(), style = if (i == 0) MaterialTheme.typography.titleLarge else MaterialTheme.typography.bodyLarge)
                            }
                        }
                        Text("آخر 14 يوماً (UTC)", style = MaterialTheme.typography.labelMedium)
                        val max = (sec.daily.maxOfOrNull { it.second } ?: 0).coerceAtLeast(1)
                        sec.daily.forEach { (d, c) ->
                            Row(Modifier.fillMaxWidth().padding(vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
                                Text(d.takeLast(5), fontSize = 12.sp, modifier = Modifier.width(48.dp))
                                Box(Modifier.weight(1f)) {
                                    Box(Modifier.fillMaxWidth(c.toFloat() / max).height(10.dp).background(MaterialTheme.colorScheme.primary))
                                }
                                Text(c.toString(), fontSize = 12.sp, textAlign = TextAlign.End, modifier = Modifier.width(36.dp))
                            }
                        }
                    }
                }
            }
        }
    }
}
'''

act = os.path.join(PKG_DIR, "AdminStatsActivity.kt")
if os.path.exists(act):
    print("   = already exists: AdminStatsActivity.kt")
else:
    if not os.path.isdir(PKG_DIR):
        raise SystemExit("ADMIN: package folder not found: {}".format(PKG_DIR))
    _write(act, KOTLIN)
    print("   + created: AdminStatsActivity.kt")

replace_once(
    MANIFEST,
    "    </application>",
    '        <activity android:name=".AdminStatsActivity" android:exported="false" />\n    </application>',
    "AdminStatsActivity",
)

replace_once(
    os.path.join(PKG_DIR, "ui", "MainScreen.kt"),
    '                            text = state.language.tr("Zevorix AI", "Zevorix AI"),\n'
    '                            style = MaterialTheme.typography.titleLarge\n',
    '                            text = state.language.tr("Zevorix AI", "Zevorix AI"),\n'
    '                            modifier = com.zevorix.assistant.adminSecretTapModifier(),\n'
    '                            style = MaterialTheme.typography.titleLarge\n',
    "adminSecretTapModifier",
)
print(">> Zevorix admin stats screen added. افتحها بـ 7 ضغطات على عنوان Zevorix AI.")
