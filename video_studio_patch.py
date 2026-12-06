#!/usr/bin/env python3
"""
Zevorix Video Studio Patch (video_studio_patch.py)
Injects an AI-powered Video Studio (Media3 Transformer + ExoPlayer + AI Video Generation)
into Zevorix AI (com.zevorix.assistant).
"""

import os
import re
import sys

PKG_DIR = "app/src/main/java/com/zevorix/assistant"
UI_SCREENS_DIR = os.path.join(PKG_DIR, "ui", "screens")
MANIFEST_PATH = "app/src/main/AndroidManifest.xml"
GRADLE_PATH = "app/build.gradle.kts"
MAIN_SCREEN_PATH = os.path.join(PKG_DIR, "ui", "MainScreen.kt")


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


def write_video_studio_files():
    os.makedirs(UI_SCREENS_DIR, exist_ok=True)

    activity_code = """package com.zevorix.assistant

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
    with open(os.path.join(PKG_DIR, "VideoStudioActivity.kt"), "w", encoding="utf-8") as f:
        f.write(activity_code)
    print("✅ Created VideoStudioActivity.kt")

    screen_code = """package com.zevorix.assistant.ui.screens

import android.content.ContentValues
import android.content.Context
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.text.SpannableString
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.OptIn
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.Effect
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.effect.OverlayEffect
import androidx.media3.effect.SpeedChangeEffect
import androidx.media3.effect.TextOverlay
import androidx.media3.effect.TextureOverlay
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.transformer.Composition
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.Effects
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.Transformer
import androidx.media3.ui.PlayerView
import com.google.common.collect.ImmutableList
import com.zevorix.assistant.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

@OptIn(UnstableApi::class)
@Composable
fun VideoStudioScreen(
    initialVideoUri: Uri? = null,
    onBack: () -> Unit = {}
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var selectedVideoUri by remember { mutableStateOf(initialVideoUri) }
    var videoDurationMs by remember { mutableLongStateOf(0L) }
    var trimRange by remember { mutableStateOf(0f..1f) }
    var overlayText by remember { mutableStateOf("") }
    var removeOriginalAudio by remember { mutableStateOf(false) }
    var playbackSpeed by remember { mutableFloatStateOf(1.0f) }

    var isExporting by remember { mutableStateOf(false) }
    var statusMessage by remember { mutableStateOf("") }

    // AI Video Generation Dialog states
    var showAiDialog by remember { mutableStateOf(false) }
    var aiPrompt by remember { mutableStateOf("") }
    var aiAspectRatio by remember { mutableStateOf("9:16") }
    var isGeneratingAi by remember { mutableStateOf(false) }

    val videoPicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.GetContent()
    ) { uri: Uri? ->
        if (uri != null) {
            selectedVideoUri = uri
            trimRange = 0f..1f
            playbackSpeed = 1.0f
            statusMessage = ""
        }
    }

    val exoPlayer = remember {
        ExoPlayer.Builder(context).build()
    }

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

    DisposableEffect(exoPlayer) {
        val listener = object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_READY) {
                    val dur = exoPlayer.duration
                    if (dur > 0) videoDurationMs = dur
                }
            }
        }
        exoPlayer.addListener(listener)
        onDispose {
            exoPlayer.removeListener(listener)
            exoPlayer.release()
        }
    }

    if (showAiDialog) {
        AlertDialog(
            onDismissRequest = { if (!isGeneratingAi) showAiDialog = false },
            title = { Text("توليد فيديو بالذكاء الاصطناعي", fontWeight = FontWeight.Bold) },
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
                        Text("الأبعاد:")
                        FilterChip(
                            selected = aiAspectRatio == "9:16",
                            onClick = { aiAspectRatio = "9:16" },
                            label = { Text("9:16 (Reels/TikTok)") }
                        )
                        FilterChip(
                            selected = aiAspectRatio == "16:9",
                            onClick = { aiAspectRatio = "16:9" },
                            label = { Text("16:9 (YouTube)") }
                        )
                    }
                    if (isGeneratingAi) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(10.dp))
                            Text("جاري توليد المقطع من الخادم...", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    enabled = aiPrompt.isNotBlank() && !isGeneratingAi,
                    onClick = {
                        isGeneratingAi = true
                        statusMessage = ""
                        scope.launch {
                            val resultUri = requestAiVideoGeneration(
                                context = context,
                                prompt = aiPrompt.trim(),
                                aspectRatio = aiAspectRatio
                            )
                            isGeneratingAi = false
                            if (resultUri != null) {
                                selectedVideoUri = resultUri
                                trimRange = 0f..1f
                                playbackSpeed = 1.0f
                                showAiDialog = false
                                statusMessage = "تم توليد المقطع بنجاح! يمكنك الآن قصه وتعديله."
                            } else {
                                Toast.makeText(
                                    context,
                                    "تعذر توليد الفيديو، تحقق من اتصال السيرفر",
                                    Toast.LENGTH_LONG
                                ).show()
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

    Scaffold(
        topBar = {
            @kotlin.OptIn(ExperimentalMaterial3Api::class)
            TopAppBar(
                title = { Text("Zevorix Video Studio", fontWeight = FontWeight.Bold) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Default.ArrowBack, contentDescription = "رجوع")
                    }
                },
                actions = {
                    TextButton(onClick = { showAiDialog = true }) {
                        Icon(Icons.Default.AutoAwesome, contentDescription = null)
                        Spacer(Modifier.width(4.dp))
                        Text("توليد AI")
                    }
                }
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(16.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // 1. معاينة الفيديو
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(230.dp)
                    .clip(RoundedCornerShape(16.dp))
                    .background(MaterialTheme.colorScheme.surfaceVariant),
                contentAlignment = Alignment.Center
            ) {
                if (selectedVideoUri != null) {
                    AndroidView(
                        factory = { ctx ->
                            PlayerView(ctx).apply {
                                player = exoPlayer
                                useController = true
                            }
                        },
                        modifier = Modifier.fillMaxSize()
                    )
                } else {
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
            }

            // 2. أزرار الاستيراد والتوليد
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

            if (selectedVideoUri != null) {
                // 3. قص الفيديو (Trim)
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text("قص الفيديو (Trim)", fontWeight = FontWeight.SemiBold)
                        val startSec = ((trimRange.start * videoDurationMs) / 1000f).toInt()
                        val endSec = ((trimRange.endInclusive * videoDurationMs) / 1000f).toInt()
                        Text(
                            text = "من $startSec ثانية إلى $endSec ثانية",
                            style = MaterialTheme.typography.bodySmall
                        )
                        RangeSlider(
                            value = trimRange,
                            onValueChange = { range ->
                                trimRange = range
                                val seekPos = (range.start * videoDurationMs).toLong()
                                exoPlayer.seekTo(seekPos)
                            },
                            valueRange = 0f..1f
                        )
                    }
                }

                // 4. التحكم بالسرعة
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text("سرعة التشغيل والتصدير: ${playbackSpeed}x", fontWeight = FontWeight.SemiBold)
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(0.5f, 1.0f, 1.5f, 2.0f).forEach { speed ->
                                FilterChip(
                                    selected = playbackSpeed == speed,
                                    onClick = { playbackSpeed = speed },
                                    label = { Text("${speed}x") }
                                )
                            }
                        }
                    }
                }

                // 5. إضافة نص على الفيديو
                OutlinedTextField(
                    value = overlayText,
                    onValueChange = { overlayText = it },
                    label = { Text("نص يظهر على الفيديو (اختياري)") },
                    leadingIcon = { Icon(Icons.Default.Title, contentDescription = null) },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp)
                )

                // 6. كتم الصوت الأصلي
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

                // 7. تصدير MP4
                Button(
                    onClick = {
                        val uri = selectedVideoUri ?: return@Button
                        isExporting = true
                        statusMessage = "جاري معالجة وتصدير الفيديو..."
                        exportEditedVideo(
                            context = context,
                            sourceUri = uri,
                            startMs = (trimRange.start * videoDurationMs).toLong(),
                            endMs = if (videoDurationMs > 0) (trimRange.endInclusive * videoDurationMs).toLong() else 0L,
                            text = overlayText.trim(),
                            speed = playbackSpeed,
                            removeAudio = removeOriginalAudio,
                            onSuccess = { savedPath ->
                                isExporting = false
                                statusMessage = "تم الحفظ بنجاح في الاستوديو!"
                                Toast.makeText(context, "تم حفظ الفيديو: $savedPath", Toast.LENGTH_LONG).show()
                            },
                            onError = { err ->
                                isExporting = false
                                statusMessage = "خطأ أثناء التصدير: $err"
                            }
                        )
                    },
                    enabled = !isExporting,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(52.dp),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    if (isExporting) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(22.dp),
                            color = MaterialTheme.colorScheme.onPrimary,
                            strokeWidth = 2.dp
                        )
                        Spacer(Modifier.width(10.dp))
                        Text("جاري التصدير...")
                    } else {
                        Icon(Icons.Default.DownloadDone, contentDescription = null)
                        Spacer(Modifier.width(8.dp))
                        Text("تصدير وحفظ الفيديو (MP4)", fontWeight = FontWeight.Bold)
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

private suspend fun requestAiVideoGeneration(
    context: Context,
    prompt: String,
    aspectRatio: String
): Uri? = withContext(Dispatchers.IO) {
    try {
        val serverUrl = BuildConfig.VIDEO_SERVER_URL.ifBlank {
            "https://voiceassistantfinal-1.onrender.com/generate-video"
        }
        val url = URL(serverUrl)
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            setRequestProperty("Content-Type", "application/json; charset=UTF-8")
            connectTimeout = 30000
            readTimeout = 120000
            doOutput = true
        }

        val payload = JSONObject().apply {
            put("prompt", prompt)
            put("aspect_ratio", aspectRatio)
        }
        conn.outputStream.use { os ->
            os.write(payload.toString().toByteArray(Charsets.UTF_8))
        }

        if (conn.responseCode !in 200..299) return@withContext null
        val responseBody = conn.inputStream.bufferedReader().use { it.readText() }
        val json = JSONObject(responseBody)
        val videoUrl = json.optString("videoUrl")
            .ifBlank { json.optString("url") }
            .ifBlank { json.optString("output") }

        if (videoUrl.isBlank()) return@withContext null

        val outFile = File(context.cacheDir, "ai_generated_${System.currentTimeMillis()}.mp4")
        URL(videoUrl).openStream().use { input ->
            outFile.outputStream().use { output ->
                input.copyTo(output)
            }
        }
        Uri.fromFile(outFile)
    } catch (e: Exception) {
        e.printStackTrace()
        null
    }
}

@OptIn(UnstableApi::class)
private fun exportEditedVideo(
    context: Context,
    sourceUri: Uri,
    startMs: Long,
    endMs: Long,
    text: String,
    speed: Float,
    removeAudio: Boolean,
    onSuccess: (String) -> Unit,
    onError: (String) -> Unit
) {
    val tempFile = File(context.cacheDir, "zevorix_edit_${System.currentTimeMillis()}.mp4")

    val mediaItemBuilder = MediaItem.Builder().setUri(sourceUri)
    if (endMs > startMs && endMs > 0L) {
        mediaItemBuilder.setClippingConfiguration(
            MediaItem.ClippingConfiguration.Builder()
                .setStartPositionMs(startMs)
                .setEndPositionMs(endMs)
                .build()
        )
    }

    val videoEffects = mutableListOf<Effect>()
    if (speed != 1.0f) {
        videoEffects.add(SpeedChangeEffect(speed))
    }
    if (text.isNotEmpty()) {
        val spannable = SpannableString(text).apply {
            setSpan(ForegroundColorSpan(Color.WHITE), 0, text.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        val textOverlay = TextOverlay.createStaticTextOverlay(spannable)
        val overlays = ImmutableList.of<TextureOverlay>(textOverlay)
        videoEffects.add(OverlayEffect(overlays))
    }

    val editedMediaItem = EditedMediaItem.Builder(mediaItemBuilder.build())
        .setRemoveAudio(removeAudio)
        .setEffects(Effects(emptyList(), videoEffects))
        .build()

    val transformer = Transformer.Builder(context)
        .addListener(object : Transformer.Listener {
            override fun onCompleted(composition: Composition, exportResult: ExportResult) {
                val savedLocation = saveTempFileToGallery(context, tempFile)
                tempFile.delete()
                onSuccess(savedLocation)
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

    transformer.start(editedMediaItem, tempFile.absolutePath)
}

private fun saveTempFileToGallery(context: Context, tempFile: File): String {
    val fileName = "Zevorix_${System.currentTimeMillis()}.mp4"
    val values = ContentValues().apply {
        put(MediaStore.Video.Media.DISPLAY_NAME, fileName)
        put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/ZevorixStudio")
        }
    }

    val resolver = context.contentResolver
    val uri = resolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values)
    if (uri != null) {
        resolver.openOutputStream(uri)?.use { out ->
            tempFile.inputStream().use { input ->
                input.copyTo(out)
            }
        }
        return "Movies/ZevorixStudio/$fileName"
    }
    return tempFile.absolutePath
}
"""
    with open(os.path.join(UI_SCREENS_DIR, "VideoStudioScreen.kt"), "w", encoding="utf-8") as f:
        f.write(screen_code)
    print("✅ Created VideoStudioScreen.kt")


def inject_manifest():
    if not os.path.exists(MANIFEST_PATH):
        sys.exit(f"❌ {MANIFEST_PATH} not found")
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    if "VideoStudioActivity" not in content:
        activity_tag = '        <activity android:name=".VideoStudioActivity" android:exported="false" />\n'
        content = content.replace("</application>", activity_tag + "    </application>", 1)
        with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
            f.write(content)
        print("✅ Registered VideoStudioActivity in AndroidManifest.xml")
    else:
        print("✅ VideoStudioActivity already in AndroidManifest.xml")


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
#!/usr/bin/env python3
"""
Zevorix Video Studio Patch (video_studio_patch.py)
Injects an AI-powered Video Studio (Media3 Transformer + ExoPlayer + AI Video Generation)
into Zevorix AI (com.zevorix.assistant).
"""

import os
import re
import sys

PKG_DIR = "app/src/main/java/com/zevorix/assistant"
UI_SCREENS_DIR = os.path.join(PKG_DIR, "ui", "screens")
MANIFEST_PATH = "app/src/main/AndroidManifest.xml"
GRADLE_PATH = "app/build.gradle.kts"
MAIN_SCREEN_PATH = os.path.join(PKG_DIR, "ui", "MainScreen.kt")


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


def write_video_studio_files():
    os.makedirs(UI_SCREENS_DIR, exist_ok=True)

    activity_code = """package com.zevorix.assistant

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
    with open(os.path.join(PKG_DIR, "VideoStudioActivity.kt"), "w", encoding="utf-8") as f:
        f.write(activity_code)
    print("✅ Created VideoStudioActivity.kt")

    screen_code = """package com.zevorix.assistant.ui.screens

import android.content.ContentValues
import android.content.Context
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.text.SpannableString
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.OptIn
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.Effect
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.effect.OverlayEffect
import androidx.media3.effect.SpeedChangeEffect
import androidx.media3.effect.TextOverlay
import androidx.media3.effect.TextureOverlay
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.transformer.Composition
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.Effects
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.Transformer
import androidx.media3.ui.PlayerView
import com.google.common.collect.ImmutableList
import com.zevorix.assistant.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

@OptIn(UnstableApi::class)
@Composable
fun VideoStudioScreen(
    initialVideoUri: Uri? = null,
    onBack: () -> Unit = {}
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var selectedVideoUri by remember { mutableStateOf(initialVideoUri) }
    var videoDurationMs by remember { mutableLongStateOf(0L) }
    var trimRange by remember { mutableStateOf(0f..1f) }
    var overlayText by remember { mutableStateOf("") }
    var removeOriginalAudio by remember { mutableStateOf(false) }
    var playbackSpeed by remember { mutableFloatStateOf(1.0f) }

    var isExporting by remember { mutableStateOf(false) }
    var statusMessage by remember { mutableStateOf("") }

    // AI Video Generation Dialog states
    var showAiDialog by remember { mutableStateOf(false) }
    var aiPrompt by remember { mutableStateOf("") }
    var aiAspectRatio by remember { mutableStateOf("9:16") }
    var isGeneratingAi by remember { mutableStateOf(false) }

    val videoPicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.GetContent()
    ) { uri: Uri? ->
        if (uri != null) {
            selectedVideoUri = uri
            trimRange = 0f..1f
            playbackSpeed = 1.0f
            statusMessage = ""
        }
    }

    val exoPlayer = remember {
        ExoPlayer.Builder(context).build()
    }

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

    DisposableEffect(exoPlayer) {
        val listener = object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_READY) {
                    val dur = exoPlayer.duration
                    if (dur > 0) videoDurationMs = dur
                }
            }
        }
        exoPlayer.addListener(listener)
        onDispose {
            exoPlayer.removeListener(listener)
            exoPlayer.release()
        }
    }

    if (showAiDialog) {
        AlertDialog(
            onDismissRequest = { if (!isGeneratingAi) showAiDialog = false },
            title = { Text("توليد فيديو بالذكاء الاصطناعي", fontWeight = FontWeight.Bold) },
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
                        Text("الأبعاد:")
                        FilterChip(
                            selected = aiAspectRatio == "9:16",
                            onClick = { aiAspectRatio = "9:16" },
                            label = { Text("9:16 (Reels/TikTok)") }
                        )
                        FilterChip(
                            selected = aiAspectRatio == "16:9",
                            onClick = { aiAspectRatio = "16:9" },
                            label = { Text("16:9 (YouTube)") }
                        )
                    }
                    if (isGeneratingAi) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(10.dp))
                            Text("جاري توليد المقطع من الخادم...", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    enabled = aiPrompt.isNotBlank() && !isGeneratingAi,
                    onClick = {
                        isGeneratingAi = true
                        statusMessage = ""
                        scope.launch {
                            val resultUri = requestAiVideoGeneration(
                                context = context,
                                prompt = aiPrompt.trim(),
                                aspectRatio = aiAspectRatio
                            )
                            isGeneratingAi = false
                            if (resultUri != null) {
                                selectedVideoUri = resultUri
                                trimRange = 0f..1f
                                playbackSpeed = 1.0f
                                showAiDialog = false
                                statusMessage = "تم توليد المقطع بنجاح! يمكنك الآن قصه وتعديله."
                            } else {
                                Toast.makeText(
                                    context,
                                    "تعذر توليد الفيديو، تحقق من اتصال السيرفر",
                                    Toast.LENGTH_LONG
                                ).show()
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

    Scaffold(
        topBar = {
            @kotlin.OptIn(ExperimentalMaterial3Api::class)
            TopAppBar(
                title = { Text("Zevorix Video Studio", fontWeight = FontWeight.Bold) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Default.ArrowBack, contentDescription = "رجوع")
                    }
                },
                actions = {
                    TextButton(onClick = { showAiDialog = true }) {
                        Icon(Icons.Default.AutoAwesome, contentDescription = null)
                        Spacer(Modifier.width(4.dp))
                        Text("توليد AI")
                    }
                }
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(16.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // 1. معاينة الفيديو
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(230.dp)
                    .clip(RoundedCornerShape(16.dp))
                    .background(MaterialTheme.colorScheme.surfaceVariant),
                contentAlignment = Alignment.Center
            ) {
                if (selectedVideoUri != null) {
                    AndroidView(
                        factory = { ctx ->
                            PlayerView(ctx).apply {
                                player = exoPlayer
                                useController = true
                            }
                        },
                        modifier = Modifier.fillMaxSize()
                    )
                } else {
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
            }

            // 2. أزرار الاستيراد والتوليد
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

            if (selectedVideoUri != null) {
                // 3. قص الفيديو (Trim)
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text("قص الفيديو (Trim)", fontWeight = FontWeight.SemiBold)
                        val startSec = ((trimRange.start * videoDurationMs) / 1000f).toInt()
                        val endSec = ((trimRange.endInclusive * videoDurationMs) / 1000f).toInt()
                        Text(
                            text = "من $startSec ثانية إلى $endSec ثانية",
                            style = MaterialTheme.typography.bodySmall
                        )
                        RangeSlider(
                            value = trimRange,
                            onValueChange = { range ->
                                trimRange = range
                                val seekPos = (range.start * videoDurationMs).toLong()
                                exoPlayer.seekTo(seekPos)
                            },
                            valueRange = 0f..1f
                        )
                    }
                }

                // 4. التحكم بالسرعة
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text("سرعة التشغيل والتصدير: ${playbackSpeed}x", fontWeight = FontWeight.SemiBold)
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(0.5f, 1.0f, 1.5f, 2.0f).forEach { speed ->
                                FilterChip(
                                    selected = playbackSpeed == speed,
                                    onClick = { playbackSpeed = speed },
                                    label = { Text("${speed}x") }
                                )
                            }
                        }
                    }
                }

                // 5. إضافة نص على الفيديو
                OutlinedTextField(
                    value = overlayText,
                    onValueChange = { overlayText = it },
                    label = { Text("نص يظهر على الفيديو (اختياري)") },
                    leadingIcon = { Icon(Icons.Default.Title, contentDescription = null) },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp)
                )

                // 6. كتم الصوت الأصلي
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

                // 7. تصدير MP4
                Button(
                    onClick = {
                        val uri = selectedVideoUri ?: return@Button
                        isExporting = true
                        statusMessage = "جاري معالجة وتصدير الفيديو..."
                        exportEditedVideo(
                            context = context,
                            sourceUri = uri,
                            startMs = (trimRange.start * videoDurationMs).toLong(),
                            endMs = if (videoDurationMs > 0) (trimRange.endInclusive * videoDurationMs).toLong() else 0L,
                            text = overlayText.trim(),
                            speed = playbackSpeed,
                            removeAudio = removeOriginalAudio,
                            onSuccess = { savedPath ->
                                isExporting = false
                                statusMessage = "تم الحفظ بنجاح في الاستوديو!"
                                Toast.makeText(context, "تم حفظ الفيديو: $savedPath", Toast.LENGTH_LONG).show()
                            },
                            onError = { err ->
                                isExporting = false
                                statusMessage = "خطأ أثناء التصدير: $err"
                            }
                        )
                    },
                    enabled = !isExporting,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(52.dp),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    if (isExporting) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(22.dp),
                            color = MaterialTheme.colorScheme.onPrimary,
                            strokeWidth = 2.dp
                        )
                        Spacer(Modifier.width(10.dp))
                        Text("جاري التصدير...")
                    } else {
                        Icon(Icons.Default.DownloadDone, contentDescription = null)
                        Spacer(Modifier.width(8.dp))
                        Text("تصدير وحفظ الفيديو (MP4)", fontWeight = FontWeight.Bold)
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

private suspend fun requestAiVideoGeneration(
    context: Context,
    prompt: String,
    aspectRatio: String
): Uri? = withContext(Dispatchers.IO) {
    try {
        val serverUrl = BuildConfig.VIDEO_SERVER_URL.ifBlank {
            "https://voiceassistantfinal-1.onrender.com/generate-video"
        }
        val url = URL(serverUrl)
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            setRequestProperty("Content-Type", "application/json; charset=UTF-8")
            connectTimeout = 30000
            readTimeout = 120000
            doOutput = true
        }

        val payload = JSONObject().apply {
            put("prompt", prompt)
            put("aspect_ratio", aspectRatio)
        }
        conn.outputStream.use { os ->
            os.write(payload.toString().toByteArray(Charsets.UTF_8))
        }

        if (conn.responseCode !in 200..299) return@withContext null
        val responseBody = conn.inputStream.bufferedReader().use { it.readText() }
        val json = JSONObject(responseBody)
        val videoUrl = json.optString("videoUrl")
            .ifBlank { json.optString("url") }
            .ifBlank { json.optString("output") }

        if (videoUrl.isBlank()) return@withContext null

        val outFile = File(context.cacheDir, "ai_generated_${System.currentTimeMillis()}.mp4")
        URL(videoUrl).openStream().use { input ->
            outFile.outputStream().use { output ->
                input.copyTo(output)
            }
        }
        Uri.fromFile(outFile)
    } catch (e: Exception) {
        e.printStackTrace()
        null
    }
}

@OptIn(UnstableApi::class)
private fun exportEditedVideo(
    context: Context,
    sourceUri: Uri,
    startMs: Long,
    endMs: Long,
    text: String,
    speed: Float,
    removeAudio: Boolean,
    onSuccess: (String) -> Unit,
    onError: (String) -> Unit
) {
    val tempFile = File(context.cacheDir, "zevorix_edit_${System.currentTimeMillis()}.mp4")

    val mediaItemBuilder = MediaItem.Builder().setUri(sourceUri)
    if (endMs > startMs && endMs > 0L) {
        mediaItemBuilder.setClippingConfiguration(
            MediaItem.ClippingConfiguration.Builder()
                .setStartPositionMs(startMs)
                .setEndPositionMs(endMs)
                .build()
        )
    }

    val videoEffects = mutableListOf<Effect>()
    if (speed != 1.0f) {
        videoEffects.add(SpeedChangeEffect(speed))
    }
    if (text.isNotEmpty()) {
        val spannable = SpannableString(text).apply {
            setSpan(ForegroundColorSpan(Color.WHITE), 0, text.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        val textOverlay = TextOverlay.createStaticTextOverlay(spannable)
        val overlays = ImmutableList.of<TextureOverlay>(textOverlay)
        videoEffects.add(OverlayEffect(overlays))
    }

    val editedMediaItem = EditedMediaItem.Builder(mediaItemBuilder.build())
        .setRemoveAudio(removeAudio)
        .setEffects(Effects(emptyList(), videoEffects))
        .build()

    val transformer = Transformer.Builder(context)
        .addListener(object : Transformer.Listener {
            override fun onCompleted(composition: Composition, exportResult: ExportResult) {
                val savedLocation = saveTempFileToGallery(context, tempFile)
                tempFile.delete()
                onSuccess(savedLocation)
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

    transformer.start(editedMediaItem, tempFile.absolutePath)
}

private fun saveTempFileToGallery(context: Context, tempFile: File): String {
    val fileName = "Zevorix_${System.currentTimeMillis()}.mp4"
    val values = ContentValues().apply {
        put(MediaStore.Video.Media.DISPLAY_NAME, fileName)
        put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/ZevorixStudio")
        }
    }

    val resolver = context.contentResolver
    val uri = resolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values)
    if (uri != null) {
        resolver.openOutputStream(uri)?.use { out ->
            tempFile.inputStream().use { input ->
                input.copyTo(out)
            }
        }
        return "Movies/ZevorixStudio/$fileName"
    }
    return tempFile.absolutePath
}
"""
    with open(os.path.join(UI_SCREENS_DIR, "VideoStudioScreen.kt"), "w", encoding="utf-8") as f:
        f.write(screen_code)
    print("✅ Created VideoStudioScreen.kt")


def inject_manifest():
    if not os.path.exists(MANIFEST_PATH):
        sys.exit(f"❌ {MANIFEST_PATH} not found")
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    if "VideoStudioActivity" not in content:
        activity_tag = '        <activity android:name=".VideoStudioActivity" android:exported="false" />\n'
        content = content.replace("</application>", activity_tag + "    </application>", 1)
        with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
            f.write(content)
        print("✅ Registered VideoStudioActivity in AndroidManifest.xml")
    else:
        print("✅ VideoStudioActivity already in AndroidManifest.xml")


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
