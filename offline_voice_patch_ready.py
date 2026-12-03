#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zevorix AI - offline voice patch (Piper Arabic + Kokoro TTS, Whisper STT via sherpa-onnx).

Run from the generated Android project root, AFTER setup.py and AFTER
speech_patch.py / clean_live_patch.py (it patches files those scripts rewrite):
    python offline_voice_patch_ready.py

Idempotent. It does not modify Gemma, cloud AI routing, index.js / Render, or the workflow.

Why sherpa-onnx 1.x (and not 2.x):
  * v2.0.0 removed espeak-ng AND piper-phonemize. Piper Arabic needs a phonemizer that
    no longer exists in 2.x (and no Android Kotlin "piper-phonemize" package is published).
  * The 1.x Android AAR still bundles espeak-ng, so Piper Arabic works with the model's own
    espeak-ng-data folder.  NOTE: espeak-ng is GPL-3 - review before a closed-source release.
  * Android coordinate (official docs): com.github.k2-fsa.sherpa-onnx:sherpa-onnx:<tag>
    (the "com.github.k2-fsa:sherpa-onnx" form is the desktop JVM jar, NOT the Android AAR).
"""
from __future__ import annotations
import re
from pathlib import Path

ROOT = Path.cwd()

SHERPA_GROUP = "com.github.k2-fsa.sherpa-onnx"
SHERPA_VERSION = "v1.13.5"          # version shown in the official Android docs; bump if needed
SHERPA_DEP = f"{SHERPA_GROUP}:sherpa-onnx:{SHERPA_VERSION}"
COMPRESS_DEP = "org.apache.commons:commons-compress:1.27.1"
GROUP_RULE = f'includeGroup("{SHERPA_GROUP}")'


def read(rel: str) -> str:
    p = ROOT / rel
    if not p.is_file():
        raise RuntimeError(f"Missing required project file: {rel}. Run setup.py first.")
    return p.read_text(encoding="utf-8")


def write(rel: str, content: str) -> None:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content.rstrip() + "\n", encoding="utf-8")


def append_once(rel: str, marker: str, addition: str) -> None:
    text = read(rel)
    if marker in text:
        return
    (ROOT / rel).write_text(text.rstrip() + "\n\n" + addition.strip() + "\n", encoding="utf-8")


def insert_after_header(text: str, header_regex: str, insertion: str, label: str, marker: str) -> str:
    """Insert `insertion` right after the first line matching header_regex (which must end with '{\\n')."""
    if marker in text:
        return text
    m = re.search(header_regex, text, flags=re.M)
    if not m:
        raise RuntimeError(f"{label}: anchor not found. Run this patch AFTER speech_patch.py / "
                           f"clean_live_patch.py and check the generated file.")
    return text[:m.end()] + insertion + text[m.end():]


# ---------------------------------------------------------------------------------------
# 1) Gradle: JitPack repo, sherpa-onnx AAR, safe archive extraction, ABI filters
# ---------------------------------------------------------------------------------------
def allow_group_in_jitpack(text: str) -> str:
    """If the JitPack repo has a content{} filter (esp32_patch adds one), whitelist sherpa's group."""
    if GROUP_RULE in text:
        return text
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if "jitpack.io" not in line:
            continue
        for j in range(i, min(i + 10, len(lines))):
            cur = lines[j]
            if j > i and re.search(r"\bmaven\b|mavenCentral|google\(", cur):
                break  # reached another repository block
            if "content" in cur and "{" in cur:
                if "includeGroup(" in cur:
                    lines[j] = re.sub(r'(includeGroup\("[^"]*"\))(?!.*includeGroup)',
                                      lambda m: m.group(1) + "; " + GROUP_RULE, cur, count=1)
                elif cur.rstrip().endswith("{"):
                    indent = re.match(r"\s*", cur).group(0) + "    "
                    lines.insert(j + 1, indent + GROUP_RULE)
                else:
                    raise RuntimeError("settings.gradle.kts: unsupported JitPack content{} filter; "
                                       f'add {GROUP_RULE} to it manually.')
                return "\n".join(lines)
        return text  # JitPack repo has no content filter -> every group is allowed
    return text


settings = read("settings.gradle.kts")
if "jitpack.io" not in settings:
    m = re.search(r"dependencyResolutionManagement\s*\{[\s\S]*?repositories\s*\{[ \t]*\n", settings)
    if not m:
        raise RuntimeError("settings.gradle.kts: dependencyResolutionManagement.repositories block not found")
    settings = settings[:m.end()] + '        maven { url = uri("https://jitpack.io") }\n' + settings[m.end():]
settings = allow_group_in_jitpack(settings)
(ROOT / "settings.gradle.kts").write_text(settings, encoding="utf-8")

gradle = read("app/build.gradle.kts")
if SHERPA_DEP not in gradle:
    deps = [
        "",
        "    // Offline voice runtime (TTS + STT). Models are downloaded at run time, never packaged in the APK.",
        f'    implementation("{SHERPA_DEP}")',
    ]
    if "org.apache.commons:commons-compress" not in gradle:
        deps.append(f'    implementation("{COMPRESS_DEP}")')
    block = "\n".join(deps) + "\n"
    gradle, n = re.subn(r"^dependencies\s*\{[ \t]*\n", lambda m: m.group(0) + block.lstrip("\n"),
                        gradle, count=1, flags=re.M)
    if n != 1:
        raise RuntimeError("app/build.gradle.kts: top-level dependencies { block not found")

if "abiFilters" not in gradle:
    gradle, n = re.subn(
        r"^([ \t]*)defaultConfig\s*\{[ \t]*\n",
        lambda m: m.group(0) + m.group(1) + '    ndk { abiFilters += listOf("arm64-v8a", "armeabi-v7a") }\n',
        gradle, count=1, flags=re.M)
    if n != 1:
        raise RuntimeError("app/build.gradle.kts: defaultConfig { block not found")

if "libc++_shared.so" not in gradle:
    # MediaPipe / LiteRT / sherpa may all ship libc++_shared.so -> "2 files found with path" otherwise.
    gradle, n = re.subn(
        r"^android\s*\{[ \t]*\n",
        lambda m: m.group(0) + '    packaging { jniLibs { pickFirsts.add("**/libc++_shared.so") } }\n',
        gradle, count=1, flags=re.M)
    if n != 1:
        print("[offline_voice_patch] WARNING: android { block not found; add pickFirsts for libc++_shared.so manually if the build reports duplicates.")

(ROOT / "app/build.gradle.kts").write_text(gradle, encoding="utf-8")

m = re.search(r"minSdk\s*=\s*(\d+)", gradle)
if m and int(m.group(1)) < 26:
    print(f"[offline_voice_patch] WARNING: minSdk={m.group(1)} < 26; commons-compress may hit java.nio.file APIs "
          "on very old devices while reading tar headers.")

PRO = next((p for p in ("app/proguard-rules.pro", "proguard-rules.pro") if (ROOT / p).is_file()),
           "app/proguard-rules.pro")
if not (ROOT / PRO).is_file():
    write(PRO, "# Zevorix ProGuard / R8 rules")
append_once(PRO, "com.k2fsa.sherpa.onnx", """
# Offline voice: sherpa-onnx is called through JNI, commons-compress has optional codecs we do not ship.
-keep class com.k2fsa.sherpa.onnx.** { *; }
-dontwarn org.apache.commons.compress.**
-dontwarn org.tukaani.xz.**
-dontwarn com.github.luben.zstd.**
-dontwarn org.brotli.dec.**
-dontwarn org.objectweb.asm.**
""")

# ---------------------------------------------------------------------------------------
# 2) Preference switch: offline voice fallback is opt-in.
# ---------------------------------------------------------------------------------------
write("app/src/main/java/com/zevorix/assistant/speech/OfflineVoicePrefs.kt", r'''package com.zevorix.assistant.speech

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

object OfflineVoicePrefs {
    private const val PREFS = "offline_voice_settings"
    private const val KEY_AUTO = "auto_offline_voice_enabled"
    @Volatile private var prefs: SharedPreferences? = null
    private val _enabled = MutableStateFlow(false)
    val enabled: StateFlow<Boolean> = _enabled.asStateFlow()

    fun init(context: Context) {
        if (prefs != null) return
        synchronized(this) {
            if (prefs != null) return
            val p = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            _enabled.value = p.getBoolean(KEY_AUTO, false)
            prefs = p
        }
    }

    fun isEnabled(context: Context): Boolean {
        init(context)
        return _enabled.value
    }

    fun setEnabled(context: Context, enabled: Boolean) {
        init(context)
        prefs?.edit()?.putBoolean(KEY_AUTO, enabled)?.apply()
        _enabled.value = enabled
    }
}
''')

# ---------------------------------------------------------------------------------------
# 3) Download catalog, safe tar.bz2 extraction and model lifecycle (app-scoped downloads).
# ---------------------------------------------------------------------------------------
write("app/src/main/java/com/zevorix/assistant/speech/OfflineVoiceModelManager.kt", r'''package com.zevorix.assistant.speech

import android.content.Context
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorInputStream
import java.io.BufferedInputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.ConcurrentHashMap

object OfflineVoiceModelManager {
    data class Model(
        val id: String,
        val title: String,
        val archiveUrl: String,
        val archiveRoot: String,
        val requiredFiles: List<String>
    )

    /** Download state shown by the UI. It lives here (not in the composable) so it survives closing the sheet. */
    data class Status(val downloading: Boolean = false, val progress: Int = 0, val error: String? = null)

    // sherpa-onnx 1.x: Piper and Kokoro need the archive's own espeak-ng-data folder (dataDir).
    val models = listOf(
        Model(
            id = "piper_ar_kareem",
            title = "Piper Arabic — Kareem medium",
            archiveUrl = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-ar_JO-kareem-medium.tar.bz2",
            archiveRoot = "vits-piper-ar_JO-kareem-medium",
            requiredFiles = listOf("ar_JO-kareem-medium.onnx", "tokens.txt", "espeak-ng-data")
        ),
        Model(
            id = "kokoro_multi",
            title = "Kokoro multilingual (English + Chinese)",
            archiveUrl = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2",
            archiveRoot = "kokoro-multi-lang-v1_0",
            requiredFiles = listOf("model.onnx", "voices.bin", "tokens.txt", "lexicon-us-en.txt", "lexicon-zh.txt", "espeak-ng-data")
        ),
        Model(
            id = "whisper_tiny_multi",
            title = "Whisper Tiny multilingual (STT)",
            archiveUrl = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-tiny.tar.bz2",
            archiveRoot = "sherpa-onnx-whisper-tiny",
            requiredFiles = listOf("tiny-encoder.int8.onnx", "tiny-decoder.int8.onnx", "tiny-tokens.txt")
        )
    )

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val jobs = ConcurrentHashMap<String, Job>()
    private val _status = MutableStateFlow<Map<String, Status>>(emptyMap())
    val status: StateFlow<Map<String, Status>> = _status.asStateFlow()

    private fun setStatus(id: String, s: Status) { _status.update { it + (id to s) } }

    private fun model(id: String) = models.firstOrNull { it.id == id }
        ?: throw IllegalArgumentException("Unknown offline voice model: $id")

    fun modelDirectory(context: Context, id: String): File {
        val m = model(id)
        return File(File(context.filesDir, "offline_voice/models/${m.id}"), m.archiveRoot)
    }

    private fun present(dir: File, rel: String): Boolean {
        val f = File(dir, rel)
        return if (rel == "espeak-ng-data") f.isDirectory && (f.list()?.isNotEmpty() == true)
        else f.isFile && f.length() > 0L
    }

    fun isInstalled(context: Context, id: String): Boolean = try {
        val m = model(id)
        val dir = modelDirectory(context, id)
        dir.isDirectory && m.requiredFiles.all { present(dir, it) }
    } catch (_: Exception) { false }

    fun isDownloading(id: String): Boolean = jobs[id]?.isActive == true

    /** Starts a download in an app-level scope (keeps running if the settings sheet is closed). */
    fun startDownload(context: Context, id: String) {
        val app = context.applicationContext
        model(id)
        if (isDownloading(id)) return
        setStatus(id, Status(downloading = true, progress = 0))
        val job = scope.launch(start = CoroutineStart.LAZY) {
            try {
                download(app, id) { p -> setStatus(id, Status(downloading = true, progress = p)) }
                setStatus(id, Status())
            } catch (e: CancellationException) {
                setStatus(id, Status())
                throw e
            } catch (e: Throwable) {
                setStatus(id, Status(error = e.message ?: e.javaClass.simpleName))
            }
        }
        jobs[id] = job
        job.invokeOnCompletion { jobs.remove(id, job) }
        job.start()
    }

    fun cancelDownload(id: String) { jobs[id]?.cancel() }

    fun delete(context: Context, id: String) {
        val m = model(id)
        cancelDownload(id)
        // Free native memory first (engines are cached between uses), then remove the files.
        when (id) {
            "whisper_tiny_multi" -> OfflineSherpaSttManager.release()
            else -> OfflineSherpaTtsManager.release(id)
        }
        File(context.filesDir, "offline_voice/models/${m.id}").deleteRecursively()
        setStatus(id, Status())
    }

    /** Downloads and safely extracts a model. Cancellable; cleans up partial files on any failure. */
    suspend fun download(context: Context, id: String, onProgress: (Int) -> Unit = {}) {
        withContext(Dispatchers.IO) {
            val m = model(id)
            if (isInstalled(context, id)) { onProgress(100); return@withContext }

            val base = File(context.filesDir, "offline_voice/models")
            if (!base.exists() && !base.mkdirs()) throw IOException("Cannot create model directory")
            val cache = File(context.cacheDir, "offline_voice_downloads").apply { mkdirs() }
            val archive = File(cache, "${m.id}.tar.bz2")
            val temp = File(base, ".${m.id}.extracting")
            temp.deleteRecursively()
            archive.delete()

            try {
                val connection = (URL(m.archiveUrl).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 20000
                    readTimeout = 60000
                    instanceFollowRedirects = true
                    setRequestProperty("User-Agent", "Zevorix-OfflineVoice/1.0")
                }
                try {
                    connection.connect()
                    if (connection.responseCode !in 200..299) throw IOException("Download failed: HTTP ${connection.responseCode}")
                    val total = connection.contentLengthLong
                    // archive + extracted copy: compressed ONNX files barely shrink, so ~2.5x is needed.
                    val needed = if (total > 0L) total * 5 / 2 else 800L * 1024 * 1024
                    if (base.usableSpace < needed) throw IOException("Not enough free storage for this model")
                    connection.inputStream.use { input ->
                        FileOutputStream(archive).use { output ->
                            val buffer = ByteArray(64 * 1024)
                            var count: Int
                            var downloaded = 0L
                            var last = -1
                            while (input.read(buffer).also { count = it } >= 0) {
                                ensureActive()
                                if (count == 0) continue
                                output.write(buffer, 0, count)
                                downloaded += count
                                if (total > 0L) {
                                    val p = ((downloaded * 100L) / total).toInt().coerceIn(0, 99)
                                    if (p != last) { last = p; onProgress(p) }
                                }
                            }
                            output.fd.sync()
                        }
                    }
                } finally { connection.disconnect() }

                if (archive.length() < 1024L) throw IOException("Downloaded archive is empty or incomplete")
                if (!temp.mkdirs()) throw IOException("Cannot create extraction directory")

                val rootPath = temp.canonicalPath + File.separator
                val copyBuffer = ByteArray(64 * 1024)
                TarArchiveInputStream(BZip2CompressorInputStream(BufferedInputStream(FileInputStream(archive), 64 * 1024))).use { tar ->
                    while (true) {
                        ensureActive()
                        val entry = tar.nextTarEntry ?: break
                        if (entry.isSymbolicLink || entry.isLink) continue
                        val out = File(temp, entry.name)
                        if (!out.canonicalPath.startsWith(rootPath)) throw IOException("Unsafe archive path")
                        if (entry.isDirectory) {
                            if (!out.exists() && !out.mkdirs()) throw IOException("Cannot create extracted directory")
                        } else if (entry.isFile) {
                            out.parentFile?.mkdirs()
                            FileOutputStream(out).use { fos ->
                                var n: Int
                                while (tar.read(copyBuffer).also { n = it } >= 0) {
                                    ensureActive()
                                    if (n > 0) fos.write(copyBuffer, 0, n)
                                }
                            }
                        }
                    }
                }

                val extractedRoot = File(temp, m.archiveRoot)
                if (!extractedRoot.isDirectory) throw IOException("Model archive layout changed: ${m.archiveRoot} not found")
                val missing = m.requiredFiles.filter { !present(extractedRoot, it) }
                if (missing.isNotEmpty()) throw IOException("Model files missing: ${missing.joinToString()}")

                val destinationParent = File(base, m.id)
                destinationParent.deleteRecursively()
                if (!destinationParent.mkdirs()) throw IOException("Cannot create final model directory")
                val destination = File(destinationParent, m.archiveRoot)
                if (!extractedRoot.renameTo(destination)) {
                    extractedRoot.copyRecursively(destination, overwrite = true)
                }
                if (!isInstalled(context, id)) {
                    destinationParent.deleteRecursively()
                    throw IOException("Model verification failed after extraction")
                }
                onProgress(100)
            } finally {
                temp.deleteRecursively()
                archive.delete()
            }
        }
    }
}
''')

# ---------------------------------------------------------------------------------------
# 4) sherpa-onnx TTS engine: Piper (Arabic) + Kokoro (English / Chinese).
# ---------------------------------------------------------------------------------------
write("app/src/main/java/com/zevorix/assistant/speech/OfflineSherpaTtsManager.kt", r'''package com.zevorix.assistant.speech

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Handler
import android.os.Looper
import com.k2fsa.sherpa.onnx.OfflineTts
import com.k2fsa.sherpa.onnx.OfflineTtsConfig
import com.k2fsa.sherpa.onnx.OfflineTtsKokoroModelConfig
import com.k2fsa.sherpa.onnx.OfflineTtsModelConfig
import com.k2fsa.sherpa.onnx.OfflineTtsVitsModelConfig
import java.io.File
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicInteger

object OfflineSherpaTtsManager {
    private const val IDLE_RELEASE_MS = 120_000L
    private const val MAX_CHARS = 4000
    private const val MAX_CHUNK = 280

    // One worker: model loading, generation and release are serialized, so a native engine is never
    // released while it is generating.
    private val executor = Executors.newSingleThreadExecutor { r ->
        Thread(r, "Zevorix-Offline-TTS").apply { isDaemon = true }
    }
    private val main = Handler(Looper.getMainLooper())
    private val engineLock = Any()          // never taken on the main thread
    private val generation = AtomicInteger(0)
    @Volatile private var track: AudioTrack? = null
    @Volatile private var lastUsed = 0L
    private var loadedId: String? = null
    private var engine: OfflineTts? = null

    private val idleRelease = Runnable {
        executor.execute {
            if (System.currentTimeMillis() - lastUsed >= IDLE_RELEASE_MS - 500L) releaseEngine(null)
        }
    }

    private val urlRegex = Regex("https?://\\S+")
    private val symbolRegex = Regex("[*_`#>~|\\p{So}\\p{Sk}]+")
    private val spacesRegex = Regex("[ \\t]+")

    private fun clean(text: String): String =
        text.replace(urlRegex, " ").replace(symbolRegex, " ").replace(spacesRegex, " ").trim()

    /** Splits into sentence-sized pieces so the first audio starts quickly and stop() reacts fast. */
    private fun chunks(text: String): List<String> {
        val out = ArrayList<String>()
        val sb = StringBuilder()
        fun flush() {
            val s = sb.toString().trim()
            if (s.isNotEmpty()) out.add(s)
            sb.setLength(0)
        }
        for (i in text.indices) {
            val ch = text[i]
            sb.append(ch)
            val next = if (i + 1 < text.length) text[i + 1] else ' '
            val sentenceEnd = (ch == '.' && next.isWhitespace()) || ch == '!' || ch == '?' ||
                ch == '؟' || ch == '。' || ch == '！' || ch == '？' || ch == '\n'
            val softBreak = sb.length >= MAX_CHUNK && (ch == ',' || ch == '،' || ch.isWhitespace())
            if (sentenceEnd || softBreak) flush()
        }
        flush()
        return out
    }

    private fun selectedModel(context: Context, locale: Locale): String? {
        if (!OfflineVoicePrefs.isEnabled(context)) return null
        return when (locale.language.lowercase(Locale.ROOT)) {
            "ar" -> "piper_ar_kareem"
            "en", "zh" -> "kokoro_multi"
            else -> null
        }?.takeIf { OfflineVoiceModelManager.isInstalled(context, it) }
    }

    fun canSpeak(context: Context, locale: Locale): Boolean = selectedModel(context, locale) != null

    fun speak(
        context: Context,
        text: String,
        locale: Locale,
        onStarted: () -> Unit,
        onFinished: () -> Unit,
        onError: () -> Unit
    ): Boolean {
        val safeText = clean(text).take(MAX_CHARS)
        if (safeText.isBlank()) return false
        val app = context.applicationContext
        val id = selectedModel(app, locale) ?: return false
        val token = generation.incrementAndGet()
        main.removeCallbacks(idleRelease)

        executor.execute {
            var player: AudioTrack? = null
            var started = false
            var framesWritten = 0L
            try {
                if (token != generation.get()) return@execute
                val tts = getEngine(app, id)
                var pcm = ShortArray(0)
                for (piece in chunks(safeText)) {
                    if (token != generation.get()) break
                    val audio = tts.generate(piece, sid = 0, speed = 1.0f)
                    val samples = audio.samples
                    if (samples.isEmpty() || audio.sampleRate <= 0) continue
                    val p = player ?: createTrack(audio.sampleRate).also { player = it; track = it }
                    if (!started) {
                        if (token != generation.get()) break
                        p.play()
                        started = true
                        main.post { if (token == generation.get()) onStarted() }
                    }
                    if (pcm.size < samples.size) pcm = ShortArray(samples.size)
                    for (k in samples.indices) pcm[k] = (samples[k].coerceIn(-1f, 1f) * 32767f).toInt().toShort()
                    var off = 0
                    while (off < samples.size && token == generation.get()) {
                        val n = p.write(pcm, off, samples.size - off, AudioTrack.WRITE_BLOCKING)
                        if (n <= 0) throw IllegalStateException("AudioTrack write failed: $n")
                        off += n
                    }
                    framesWritten += off
                }
                if (token == generation.get()) {
                    val p = player ?: throw IllegalStateException("Empty TTS output")
                    // let the buffered tail finish playing before reporting "finished"
                    val deadline = System.currentTimeMillis() + 2000L
                    while (token == generation.get() && p.playbackHeadPosition.toLong() < framesWritten &&
                        System.currentTimeMillis() < deadline) {
                        Thread.sleep(15)
                    }
                    if (token == generation.get()) {
                        try { p.stop() } catch (_: Exception) { }
                        main.post { if (token == generation.get()) onFinished() }
                    }
                }
            } catch (_: Throwable) {   // includes OutOfMemoryError / UnsatisfiedLinkError from native code
                if (token == generation.get()) main.post { if (token == generation.get()) onError() }
            } finally {
                releasePlayer(player)
                if (track === player) track = null
                lastUsed = System.currentTimeMillis()
                main.post { main.removeCallbacks(idleRelease); main.postDelayed(idleRelease, IDLE_RELEASE_MS) }
            }
        }
        return true
    }

    fun stop() {
        generation.incrementAndGet()
        val current = track
        track = null
        releasePlayer(current)
    }

    /** Frees a loaded engine (used when its model files are deleted). Safe to call from any thread. */
    fun release(id: String) {
        executor.execute { releaseEngine(id) }
    }

    private fun releasePlayer(p: AudioTrack?) {
        if (p == null) return
        try { p.pause(); p.flush(); p.stop() } catch (_: Exception) { }
        try { p.release() } catch (_: Exception) { }
    }

    private fun createTrack(rate: Int): AudioTrack {
        val min = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        if (min <= 0) throw IllegalStateException("Unsupported audio format")
        return AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setSampleRate(rate)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .build()
            )
            .setBufferSizeInBytes(maxOf(min * 2, 8192))
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()
    }

    private fun releaseEngine(onlyId: String?) {
        synchronized(engineLock) {
            if (onlyId != null && loadedId != onlyId) return
            try { engine?.release() } catch (_: Throwable) { }
            engine = null
            loadedId = null
        }
    }

    private fun getEngine(context: Context, id: String): OfflineTts = synchronized(engineLock) {
        val current = engine
        if (current != null && loadedId == id) return@synchronized current
        try { current?.release() } catch (_: Throwable) { }
        engine = null
        loadedId = null

        val dir = OfflineVoiceModelManager.modelDirectory(context, id)
        fun path(name: String) = File(dir, name).absolutePath

        val config = if (id == "piper_ar_kareem") {
            OfflineTtsConfig(
                model = OfflineTtsModelConfig(
                    vits = OfflineTtsVitsModelConfig(
                        model = path("ar_JO-kareem-medium.onnx"),
                        tokens = path("tokens.txt"),
                        dataDir = path("espeak-ng-data")
                    ),
                    numThreads = 2,
                    provider = "cpu"
                )
            )
        } else {
            val fsts = listOf("date-zh.fst", "number-zh.fst", "phone-zh.fst")
                .filter { File(dir, it).isFile }
                .joinToString(",") { path(it) }
            OfflineTtsConfig(
                model = OfflineTtsModelConfig(
                    kokoro = OfflineTtsKokoroModelConfig(
                        model = path("model.onnx"),
                        voices = path("voices.bin"),
                        tokens = path("tokens.txt"),
                        dataDir = path("espeak-ng-data"),
                        dictDir = if (File(dir, "dict").isDirectory) path("dict") else "",
                        lexicon = path("lexicon-us-en.txt") + "," + path("lexicon-zh.txt")
                    ),
                    numThreads = 2,
                    provider = "cpu"
                ),
                ruleFsts = fsts
            )
        }
        val created = OfflineTts(config = config)
        engine = created
        loadedId = id
        created
    }
}
''')

# ---------------------------------------------------------------------------------------
# 5) Whisper multilingual offline STT: AudioRecord -> PCM -> OfflineRecognizer.
# ---------------------------------------------------------------------------------------
write("app/src/main/java/com/zevorix/assistant/speech/OfflineSherpaSttManager.kt", r'''package com.zevorix.assistant.speech

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import android.speech.SpeechRecognizer
import androidx.core.content.ContextCompat
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import com.k2fsa.sherpa.onnx.OfflineWhisperModelConfig
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.util.Locale
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.sqrt

class OfflineSherpaSttManager(context: Context) {
    // Flags are per session: starting a new session can never "un-stop" the previous capture thread.
    private class Session {
        val stop = AtomicBoolean(false)
        val cancelled = AtomicBoolean(false)
    }

    private val appContext = context.applicationContext
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var session: Session? = null

    fun isModelInstalled(): Boolean = OfflineVoiceModelManager.isInstalled(appContext, MODEL_ID)

    fun start(languageTag: String, listener: SpeechRecognizerManager.Listener) {
        if (!isModelInstalled()) throw IllegalStateException("Whisper model is not installed")
        session?.let { it.cancelled.set(true); it.stop.set(true) }
        val s = Session()
        session = s
        Thread({ captureAndDecode(s, languageTag, listener) }, "Zevorix-Offline-STT").apply { isDaemon = true; start() }
    }

    /** Stop recording and decode what was captured. */
    fun stop() { session?.stop?.set(true) }

    /** Abort: nothing is decoded and no callbacks are delivered. */
    fun cancel() { session?.let { it.cancelled.set(true); it.stop.set(true) } }

    private fun captureAndDecode(s: Session, languageTag: String, listener: SpeechRecognizerManager.Listener) {
        var recorder: AudioRecord? = null
        val bytes = ByteArrayOutputStream()
        try {
            if (ContextCompat.checkSelfPermission(appContext, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                throw SecurityException("Microphone permission is missing")
            }
            val rate = 16000
            val minBuffer = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            if (minBuffer <= 0) throw IOException("AudioRecord buffer configuration failed")
            val rec = AudioRecord(
                MediaRecorder.AudioSource.VOICE_RECOGNITION,
                rate,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                maxOf(minBuffer * 2, rate * 2)
            )
            recorder = rec
            if (rec.state != AudioRecord.STATE_INITIALIZED) throw IOException("AudioRecord initialization failed")
            rec.startRecording()
            main.post { if (!s.cancelled.get()) listener.onReady() }

            val buffer = ShortArray(1600) // 100 ms at 16 kHz
            var speechSeen = false
            var silenceMs = 0L
            var elapsedMs = 0L
            var emptyReads = 0
            var noise = 0.0
            var threshold = 0.012
            while (!s.stop.get() && elapsedMs < 30000L) {
                val count = rec.read(buffer, 0, buffer.size)
                if (count < 0) throw IOException("AudioRecord read error: $count")
                if (count == 0) {
                    if (++emptyReads > 50) throw IOException("AudioRecord returned no data")
                    continue
                }
                emptyReads = 0
                var energy = 0.0
                for (i in 0 until count) energy += buffer[i].toDouble() * buffer[i].toDouble()
                val rms = sqrt(energy / count) / 32768.0
                val segmentMs = count * 1000L / rate
                elapsedMs += segmentMs
                // first 300 ms = room noise estimate, so a noisy room does not count as speech
                if (elapsedMs <= 300L) {
                    noise = maxOf(noise, rms)
                    threshold = (noise * 2.5).coerceIn(0.012, 0.05)
                } else if (rms > threshold) { speechSeen = true; silenceMs = 0L }
                else if (speechSeen) silenceMs += segmentMs
                for (i in 0 until count) {
                    val v = buffer[i].toInt()
                    bytes.write(v and 0xff)
                    bytes.write((v shr 8) and 0xff)
                }
                if (speechSeen && silenceMs >= 1500L) break
                if (!speechSeen && elapsedMs >= 8000L) break
            }
            try { rec.stop() } catch (_: Exception) { }
            if (s.cancelled.get()) return
            main.post { if (!s.cancelled.get()) listener.onEnd() }
            if (!speechSeen || bytes.size() < 3200) {
                main.post { if (!s.cancelled.get()) listener.onError(SpeechRecognizer.ERROR_NO_MATCH) }
                return
            }
            val raw = bytes.toByteArray()
            val samples = FloatArray(raw.size / 2) { i ->
                val value = ((raw[i * 2].toInt() and 0xff) or (raw[i * 2 + 1].toInt() shl 8)).toShort()
                value / 32768.0f
            }
            val language = languageTag.substringBefore('-').substringBefore('_').lowercase(Locale.ROOT)
                .let { if (it.isBlank()) "ar" else it }
            val result = decode(appContext, language, samples)
            main.post {
                if (!s.cancelled.get()) {
                    if (result.isBlank()) listener.onError(SpeechRecognizer.ERROR_NO_MATCH) else listener.onResult(result)
                }
            }
        } catch (_: SecurityException) {
            main.post { if (!s.cancelled.get()) listener.onError(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) }
        } catch (_: Throwable) {   // includes OutOfMemoryError / UnsatisfiedLinkError from native code
            main.post { if (!s.cancelled.get()) listener.onError(SpeechRecognizer.ERROR_AUDIO) }
        } finally {
            try { recorder?.release() } catch (_: Exception) { }
            if (session === s) session = null
        }
    }

    companion object {
        const val MODEL_ID = "whisper_tiny_multi"
        private const val IDLE_MS = 120_000L

        private val decodeLock = Any()
        private var cached: OfflineRecognizer? = null
        private var cachedLanguage: String? = null
        @Volatile private var lastUsed = 0L
        private val idleHandler = Handler(Looper.getMainLooper())
        private val idleRunnable = Runnable {
            Thread({
                if (System.currentTimeMillis() - lastUsed >= IDLE_MS - 500L) release()
            }, "Zevorix-Offline-STT-idle").apply { isDaemon = true; start() }
        }

        /** Frees the cached Whisper model (idle timeout, or when its files are deleted). */
        fun release() {
            synchronized(decodeLock) {
                try { cached?.release() } catch (_: Throwable) { }
                cached = null
                cachedLanguage = null
            }
        }

        private fun buildConfig(context: Context, language: String): OfflineRecognizerConfig {
            val dir = OfflineVoiceModelManager.modelDirectory(context, MODEL_ID)
            val modelConfig = OfflineModelConfig(
                whisper = OfflineWhisperModelConfig(
                    encoder = File(dir, "tiny-encoder.int8.onnx").absolutePath,
                    decoder = File(dir, "tiny-decoder.int8.onnx").absolutePath,
                    language = language,
                    task = "transcribe"
                ),
                tokens = File(dir, "tiny-tokens.txt").absolutePath,
                numThreads = 2,
                provider = "cpu"
            )
            return OfflineRecognizerConfig(modelConfig = modelConfig)
        }

        // The recognizer is cached between utterances (loading Whisper per phrase costs seconds)
        // and released after IDLE_MS. Language is part of its config, so a change reloads it.
        private fun decode(context: Context, language: String, samples: FloatArray): String {
            val text = synchronized(decodeLock) {
                val existing = cached
                val recognizer: OfflineRecognizer = if (existing != null && cachedLanguage == language) {
                    existing
                } else {
                    try { existing?.release() } catch (_: Throwable) { }
                    cached = null
                    cachedLanguage = null
                    val created = OfflineRecognizer(config = buildConfig(context, language))
                    cached = created
                    cachedLanguage = language
                    created
                }
                lastUsed = System.currentTimeMillis()
                val stream = recognizer.createStream()
                try {
                    stream.acceptWaveform(samples, sampleRate = 16000)
                    recognizer.decode(stream)
                    recognizer.getResult(stream).text.trim()
                } finally {
                    stream.release()
                }
            }
            idleHandler.removeCallbacks(idleRunnable)
            idleHandler.postDelayed(idleRunnable, IDLE_MS)
            return text
        }
    }
}
''')

# ---------------------------------------------------------------------------------------
# 6) Wire offline STT into SpeechRecognizerManager (opt-in, only when the network is unavailable).
#    Anchors are regex-based and fail loudly: a silent partial wiring would leave STT un-stoppable.
# ---------------------------------------------------------------------------------------
manager_rel = "app/src/main/java/com/zevorix/assistant/speech/SpeechRecognizerManager.kt"
manager = read(manager_rel)

manager = insert_after_header(
    manager, r"^[ \t]*private var recognizer: SpeechRecognizer\? = null[ \t]*\n",
    "    private val sherpaOffline = OfflineSherpaSttManager(appContext)\n"
    "    @Volatile private var sherpaActive = false\n",
    "SpeechRecognizerManager: recognizer field", "private val sherpaOffline")

if "sherpaOffline.start(languageTag" not in manager:
    m = re.search(r"^([ \t]*)val created = try \{\s*\n\s*OfflineSpeech\.createRecognizer\(appContext, offline\)",
                  manager, flags=re.M)
    if not m:
        raise RuntimeError("SpeechRecognizerManager: begin() anchor (val created = try { OfflineSpeech.createRecognizer(...)) "
                           "not found. Run this patch after speech_patch.py / clean_live_patch.py.")
    insert = '''        // If the user enabled automatic offline mode and Whisper was downloaded, use Sherpa directly.
        if (offline && OfflineVoicePrefs.isEnabled(appContext) && sherpaOffline.isModelInstalled()) {
            try {
                requestFocus()
                sherpaActive = true
                sherpaOffline.start(languageTag, object : Listener {
                    override fun onReady() { listener?.onReady() }
                    override fun onPartial(text: String) { listener?.onPartial(text) }
                    override fun onResult(text: String) { sherpaActive = false; abandonFocus(); listener?.onResult(text) }
                    override fun onError(code: Int) { sherpaActive = false; abandonFocus(); listener?.onError(code) }
                    override fun onEnd() { listener?.onEnd() }
                })
                return
            } catch (_: Exception) {
                sherpaActive = false
                abandonFocus()
                // Continue with Android's on-device SpeechRecognizer as a secondary fallback.
            }
        }
'''
    manager = manager[:m.start()] + insert + manager[m.start():]

# stop / cancel / release: insert a guard at the top of each function body (robust to body changes).
manager = insert_after_header(
    manager, r"^[ \t]*fun stop\(\)\s*\{[ \t]*\n",
    "        if (sherpaActive) { sherpaOffline.stop(); return }\n",
    "SpeechRecognizerManager: fun stop()", "sherpaOffline.stop()")
manager = insert_after_header(
    manager, r"^[ \t]*fun cancel\(\)\s*\{[ \t]*\n",
    "        if (sherpaActive) { sherpaOffline.cancel(); sherpaActive = false }\n",
    "SpeechRecognizerManager: fun cancel()", "sherpaOffline.cancel()")
manager = insert_after_header(
    manager, r"^[ \t]*private fun releaseRecognizer\(\)\s*\{[ \t]*\n",
    "        if (sherpaActive) { sherpaOffline.cancel(); sherpaActive = false }\n",
    "SpeechRecognizerManager: releaseRecognizer()", "private fun releaseRecognizer() {\n        if (sherpaActive)")
(ROOT / manager_rel).write_text(manager, encoding="utf-8")

# ---------------------------------------------------------------------------------------
# 7) Wire offline TTS into TextToSpeechManager (Gemini / Android TTS stay as fallbacks).
# ---------------------------------------------------------------------------------------
tts_rel = "app/src/main/java/com/zevorix/assistant/speech/TextToSpeechManager.kt"
tts = read(tts_rel)
if "OfflineSherpaTtsManager.speak(" not in tts:
    m = re.search(r"^([ \t]*)private fun speakSystem\(text: String, locale: Locale\): Boolean \{[ \t]*\n", tts, flags=re.M)
    if not m:
        raise RuntimeError("TextToSpeechManager: 'private fun speakSystem(text: String, locale: Locale): Boolean {' not found")
    new_fn = '''    private fun speakSystem(text: String, locale: Locale): Boolean {
        // Offline TTS is used only after the user enables it and the network is unavailable.
        if (OfflineVoicePrefs.isEnabled(appContext) && !OfflineSpeech.isOnline(appContext) &&
            OfflineSherpaTtsManager.canSpeak(appContext, locale)
        ) {
            val accepted = OfflineSherpaTtsManager.speak(
                context = appContext,
                text = text,
                locale = locale,
                onStarted = { onSpeakingChanged?.invoke(true) },
                onFinished = { onSpeakingChanged?.invoke(false) },
                onError = {
                    val continued = speakSystemNative(text, locale)
                    if (!continued) onSpeakingChanged?.invoke(false)
                }
            )
            if (accepted) return true
        }
        return speakSystemNative(text, locale)
    }

    private fun speakSystemNative(text: String, locale: Locale): Boolean {
'''
    tts = tts[:m.start()] + new_fn + tts[m.end():]
tts = insert_after_header(tts, r"^[ \t]*fun stop\(\)\s*\{[ \t]*\n",
                          "        OfflineSherpaTtsManager.stop()\n",
                          "TextToSpeechManager: fun stop()", "OfflineSherpaTtsManager.stop()")
if re.search(r"^[ \t]*fun shutdown\(\)\s*\{[ \t]*\n", tts, flags=re.M):
    if "fun shutdown() {\n        OfflineSherpaTtsManager.stop()" not in tts:
        tts = insert_after_header(tts, r"^[ \t]*fun shutdown\(\)\s*\{[ \t]*\n",
                                  "        OfflineSherpaTtsManager.stop()\n",
                                  "TextToSpeechManager: fun shutdown()", "fun shutdown() {\n        OfflineSherpaTtsManager.stop()")
else:
    print("[offline_voice_patch] WARNING: TextToSpeechManager.shutdown() not found; offline TTS is stopped via stop() only.")
(ROOT / tts_rel).write_text(tts, encoding="utf-8")

# ---------------------------------------------------------------------------------------
# 8) UI section in the existing Voice settings sheet: opt-in + model download / cancel / delete.
# ---------------------------------------------------------------------------------------
write("app/src/main/java/com/zevorix/assistant/ui/components/OfflineVoiceModelsSection.kt", r'''package com.zevorix.assistant.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.zevorix.assistant.speech.OfflineVoiceModelManager
import com.zevorix.assistant.speech.OfflineVoicePrefs
import com.zevorix.assistant.viewmodel.AppLanguage

@Composable
fun OfflineVoiceModelsSection(language: AppLanguage) {
    val context = LocalContext.current
    val enabled by OfflineVoicePrefs.enabled.collectAsState()
    val statuses by OfflineVoiceModelManager.status.collectAsState()
    val refresh = remember { mutableStateMapOf<String, Int>() }

    LaunchedEffect(Unit) { OfflineVoicePrefs.init(context) }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
        Text(language.tr("الصوت المحلي دون إنترنت", "Offline voice models"), style = MaterialTheme.typography.titleMedium)
        Text(
            language.tr(
                "فعّل التبديل لاستخدام النماذج المحلية تلقائياً عند انقطاع الإنترنت. نزّل النماذج التي تحتاجها فقط (ملفات كبيرة، يفضّل Wi‑Fi)؛ ملفاتها لا تدخل في حجم APK.",
                "Enable automatic local voice fallback when the internet is unavailable. Download only the models you need (large files, Wi‑Fi recommended); model files are not bundled in the APK."
            ),
            style = MaterialTheme.typography.bodySmall
        )
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
            Text(language.tr("التبديل التلقائي دون إنترنت", "Automatic offline fallback"), modifier = Modifier.weight(1f))
            Switch(checked = enabled, onCheckedChange = { OfflineVoicePrefs.setEnabled(context, it) })
        }
        OfflineVoiceModelManager.models.forEach { model ->
            val st = statuses[model.id] ?: OfflineVoiceModelManager.Status()
            val installed = remember(model.id, st.downloading, refresh[model.id]) {
                OfflineVoiceModelManager.isInstalled(context, model.id)
            }
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(model.title, style = MaterialTheme.typography.titleSmall)
                    val description = when (model.id) {
                        "piper_ar_kareem" -> language.tr("تحويل النص إلى كلام باللغة العربية.", "Arabic text-to-speech.")
                        "kokoro_multi" -> language.tr("تحويل النص إلى كلام بالإنجليزية والصينية فقط؛ لا يدعم العربية.", "English and Chinese TTS only; Arabic is not supported by this Kokoro pack.")
                        else -> language.tr("التعرف على الكلام وتحويله إلى نص، ويدعم العربية ضمن اللغات المتعددة (دقة النموذج الصغير محدودة).", "Speech-to-text with multilingual support including Arabic (the tiny model has limited accuracy).")
                    }
                    Text(description, style = MaterialTheme.typography.bodySmall)
                    if (st.downloading) {
                        LinearProgressIndicator(progress = st.progress.coerceIn(0, 100) / 100f, modifier = Modifier.fillMaxWidth())
                        Text("${st.progress}%", style = MaterialTheme.typography.labelSmall)
                    }
                    st.error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        if (installed) {
                            Text(language.tr("مثبّت", "Installed"), color = MaterialTheme.colorScheme.primary, modifier = Modifier.weight(1f))
                            OutlinedButton(onClick = {
                                OfflineVoiceModelManager.delete(context, model.id)
                                refresh[model.id] = (refresh[model.id] ?: 0) + 1
                            }) { Text(language.tr("حذف", "Delete")) }
                        } else if (st.downloading) {
                            Text(language.tr("جارٍ التنزيل…", "Downloading…"), modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                            OutlinedButton(onClick = { OfflineVoiceModelManager.cancelDownload(model.id) }) {
                                Text(language.tr("إلغاء", "Cancel"))
                            }
                        } else {
                            Text(language.tr("غير مثبّت", "Not installed"), modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                            Button(onClick = { OfflineVoiceModelManager.startDownload(context, model.id) }) {
                                Text(language.tr("تنزيل", "Download"))
                            }
                        }
                    }
                }
            }
        }
    }
}
''')

# VoiceSettingsSheet lives in the same package (ui.components) -> no import needed.
sheet_rel = "app/src/main/java/com/zevorix/assistant/ui/components/VoiceSettingsSheet.kt"
sheet = read(sheet_rel)
if "OfflineVoiceModelsSection(language)" not in sheet:
    m = re.search(
        r'^([ \t]*)Text\(\s*text\s*=\s*language\.tr\("الصوت",\s*"Voice"\),\s*style\s*=\s*MaterialTheme\.typography\.titleLarge\s*\)[ \t]*\n',
        sheet, flags=re.M)
    if not m:
        raise RuntimeError('VoiceSettingsSheet: title Text(language.tr("الصوت", "Voice")) anchor not found')
    sheet = sheet[:m.end()] + m.group(1) + "OfflineVoiceModelsSection(language)\n" + sheet[m.end():]
(ROOT / sheet_rel).write_text(sheet, encoding="utf-8")

# ---------------------------------------------------------------------------------------
# 9) Sanity checks before reporting success.
# ---------------------------------------------------------------------------------------
for rel in (
    "app/src/main/java/com/zevorix/assistant/speech/OfflineVoicePrefs.kt",
    "app/src/main/java/com/zevorix/assistant/speech/OfflineVoiceModelManager.kt",
    "app/src/main/java/com/zevorix/assistant/speech/OfflineSherpaTtsManager.kt",
    "app/src/main/java/com/zevorix/assistant/speech/OfflineSherpaSttManager.kt",
    "app/src/main/java/com/zevorix/assistant/ui/components/OfflineVoiceModelsSection.kt",
):
    if not (ROOT / rel).is_file():
        raise RuntimeError(f"Patch output missing: {rel}")
for needle in ("OfflineSherpaSttManager(appContext)", "sherpaOffline.start(languageTag", "sherpaOffline.stop()", "sherpaOffline.cancel()"):
    if needle not in read(manager_rel):
        raise RuntimeError(f"STT integration check failed: {needle}")
for needle in ("OfflineSherpaTtsManager.speak(", "OfflineSherpaTtsManager.stop()", "speakSystemNative"):
    if needle not in read(tts_rel):
        raise RuntimeError(f"TTS integration check failed: {needle}")
if "OfflineVoiceModelsSection(language)" not in read(sheet_rel):
    raise RuntimeError("Voice settings integration check failed")
if SHERPA_DEP not in read("app/build.gradle.kts") or "jitpack.io" not in read("settings.gradle.kts"):
    raise RuntimeError("Gradle integration check failed")

print("[offline_voice_patch] Applied successfully.")
print(f"[offline_voice_patch] Added: Piper Arabic TTS, Kokoro English/Chinese TTS, Whisper multilingual STT via {SHERPA_DEP}.")
print("[offline_voice_patch] Models are optional downloads in app-private storage; no model weights are bundled in the APK.")
print("[offline_voice_patch] Enable 'Automatic offline fallback' in Settings > Voice > Offline voice models.")
