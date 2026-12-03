#!/usr/bin/env python3
# Zevorix Local Models installer (v2): on-device model library page (LiteRT-LM, .litertlm) AND
# wiring of the offline chat reply (askAiLocal in MainViewModel) to those models.
# Run after `python setup.py`. Safe to run more than once.
from pathlib import Path
import re
import sys

ROOT = Path('.')
PKG = ROOT / 'app/src/main/java/com/zevorix/assistant'
GRADLE = ROOT / 'app/build.gradle.kts'
MANIFEST = ROOT / 'app/src/main/AndroidManifest.xml'
SCREEN = PKG / 'ui/MainScreen.kt'
VM = PKG / 'viewmodel/MainViewModel.kt'


def fail(message):
    print('ERROR: ' + message, file=sys.stderr)
    raise SystemExit(1)

for required in (GRADLE, MANIFEST, SCREEN, VM):
    if not required.is_file():
        fail(f'Missing generated project file: {required}')

# LiteRT-LM 0.16.1 is pinned for compatibility with this project’s Kotlin 2.2.20 toolchain.
gradle = GRADLE.read_text(encoding='utf-8')
dep = '    implementation("com.google.ai.edge.litertlm:litertlm-android:0.16.1")'
if 'com.google.ai.edge.litertlm:litertlm-android:' not in gradle:
    marker = 'dependencies {\n'
    if marker not in gradle:
        fail('Could not locate dependencies block in app/build.gradle.kts')
    gradle = gradle.replace(marker, marker + dep + '\n', 1)
    GRADLE.write_text(gradle, encoding='utf-8')

manifest = MANIFEST.read_text(encoding='utf-8')
activity = '        <activity android:name=".localmodels.LocalModelsActivity" android:exported="false" />'
if '.localmodels.LocalModelsActivity' not in manifest:
    if '</application>' not in manifest:
        fail('Could not locate </application> in AndroidManifest.xml')
    manifest = manifest.replace('</application>', activity + '\n    </application>', 1)
    MANIFEST.write_text(manifest, encoding='utf-8')

# A single, stable entry in the existing Settings dropdown.
screen = SCREEN.read_text(encoding='utf-8')
menu_anchor = '                                onDismissRequest = { showSettingsMenu = false }\n                            ) {\n'
menu_item = '''                                DropdownMenuItem(
                                    text = { Text(state.language.tr("مكتبة النماذج المحلية", "Local AI Models")) },
                                    onClick = {
                                        showSettingsMenu = false
                                        context.startActivity(android.content.Intent(context, com.zevorix.assistant.localmodels.LocalModelsActivity::class.java))
                                    }
                                )
'''
if 'LocalModelsActivity::class.java' not in screen:
    if menu_anchor not in screen:
        fail('Settings menu insertion point was not found; refusing to modify MainScreen blindly')
    screen = screen.replace(menu_anchor, menu_anchor + menu_item, 1)
    SCREEN.write_text(screen, encoding='utf-8')

out = PKG / 'localmodels/LocalModelsActivity.kt'
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(r'''package com.zevorix.assistant.localmodels

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.delay
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit

/**
 * Model catalogue is deliberately restricted to published LiteRT-LM artifacts (.litertlm).
 * Arbitrary GGUF/GGML/Safetensors files are not interchangeable runtime formats.
 */
class LocalModelsActivity : ComponentActivity() {
    private val http by lazy { OkHttpClient.Builder().callTimeout(45, TimeUnit.SECONDS).build() }
    private val downloads by lazy { getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager }
    private val modelDir by lazy { LiteRtEngine.modelDir(this) }

    data class Model(val repo: String, val name: String, val file: String, val downloads: Long) {
        val id: String get() = "$repo/$file"
        companion object {
            fun safeName(value: String) = value.substringAfterLast('/').replace(Regex("[^A-Za-z0-9._-]"), "_")
        }
    }

    private val isArabicDevice: Boolean get() = java.util.Locale.getDefault().language.equals("ar", ignoreCase = true)
    private fun tr(ar: String, en: String): String = if (isArabicDevice) ar else en

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { LibraryScreen() }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    @Composable
    private fun LibraryScreen() {
        var models by remember { mutableStateOf<List<Model>>(emptyList()) }
        var loading by remember { mutableStateOf(false) }
        var error by remember { mutableStateOf<String?>(null) }
        var query by remember { mutableStateOf("") }
        var activeDownload by remember { mutableStateOf<Long?>(null) }
        var downloadProgress by remember { mutableStateOf(0) }
        var chatModel by remember { mutableStateOf<File?>(null) }
        var prompt by remember { mutableStateOf("") }
        var answer by remember { mutableStateOf("") }
        var busy by remember { mutableStateOf(false) }
        var refreshTick by remember { mutableStateOf(0) }
        var activePath by remember { mutableStateOf(LiteRtEngine.activeModel(this@LocalModelsActivity)?.absolutePath) }

        fun refresh() {
            loading = true; error = null
            lifecycleScope.launch {
                try {
                    val found = withContext(Dispatchers.IO) { fetchModels() }
                    models = found
                    if (found.isEmpty()) error = tr("لم يعثر على ملفات .litertlm عامة في فهرس LiteRT Community.", "No public .litertlm files were found in the LiteRT Community catalogue.")
                } catch (e: Exception) { error = e.message ?: tr("تعذر تحميل الفهرس", "Could not load the catalogue") }
                loading = false
            }
        }

        LaunchedEffect(Unit) { refresh() }
        LaunchedEffect(activeDownload) {
            val id = activeDownload ?: return@LaunchedEffect
            while (true) {
                val state = downloadState(id)
                downloadProgress = state.second
                if (state.first == DownloadManager.STATUS_SUCCESSFUL) {
                    activeDownload = null
                    refreshTick++
                    activePath = LiteRtEngine.activeModel(this@LocalModelsActivity)?.absolutePath
                    Toast.makeText(this@LocalModelsActivity, tr("اكتمل تنزيل النموذج", "Model download complete"), Toast.LENGTH_LONG).show()
                    break
                }
                if (state.first == DownloadManager.STATUS_FAILED) {
                    activeDownload = null
                    error = tr("فشل التنزيل. تحقق من الاتصال والمساحة المتاحة ثم أعد المحاولة.", "Download failed. Check your connection and free storage, then try again.")
                    break
                }
                delay(700)
            }
        }

        MaterialTheme {
            Scaffold(topBar = { TopAppBar(title = { Text(tr("مكتبة النماذج المحلية", "Local AI Models")) }) }) { padding ->
                Column(Modifier.fillMaxSize().padding(padding).padding(16.dp)) {
                    Text(tr("نماذج LiteRT-LM المتوافقة", "Compatible LiteRT-LM models"), style = MaterialTheme.typography.titleMedium)
                    Card(
                        Modifier.fillMaxWidth().padding(vertical = 6.dp),
                        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)
                    ) {
                        Column(Modifier.padding(12.dp)) {
                            Text(tr("✅ نماذج ذكاء اصطناعي نصية مجانية وتعمل بدون إنترنت", "✅ Free text AI models that work offline"), style = MaterialTheme.typography.titleSmall)
                            Text(tr("بعد تنزيل أي نموذج يمكنك استخدامه للمحادثة دون اتصال بالإنترنت وبدون أي تكلفة. يُستخدم النموذج المفعّل تلقائياً للرد في المحادثة الرئيسية عند انقطاع الإنترنت، وتُكتشف ملفات .litertlm الموجودة في مجلد voice assistant 2 تلقائياً.", "Once downloaded, a model can be used for chat with no internet connection and at no cost. The active model is used automatically for replies in the main chat when the internet is down, and .litertlm files placed in the 'voice assistant 2' folder are detected automatically."), style = MaterialTheme.typography.bodySmall)
                            Spacer(Modifier.height(4.dp))
                            Text(tr("📊 كلما كان حجم النموذج أكبر زادت قدرته على التحليل والبرمجة، لكن يزداد استهلاك المعالج والذاكرة (RAM). اختر الحجم المناسب لهاتفك.", "📊 The larger the model, the better it is at analysis and coding, but the more CPU and RAM it uses. Choose a size that suits your phone."), style = MaterialTheme.typography.bodySmall)
                        }
                    }
                    Text(tr("يعرض هذا القسم الملفات المنشورة بصيغة .litertlm فقط. تنزيل النموذج لا يعني أن كل نموذج من Hugging Face متوافق تلقائياً.", "This list shows only files published in the .litertlm format. Not every Hugging Face model is compatible."), style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(10.dp))
                    OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), label = { Text(tr("بحث في النماذج", "Search models")) }, singleLine = true)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { refresh() }, enabled = !loading) { Text(if (loading) tr("جارٍ التحديث…", "Refreshing…") else tr("تحديث المكتبة", "Refresh library")) }
                        OutlinedButton(onClick = { chatModel = null; answer = "" }) { Text(tr("إدارة المحادثة", "Manage chat")) }
                    }
                    if (activeDownload != null) {
                        LinearProgressIndicator(progress = { downloadProgress / 100f }, Modifier.fillMaxWidth())
                        Text(tr("التنزيل: $downloadProgress%", "Downloading: $downloadProgress%"))
                    }
                    error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                    LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.weight(1f)) {
                        items(models.filter { it.name.contains(query, true) || it.repo.contains(query, true) }) { model ->
                            val tick = refreshTick
                            var sizeBytes by remember(model.id) { mutableStateOf(sizeCache[model.id] ?: -1L) }
                            LaunchedEffect(model.id) {
                                if (sizeBytes < 0L) {
                                    val found = withContext(Dispatchers.IO) { try { fetchSize(model) } catch (e: Exception) { -1L } }
                                    if (found > 0L) { sizeCache[model.id] = found; sizeBytes = found }
                                }
                            }
                            val local = File(modelDir, Model.safeName(model.file))
                            Card(Modifier.fillMaxWidth()) {
                                Column(Modifier.padding(12.dp)) {
                                    Text(tr("⚠️ تحذير: يستهلك المعالج والذاكرة بشكل كبير، ويتطلب هاتفاً بمعالج قوي ورام عالية.", "⚠️ Warning: heavy CPU and RAM usage. Requires a phone with a powerful processor and plenty of RAM."), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.labelMedium)
                                    Spacer(Modifier.height(4.dp))
                                    Text(if (sizeBytes > 0L) tr("📦 حجم التنزيل: ", "📦 Download size: ") + formatSize(sizeBytes) else tr("📦 حجم التنزيل: جارٍ الحساب…", "📦 Download size: calculating…"), style = MaterialTheme.typography.labelLarge)
                                    Spacer(Modifier.height(4.dp))
                                    Text(model.name, style = MaterialTheme.typography.titleMedium)
                                    Text(model.repo, style = MaterialTheme.typography.bodySmall)
                                    Text(tr("ملف: ${model.file} • تنزيلات المستودع: ${model.downloads}", "File: ${model.file} • Repo downloads: ${model.downloads}"), style = MaterialTheme.typography.bodySmall)
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        if (tick >= 0 && local.exists() && local.length() > 0L && activeDownload == null) {
                                            Button(onClick = { chatModel = local; answer = "" }) { Text(tr("تشغيل محلياً", "Run locally")) }
                                            OutlinedButton(onClick = {
                                                lifecycleScope.launch {
                                                    LiteRtEngine.release()
                                                    local.delete()
                                                    if (chatModel?.absolutePath == local.absolutePath) chatModel = null
                                                    refreshTick++
                                                    activePath = LiteRtEngine.activeModel(this@LocalModelsActivity)?.absolutePath
                                                }
                                            }) { Text(tr("حذف", "Delete")) }
                                        } else {
                                            Button(enabled = activeDownload == null, onClick = { activeDownload = enqueue(model) }) { Text(tr("تنزيل", "Download")) }
                                        }
                                    }
                                    if (tick >= 0 && local.exists() && local.length() > 0L && activeDownload == null) {
                                        if (activePath == local.absolutePath) {
                                            Text(tr("✓ نموذج الرد دون إنترنت في المحادثة الرئيسية", "✓ Offline reply model in the main chat"), style = MaterialTheme.typography.bodySmall)
                                            OutlinedButton(onClick = {
                                                LiteRtEngine.setActive(this@LocalModelsActivity, null)
                                                activePath = LiteRtEngine.activeModel(this@LocalModelsActivity)?.absolutePath
                                            }) { Text(tr("إيقاف استخدامه للرد", "Stop using for replies")) }
                                        } else {
                                            OutlinedButton(onClick = {
                                                LiteRtEngine.setActive(this@LocalModelsActivity, local)
                                                activePath = LiteRtEngine.activeModel(this@LocalModelsActivity)?.absolutePath
                                            }) { Text(tr("استخدمه للرد دون إنترنت", "Use for offline replies")) }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    chatModel?.let { file ->
                        HorizontalDivider()
                        Text(tr("محادثة محلية: ${file.name}", "Local chat: ${file.name}"), style = MaterialTheme.typography.titleMedium)
                        OutlinedTextField(prompt, { prompt = it }, Modifier.fillMaxWidth(), label = { Text(tr("اكتب سؤالك", "Type your question")) })
                        Button(enabled = !busy && prompt.isNotBlank(), onClick = {
                            val input = prompt; prompt = ""; busy = true; answer = ""
                            lifecycleScope.launch {
                                try { answer = runLocalModel(file, input) }
                                catch (e: Exception) { answer = tr("تعذر تشغيل النموذج: ${e.message}", "Could not run the model: ${e.message}") }
                                busy = false
                            }
                        }) { Text(if (busy) tr("يفكر…", "Thinking…") else tr("إرسال دون إنترنت", "Send (offline)")) }
                        Text(answer)
                    }
                }
            }
        }
    }

    private fun fetchModels(): List<Model> {
        val request = Request.Builder()
            .url("https://huggingface.co/api/models?author=litert-community&limit=100&sort=downloads&direction=-1&full=true")
            .header("User-Agent", "Zevorix-LocalModelLibrary/1.0").build()
        http.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("Hugging Face HTTP ${response.code}")
            val array = JSONArray(response.body?.string() ?: "[]")
            val result = mutableListOf<Model>()
            for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                val repo = item.optString("id")
                val siblings = item.optJSONArray("siblings") ?: JSONArray()
                for (j in 0 until siblings.length()) {
                    val file = siblings.getJSONObject(j).optString("rfilename")
                    if (file.endsWith(".litertlm", true)) {
                        result += Model(repo, repo.substringAfter('/'), file, item.optLong("downloads"))
                    }
                }
            }
            return result
        }
    }

    private val sizeCache = ConcurrentHashMap<String, Long>()

    /** File size from a HEAD request (the catalogue list does not carry sizes). -1 when unknown. */
    private fun fetchSize(model: Model): Long {
        val url = "https://huggingface.co/${model.repo}/resolve/main/${Uri.encode(model.file, "/")}"
        val request = Request.Builder().url(url).head().header("User-Agent", "Zevorix-LocalModelLibrary/1.0").build()
        http.newCall(request).execute().use { response ->
            if (!response.isSuccessful) return -1L
            return response.header("Content-Length")?.toLongOrNull() ?: response.header("X-Linked-Size")?.toLongOrNull() ?: -1L
        }
    }

    private fun formatSize(bytes: Long): String = when {
        bytes >= 1_073_741_824L -> String.format(java.util.Locale.US, "%.2f GB", bytes / 1_073_741_824.0)
        else -> String.format(java.util.Locale.US, "%d MB", bytes / 1_048_576L)
    }

    private fun enqueue(model: Model): Long {
        val url = "https://huggingface.co/${model.repo}/resolve/main/${Uri.encode(model.file, "/")}?download=true"
        val request = DownloadManager.Request(Uri.parse(url))
            .setTitle("Zevorix • ${model.name}")
            .setDescription(tr("تنزيل نموذج ذكاء اصطناعي محلي", "Downloading a local AI model"))
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setAllowedOverMetered(true).setAllowedOverRoaming(false)
            .setDestinationUri(Uri.fromFile(File(modelDir, Model.safeName(model.file))))
        return downloads.enqueue(request)
    }

    private fun downloadState(id: Long): Pair<Int, Int> {
        val cursor = downloads.query(DownloadManager.Query().setFilterById(id))
        cursor.use {
            if (it == null || !it.moveToFirst()) return DownloadManager.STATUS_FAILED to 0
            val status = it.getInt(it.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
            val total = it.getLong(it.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES))
            val done = it.getLong(it.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
            val percent = if (total > 0) ((done * 100) / total).toInt().coerceIn(0, 100) else 0
            return status to percent
        }
    }

    private suspend fun runLocalModel(file: File, prompt: String): String =
        LiteRtEngine.generate(file, prompt).getOrThrow()
}
''', encoding='utf-8')

engine_out = PKG / 'localmodels/LiteRtEngine.kt'
engine_out.write_text(r'''package com.zevorix.assistant.localmodels

import android.content.Context
import android.os.Environment
import android.os.Handler
import android.os.Looper
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File

/**
 * One shared LiteRT-LM engine used by both the Local Models page and the offline chat reply.
 * Models are .litertlm files found in:
 *   1) <app files>/Documents/ZevorixModels   (downloaded from the library page)
 *   2) <shared storage>/voice assistant 2/   (copied by hand; needs file access on the phone)
 * The engine stays in memory for a short idle time, then is released to free RAM.
 */
object LiteRtEngine {
    private const val PREFS = "zevorix_local_models"
    private const val KEY_ACTIVE = "active_model"
    private const val MIN_MODEL_BYTES = 50L * 1024 * 1024
    private const val IDLE_MS = 120_000L

    private val lock = Mutex()
    private var engine: Engine? = null
    private var enginePath: String? = null
    private val handler = Handler(Looper.getMainLooper())
    private val idleRelease = Runnable { Thread { releaseIfIdle() }.start() }

    fun modelDir(context: Context): File =
        File(context.getExternalFilesDir(Environment.DIRECTORY_DOCUMENTS), "ZevorixModels").apply { mkdirs() }

    private fun sharedDir(): File? = try {
        com.zevorix.assistant.data.GemmaManager.externalModelFile().parentFile
    } catch (e: Throwable) {
        null
    }

    /** Every usable .litertlm file (library folder first, then voice assistant 2). */
    fun installedModels(context: Context): List<File> {
        val result = mutableListOf<File>()
        for (dir in listOfNotNull(modelDir(context), sharedDir())) {
            val files = dir.listFiles()?.filter {
                it.isFile && it.length() >= MIN_MODEL_BYTES && it.name.endsWith(".litertlm", ignoreCase = true)
            }?.sortedBy { it.name } ?: emptyList()
            result += files
        }
        return result
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** The model used for offline replies: the chosen one, none if switched off, else the first one found. */
    fun activeModel(context: Context): File? {
        val all = installedModels(context)
        val saved = prefs(context).getString(KEY_ACTIVE, null)
        if (saved == "") return null
        return all.firstOrNull { it.absolutePath == saved } ?: all.firstOrNull()
    }

    /** null switches the LiteRT offline model off. */
    fun setActive(context: Context, file: File?) {
        prefs(context).edit().putString(KEY_ACTIVE, file?.absolutePath ?: "").apply()
    }

    suspend fun generate(model: File, prompt: String, system: String = ""): Result<String> =
        withContext(Dispatchers.IO) {
            lock.withLock {
                handler.removeCallbacks(idleRelease)
                try {
                    val eng = obtain(model)
                    val text = if (system.isBlank()) prompt else system + "\n\n" + prompt
                    val out = StringBuilder()
                    eng.createConversation().use { conversation ->
                        conversation.sendMessageAsync(text).collect { chunk -> out.append(chunk.toString()) }
                    }
                    Result.success<String>(out.toString().trim())
                } catch (e: CancellationException) {
                    closeEngine()
                    throw e
                } catch (e: Throwable) {
                    closeEngine()
                    Result.failure<String>(e)
                } finally {
                    handler.postDelayed(idleRelease, IDLE_MS)
                }
            }
        }

    suspend fun release() {
        handler.removeCallbacks(idleRelease)
        lock.withLock { closeEngine() }
    }

    private fun releaseIfIdle() {
        if (lock.tryLock()) {
            try { closeEngine() } finally { lock.unlock() }
        }
    }

    private fun obtain(model: File): Engine {
        val path = model.absolutePath
        val current = engine
        if (current != null && enginePath == path) return current
        closeEngine()
        val created = Engine(EngineConfig(modelPath = path, backend = Backend.CPU()))
        created.initialize()
        engine = created
        enginePath = path
        return created
    }

    private fun closeEngine() {
        try { engine?.close() } catch (ignored: Throwable) { }
        engine = null
        enginePath = null
    }
}
''', encoding='utf-8')

# Offline chat reply: try the LiteRT-LM model first, fall back to the existing MediaPipe Gemma flow.
vm = VM.read_text(encoding='utf-8')
if 'LiteRtEngine.activeModel' not in vm:
    vm_old = '''        var ok = false
        val reply: String = if (!GemmaManager.isModelAvailable(app)) {
            localModelMissingText(app, lang)
        } else if (!GemmaManager.initialize(app)) {'''
    vm_new = '''        var ok = false
        // LiteRT-LM (.litertlm) model from the Local Models library / voice assistant 2 goes first.
        val liteModel = com.zevorix.assistant.localmodels.LiteRtEngine.activeModel(app)
        val liteReply: String? = liteModel?.let { model ->
            val liteSystem = lang.tr(
                "أجب عن السؤال التالي مباشرة وبدقة وبالعربية البسيطة في جملتين أو ثلاث. لا تكرر السؤال ولا تعرّف بنفسك. إذا لم تكن متأكداً فقل إنك لا تعرف.",
                "Answer the following question directly and accurately, briefly, in the same language as the question. Do not repeat the question or introduce yourself. If you are not sure, say you do not know."
            )
            com.zevorix.assistant.localmodels.LiteRtEngine
                .generate(model, lang.tr("السؤال: ", "Question: ") + text, liteSystem)
                .getOrNull()?.takeIf { it.isNotBlank() }
        }
        if (liteReply != null) ok = true
        val reply: String = if (liteReply != null) {
            liteReply
        } else if (!GemmaManager.isModelAvailable(app)) {
            localModelMissingText(app, lang)
        } else if (!GemmaManager.initialize(app)) {'''
    if vm.count(vm_old) != 1:
        fail('askAiLocal insertion point was not found in MainViewModel.kt; refusing to modify it blindly')
    VM.write_text(vm.replace(vm_old, vm_new, 1), encoding='utf-8')

print('Zevorix Local Models v2 installed: LiteRT-LM runtime, model library page, shared engine, and offline chat reply wired to .litertlm models (library folder + voice assistant 2).')
