#!/usr/bin/env python3
"""
Zevorix Video Studio Patch (video_studio_patch.py)  -  v4 (CapCut-style editor + Merge + Translate/Dub)

Injects an AI-powered Video Studio (Media3 Transformer + ExoPlayer + AI Video Generation)
into Zevorix AI (com.zevorix.assistant).

Editor tools (bottom toolbar):  Trim | Speed | Text | Audio | Canvas/Flip | Translate/Dub
Merge:                          dialog (top bar / empty state / toolbar) -> Media3 sequence -> loaded back into the editor
Translate/Dub:                  server endpoint  <base>/api/translate-video  (result pushed via FCM / VideoReadyBus)
Export:                         Media3 Transformer -> Movies/ZevorixStudio, then quick Share.
AI generate / AI edit:          BuildConfig.VIDEO_SERVER_URL (fallback voiceassistantfinal-1.onrender.com).
"""

import os
import re
import sys

PKG_DIR = "app/src/main/java/com/zevorix/assistant"
UI_SCREENS_DIR = os.path.join(PKG_DIR, "ui", "screens")
MANIFEST_PATH = "app/src/main/AndroidManifest.xml"
GRADLE_PATH = "app/build.gradle.kts"
MAIN_SCREEN_PATH = os.path.join(PKG_DIR, "ui", "MainScreen.kt")


# ──────────────────────────────────────────────────────────────────────────────
# 1) Gradle: Media3 dependencies (only the light modules, no FFmpeg)
# ──────────────────────────────────────────────────────────────────────────────
def inject_gradle_dependencies():
    if not os.path.exists(GRADLE_PATH):
        sys.exit(f"❌ {GRADLE_PATH} not found")
    with open(GRADLE_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    if "media3-transformer" in content:
        print("✅ Media3 dependencies already present in build.gradle.kts")
        return

    media3_deps = """    // Zevorix Video Studio (Media3)
    val media3Version = "1.4.1"
    implementation("androidx.media3:media3-exoplayer:$media3Version")
    implementation("androidx.media3:media3-ui:$media3Version")
    implementation("androidx.media3:media3-transformer:$media3Version")
    implementation("androidx.media3:media3-effect:$media3Version")
    implementation("androidx.media3:media3-common:$media3Version")
"""
    content, count = re.subn(
        r"^dependencies\s*\{\s*\n",
        lambda m: m.group(0) + media3_deps,
        content,
        count=1,
        flags=re.M,
    )
    if count == 0:
        sys.exit("❌ dependencies block not found in app/build.gradle.kts")

    with open(GRADLE_PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print("✅ Injected Media3 dependencies into app/build.gradle.kts")


# ──────────────────────────────────────────────────────────────────────────────
# 2) Kotlin sources: VideoStudioActivity.kt + VideoStudioScreen.kt
# ──────────────────────────────────────────────────────────────────────────────
ACTIVITY_CODE = r"""package com.zevorix.assistant

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.darkColorScheme
import com.zevorix.assistant.ui.screens.VideoStudioScreen

class VideoStudioActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = darkColorScheme()) {
                Surface {
                    VideoStudioScreen(onBack = { finish() })
                }
            }
        }
    }
}
"""

SCREEN_CODE = r"""@file:kotlin.OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.zevorix.assistant.ui.screens

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.text.SpannableString
import android.text.Spanned
import android.text.style.AbsoluteSizeSpan
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.graphics.Typeface
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.OptIn
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.Effect
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.ChannelMixingAudioProcessor
import androidx.media3.common.audio.ChannelMixingMatrix
import androidx.media3.common.audio.SonicAudioProcessor
import androidx.media3.common.util.UnstableApi
import androidx.media3.effect.OverlayEffect
import androidx.media3.effect.OverlaySettings
import androidx.media3.effect.Presentation
import androidx.media3.effect.ScaleAndRotateTransformation
import androidx.media3.effect.SpeedChangeEffect
import androidx.media3.effect.TextOverlay
import androidx.media3.effect.TextureOverlay
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.transformer.Composition
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.EditedMediaItemSequence
import androidx.media3.transformer.Effects
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.Transformer
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import com.google.common.collect.ImmutableList
import com.zevorix.assistant.BuildConfig
import com.zevorix.assistant.data.CreditsManager
import com.zevorix.assistant.data.LicenseManager
import com.zevorix.assistant.service.VideoReadyBus
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit

// ─────────────────────────────────────────────────────────────────────────────
// Editor model
// ─────────────────────────────────────────────────────────────────────────────
private enum class StudioTool { TRIM, SPEED, TEXT, AUDIO, CANVAS, TRANSLATE }

private enum class TextPos { TOP, MIDDLE, BOTTOM }

private class TextColorOption(val label: String, val argb: Int)

private val TEXT_COLORS = listOf(
    TextColorOption("أبيض", 0xFFFFFFFF.toInt()),
    TextColorOption("أصفر", 0xFFFFEB3B.toInt()),
    TextColorOption("سماوي", 0xFF00E5FF.toInt()),
    TextColorOption("أحمر", 0xFFFF1744.toInt())
)

private val SPEED_OPTIONS = listOf(0.5f, 1.0f, 1.5f, 2.0f)

// ── Merge model ──
private class MergeClip(val uri: Uri, val name: String, val durationMs: Long)

private val MERGE_SIZES = listOf("16:9", "9:16", "1:1")

// ── Translate / Dub model ──
private class LangOption(val code: String, val label: String)

private val TARGET_LANGS = listOf(
    LangOption("ar", "العربية"),
    LangOption("en", "English"),
    LangOption("fr", "Français"),
    LangOption("es", "Español"),
    LangOption("de", "Deutsch"),
    LangOption("tr", "Türkçe"),
    LangOption("ru", "Русский"),
    LangOption("pt", "Português"),
    LangOption("it", "Italiano"),
    LangOption("hi", "हिन्दी"),
    LangOption("ur", "اردو"),
    LangOption("id", "Indonesia"),
    LangOption("zh", "中文"),
    LangOption("ja", "日本語"),
    LangOption("ko", "한국어")
)

private class ExportOptions(
    val sourceUri: Uri,
    val startMs: Long,
    val endMs: Long,
    val speed: Float,
    val text: String,
    val textColor: Int,
    val textPos: TextPos,
    val removeOriginalAudio: Boolean,
    val extraAudioUri: Uri?,
    val extraAudioVolume: Float,
    val flipHorizontal: Boolean,
    val aspect: String,
    val cropToFill: Boolean
)

private fun aspectValue(aspect: String): Float? = when (aspect) {
    "9:16" -> 9f / 16f
    "16:9" -> 16f / 9f
    else -> null
}

private fun formatMs(ms: Long): String {
    val safe = if (ms < 0L) 0L else ms
    val totalSec = safe / 1000
    val tenths = (safe % 1000) / 100
    return (totalSec / 60).toString() + ":" + (totalSec % 60).toString().padStart(2, '0') + "." + tenths
}

private fun displayName(context: Context, uri: Uri): String {
    return try {
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        } ?: "audio"
    } catch (e: Exception) {
        "audio"
    }
}

private fun mediaDurationMs(context: Context, uri: Uri): Long {
    val retriever = MediaMetadataRetriever()
    return try {
        retriever.setDataSource(context, uri)
        retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0L
    } catch (e: Exception) {
        0L
    } finally {
        try {
            retriever.release()
        } catch (e: Exception) {
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Screen
// ─────────────────────────────────────────────────────────────────────────────
@OptIn(UnstableApi::class)
@Composable
fun VideoStudioScreen(
    initialVideoUri: Uri? = null,
    onBack: () -> Unit = {}
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    // Source + playback
    var selectedVideoUri by remember { mutableStateOf(initialVideoUri) }
    var videoDurationMs by remember { mutableLongStateOf(0L) }
    var positionMs by remember { mutableLongStateOf(0L) }
    var isPlaying by remember { mutableStateOf(false) }

    // Edit state
    var activeTool by remember { mutableStateOf(StudioTool.TRIM) }
    var trimRange by remember { mutableStateOf(0f..1f) }
    var playbackSpeed by remember { mutableFloatStateOf(1.0f) }
    var overlayText by remember { mutableStateOf("") }
    var textColor by remember { mutableIntStateOf(TEXT_COLORS[0].argb) }
    var textPos by remember { mutableStateOf(TextPos.BOTTOM) }
    var removeOriginalAudio by remember { mutableStateOf(false) }
    var extraAudioUri by remember { mutableStateOf<Uri?>(null) }
    var extraAudioName by remember { mutableStateOf("") }
    var extraAudioVolume by remember { mutableFloatStateOf(0.8f) }
    var flipHorizontal by remember { mutableStateOf(false) }
    var aspect by remember { mutableStateOf("original") }
    var cropToFill by remember { mutableStateOf(false) }

    // Merge state
    val mergeClips = remember { mutableStateListOf<MergeClip>() }
    var showMergeDialog by remember { mutableStateOf(false) }
    var mergeSize by remember { mutableStateOf("16:9") }
    var isMerging by remember { mutableStateOf(false) }

    // Translate / dub state
    var trMode by remember { mutableStateOf("both") }          // subtitles | dub | both
    var trLang by remember { mutableStateOf("ar") }
    var trVoice by remember { mutableStateOf("female") }       // female | male
    var trOriginalVolume by remember { mutableFloatStateOf(0.15f) }
    var isTranslating by remember { mutableStateOf(false) }

    // Export state
    var isExporting by remember { mutableStateOf(false) }
    var statusMessage by remember { mutableStateOf("") }
    var lastSavedUri by remember { mutableStateOf<Uri?>(null) }

    // AI generation / AI edit dialog state
    var showAiDialog by remember { mutableStateOf(false) }
    var aiPrompt by remember { mutableStateOf("") }
    var aiMode by remember { mutableStateOf("generate") }
    var aiQuality by remember { mutableStateOf("720p") }
    var aiSeconds by remember { mutableFloatStateOf(6f) }
    var aiQuote by remember { mutableStateOf<Int?>(null) }
    var isGeneratingAi by remember { mutableStateOf(false) }

    val videoPicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.GetContent()
    ) { uri: Uri? ->
        if (uri != null) {
            selectedVideoUri = uri
            trimRange = 0f..1f
            playbackSpeed = 1.0f
            lastSavedUri = null
            statusMessage = ""
        }
    }

    val audioPicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.GetContent()
    ) { uri: Uri? ->
        if (uri != null) {
            extraAudioUri = uri
            extraAudioName = displayName(context, uri)
        }
    }

    val mergePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.GetMultipleContents()
    ) { uris: List<Uri> ->
        uris.forEach { u ->
            mergeClips.add(MergeClip(u, displayName(context, u), mediaDurationMs(context, u)))
        }
        if (uris.isNotEmpty()) showMergeDialog = true
    }

    val exoPlayer = remember { ExoPlayer.Builder(context).build() }
    val audioPlayer = remember { ExoPlayer.Builder(context).build() }

    LaunchedEffect(selectedVideoUri) {
        selectedVideoUri?.let { uri ->
            exoPlayer.setMediaItem(MediaItem.fromUri(uri))
            exoPlayer.prepare()
            exoPlayer.playWhenReady = true
        }
    }

    LaunchedEffect(playbackSpeed) {
        exoPlayer.playbackParameters = PlaybackParameters(playbackSpeed)
    }

    LaunchedEffect(removeOriginalAudio) {
        exoPlayer.volume = if (removeOriginalAudio) 0f else 1f
    }

    LaunchedEffect(extraAudioUri) {
        val uri = extraAudioUri
        if (uri != null) {
            audioPlayer.setMediaItem(MediaItem.fromUri(uri))
            audioPlayer.prepare()
            audioPlayer.playWhenReady = exoPlayer.isPlaying
        } else {
            audioPlayer.stop()
            audioPlayer.clearMediaItems()
        }
    }

    LaunchedEffect(extraAudioVolume) {
        audioPlayer.volume = extraAudioVolume
    }

    DisposableEffect(exoPlayer) {
        val listener = object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_READY) {
                    val dur = exoPlayer.duration
                    if (dur > 0) videoDurationMs = dur
                }
                if (playbackState == Player.STATE_ENDED) {
                    exoPlayer.seekTo((trimRange.start * videoDurationMs).toLong())
                    exoPlayer.pause()
                }
            }

            override fun onIsPlayingChanged(playing: Boolean) {
                isPlaying = playing
                if (extraAudioUri != null) {
                    if (playing) {
                        val s = (trimRange.start * videoDurationMs).toLong()
                        audioPlayer.seekTo((exoPlayer.currentPosition - s).coerceAtLeast(0L))
                        audioPlayer.play()
                    } else {
                        audioPlayer.pause()
                    }
                }
            }
        }
        exoPlayer.addListener(listener)
        onDispose {
            exoPlayer.removeListener(listener)
            exoPlayer.release()
            audioPlayer.release()
        }
    }

    // Position ticker + loop inside the trimmed range
    LaunchedEffect(exoPlayer) {
        while (true) {
            delay(100)
            positionMs = exoPlayer.currentPosition
            if (videoDurationMs > 0 && exoPlayer.isPlaying) {
                val endNow = (trimRange.endInclusive * videoDurationMs).toLong()
                if (exoPlayer.currentPosition >= endNow) {
                    exoPlayer.seekTo((trimRange.start * videoDurationMs).toLong())
                    if (extraAudioUri != null) audioPlayer.seekTo(0L)
                }
            }
        }
    }

    // AI price quote (debounced)
    LaunchedEffect(showAiDialog, aiQuality, aiSeconds) {
        if (showAiDialog) {
            delay(350)
            aiQuote = fetchVideoQuote(aiQuality, aiSeconds.toInt())
        }
    }

    val startMs = (trimRange.start * videoDurationMs).toLong()
    val endMs = (trimRange.endInclusive * videoDurationMs).toLong()
    val selectedMs = (endMs - startMs).coerceAtLeast(0L)
    val outputMs = if (playbackSpeed > 0f) (selectedMs / playbackSpeed).toLong() else selectedMs

    // ── AI dialog ────────────────────────────────────────────────────────────
    if (showAiDialog) {
        AlertDialog(
            onDismissRequest = { if (!isGeneratingAi) showAiDialog = false },
            title = {
                Text(
                    if (aiMode == "edit") "تعديل الفيديو بالذكاء الاصطناعي" else "توليد فيديو بالذكاء الاصطناعي",
                    fontWeight = FontWeight.Bold
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(
                        value = aiPrompt,
                        onValueChange = { aiPrompt = it },
                        label = { Text("صف المشهد الذي تريد إنشاءه...") },
                        minLines = 3,
                        modifier = Modifier.fillMaxWidth()
                    )
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        FilterChip(
                            selected = aiMode == "generate",
                            onClick = { aiMode = "generate" },
                            label = { Text("توليد جديد") }
                        )
                        FilterChip(
                            selected = aiMode == "edit",
                            enabled = selectedVideoUri != null,
                            onClick = { aiMode = "edit" },
                            label = { Text("تعديل الفيديو الحالي") }
                        )
                    }
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("الجودة:")
                        listOf("480p", "720p", "1080p").forEach { q ->
                            FilterChip(
                                selected = aiQuality == q,
                                onClick = { aiQuality = q },
                                label = { Text(q) }
                            )
                        }
                    }
                    Text("المدة: " + aiSeconds.toInt() + " ثانية", style = MaterialTheme.typography.bodySmall)
                    Slider(
                        value = aiSeconds,
                        onValueChange = { aiSeconds = it },
                        valueRange = 2f..20f,
                        steps = 17
                    )
                    Text(
                        if (aiQuote != null) "التكلفة: " + aiQuote + " رصيد" else "التكلفة: ...",
                        style = MaterialTheme.typography.bodySmall
                    )
                    if (isGeneratingAi) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(10.dp))
                            Text("جاري المعالجة على الخادم، قد يستغرق عدة دقائق...", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    enabled = aiPrompt.isNotBlank() && !isGeneratingAi && (aiMode != "edit" || selectedVideoUri != null),
                    onClick = {
                        isGeneratingAi = true
                        statusMessage = ""
                        scope.launch {
                            val source = if (aiMode == "edit") selectedVideoUri else null
                            val result = requestAiVideo(
                                context = context,
                                prompt = aiPrompt.trim(),
                                quality = aiQuality,
                                seconds = aiSeconds.toInt(),
                                sourceUri = source
                            )
                            isGeneratingAi = false
                            when (result) {
                                is AiVideoResult.Ready -> {
                                    selectedVideoUri = result.uri
                                    trimRange = 0f..1f
                                    playbackSpeed = 1.0f
                                    lastSavedUri = null
                                    showAiDialog = false
                                    statusMessage = "تم إنشاء المقطع بنجاح! يمكنك الآن قصه وتعديله."
                                }
                                is AiVideoResult.Failed -> {
                                    Toast.makeText(context, result.message, Toast.LENGTH_LONG).show()
                                }
                            }
                        }
                    }
                ) {
                    Text("توليد الآن")
                }
            },
            dismissButton = {
                TextButton(
                    enabled = !isGeneratingAi,
                    onClick = { showAiDialog = false }
                ) {
                    Text("إلغاء")
                }
            }
        )
    }

    // ── Merge dialog ─────────────────────────────────────────────────────────
    if (showMergeDialog) {
        AlertDialog(
            onDismissRequest = { if (!isMerging) showMergeDialog = false },
            title = { Text("دمج مقاطع الفيديو", fontWeight = FontWeight.Bold) },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            enabled = !isMerging,
                            onClick = { mergePicker.launch("video/*") },
                            modifier = Modifier.weight(1f)
                        ) {
                            Icon(Icons.Default.Add, contentDescription = null)
                            Spacer(Modifier.width(4.dp))
                            Text("إضافة مقاطع")
                        }
                        val current = selectedVideoUri
                        if (current != null) {
                            OutlinedButton(
                                enabled = !isMerging,
                                onClick = {
                                    mergeClips.add(MergeClip(current, "الفيديو الحالي", videoDurationMs))
                                }
                            ) {
                                Text("+ الحالي")
                            }
                        }
                    }
                    if (mergeClips.size < 2) {
                        Text(
                            "أضف مقطعين على الأقل. يتم الدمج بحسب الترتيب أدناه.",
                            style = MaterialTheme.typography.bodySmall
                        )
                    }
                    mergeClips.forEachIndexed { index, clip ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                (index + 1).toString() + ". " + clip.name + " (" + formatMs(clip.durationMs) + ")",
                                modifier = Modifier.weight(1f),
                                maxLines = 1,
                                style = MaterialTheme.typography.bodyMedium
                            )
                            IconButton(
                                enabled = !isMerging && index > 0,
                                onClick = {
                                    val c = mergeClips.removeAt(index)
                                    mergeClips.add(index - 1, c)
                                }
                            ) { Icon(Icons.Default.KeyboardArrowUp, contentDescription = "أعلى") }
                            IconButton(
                                enabled = !isMerging && index < mergeClips.size - 1,
                                onClick = {
                                    val c = mergeClips.removeAt(index)
                                    mergeClips.add(index + 1, c)
                                }
                            ) { Icon(Icons.Default.KeyboardArrowDown, contentDescription = "أسفل") }
                            IconButton(
                                enabled = !isMerging,
                                onClick = { mergeClips.removeAt(index) }
                            ) { Icon(Icons.Default.Delete, contentDescription = "حذف") }
                        }
                    }
                    Text("أبعاد الناتج", style = MaterialTheme.typography.bodySmall)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        MERGE_SIZES.forEach { sz ->
                            FilterChip(
                                selected = mergeSize == sz,
                                enabled = !isMerging,
                                onClick = { mergeSize = sz },
                                label = { Text(sz) }
                            )
                        }
                    }
                    Text(
                        "المدة الإجمالية: " + formatMs(mergeClips.sumOf { it.durationMs }),
                        style = MaterialTheme.typography.bodySmall
                    )
                    if (isMerging) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(10.dp))
                            Text("جاري دمج المقاطع...", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    enabled = mergeClips.size >= 2 && !isMerging,
                    onClick = {
                        isMerging = true
                        statusMessage = ""
                        exoPlayer.pause()
                        mergeVideos(
                            context = context,
                            clips = mergeClips.toList(),
                            size = mergeSize,
                            onSuccess = { file ->
                                isMerging = false
                                selectedVideoUri = Uri.fromFile(file)
                                trimRange = 0f..1f
                                playbackSpeed = 1.0f
                                lastSavedUri = null
                                mergeClips.clear()
                                showMergeDialog = false
                                statusMessage = "تم دمج المقاطع! يمكنك الآن تعديل الفيديو الناتج وتصديره."
                            },
                            onError = { err ->
                                isMerging = false
                                statusMessage = "خطأ أثناء الدمج: " + err
                            }
                        )
                    }
                ) {
                    Text("دمج الآن")
                }
            },
            dismissButton = {
                TextButton(
                    enabled = !isMerging,
                    onClick = { showMergeDialog = false }
                ) {
                    Text("إغلاق")
                }
            }
        )
    }

    // ── Main layout ──────────────────────────────────────────────────────────
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Zevorix Video Studio", fontWeight = FontWeight.Bold) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Default.ArrowBack, contentDescription = "رجوع")
                    }
                },
                actions = {
                    TextButton(onClick = { showMergeDialog = true }) {
                        Icon(Icons.Default.MergeType, contentDescription = null)
                        Spacer(Modifier.width(4.dp))
                        Text("دمج")
                    }
                    TextButton(onClick = { showAiDialog = true }) {
                        Icon(Icons.Default.AutoAwesome, contentDescription = null)
                        Spacer(Modifier.width(4.dp))
                        Text("توليد AI")
                    }
                }
            )
        },
        bottomBar = {
            if (selectedVideoUri != null) {
                Surface(tonalElevation = 3.dp) {
                    Column(modifier = Modifier.fillMaxWidth()) {
                        if (isExporting) {
                            LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                        }
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 12.dp, vertical = 8.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Button(
                                onClick = {
                                    val uri = selectedVideoUri ?: return@Button
                                    isExporting = true
                                    lastSavedUri = null
                                    statusMessage = "جاري معالجة وتصدير الفيديو..."
                                    exoPlayer.pause()
                                    exportEditedVideo(
                                        context = context,
                                        o = ExportOptions(
                                            sourceUri = uri,
                                            startMs = startMs,
                                            endMs = if (videoDurationMs > 0) endMs else 0L,
                                            speed = playbackSpeed,
                                            text = overlayText.trim(),
                                            textColor = textColor,
                                            textPos = textPos,
                                            removeOriginalAudio = removeOriginalAudio,
                                            extraAudioUri = extraAudioUri,
                                            extraAudioVolume = extraAudioVolume,
                                            flipHorizontal = flipHorizontal,
                                            aspect = aspect,
                                            cropToFill = cropToFill
                                        ),
                                        onSuccess = { savedPath, savedUri ->
                                            isExporting = false
                                            lastSavedUri = savedUri
                                            statusMessage = "تم الحفظ بنجاح في: " + savedPath
                                        },
                                        onError = { err ->
                                            isExporting = false
                                            statusMessage = "خطأ أثناء التصدير: " + err
                                        }
                                    )
                                },
                                enabled = !isExporting,
                                modifier = Modifier
                                    .weight(1f)
                                    .height(48.dp),
                                shape = RoundedCornerShape(14.dp)
                            ) {
                                if (isExporting) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(20.dp),
                                        color = MaterialTheme.colorScheme.onPrimary,
                                        strokeWidth = 2.dp
                                    )
                                    Spacer(Modifier.width(8.dp))
                                    Text("جاري التصدير...")
                                } else {
                                    Icon(Icons.Default.DownloadDone, contentDescription = null)
                                    Spacer(Modifier.width(8.dp))
                                    Text("تصدير MP4", fontWeight = FontWeight.Bold)
                                }
                            }
                            if (lastSavedUri != null) {
                                OutlinedButton(
                                    onClick = {
                                        val u = lastSavedUri
                                        if (u != null) shareVideo(context, u)
                                    },
                                    modifier = Modifier.height(48.dp),
                                    shape = RoundedCornerShape(14.dp)
                                ) {
                                    Icon(Icons.Default.Share, contentDescription = null)
                                    Spacer(Modifier.width(6.dp))
                                    Text("مشاركة")
                                }
                            }
                        }
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(bottom = 6.dp),
                            horizontalArrangement = Arrangement.SpaceEvenly
                        ) {
                            ToolButton("قص", Icons.Default.ContentCut, activeTool == StudioTool.TRIM) {
                                activeTool = StudioTool.TRIM
                            }
                            ToolButton("سرعة", Icons.Default.Speed, activeTool == StudioTool.SPEED) {
                                activeTool = StudioTool.SPEED
                            }
                            ToolButton("نص", Icons.Default.TextFields, activeTool == StudioTool.TEXT) {
                                activeTool = StudioTool.TEXT
                            }
                            ToolButton("صوت", Icons.Default.MusicNote, activeTool == StudioTool.AUDIO) {
                                activeTool = StudioTool.AUDIO
                            }
                            ToolButton("أبعاد", Icons.Default.Crop, activeTool == StudioTool.CANVAS) {
                                activeTool = StudioTool.CANVAS
                            }
                            ToolButton("ترجمة", Icons.Default.Translate, activeTool == StudioTool.TRANSLATE) {
                                activeTool = StudioTool.TRANSLATE
                            }
                            ToolButton("دمج", Icons.Default.MergeType, false) {
                                showMergeDialog = true
                            }
                        }
                    }
                }
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(horizontal = 16.dp, vertical = 12.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            if (selectedVideoUri == null) {
                // Empty state
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(230.dp)
                        .clip(RoundedCornerShape(16.dp))
                        .background(MaterialTheme.colorScheme.surfaceVariant),
                    contentAlignment = Alignment.Center
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Icon(
                            Icons.Default.VideoLibrary,
                            contentDescription = null,
                            modifier = Modifier.size(48.dp),
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(Modifier.height(8.dp))
                        Text("اختر فيديو من هاتفك أو ولّد مقطعاً بالذكاء الاصطناعي")
                    }
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Button(
                        onClick = { videoPicker.launch("video/*") },
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(12.dp)
                    ) {
                        Icon(Icons.Default.FolderOpen, contentDescription = null)
                        Spacer(Modifier.width(6.dp))
                        Text("اختيار فيديو")
                    }
                    OutlinedButton(
                        onClick = { showAiDialog = true },
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(12.dp)
                    ) {
                        Icon(Icons.Default.MovieFilter, contentDescription = null)
                        Spacer(Modifier.width(6.dp))
                        Text("مقطع AI جديد")
                    }
                }
                OutlinedButton(
                    onClick = { mergePicker.launch("video/*") },
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    Icon(Icons.Default.MergeType, contentDescription = null)
                    Spacer(Modifier.width(6.dp))
                    Text("دمج عدة مقاطع فيديو")
                }
            } else {
                // 1) Live preview (trim loop, speed, flip, canvas, text overlay, mute)
                val ratio = aspectValue(aspect)
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(300.dp)
                        .clip(RoundedCornerShape(16.dp))
                        .background(Color.Black)
                        .clickable {
                            if (exoPlayer.isPlaying) exoPlayer.pause() else exoPlayer.play()
                        },
                    contentAlignment = Alignment.Center
                ) {
                    Box(
                        modifier = (if (ratio != null) Modifier.aspectRatio(ratio) else Modifier.fillMaxSize())
                            .background(Color.Black)
                    ) {
                        AndroidView(
                            factory = { ctx ->
                                PlayerView(ctx).apply {
                                    player = exoPlayer
                                    useController = false
                                }
                            },
                            update = { view ->
                                view.resizeMode =
                                    if (cropToFill && ratio != null) AspectRatioFrameLayout.RESIZE_MODE_ZOOM
                                    else AspectRatioFrameLayout.RESIZE_MODE_FIT
                            },
                            modifier = Modifier
                                .fillMaxSize()
                                .graphicsLayer { scaleX = if (flipHorizontal) -1f else 1f }
                        )
                        if (overlayText.isNotBlank()) {
                            Text(
                                text = overlayText,
                                color = Color(textColor),
                                fontSize = 22.sp,
                                fontWeight = FontWeight.Bold,
                                modifier = Modifier
                                    .align(
                                        when (textPos) {
                                            TextPos.TOP -> Alignment.TopCenter
                                            TextPos.MIDDLE -> Alignment.Center
                                            TextPos.BOTTOM -> Alignment.BottomCenter
                                        }
                                    )
                                    .padding(16.dp)
                            )
                        }
                    }
                }

                // 2) Transport row
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    IconButton(onClick = {
                        if (exoPlayer.isPlaying) exoPlayer.pause() else exoPlayer.play()
                    }) {
                        Icon(
                            if (isPlaying) Icons.Default.Pause else Icons.Default.PlayArrow,
                            contentDescription = "تشغيل / إيقاف"
                        )
                    }
                    Text(
                        formatMs(positionMs - startMs) + " / " + formatMs(selectedMs),
                        style = MaterialTheme.typography.bodyMedium
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = { videoPicker.launch("video/*") }) {
                            Icon(Icons.Default.FolderOpen, contentDescription = "اختيار فيديو آخر")
                        }
                        IconButton(onClick = { showAiDialog = true }) {
                            Icon(Icons.Default.MovieFilter, contentDescription = "مقطع AI")
                        }
                    }
                }

                // 3) Active tool panel
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        when (activeTool) {
                            StudioTool.TRIM -> {
                                Text("قص الفيديو (Trim)", fontWeight = FontWeight.SemiBold)
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Text("البداية " + formatMs(startMs), style = MaterialTheme.typography.bodySmall)
                                    Text("المدة " + formatMs(selectedMs), style = MaterialTheme.typography.bodySmall)
                                    Text("النهاية " + formatMs(endMs), style = MaterialTheme.typography.bodySmall)
                                }
                                RangeSlider(
                                    value = trimRange,
                                    onValueChange = { range ->
                                        if (range.endInclusive - range.start >= 0.02f) {
                                            val movedStart =
                                                Math.abs(range.start - trimRange.start) >=
                                                    Math.abs(range.endInclusive - trimRange.endInclusive)
                                            trimRange = range
                                            if (videoDurationMs > 0) {
                                                val target = if (movedStart) range.start else range.endInclusive
                                                exoPlayer.seekTo((target * videoDurationMs).toLong())
                                            }
                                        }
                                    },
                                    valueRange = 0f..1f
                                )
                            }

                            StudioTool.SPEED -> {
                                Text("السرعة: " + playbackSpeed + "x", fontWeight = FontWeight.SemiBold)
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    SPEED_OPTIONS.forEach { speed ->
                                        FilterChip(
                                            selected = playbackSpeed == speed,
                                            onClick = { playbackSpeed = speed },
                                            label = { Text(speed.toString() + "x") }
                                        )
                                    }
                                }
                                Text(
                                    "مدة الناتج بعد السرعة: " + formatMs(outputMs),
                                    style = MaterialTheme.typography.bodySmall
                                )
                            }

                            StudioTool.TEXT -> {
                                Text("نص على الفيديو", fontWeight = FontWeight.SemiBold)
                                OutlinedTextField(
                                    value = overlayText,
                                    onValueChange = { overlayText = it },
                                    label = { Text("اكتب النص (اختياري)") },
                                    leadingIcon = { Icon(Icons.Default.Title, contentDescription = null) },
                                    modifier = Modifier.fillMaxWidth(),
                                    singleLine = true,
                                    shape = RoundedCornerShape(12.dp)
                                )
                                Text("اللون", style = MaterialTheme.typography.bodySmall)
                                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                    TEXT_COLORS.forEach { option ->
                                        Box(
                                            modifier = Modifier
                                                .size(36.dp)
                                                .clip(CircleShape)
                                                .background(Color(option.argb))
                                                .border(
                                                    width = if (textColor == option.argb) 3.dp else 1.dp,
                                                    color = if (textColor == option.argb) MaterialTheme.colorScheme.primary
                                                    else MaterialTheme.colorScheme.outline,
                                                    shape = CircleShape
                                                )
                                                .clickable { textColor = option.argb }
                                        )
                                    }
                                }
                                Text("الموضع", style = MaterialTheme.typography.bodySmall)
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    FilterChip(
                                        selected = textPos == TextPos.TOP,
                                        onClick = { textPos = TextPos.TOP },
                                        label = { Text("أعلى") }
                                    )
                                    FilterChip(
                                        selected = textPos == TextPos.MIDDLE,
                                        onClick = { textPos = TextPos.MIDDLE },
                                        label = { Text("وسط") }
                                    )
                                    FilterChip(
                                        selected = textPos == TextPos.BOTTOM,
                                        onClick = { textPos = TextPos.BOTTOM },
                                        label = { Text("أسفل") }
                                    )
                                }
                            }

                            StudioTool.AUDIO -> {
                                Text("الصوت", fontWeight = FontWeight.SemiBold)
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Text("كتم الصوت الأصلي للفيديو")
                                    Switch(
                                        checked = removeOriginalAudio,
                                        onCheckedChange = { removeOriginalAudio = it }
                                    )
                                }
                                if (extraAudioUri == null) {
                                    OutlinedButton(
                                        onClick = { audioPicker.launch("audio/*") },
                                        modifier = Modifier.fillMaxWidth(),
                                        shape = RoundedCornerShape(12.dp)
                                    ) {
                                        Icon(Icons.Default.MusicNote, contentDescription = null)
                                        Spacer(Modifier.width(6.dp))
                                        Text("إضافة ملف صوتي (Add Audio)")
                                    }
                                } else {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.SpaceBetween
                                    ) {
                                        Text(
                                            extraAudioName,
                                            modifier = Modifier.weight(1f),
                                            maxLines = 1,
                                            style = MaterialTheme.typography.bodyMedium
                                        )
                                        TextButton(onClick = {
                                            extraAudioUri = null
                                            extraAudioName = ""
                                        }) {
                                            Text("إزالة")
                                        }
                                    }
                                    Text(
                                        "مستوى الصوت المضاف: " + (extraAudioVolume * 100).toInt() + "%",
                                        style = MaterialTheme.typography.bodySmall
                                    )
                                    Slider(
                                        value = extraAudioVolume,
                                        onValueChange = { extraAudioVolume = it },
                                        valueRange = 0f..1f
                                    )
                                }
                            }

                            StudioTool.CANVAS -> {
                                Text("الأبعاد والقلب (Canvas & Flip)", fontWeight = FontWeight.SemiBold)
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    FilterChip(
                                        selected = aspect == "original",
                                        onClick = { aspect = "original" },
                                        label = { Text("الأصلي") }
                                    )
                                    FilterChip(
                                        selected = aspect == "9:16",
                                        onClick = { aspect = "9:16" },
                                        label = { Text("9:16") }
                                    )
                                    FilterChip(
                                        selected = aspect == "16:9",
                                        onClick = { aspect = "16:9" },
                                        label = { Text("16:9") }
                                    )
                                }
                                if (aspect != "original") {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.SpaceBetween
                                    ) {
                                        Text("ملء الإطار (قص الأطراف)")
                                        Switch(checked = cropToFill, onCheckedChange = { cropToFill = it })
                                    }
                                }
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Icon(Icons.Default.Flip, contentDescription = null)
                                        Spacer(Modifier.width(8.dp))
                                        Text("قلب أفقي (Flip)")
                                    }
                                    Switch(checked = flipHorizontal, onCheckedChange = { flipHorizontal = it })
                                }
                            }

                            StudioTool.TRANSLATE -> {
                                Text("الترجمة والدبلجة بالذكاء الاصطناعي", fontWeight = FontWeight.SemiBold)
                                Text("نوع المخرجات", style = MaterialTheme.typography.bodySmall)
                                Row(
                                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    FilterChip(
                                        selected = trMode == "subtitles",
                                        onClick = { trMode = "subtitles" },
                                        label = { Text("ترجمة نصية") }
                                    )
                                    FilterChip(
                                        selected = trMode == "dub",
                                        onClick = { trMode = "dub" },
                                        label = { Text("دبلجة صوتية") }
                                    )
                                    FilterChip(
                                        selected = trMode == "both",
                                        onClick = { trMode = "both" },
                                        label = { Text("الاثنان معاً") }
                                    )
                                }
                                Text("اللغة المستهدفة", style = MaterialTheme.typography.bodySmall)
                                Row(
                                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    TARGET_LANGS.forEach { lang ->
                                        FilterChip(
                                            selected = trLang == lang.code,
                                            onClick = { trLang = lang.code },
                                            label = { Text(lang.label) }
                                        )
                                    }
                                }
                                if (trMode != "subtitles") {
                                    Text("صوت المعلّق", style = MaterialTheme.typography.bodySmall)
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        FilterChip(
                                            selected = trVoice == "female",
                                            onClick = { trVoice = "female" },
                                            label = { Text("صوت أنثوي") }
                                        )
                                        FilterChip(
                                            selected = trVoice == "male",
                                            onClick = { trVoice = "male" },
                                            label = { Text("صوت ذكوري") }
                                        )
                                    }
                                    Text(
                                        "مستوى الصوت الأصلي في الخلفية: " + (trOriginalVolume * 100).toInt() + "%",
                                        style = MaterialTheme.typography.bodySmall
                                    )
                                    Slider(
                                        value = trOriginalVolume,
                                        onValueChange = { trOriginalVolume = it },
                                        valueRange = 0f..1f
                                    )
                                }
                                Text(
                                    "تتم المعالجة على الخادم للفيديو كاملاً (حتى 100MB) وقد تستهلك رصيداً. بعد الانتهاء يُفتح الناتج هنا لتكمل عليه القص والتصدير.",
                                    style = MaterialTheme.typography.bodySmall
                                )
                                if (isTranslating) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                                        Spacer(Modifier.width(10.dp))
                                        Text("جاري الترجمة، قد يستغرق عدة دقائق...", style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                                Button(
                                    enabled = !isTranslating && !isExporting,
                                    modifier = Modifier.fillMaxWidth(),
                                    shape = RoundedCornerShape(12.dp),
                                    onClick = {
                                        val src = selectedVideoUri ?: return@Button
                                        isTranslating = true
                                        statusMessage = ""
                                        exoPlayer.pause()
                                        scope.launch {
                                            val result = requestTranslatedVideo(
                                                context = context,
                                                sourceUri = src,
                                                mode = trMode,
                                                targetLang = trLang,
                                                voice = trVoice,
                                                originalVolume = trOriginalVolume
                                            )
                                            isTranslating = false
                                            when (result) {
                                                is AiVideoResult.Ready -> {
                                                    selectedVideoUri = result.uri
                                                    trimRange = 0f..1f
                                                    playbackSpeed = 1.0f
                                                    lastSavedUri = null
                                                    statusMessage = "تمت الترجمة بنجاح! راجع النتيجة ثم صدّرها."
                                                }
                                                is AiVideoResult.Failed -> {
                                                    statusMessage = "خطأ أثناء الترجمة: " + result.message
                                                    Toast.makeText(context, result.message, Toast.LENGTH_LONG).show()
                                                }
                                            }
                                        }
                                    }
                                ) {
                                    Icon(Icons.Default.Translate, contentDescription = null)
                                    Spacer(Modifier.width(8.dp))
                                    Text("ابدأ الترجمة / الدبلجة", fontWeight = FontWeight.Bold)
                                }
                            }
                        }
                    }
                }
            }

            if (statusMessage.isNotEmpty()) {
                Text(
                    text = statusMessage,
                    color = if (statusMessage.contains("خطأ")) MaterialTheme.colorScheme.error
                    else MaterialTheme.colorScheme.primary,
                    style = MaterialTheme.typography.bodyMedium
                )
            }
        }
    }
}

@Composable
private fun ToolButton(
    label: String,
    icon: ImageVector,
    selected: Boolean,
    onClick: () -> Unit
) {
    val tint = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant
    Column(
        modifier = Modifier
            .clip(RoundedCornerShape(12.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 6.dp, vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Icon(icon, contentDescription = label, tint = tint)
        Text(label, color = tint, style = MaterialTheme.typography.labelSmall)
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// AI video: generate-video / edit-video / video-pricing on the Zevorix server
// ─────────────────────────────────────────────────────────────────────────────
private sealed class AiVideoResult {
    class Ready(val uri: Uri) : AiVideoResult()
    class Failed(val message: String) : AiVideoResult()
}

private val studioHttp: OkHttpClient by lazy {
    OkHttpClient.Builder()
        .connectTimeout(60, TimeUnit.SECONDS)
        .readTimeout(240, TimeUnit.SECONDS)
        .writeTimeout(300, TimeUnit.SECONDS)
        .build()
}

/** BuildConfig.VIDEO_SERVER_URL (fallback below) points at generate-video; the sibling endpoints share its base. */
private fun videoApiUrl(endpoint: String): String {
    val base = BuildConfig.VIDEO_SERVER_URL.ifBlank {
        "https://voiceassistantfinal-1.onrender.com/generate-video"
    }
    val url = if (base.contains("generate-video")) base.replace("generate-video", endpoint)
    else base.trimEnd('/') + "/" + endpoint
    // The Render server mounts every route under /api/.
    return if (url.contains("/api/")) url else url.replace("/" + endpoint, "/api/" + endpoint)
}

private suspend fun studioDeviceId(context: Context): String =
    CreditsManager.currentDeviceId().ifBlank {
        withContext(Dispatchers.IO) {
            android.provider.Settings.Secure.getString(
                context.contentResolver,
                android.provider.Settings.Secure.ANDROID_ID
            ).orEmpty()
        }
    }

private fun studioLicenseKey(): String = when {
    LicenseManager.hasLifetime() -> "lifetime"
    LicenseManager.subscriptionActive() -> "subscription"
    else -> ""
}

private fun httpErrorMessage(code: Int): String = when (code) {
    402 -> "الرصيد غير كافٍ أو الميزة تتطلب اشتراكاً"
    401, 403 -> "الترخيص غير صالح أو مرتبط بجهاز آخر"
    400 -> "طلب غير صالح (الوصف من 3 إلى 500 حرف)"
    413 -> "حجم الفيديو كبير (الحد الأقصى 100MB)"
    503 -> "الخدمة غير مهيأة على الخادم"
    else -> "خطأ من الخادم ($code)"
}

private suspend fun fetchVideoQuote(quality: String, seconds: Int): Int? = withContext(Dispatchers.IO) {
    try {
        val url = URL(videoApiUrl("video-pricing") + "?quality=" + quality + "&duration=" + seconds)
        val conn = (url.openConnection() as HttpURLConnection).apply {
            connectTimeout = 15000
            readTimeout = 30000
        }
        if (conn.responseCode !in 200..299) return@withContext null
        val json = JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
        json.optJSONObject("quote")?.optInt("cost", -1)?.takeIf { it > 0 }
    } catch (e: Exception) {
        null
    }
}

/** Starts the job on the server. Returns null when it started, otherwise an error message. */
private suspend fun startAiVideoJob(
    context: Context,
    prompt: String,
    quality: String,
    seconds: Int,
    sourceUri: Uri?
): String? {
    val deviceId = studioDeviceId(context)
    val license = studioLicenseKey()
    var tmp: File? = null
    return try {
        val request = if (sourceUri == null) {
            val json = JSONObject()
                .put("prompt", prompt)
                .put("deviceId", deviceId)
                .put("licenseKey", license)
                .put("quality", quality)
                .put("duration", seconds)
            Request.Builder()
                .url(videoApiUrl("generate-video"))
                .post(json.toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
                .build()
        } else {
            val src = File(context.cacheDir, "edit_src_" + System.currentTimeMillis() + ".mp4")
            tmp = src
            val input = context.contentResolver.openInputStream(sourceUri)
                ?: return "تعذر قراءة الفيديو المحدد"
            input.use { i -> src.outputStream().use { o -> i.copyTo(o) } }
            val form = MultipartBody.Builder().setType(MultipartBody.FORM)
                .addFormDataPart("prompt", prompt)
                .addFormDataPart("deviceId", deviceId)
                .addFormDataPart("licenseKey", license)
                .addFormDataPart("quality", quality)
                .addFormDataPart("duration", seconds.toString())
                .addFormDataPart("video", "video.mp4", src.asRequestBody("video/mp4".toMediaType()))
                .build()
            Request.Builder().url(videoApiUrl("edit-video")).post(form).build()
        }
        studioHttp.newCall(request).execute().use { resp ->
            if (resp.isSuccessful) null else httpErrorMessage(resp.code)
        }
    } catch (e: Exception) {
        "تعذر الاتصال بالخادم: " + (e.message ?: "")
    } finally {
        tmp?.delete()
    }
}

/**
 * The server answers at once ("started") and pushes the finished video through FCM,
 * which ZevorixFirebaseMessagingService forwards to VideoReadyBus. We wait for that event here.
 */
private suspend fun requestAiVideo(
    context: Context,
    prompt: String,
    quality: String,
    seconds: Int,
    sourceUri: Uri?
): AiVideoResult {
    val seen = VideoReadyBus.events.replayCache.map { it.url }.toSet()
    val error = withContext(Dispatchers.IO) {
        startAiVideoJob(context, prompt.take(500), quality, seconds, sourceUri)
    }
    if (error != null) return AiVideoResult.Failed(error)

    val event = withTimeoutOrNull(600_000L) {
        VideoReadyBus.events.first { it.url !in seen }
    } ?: return AiVideoResult.Failed("انتهت مهلة الانتظار. إن نجح التوليد سيصلك إشعار ويظهر الفيديو في المحادثة.")

    return withContext(Dispatchers.IO) {
        try {
            val outFile = File(context.cacheDir, "ai_video_" + System.currentTimeMillis() + ".mp4")
            URL(event.url).openStream().use { input ->
                outFile.outputStream().use { output -> input.copyTo(output) }
            }
            AiVideoResult.Ready(Uri.fromFile(outFile))
        } catch (e: Exception) {
            AiVideoResult.Failed("تعذر تنزيل الفيديو الجاهز: " + (e.message ?: ""))
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Export (Media3 Transformer)
// ─────────────────────────────────────────────────────────────────────────────
// ─────────────────────────────────────────────────────────────────────────────
// Merge (Media3 Transformer): clips -> one sequence -> cache file, loaded back into the editor
// ─────────────────────────────────────────────────────────────────────────────
@OptIn(UnstableApi::class)
private fun mergeVideos(
    context: Context,
    clips: List<MergeClip>,
    size: String,
    onSuccess: (File) -> Unit,
    onError: (String) -> Unit
) {
    val outFile = File(context.cacheDir, "zevorix_merge_" + System.currentTimeMillis() + ".mp4")
    val w: Int
    val h: Int
    when (size) {
        "9:16" -> { w = 720; h = 1280 }
        "1:1" -> { w = 1080; h = 1080 }
        else -> { w = 1280; h = 720 }
    }

    // Every clip is scaled to the same canvas so clips of different sizes/orientations can be joined.
    val items = clips.map { clip ->
        val fit = Presentation.createForWidthAndHeight(w, h, Presentation.LAYOUT_SCALE_TO_FIT)
        EditedMediaItem.Builder(MediaItem.fromUri(clip.uri))
            .setEffects(Effects(emptyList<AudioProcessor>(), listOf<Effect>(fit)))
            .build()
    }
    val composition = Composition.Builder(listOf(EditedMediaItemSequence(items))).build()

    val transformer = Transformer.Builder(context)
        .addListener(object : Transformer.Listener {
            override fun onCompleted(composition: Composition, exportResult: ExportResult) {
                onSuccess(outFile)
            }

            override fun onError(
                composition: Composition,
                exportResult: ExportResult,
                exportException: ExportException
            ) {
                outFile.delete()
                onError(exportException.localizedMessage ?: "فشل الدمج")
            }
        })
        .build()

    transformer.start(composition, outFile.absolutePath)
}

// ─────────────────────────────────────────────────────────────────────────────
// Translate / Dub: POST <base>/api/translate-video, result is pushed via FCM -> VideoReadyBus
// ─────────────────────────────────────────────────────────────────────────────
private fun translateErrorMessage(code: Int): String = when (code) {
    404, 501 -> "ميزة الترجمة والدبلجة غير مفعّلة على الخادم بعد"
    422 -> "لم يتم العثور على كلام واضح في الفيديو (أُعيد رصيدك)"
    413 -> "الفيديو كبير أو طويل جداً للترجمة (الحد الأقصى 3 دقائق)"
    429 -> "الخادم مشغول بمعالجة فيديو آخر، حاول بعد دقيقة"
    502 -> "تعذر تفريغ الكلام من الفيديو (أُعيد رصيدك)"
    else -> httpErrorMessage(code)
}

/** Starts the translate job on the server. Returns null when it started, otherwise an error message. */
private suspend fun startTranslateJob(
    context: Context,
    sourceUri: Uri,
    mode: String,
    targetLang: String,
    voice: String,
    originalVolume: Float
): String? {
    val deviceId = studioDeviceId(context)
    val license = studioLicenseKey()
    val src = File(context.cacheDir, "translate_src_" + System.currentTimeMillis() + ".mp4")
    return try {
        val input = context.contentResolver.openInputStream(sourceUri)
            ?: return "تعذر قراءة الفيديو المحدد"
        input.use { i -> src.outputStream().use { o -> i.copyTo(o) } }
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("deviceId", deviceId)
            .addFormDataPart("licenseKey", license)
            .addFormDataPart("mode", mode)
            .addFormDataPart("sourceLang", "auto")
            .addFormDataPart("targetLang", targetLang)
            .addFormDataPart("voice", voice)
            .addFormDataPart("originalVolume", originalVolume.toString())
            .addFormDataPart("video", "video.mp4", src.asRequestBody("video/mp4".toMediaType()))
            .build()
        val request = Request.Builder().url(videoApiUrl("translate-video")).post(form).build()
        studioHttp.newCall(request).execute().use { resp ->
            if (resp.isSuccessful) null else translateErrorMessage(resp.code)
        }
    } catch (e: Exception) {
        "تعذر الاتصال بالخادم: " + (e.message ?: "")
    } finally {
        src.delete()
    }
}

private suspend fun requestTranslatedVideo(
    context: Context,
    sourceUri: Uri,
    mode: String,
    targetLang: String,
    voice: String,
    originalVolume: Float
): AiVideoResult {
    val seen = VideoReadyBus.events.replayCache.map { it.url }.toSet()
    val error = withContext(Dispatchers.IO) {
        startTranslateJob(context, sourceUri, mode, targetLang, voice, originalVolume)
    }
    if (error != null) return AiVideoResult.Failed(error)

    val event = withTimeoutOrNull(900_000L) {
        VideoReadyBus.events.first { it.url !in seen }
    } ?: return AiVideoResult.Failed("انتهت مهلة الانتظار. إن نجحت المعالجة سيصلك إشعار بالفيديو الجاهز.")

    return withContext(Dispatchers.IO) {
        try {
            val outFile = File(context.cacheDir, "translated_video_" + System.currentTimeMillis() + ".mp4")
            URL(event.url).openStream().use { input ->
                outFile.outputStream().use { output -> input.copyTo(output) }
            }
            AiVideoResult.Ready(Uri.fromFile(outFile))
        } catch (e: Exception) {
            AiVideoResult.Failed("تعذر تنزيل الفيديو المترجم: " + (e.message ?: ""))
        }
    }
}

@OptIn(UnstableApi::class)
private fun exportEditedVideo(
    context: Context,
    o: ExportOptions,
    onSuccess: (String, Uri) -> Unit,
    onError: (String) -> Unit
) {
    val tempFile = File(context.cacheDir, "zevorix_edit_" + System.currentTimeMillis() + ".mp4")

    // Trim
    val mediaItemBuilder = MediaItem.Builder().setUri(o.sourceUri)
    val hasClip = o.endMs > o.startMs && o.endMs > 0L
    if (hasClip) {
        mediaItemBuilder.setClippingConfiguration(
            MediaItem.ClippingConfiguration.Builder()
                .setStartPositionMs(o.startMs)
                .setEndPositionMs(o.endMs)
                .build()
        )
    }

    // Video effects: flip -> canvas -> speed -> text
    val videoEffects = mutableListOf<Effect>()
    if (o.flipHorizontal) {
        videoEffects.add(
            ScaleAndRotateTransformation.Builder().setScale(-1f, 1f).build()
        )
    }
    val ratio = aspectValue(o.aspect)
    if (ratio != null) {
        videoEffects.add(
            Presentation.createForAspectRatio(
                ratio,
                if (o.cropToFill) Presentation.LAYOUT_SCALE_TO_FIT_WITH_CROP
                else Presentation.LAYOUT_SCALE_TO_FIT
            )
        )
    }
    if (o.speed != 1.0f) {
        videoEffects.add(SpeedChangeEffect(o.speed))
    }
    if (o.text.isNotEmpty()) {
        val spannable = SpannableString(o.text).apply {
            setSpan(ForegroundColorSpan(o.textColor), 0, o.text.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            setSpan(AbsoluteSizeSpan(72), 0, o.text.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            setSpan(StyleSpan(Typeface.BOLD), 0, o.text.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        val anchorY = when (o.textPos) {
            TextPos.TOP -> 0.75f
            TextPos.MIDDLE -> 0f
            TextPos.BOTTOM -> -0.75f
        }
        val settings = OverlaySettings.Builder()
            .setBackgroundFrameAnchor(0f, anchorY)
            .build()
        val textOverlay = TextOverlay.createStaticTextOverlay(spannable, settings)
        val overlays = ImmutableList.of<TextureOverlay>(textOverlay)
        videoEffects.add(OverlayEffect(overlays))
    }

    // Audio of the main clip: keep pitch while speeding up / slowing down
    val mainAudio = mutableListOf<AudioProcessor>()
    if (o.speed != 1.0f && !o.removeOriginalAudio) {
        val sonic = SonicAudioProcessor()
        sonic.setSpeed(o.speed)
        mainAudio.add(sonic)
    }

    val mainItem = EditedMediaItem.Builder(mediaItemBuilder.build())
        .setRemoveAudio(o.removeOriginalAudio)
        .setEffects(Effects(mainAudio, videoEffects))
        .build()

    val sequences = mutableListOf(EditedMediaItemSequence(listOf(mainItem)))

    // Extra audio track (music / voice-over), cut to the output length, with its own volume
    val extraAudio = o.extraAudioUri
    if (extraAudio != null) {
        val outputMs = if (hasClip) (((o.endMs - o.startMs) / o.speed).toLong()) else 0L
        val audioBuilder = MediaItem.Builder().setUri(extraAudio)
        if (outputMs > 0L) {
            val audioDur = mediaDurationMs(context, extraAudio)
            val audioEnd = if (audioDur > 0L && audioDur < outputMs) audioDur else outputMs
            audioBuilder.setClippingConfiguration(
                MediaItem.ClippingConfiguration.Builder()
                    .setStartPositionMs(0L)
                    .setEndPositionMs(audioEnd)
                    .build()
            )
        }
        val audioProcessors = mutableListOf<AudioProcessor>()
        if (o.extraAudioVolume < 0.99f) {
            val mixer = ChannelMixingAudioProcessor()
            mixer.putChannelMixingMatrix(ChannelMixingMatrix.create(1, 1).scaleBy(o.extraAudioVolume))
            mixer.putChannelMixingMatrix(ChannelMixingMatrix.create(2, 2).scaleBy(o.extraAudioVolume))
            audioProcessors.add(mixer)
        }
        val audioItem = EditedMediaItem.Builder(audioBuilder.build())
            .setEffects(Effects(audioProcessors, emptyList()))
            .build()
        sequences.add(EditedMediaItemSequence(listOf(audioItem)))
    }

    val composition = Composition.Builder(sequences).build()

    val transformer = Transformer.Builder(context)
        .addListener(object : Transformer.Listener {
            override fun onCompleted(composition: Composition, exportResult: ExportResult) {
                val saved = saveTempFileToGallery(context, tempFile)
                tempFile.delete()
                if (saved != null) onSuccess(saved.first, saved.second) else onError("تعذر حفظ الملف في المعرض")
            }

            override fun onError(
                composition: Composition,
                exportResult: ExportResult,
                exportException: ExportException
            ) {
                tempFile.delete()
                onError(exportException.localizedMessage ?: "فشل التصدير")
            }
        })
        .build()

    transformer.start(composition, tempFile.absolutePath)
}

/** Saves into Movies/ZevorixStudio. Returns (display path, content Uri) or null on failure. */
private fun saveTempFileToGallery(context: Context, tempFile: File): Pair<String, Uri>? {
    val fileName = "Zevorix_" + System.currentTimeMillis() + ".mp4"
    val values = ContentValues().apply {
        put(MediaStore.Video.Media.DISPLAY_NAME, fileName)
        put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/ZevorixStudio")
            put(MediaStore.Video.Media.IS_PENDING, 1)
        }
    }

    val resolver = context.contentResolver
    val uri = resolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values) ?: return null
    return try {
        val out = resolver.openOutputStream(uri) ?: throw java.io.IOException("no output stream")
        out.use { stream ->
            tempFile.inputStream().use { input -> input.copyTo(stream) }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val done = ContentValues().apply { put(MediaStore.Video.Media.IS_PENDING, 0) }
            resolver.update(uri, done, null, null)
        }
        Pair("Movies/ZevorixStudio/" + fileName, uri)
    } catch (e: Exception) {
        try {
            resolver.delete(uri, null, null)
        } catch (ignored: Exception) {
        }
        null
    }
}

/** Quick share of the exported video (Intent.ACTION_SEND). */
private fun shareVideo(context: Context, uri: Uri) {
    val send = Intent(Intent.ACTION_SEND).apply {
        type = "video/mp4"
        putExtra(Intent.EXTRA_STREAM, uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    val chooser = Intent.createChooser(send, "مشاركة الفيديو").apply {
        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
    try {
        context.startActivity(chooser)
    } catch (e: Exception) {
        Toast.makeText(context, "تعذر فتح قائمة المشاركة", Toast.LENGTH_SHORT).show()
    }
}
"""


def write_video_studio_files():
    os.makedirs(UI_SCREENS_DIR, exist_ok=True)

    with open(os.path.join(PKG_DIR, "VideoStudioActivity.kt"), "w", encoding="utf-8") as f:
        f.write(ACTIVITY_CODE)
    print("✅ Created VideoStudioActivity.kt")

    with open(os.path.join(UI_SCREENS_DIR, "VideoStudioScreen.kt"), "w", encoding="utf-8") as f:
        f.write(SCREEN_CODE)
    print("✅ Created VideoStudioScreen.kt")


# ──────────────────────────────────────────────────────────────────────────────
# 3) AndroidManifest.xml
# ──────────────────────────────────────────────────────────────────────────────
def inject_manifest():
    if not os.path.exists(MANIFEST_PATH):
        sys.exit(f"❌ {MANIFEST_PATH} not found")
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    if "VideoStudioActivity" not in content:
        activity_tag = (
            '        <activity android:name=".VideoStudioActivity" '
            'android:exported="false" '
            'android:configChanges="orientation|screenSize|screenLayout|keyboardHidden" />\n'
        )
        content = content.replace("</application>", activity_tag + "    </application>", 1)
        with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
            f.write(content)
        print("✅ Registered VideoStudioActivity in AndroidManifest.xml")
    else:
        print("✅ VideoStudioActivity already in AndroidManifest.xml")


# ──────────────────────────────────────────────────────────────────────────────
# 4) MainScreen.kt: side-menu entry (cloned from the Code Studio / App Builder item)
# ──────────────────────────────────────────────────────────────────────────────
def inject_main_screen_menu():
    if not os.path.exists(MAIN_SCREEN_PATH):
        sys.exit(f"❌ {MAIN_SCREEN_PATH} not found")
    with open(MAIN_SCREEN_PATH, "r", encoding="utf-8") as f:
        s = f.read()

    if "VideoStudioActivity" in s:
        print("✅ Video Studio menu item already present in MainScreen.kt")
        return

    def match_parens(t, i):
        depth, j, instr = 0, i, False
        while j < len(t):
            ch = t[j]
            if instr:
                if ch == "\\":
                    j += 2
                    continue
                if ch == '"':
                    instr = False
            else:
                if ch == '"':
                    instr = True
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        return j
            j += 1
        sys.exit("❌ Unbalanced parentheses while patching MainScreen.kt")

    anchor = "CodeStudioActivity::class.java"
    if anchor not in s:
        anchor = "AppBuilderActivity::class.java"
    if anchor not in s:
        sys.exit("❌ Could not find anchor menu item in MainScreen.kt")

    k = s.index(anchor)
    start = s.rfind("DropdownMenuItem(", 0, k)
    if start < 0:
        sys.exit("❌ DropdownMenuItem block not found in MainScreen.kt")

    end = match_parens(s, start + len("DropdownMenuItem"))
    block = s[start : end + 1]

    new_block = block.replace("CodeStudioActivity::class.java", "VideoStudioActivity::class.java")
    new_block = new_block.replace("AppBuilderActivity::class.java", "VideoStudioActivity::class.java")

    ti = new_block.find("Text(")
    if ti >= 0:
        te = match_parens(new_block, ti + 4)
        new_block = new_block[:ti] + 'Text("🎬 Video Studio")' + new_block[te + 1 :]

    ls = s.rfind("\n", 0, start) + 1
    indent = s[ls:start]
    s = s[: end + 1] + "\n" + indent + new_block + s[end + 1 :]

    with open(MAIN_SCREEN_PATH, "w", encoding="utf-8") as f:
        f.write(s)
    print("✅ Injected Video Studio menu item into MainScreen.kt")


if __name__ == "__main__":
    inject_gradle_dependencies()
    write_video_studio_files()
    inject_manifest()
    inject_main_screen_menu()
    print("🎉 Zevorix Video Studio patch completed successfully!")
