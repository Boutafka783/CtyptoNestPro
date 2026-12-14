#!/usr/bin/env bash
# Zevorix bundle: recreates the files below in the repository root.
# Edit a file between its two markers. Usage: bash zevorix_bundle.sh
set -euo pipefail

# ===== FILE: AiChatService.kt =====
cat > AiChatService.kt <<'__ZVX_END_AiChatService_kt__'
package com.example.voiceassistant.data

import android.util.Base64
import android.util.Log
import com.example.voiceassistant.data.models.CodeBlock
import com.example.voiceassistant.viewmodel.AppLanguage
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Call
import okhttp3.Callback
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject

const val GEMINI_API_KEY = "AQ.Ab8RN6JMgxW9_1H8CqZYKDmu8sDG2wHtH13ZmMqI-kgO-a7-Cw"
const val OPENAI_API_KEY = ""
const val CLAUDE_API_KEY = ""

// الترتيب = الأسرع والأكثر استقراراً أولاً. نماذج gemini-1.5 أُوقفت نهائياً من Google (تعطي model not found)،
// لذلك لا تضعها هنا. نماذج Flash-Lite هي الأسرع، و gemini-3.8-flash الأذكى كخيار احتياطي.
val GEMINI_MODELS = listOf(
    "gemini-2.5-flash-lite",    // الأسرع والأكثر استقراراً
    "gemini-3.1-flash-lite",    // سريع وحديث
    "gemini-3.8-flash",         // الأحدث والأقوى (أبطأ قليلاً)
    "gemini-2.5-flash"          // احتياطي أخير
)
const val IMAGE_MODEL = "gemini-2.5-flash-image"

private const val GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/models/"
private const val OPENAI_BASE = "https://api.openai.com/v1/chat/completions"
private const val CLAUDE_BASE = "https://api.anthropic.com/v1/messages"

private val RETRY_CODES = setOf(429, 500, 502, 503, 504)
private const val MAX_HISTORY_MESSAGES = 12
private const val TAG = "AiChat"

// أقصى زمن إجمالي لسلسلة نماذج Gemini كلها: بعده تظهر رسالة خطأ بدل أن تبقى "جارٍ المعالجة" معلّقة.
private const val GEMINI_TOTAL_TIMEOUT_MS = 40_000L

// عند وجود ملف عمل (قراءة/تعديل كود) يتضمن الرد الملف كاملاً، لذلك نمنحه وقتاً أطول.
private const val EDIT_TOTAL_TIMEOUT_MS = 110_000L

enum class AiError { NOT_CONFIGURED, BAD_KEY, RATE_LIMIT, NETWORK, EMPTY, OTHER }

sealed class AiResult {
    data class Success(val text: String, val code: List<CodeBlock> = emptyList()) : AiResult()
    data class Error(val kind: AiError, val detail: String = "") : AiResult()
}

sealed class ImageResult {
    class Success(val bytes: ByteArray) : ImageResult()
    data class Error(val kind: AiError, val detail: String = "") : ImageResult()
}

/** The code file the user is working on: read once, then explained / edited over several requests. */
data class WorkingFile(
    val name: String,
    /** Uri of the original file (null = unknown, so the edit can only be copied or saved as new). */
    val uri: String?,
    val content: String
)

class AiChatService {

    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .writeTimeout(10, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .callTimeout(25, TimeUnit.SECONDS)   // حد أقصى لكل محاولة (نموذج) حتى لا يعلق الطلب
        .build()

    // للطلبات الثقيلة فقط (توليد الصور / تحليل الملفات): تحتاج وقتاً أطول من الدردشة العادية.
    private val longClient: OkHttpClient = client.newBuilder()
        .readTimeout(90, TimeUnit.SECONDS)
        .callTimeout(100, TimeUnit.SECONDS)
        .build()

    // نماذج رجعت 404 (غير موجودة/متوقفة): نتجاوزها في بقية الجلسة بدل إعادة تجربتها كل مرة.
    private val unavailableModels: MutableSet<String> = java.util.concurrent.ConcurrentHashMap.newKeySet()

    private fun activeModels(): List<String> =
        GEMINI_MODELS.filter { it !in unavailableModels }.ifEmpty { GEMINI_MODELS }

    private val history = ArrayList<Pair<String, String>>()
    private val lock = Any()

    /** While set, its content is sent with every request so the AI can read and edit it. */
    @Volatile
    var workingFile: WorkingFile? = null

    fun isConfigured(): Boolean = GEMINI_API_KEY.isNotBlank() || OPENAI_API_KEY.isNotBlank() || CLAUDE_API_KEY.isNotBlank()

    fun clearHistory() {
        synchronized(lock) { history.clear() }
    }

    suspend fun ask(text: String, lang: AppLanguage): AiResult = withContext(Dispatchers.IO) {
        if (!isConfigured()) return@withContext AiResult.Error(AiError.NOT_CONFIGURED)

        val trace = ArrayList<String>()
        var lastError: AiResult.Error = AiResult.Error(AiError.OTHER, "No models tried")

        if (GEMINI_API_KEY.isNotBlank()) {
            var timedOut = true
            val editing = workingFile != null
            val totalTimeout = if (editing) EDIT_TOTAL_TIMEOUT_MS else GEMINI_TOTAL_TIMEOUT_MS
            // للتعديل على الكود نفضّل النماذج الأقوى (غير lite) أولاً.
            val models = if (editing) activeModels().sortedBy { if (it.contains("lite")) 1 else 0 } else activeModels()
            val geminiResult: AiResult? = withTimeoutOrNull(totalTimeout) {
                for (modelName in models) {
                    val started = System.currentTimeMillis()
                    val result = askGeminiModel(modelName, text, lang)
                    val took = System.currentTimeMillis() - started
                    if (result is AiResult.Success) {
                        Log.i(TAG, "$modelName OK in ${took}ms")
                        timedOut = false
                        return@withTimeoutOrNull result
                    }
                    if (result is AiResult.Error) {
                        val line = "$modelName ${took}ms ${result.kind} ${result.detail}".take(140)
                        Log.w(TAG, line)   // Logcat: فلتر AiChat
                        trace.add(line)
                        lastError = result
                        if (result.kind == AiError.BAD_KEY || result.kind == AiError.NOT_CONFIGURED) break
                    }
                }
                timedOut = false
                null
            }
            if (geminiResult is AiResult.Success) return@withContext geminiResult
            val summary = trace.joinToString(" | ").take(400)
            lastError = if (timedOut) {
                AiResult.Error(AiError.NETWORK, "timeout ${totalTimeout / 1000}s | $summary")
            } else {
                lastError.copy(detail = summary.ifBlank { lastError.detail })
            }
        }

        if (OPENAI_API_KEY.isNotBlank()) {
            val result = askChatGPT(text, lang)
            if (result is AiResult.Success) return@withContext result
            if (result is AiResult.Error) lastError = result
        }

        if (CLAUDE_API_KEY.isNotBlank()) {
            val result = askClaude(text, lang)
            if (result is AiResult.Success) return@withContext result
            if (result is AiResult.Error) lastError = result
        }

        return@withContext lastError
    }

    private suspend fun askGeminiModel(modelName: String, text: String, lang: AppLanguage): AiResult {
        try {
            val json = buildGeminiBody(text, lang).toString()
            val request = Request.Builder()
                .url("$GEMINI_BASE$modelName:generateContent")
                .header("x-goog-api-key", GEMINI_API_KEY)
                .post(json.toRequestBody("application/json; charset=utf-8".toMediaType()))
                .build()

            (if (workingFile != null) longClient else client).newCall(request).await().use { response ->
                val raw = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    if (response.code == 404) unavailableModels.add(modelName)
                    return AiResult.Error(kindForGemini(response.code, raw), apiError(response.code, raw))
                }
                val full = extractGeminiText(raw)
                if (full.isBlank()) return AiResult.Error(AiError.EMPTY)
                val (spoken, rawCode) = splitCode(full, lang)
                val code = applyEdit(rawCode)
                // The edited file already lives in the system prompt, so history only keeps the short summary.
                remember(text, if (code.any { it.isEdit }) spoken else full)
                return AiResult.Success(spoken, code)
            }
        } catch (e: IOException) {
            return AiResult.Error(AiError.NETWORK, e.toString().take(160))
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return AiResult.Error(AiError.OTHER, e.toString().take(160))
        }
    }

    private suspend fun askChatGPT(text: String, lang: AppLanguage): AiResult {
        try {
            val json = JSONObject()
                .put("model", "gpt-4o-mini")
                .put("messages", JSONArray().put(JSONObject().put("role", "user").put("content", text)))
                .toString()
            val request = Request.Builder()
                .url(OPENAI_BASE)
                .header("Authorization", "Bearer $OPENAI_API_KEY")
                .post(json.toRequestBody("application/json".toMediaType()))
                .build()
            client.newCall(request).await().use { response ->
                val raw = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    return AiResult.Error(if (response.code == 401) AiError.BAD_KEY else AiError.OTHER, "HTTP ${response.code}")
                }
                val full = JSONObject(raw).getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content")
                val (spoken, code) = splitCode(full, lang)
                return AiResult.Success(spoken, code)
            }
        } catch (e: Exception) {
            return AiResult.Error(AiError.NETWORK, e.toString().take(160))
        }
    }

    private suspend fun askClaude(text: String, lang: AppLanguage): AiResult {
        try {
            val json = JSONObject()
                .put("model", "claude-3-haiku-20240307")
                .put("max_tokens", 4096)
                .put("messages", JSONArray().put(JSONObject().put("role", "user").put("content", text)))
                .toString()
            val request = Request.Builder()
                .url(CLAUDE_BASE)
                .header("x-api-key", CLAUDE_API_KEY)
                .header("anthropic-version", "2023-06-01")
                .post(json.toRequestBody("application/json".toMediaType()))
                .build()
            client.newCall(request).await().use { response ->
                val raw = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    return AiResult.Error(if (response.code == 401) AiError.BAD_KEY else AiError.OTHER, "HTTP ${response.code}")
                }
                val full = JSONObject(raw).getJSONArray("content").getJSONObject(0).getString("text")
                val (spoken, code) = splitCode(full, lang)
                return AiResult.Success(spoken, code)
            }
        } catch (e: Exception) {
            return AiResult.Error(AiError.NETWORK, e.toString().take(160))
        }
    }

    suspend fun generateImage(prompt: String): ImageResult = withContext(Dispatchers.IO) {
        if (GEMINI_API_KEY.isBlank()) return@withContext ImageResult.Error(AiError.NOT_CONFIGURED)
        try {
            val json = JSONObject()
                .put("contents", JSONArray().put(turn("user", prompt)))
                .put("generationConfig", JSONObject().put("responseModalities", JSONArray().put("TEXT").put("IMAGE")))
                .toString()
            val request = Request.Builder()
                .url("$GEMINI_BASE$IMAGE_MODEL:generateContent")
                .header("x-goog-api-key", GEMINI_API_KEY)
                .post(json.toRequestBody("application/json; charset=utf-8".toMediaType()))
                .build()
            longClient.newCall(request).await().use { response ->
                val raw = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    return@withContext ImageResult.Error(kindForGemini(response.code, raw), apiError(response.code, raw))
                }
                val parts = JSONObject(raw).optJSONArray("candidates")?.optJSONObject(0)?.optJSONObject("content")?.optJSONArray("parts")
                    ?: return@withContext ImageResult.Error(AiError.EMPTY)
                for (i in 0 until parts.length()) {
                    val part = parts.optJSONObject(i) ?: continue
                    val inline = part.optJSONObject("inlineData") ?: part.optJSONObject("inline_data")
                    val data = inline?.optString("data").orEmpty()
                    if (data.isNotBlank()) return@withContext ImageResult.Success(Base64.decode(data, Base64.DEFAULT))
                }
                return@withContext ImageResult.Error(AiError.EMPTY)
            }
        } catch (e: Exception) {
            return@withContext ImageResult.Error(AiError.NETWORK, e.toString().take(160))
        }
    }

    /** تنفيذ الطلب بشكل قابل للإلغاء: عند انتهاء المهلة أو إلغاء الكوروتين يُقطع الاتصال فعلاً. */
    private suspend fun Call.await(): Response = suspendCancellableCoroutine { cont ->
        cont.invokeOnCancellation { cancel() }
        enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                if (cont.isActive) cont.resumeWithException(e)
            }

            override fun onResponse(call: Call, response: Response) {
                cont.resume(response)
            }
        })
    }

    private fun kindForGemini(code: Int, raw: String): AiError = when (code) {
        401, 403 -> AiError.BAD_KEY
        400 -> if (raw.contains("API key", ignoreCase = true)) AiError.BAD_KEY else AiError.OTHER
        429 -> AiError.RATE_LIMIT
        else -> AiError.OTHER
    }

    private fun apiError(code: Int, raw: String): String {
        val msg = try { JSONObject(raw).optJSONObject("error")?.optString("message").orEmpty() } catch (e: Exception) { "" }
        return "HTTP $code: " + msg.replace("\n", " ").take(200)
    }

    /** Sends a question together with one attached file (image, PDF or text) to Gemini. */
    suspend fun askWithFile(
        text: String,
        lang: AppLanguage,
        mime: String,
        name: String,
        bytes: ByteArray
    ): AiResult = withContext(Dispatchers.IO) {
        if (!isConfigured()) return@withContext AiResult.Error(AiError.NOT_CONFIGURED)

        val isMedia = mime.startsWith("image/") || mime == "application/pdf"
        val parts = JSONArray()
        if (isMedia) {
            parts.put(JSONObject().put("text", text))
            parts.put(
                JSONObject().put(
                    "inline_data",
                    JSONObject()
                        .put("mime_type", mime)
                        .put("data", java.util.Base64.getEncoder().encodeToString(bytes))
                )
            )
        } else {
            // Any other file is sent as plain text, so it must be valid UTF-8 and reasonably small.
            if (bytes.size > 1_000_000) {
                return@withContext AiResult.Error(AiError.OTHER, lang.tr("الملف النصي كبير جداً.", "Text file is too large."))
            }
            val decoded = try {
                Charsets.UTF_8.newDecoder()
                    .onMalformedInput(java.nio.charset.CodingErrorAction.REPORT)
                    .decode(java.nio.ByteBuffer.wrap(bytes))
                    .toString()
            } catch (e: java.nio.charset.CharacterCodingException) {
                return@withContext AiResult.Error(AiError.OTHER, lang.tr("نوع هذا الملف غير مدعوم (الصور و PDF والملفات النصية فقط).", "This file type is not supported (images, PDF and text files only)."))
            }
            parts.put(JSONObject().put("text", "$text\n\n--- ${lang.tr("محتوى الملف", "File content")}: $name ---\n$decoded"))
        }

        try {
            val contents = JSONArray()
            synchronized(lock) {
                history.forEach { (role, t) -> contents.put(turn(role, t)) }
            }
            contents.put(JSONObject().put("role", "user").put("parts", parts))

            val body = JSONObject()
                .put(
                    "system_instruction",
                    JSONObject().put("parts", JSONArray().put(JSONObject().put("text", systemPrompt(lang))))
                )
                .put("contents", contents)
                .put("generationConfig", JSONObject().put("maxOutputTokens", 16384))

            val request = Request.Builder()
                .url("$GEMINI_BASE${GEMINI_MODELS.first()}:generateContent")
                .header("x-goog-api-key", GEMINI_API_KEY)
                .post(body.toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
                .build()

            longClient.newCall(request).execute().use { response ->
                val raw = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    return@withContext AiResult.Error(kindForGemini(response.code, raw), apiError(response.code, raw))
                }
                val full = extractGeminiText(raw)
                if (full.isBlank()) {
                    return@withContext AiResult.Error(AiError.EMPTY)
                }
                val (spoken, code) = splitCode(full, lang)
                remember("$text [$name]", full)
                AiResult.Success(spoken, code)
            }
        } catch (e: IOException) {
            AiResult.Error(AiError.NETWORK, e.toString().take(160))
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            AiResult.Error(AiError.OTHER, e.toString().take(160))
        }
    }

    private fun turn(role: String, text: String): JSONObject =
        JSONObject().put("role", role).put("parts", JSONArray().put(JSONObject().put("text", text)))

    private fun basePrompt(lang: AppLanguage): String = lang.tr(
        "أنت مساعد صوتي ذكي. أجب بالعربية وبإيجاز. إذا طلب المستخدم كوداً، اكتبه داخل كتلة markdown.",
        "You are a smart voice assistant. Answer briefly in English. If the user asks for code, provide it in a markdown block."
    )

    private fun editingRules(): String = """
        The user is working on the code file given below. You can read it, explain it, find bugs and edit it when asked.
        Rules:
        1. When asked to change, fix, add or refactor something, return the COMPLETE updated file (never only a snippet, never "rest unchanged") in exactly ONE code block. Write the word edit after the language on the opening fence, for example ```kotlin edit. Keep all unrelated code and formatting exactly as it was.
        2. Outside the code block write 1-3 short plain sentences saying what you changed. They are read aloud, so put no code or symbols there.
        3. If the user only asks a question or wants an explanation, answer in plain text and do NOT return the whole file.
        4. If the request is unclear, ask one short question instead of guessing.
        5. If the question is unrelated to this file, ignore the file.
    """.trimIndent()

    private fun systemPrompt(lang: AppLanguage): String {
        val base = basePrompt(lang)
        val file = workingFile ?: return base
        return base + "\n\n" + editingRules() +
            "\n\n=== BEGIN FILE: ${file.name} ===\n" + file.content + "\n=== END FILE ==="
    }

    private fun buildGeminiBody(text: String, lang: AppLanguage): JSONObject {
        val contents = JSONArray()
        synchronized(lock) { history.forEach { (role, t) -> contents.put(turn(role, t)) } }
        contents.put(turn("user", text))
        return JSONObject()
            .put("system_instruction", JSONObject().put("parts", JSONArray().put(JSONObject().put("text", systemPrompt(lang)))))
            .put("contents", contents)
            .put("generationConfig", JSONObject().put("maxOutputTokens", if (workingFile != null) 32768 else 8192))
    }

    private fun extractGeminiText(raw: String): String {
        val parts = JSONObject(raw).optJSONArray("candidates")?.optJSONObject(0)?.optJSONObject("content")?.optJSONArray("parts") ?: return ""
        val sb = StringBuilder()
        for (i in 0 until parts.length()) {
            parts.optJSONObject(i)?.optString("text")?.let { sb.append(it) }
        }
        return sb.toString().trim()
    }

    // group 1 = language, group 2 = extra words on the fence line (e.g. "edit"), group 3 = the code.
    private val fence = Regex("```([A-Za-z0-9+#._-]*)([^\\r\\n]*)\\r?\\n([\\s\\S]*?)```")

    private fun splitCode(full: String, lang: AppLanguage): Pair<String, List<CodeBlock>> {
        if (!full.contains("```")) return clean(full) to emptyList()
        val text = if (Regex("```").findAll(full).count() % 2 == 1) full + "\n```" else full
        val blocks = fence.findAll(text).map {
            CodeBlock(
                language = it.groupValues[1].lowercase(),
                content = it.groupValues[3].trimEnd(),
                isEdit = it.groupValues[2].contains("edit", ignoreCase = true)
            )
        }.toList()
        if (blocks.isEmpty()) return clean(full) to emptyList()
        var spoken = clean(fence.replace(text, " "))
        if (spoken.isBlank()) spoken = lang.tr("تفضل، هذا هو الكود.", "Here is the code.")
        return spoken to blocks
    }

    /**
     * If the answer holds the complete edited file, it becomes the new working file and the block is tagged
     * with the original file name / Uri so the UI can write it back. Short snippets are left untouched.
     */
    private fun applyEdit(blocks: List<CodeBlock>): List<CodeBlock> {
        val file = workingFile ?: return blocks
        val originalLines = file.content.lines().size
        val edited = blocks.firstOrNull { it.isEdit }
            ?: blocks.singleOrNull()?.takeIf { it.content.lines().size >= originalLines * 6 / 10 }
            ?: return blocks
        val trailing = if (file.content.endsWith("\n")) "\n" else ""
        workingFile = file.copy(content = edited.content + trailing)
        return blocks.map {
            if (it === edited) it.copy(isEdit = true, fileName = file.name, sourceUri = file.uri) else it
        }
    }

    private fun clean(text: String): String = text.replace("*", "").replace("#", "").replace("`", "").replace(Regex("\\n{2,}"), "\n").trim()

    private fun remember(userText: String, answer: String) {
        synchronized(lock) {
            history.add("user" to userText)
            history.add("model" to answer)
            while (history.size > MAX_HISTORY_MESSAGES) history.removeAt(0)
        }
    }
}
__ZVX_END_AiChatService_kt__

# ===== FILE: AiRouter.kt =====
cat > AiRouter.kt <<'__ZVX_END_AiRouter_kt__'
package com.zevorix.assistant

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow

class AiRouter(context: Context) {
    private val localAiService = LocalAiService(context)
    private val appContext = context.applicationContext

    // دالة للتحقق من توفر الإنترنت
    private fun isNetworkAvailable(): Boolean {
        val connectivityManager = appContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = connectivityManager.activeNetwork ?: return false
        val capabilities = connectivityManager.getNetworkCapabilities(network) ?: return false
        return capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
               capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
    }

    fun routeQuery(prompt: String): Flow<String> = flow {
        // إذا لم يكن هناك إنترنت، استخدم النموذج المحلي مباشرة
        if (!isNetworkAvailable()) {
            localAiService.generateStream(prompt).collect { chunk: String ->
                emit(chunk)
            }
            return@flow
        }

        // إذا كان هناك إنترنت، يمكنك هنا استدعاء الخدمة السحابية (AiChatService)
        // أو الاستمرار في استخدام المحلي حسب رغبتك.
        // مثال: استخدام المحلي فقط:
        localAiService.generateStream(prompt).collect { chunk: String ->
            emit(chunk)
        }
    }
}
__ZVX_END_AiRouter_kt__
truncate -s -1 AiRouter.kt

# ===== FILE: LocalAiService.kt =====
cat > LocalAiService.kt <<'__ZVX_END_LocalAiService_kt__'
package com.zevorix.assistant

import android.content.Context
import android.os.Environment
import com.google.mediapipe.tasks.genai.llminference.LlmInference
import com.google.mediapipe.tasks.genai.llminference.LlmInferenceSession
import com.google.mediapipe.tasks.genai.llminference.ProgressListener
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.callbackFlow // ✅ تمت إضافة هذا الاستيراد
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.launch // ✅ تمت إضافة هذا الاستيراد
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileNotFoundException
import java.util.concurrent.Executor

/** إعدادات النموذج المحلي. */
data class LocalAiConfig(
    val modelFileName: String = "gemma-2b-it-cpu-int4.bin",
    val maxTokens: Int = 1024,
    val temperature: Float = 0.7f,
    val topK: Int = 40,
    val randomSeed: Int = 0,
    val backend: LlmInference.Backend = LlmInference.Backend.CPU,
    val promptTemplate: (String) -> String = { userText ->
        "<start_of_turn>user\n$userText<end_of_turn>\n<start_of_turn>model\n"
    },
)

sealed interface LocalAiState {
    data object Unloaded : LocalAiState
    data object Loading : LocalAiState
    data object Ready : LocalAiState
    data class Error(val message: String) : LocalAiState
}

class LocalAiService(
    context: Context,
    private val config: LocalAiConfig = LocalAiConfig(),
) {
    private val appContext = context.applicationContext

    private val loadMutex = Mutex()
    private val inferenceMutex = Mutex()

    @Volatile
    private var llm: LlmInference? = null

    private val _state = MutableStateFlow<LocalAiState>(LocalAiState.Unloaded)
    val state: StateFlow<LocalAiState> = _state.asStateFlow()

    val isReady: Boolean get() = llm != null

    suspend fun load(): Result<Unit> = loadMutex.withLock {
        if (llm != null) return@withLock Result.success(Unit)
        withContext(Dispatchers.IO) {
            _state.value = LocalAiState.Loading
            runCatching {
                val modelFile = resolveModelFile()
                val options = LlmInference.LlmInferenceOptions.builder()
                    .setModelPath(modelFile.absolutePath)
                    .setMaxTokens(config.maxTokens)
                    .setPreferredBackend(config.backend)
                    .build()
                llm = LlmInference.createFromOptions(appContext, options)
                _state.value = LocalAiState.Ready
            }.onFailure {
                llm = null
                _state.value = LocalAiState.Error(it.message ?: "فشل تحميل النموذج")
            }
        }
    }

    suspend fun generate(
        prompt: String,
        temperature: Float = config.temperature,
        topK: Int = config.topK,
    ): String = withContext(Dispatchers.IO) {
        generateStream(prompt, temperature, topK).toList().joinToString("")
    }

    fun generateStream(
        prompt: String,
        temperature: Float = config.temperature,
        topK: Int = config.topK,
    ): Flow<String> = callbackFlow {
        // ✅ نستخدم launch لأن callbackFlow ليست دالة معلقة، لكنها توفر نطاق كوروتين
        launch {
            load().getOrThrow()
            val engine = checkNotNull(llm) { "النموذج غير محمّل" }

            inferenceMutex.withLock {
                val sessionOptions = LlmInferenceSession.LlmInferenceSessionOptions.builder()
                    .setTemperature(temperature)
                    .setTopK(topK)
                    .setRandomSeed(config.randomSeed)
                    .build()
                val session = LlmInferenceSession.createFromOptions(engine, sessionOptions)

                try {
                    session.addQueryChunk(config.promptTemplate(prompt))

                    val future = session.generateResponseAsync(
                        ProgressListener { partial, done ->
                            if (!partial.isNullOrEmpty()) {
                                trySend(partial)
                            }
                            if (done) {
                                close()
                            }
                        }
                    )
                    future.addListener(
                        {
                            try {
                                future.get()
                            } catch (e: Exception) {
                                if (e !is CancellationException) close(e)
                            }
                        },
                        Executor { it.run() }
                    )

                    awaitClose {
                        // إغلاق سليم بدون أخطاء
                    }
                } finally {
                    runCatching { session.close() }
                }
            }
        }
    }

    fun release() {
        runCatching { llm?.close() }
        llm = null
        _state.value = LocalAiState.Unloaded
    }

    private fun resolveModelFile(): File {
        // 1. البحث في مجلد "voice assistant 2" في التخزين العام/الخارجي
        val externalDir = File(Environment.getExternalStorageDirectory(), "voice assistant 2")
        val target = File(externalDir, config.modelFileName)
        if (target.exists() && target.length() > 0) {
            return target
        }

        // 2. البحث في مسار التطبيق الداخلي (مجلد models)
        val internalDir = File(appContext.filesDir, "models")
        val internalTarget = File(internalDir, config.modelFileName)
        if (internalTarget.exists() && internalTarget.length() > 0) {
            return internalTarget
        }

        // 3. البحث في مسار التطبيق الداخلي مباشرة
        val directInternal = File(appContext.filesDir, config.modelFileName)
        if (directInternal.exists() && directInternal.length() > 0) {
            return directInternal
        }

        throw FileNotFoundException(
            "ملف النموذج ${config.modelFileName} غير موجود في مجلد 'voice assistant 2' ولا في مسار التطبيق الداخلي."
        )
    }
}
__ZVX_END_LocalAiService_kt__

# ===== FILE: MainViewModel.kt =====
cat > MainViewModel.kt <<'__ZVX_END_MainViewModel_kt__'
package com.zevorix.assistant

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

class MainViewModel(application: Application) : AndroidViewModel(application) {
    private val localAiService = LocalAiService(application)

    private val _uiState = MutableStateFlow("")
    val uiState: StateFlow<String> = _uiState.asStateFlow()

    fun askLocalAi(prompt: String) {
        viewModelScope.launch {
            try {
                _uiState.value = "جاري التفكير محلياً..."
                val fullResponse = StringBuilder()
                localAiService.generateStream(prompt).collectLatest { chunk ->
                    fullResponse.append(chunk)
                    _uiState.value = fullResponse.toString()
                }
            } catch (e: Exception) {
                _uiState.value = "حدث خطأ: ${e.localizedMessage}"
            }
        }
    }
}
__ZVX_END_MainViewModel_kt__

# ===== FILE: bridge_patch.py =====
cat > bridge_patch.py <<'__ZVX_END_bridge_patch_py__'
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bridge_patch.py — الجسر (الميكاترونكس)
يربط مختبر الإلكترونيات بمختبر الميكانيكا عبر SharedPreferences.
آمن للتشغيل المتكرر. ينشئ نسخ احتياطية .bak
"""
import os, re, shutil, sys

ROOT = os.environ.get("PROJECT_DIR", ".")


def discover_package():
    """اكتشاف الحزمة حسب إعدادات المشروع، مع إبقاء القيمة القديمة كخيار احتياطي."""
    # 1) متغير البيئة APP_PACKAGE
    value = os.environ.get("APP_PACKAGE", "").strip()
    if value:
        return value

    # 2) namespace أو applicationId من Gradle
    gradle_files = [
        os.path.join(ROOT, "app", "build.gradle.kts"),
        os.path.join(ROOT, "app", "build.gradle"),
        os.path.join(ROOT, "build.gradle.kts"),
        os.path.join(ROOT, "build.gradle"),
    ]
    for gradle_file in gradle_files:
        if not os.path.isfile(gradle_file):
            continue
        with open(gradle_file, "r", encoding="utf-8") as f:
            content = f.read()
        for key in ("namespace", "applicationId"):
            match = re.search(
                "\\b" + key + "\\s*(?:=\\s*)?[\\\"']([A-Za-z_][A-Za-z0-9_.]*)[\\\"']",
                content
            )
            if match:
                return match.group(1)

    # 3) package من AndroidManifest.xml
    manifest = os.path.join(ROOT, "app", "src", "main", "AndroidManifest.xml")
    if os.path.isfile(manifest):
        with open(manifest, "r", encoding="utf-8") as f:
            match = re.search("\\bpackage\\s*=\\s*[\\\"']([^\\\"']+)[\\\"']", f.read())
        if match:
            return match.group(1).strip()

    # 4) fallback
    return "com.zevorix.assistant"


PACKAGE_NAME = discover_package()
PKG_DIR = os.path.join(ROOT, "app", "src", "main", "java", *PACKAGE_NAME.split("."))
ASSETS_DIR = os.path.join(ROOT, "app", "src", "main", "assets")
CIRCUIT_HTML = os.path.join(ASSETS_DIR, "circuit_sim.html")
MECH_HTML = os.path.join(ASSETS_DIR, "mech_sim.html")
CIRCUIT_KT = os.path.join(PKG_DIR, "CircuitSimulatorActivity.kt")
MECH_KT = os.path.join(PKG_DIR, "MechSimulatorActivity.kt")
ROBOT_KT = os.path.join(PKG_DIR, "RobotStudioActivity.kt")

def die(m): sys.exit("bridge_patch.py: " + m)
def read(p):
    if not os.path.isfile(p): die("لم أجد: " + p)
    with open(p, "r", encoding="utf-8", newline="") as f: return f.read()
def write(p, t):
    with open(p, "w", encoding="utf-8", newline="\n") as f: f.write(t)

def patch(text, old, new, mark, label, stats):
    if mark in text:
        print("   = تخطّي %s (مُطبَّق)" % label); stats["skip"] += 1; return text
    n = text.count(old)
    if n == 0:
        print("   ✗ فشل %s: لم أجد الكتلة" % label); stats["fail"] += 1; return text
    if n > 1:
        print("   ✗ فشل %s: وُجدت %d مرات" % (label, n)); stats["fail"] += 1; return text
    print("   + %s" % label); stats["ok"] += 1
    return text.replace(old, new, 1)

def main():
    stats = {"ok": 0, "skip": 0, "fail": 0, "warn": 0}

    for p in [CIRCUIT_HTML, MECH_HTML, CIRCUIT_KT, MECH_KT]:
        if os.path.isfile(p): shutil.copy2(p, p + ".bak")
    print(">> نسخ احتياطية: *.bak"); print()

    # ═══ 1. Circuit HTML: publishBridge() ═══
    ch = read(CIRCUIT_HTML)
    old = "function measureResistance(keyA, keyB) {"
    new = """function publishBridge() {
  if (!(window.Android && Android.saveBridgeState)) return;
  try {
    if (!sim || !sim.ok) { Android.saveBridgeState('{}'); return; }
    var list = [];
    comps.forEach(function(c) {
      if (c.type === 'motor') {
        list.push({ id: c.id, on: Math.abs(sim.I[c.id]) > 0.001, v: Math.abs(sim.V[c.id]) });
      }
    });
    Android.saveBridgeState(JSON.stringify({ motors: list, ts: Date.now() }));
  } catch (e) {}
}

function measureResistance(keyA, keyB) {"""
    ch = patch(ch, old, new, "function publishBridge()",
               "circuit HTML: دالة publishBridge", stats)

    # ═══ 2. Circuit HTML: استدعاء من recompute ═══
    old2 = """  if (!fast) updateTools();
  updateSound();
  if (!fast) { draw(); scheduleSave(); }"""
    new2 = """  if (!fast) updateTools();
  updateSound();
  publishBridge();
  if (!fast) { draw(); scheduleSave(); }"""
    ch = patch(ch, old2, new2, "publishBridge();\n  if (!fast)",
               "circuit HTML: استدعاء publishBridge", stats)
    if stats["fail"] == 0: write(CIRCUIT_HTML, ch)

    # ═══ 3. Circuit Kotlin: saveBridgeState ═══
    ck = read(CIRCUIT_KT)
    old3 = '''        @JavascriptInterface fun loadState(): String = prefs.getString("state", "") ?: ""'''
    new3 = '''        @JavascriptInterface fun loadState(): String = prefs.getString("state", "") ?: ""

        @JavascriptInterface
        fun saveBridgeState(json: String) {
            if (json.length < 20000) {
                getSharedPreferences("mech_bridge", android.content.Context.MODE_PRIVATE).edit().putString("state", json).apply()
            }
        }'''
    ck = patch(ck, old3, new3, "fun saveBridgeState",
               "circuit Kotlin: saveBridgeState", stats)
    if stats["fail"] == 0: write(CIRCUIT_KT, ck)

    # ═══ 4. Mech Kotlin: loadBridgeState + saveState + loadState ═══
    mk = read(MECH_KT)
    old4 = """        @JavascriptInterface
        fun close() { runOnUiThread { finish() } }"""
    # 🚨 تم إصلاح هذا الجزء بتحويل الدوال إلى Block Body 🚨
    new4 = """        @JavascriptInterface
        fun close() { runOnUiThread { finish() } }

        @JavascriptInterface
        fun loadBridgeState(): String {
            return getSharedPreferences("mech_bridge", android.content.Context.MODE_PRIVATE).getString("state", "") ?: ""
        }

        @JavascriptInterface
        fun saveState(json: String) {
            if (json.length < 500000) {
                getSharedPreferences("mech_lab", android.content.Context.MODE_PRIVATE).edit().putString("state", json).apply()
            }
        }

        @JavascriptInterface
        fun loadState(): String {
            return getSharedPreferences("mech_lab", android.content.Context.MODE_PRIVATE).getString("state", "") ?: ""
        }"""
    mk = patch(mk, old4, new4, "fun loadBridgeState",
               "mech Kotlin: loadBridgeState + saveState + loadState", stats)
    if stats["fail"] == 0: write(MECH_KT, mk)

    # ═══ 5. Mech HTML: زر ربط ═══
    mh = read(MECH_HTML)
    old5 = """  <button id="btnPause" onclick="togglePause()">⏸</button>"""
    new5 = """  <button id="btnBridge" onclick="toggleBridge()">🔗 ربط</button>
  <button id="btnPause" onclick="togglePause()">⏸</button>"""
    mh = patch(mh, old5, new5, 'id="btnBridge"',
               "mech HTML: زر ربط", stats)

    # ═══ 6. Mech HTML: متغيرات ═══
    old6 = "var busy = false, busyTimer = null, last = 0, acc = 0;"
    new6 = """var busy = false, busyTimer = null, last = 0, acc = 0;
var bridgeOn = false, bridgeLastPoll = 0;"""
    mh = patch(mh, old6, new6, "var bridgeOn = false",
               "mech HTML: متغيرات bridge", stats)

    # ═══ 7. Mech HTML: toggleBridge + pollBridge ═══
    old7 = """function togglePause() {
  paused = !paused;
  document.getElementById("btnPause").textContent = paused ? "▶" : "⏸";
}"""
    new7 = """function togglePause() {
  paused = !paused;
  document.getElementById("btnPause").textContent = paused ? "▶" : "⏸";
}

function toggleBridge() {
  bridgeOn = !bridgeOn;
  var b = document.getElementById("btnBridge");
  if (b) { b.className = bridgeOn ? "primary" : ""; b.textContent = bridgeOn ? "🔗 متصل" : "🔗 ربط"; }
}

function pollBridge(now) {
  if (!bridgeOn) return;
  if (now - bridgeLastPoll < 200) return;
  bridgeLastPoll = now;
  if (!(window.Android && Android.loadBridgeState)) return;
  try {
    var raw = Android.loadBridgeState();
    if (!raw || raw === "{}") return;
    var data = JSON.parse(raw);
    var motors = data.motors || [];
    var anyOn = false, maxV = 0;
    for (var i = 0; i < motors.length; i++) {
      if (motors[i].on) { anyOn = true; if (motors[i].v > maxV) maxV = motors[i].v; }
    }
    var targetRpm = anyOn ? Math.min(300, Math.max(15, maxV * 15)) : 0;
    bodies.forEach(function(o) {
      if (o.type === "motor") {
        o.rpm = targetRpm;
        o.bridgeDriven = anyOn;
      }
    });
  } catch (e) {}
}"""
    mh = patch(mh, old7, new7, "function toggleBridge()",
               "mech HTML: toggleBridge + pollBridge", stats)

    # ═══ 8. Mech HTML: استدعاء pollBridge من loop ═══
    old8 = """function loop(t) {
  var dt = Math.min(0.05, ((t - last) / 1000) || 0);
  last = t;
  if (!paused) {"""
    new8 = """function loop(t) {
  var dt = Math.min(0.05, ((t - last) / 1000) || 0);
  last = t;
  pollBridge(t);
  if (!paused) {"""
    mh = patch(mh, old8, new8, "pollBridge(t);\n  if (!paused)",
               "mech HTML: استدعاء pollBridge في loop", stats)
    if stats["fail"] == 0: write(MECH_HTML, mh)


    # ═══ 9. Robot Kotlin: إضافة دوال الجسر والحفظ ═══
    if not os.path.isfile(ROBOT_KT):
        print("   = تخطّي robot Kotlin: الملف RobotStudioActivity.kt غير موجود")
        stats["skip"] += 1
    else:
        shutil.copy2(ROBOT_KT, ROBOT_KT + ".bak")
        rk = read(ROBOT_KT)
        robot_anchor = """    }

    private fun js(code: String) = runOnUiThread { web.evaluateJavascript(code, null) }"""
        robot_methods = """        // قراءة حالة المحركات القادمة من مختبر الإلكترونيات
        @JavascriptInterface
        fun loadBridgeState(): String {
            return getSharedPreferences("mech_bridge", android.content.Context.MODE_PRIVATE).getString("state", "") ?: ""
        }

        // حفظ واسترجاع حالة ورشة الروبوتات محلياً
        @JavascriptInterface
        fun saveState(json: String) {
            if (json.length < 500000) {
                getSharedPreferences("robot_lab", android.content.Context.MODE_PRIVATE).edit().putString("state", json).apply()
            }
        }

        @JavascriptInterface
        fun loadState(): String {
            return getSharedPreferences("robot_lab", android.content.Context.MODE_PRIVATE).getString("state", "") ?: ""
        }

    }

    private fun js(code: String) = runOnUiThread { web.evaluateJavascript(code, null) }"""
        if "fun loadBridgeState" in rk:
            print("   = تخطّي robot Kotlin: دوال الجسر موجودة مسبقاً")
            stats["skip"] += 1
        elif rk.count(robot_anchor) != 1:
            print("   ⚠ تحذير robot Kotlin: لم أجد موضع إدراج الدوال كما هو متوقع")
            stats["warn"] += 1
        else:
            rk = rk.replace(robot_anchor, robot_methods, 1)
            write(ROBOT_KT, rk)
            print("   + robot Kotlin: loadBridgeState + saveState + loadState")
            stats["ok"] += 1

        # ═══ 9b. Robot Kotlin: قبول استجابة JSON الخام من الخادم ═══
        # مهم: السطور هنا داخل Thread → try → use → askAi، فإزاحتها 24 مسافة
        old9b = """                        val text = json?.optString("text", "") ?: ""
                        if (r.isSuccessful && text.isNotEmpty()) {
                            reply(id, true, text)
                        } else {
                            reply(id, false, "")
                        }"""
        new9b = """                        val text = json?.optString("text", "") ?: ""
                        // الخادم قد يرجع JSON مباشراً (مثل {"action":"build",...}) بدون حقل text
                        val hasAction = try { json?.has("action") == true } catch (e: Exception) { false }
                        if (r.isSuccessful && hasAction) {
                            reply(id, true, raw)
                        } else if (r.isSuccessful && text.isNotEmpty()) {
                            reply(id, true, text)
                        } else if (r.isSuccessful && raw.trim().startsWith("{")) {
                            reply(id, true, raw)
                        } else {
                            reply(id, false, "")
                        }"""
        mark_9b = "hasAction"
        if mark_9b in rk:
            print("   = تخطّي robot Kotlin: معالجة JSON الخام موجودة مسبقاً")
            stats["skip"] += 1
        elif rk.count(old9b) != 1:
            print("   ⚠ تحذير robot Kotlin: لم أجد مقطع askAi المطلوب مطابقاً")
            stats["warn"] += 1
        else:
            rk = rk.replace(old9b, new9b, 1)
            write(ROBOT_KT, rk)
            print("   + robot Kotlin: إصلاح استجابة JSON الخام في askAi")
            stats["ok"] += 1

    print()
    print(">> النتيجة: %d مطبّق + %d متخطّى + %d تحذير + %d فشل." % (stats["ok"], stats["skip"], stats["warn"], stats["fail"]))
    if stats["fail"] > 0:
        print("   ⚠ لم يتم حفظ بعض الملفات. راجع الرسائل.")
        sys.exit(1)

if __name__ == "__main__":
    main()
__ZVX_END_bridge_patch_py__
truncate -s -1 bridge_patch.py

# ===== FILE: local_ai_patch.py =====
cat > local_ai_patch.py <<'__ZVX_END_local_ai_patch_py__'
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
local_ai_patch.py
-----------------
Adds on-device AI (MediaPipe LLM Inference + Gemma2-2B) alongside the cloud AI.
"""
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.getcwd())
MARK = "/*LOCAL_AI*/"
HTML_MARK = "<!--LOCAL_AI-->"

# ---- Configuration --------------------------------------------------------
MEDIAPIPE_DEP = 'implementation("com.google.mediapipe:tasks-genai:0.10.22")'

# اسم الملف والرابط المباشر؛ مستودع Hugging Face يعرض الملف فعلياً بامتداد .bin.
MODEL_NAME = "gemma2-2b-it-int8-web.task.bin"
MODEL_URL = "https://huggingface.co/litert-community/Gemma2-2B-IT/resolve/main/gemma2-2b-it-int8-web.task.bin"


DEFAULT_BRIDGE_NAME = "Android"
# نضيف نشاط الروبوت كي يُحقن الجسر عند التشغيل الثاني بعد توليده وتعديله.
ACTIVITY_FILES = [
    "CircuitSimulatorActivity.kt",
    "MechSimulatorActivity.kt",
    "RobotStudioActivity.kt",
]
# نعدّل مصدر ورشة الروبوتات قبل ضغطه داخل RobotStudioActivity.kt.
HTML_FILES = [
    "circuit_sim.html",
    "mech_sim.html",
    "robot_lab.html",
]
SKIP_DIRS = {".git", "build", ".gradle", "node_modules", ".idea"}

LOG = []
FAILED = []

def log(status, msg):
    LOG.append((status, msg))
    print("[%s] %s" % (status, msg))

def find_files(name):
    out = []
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        if name in files:
            out.append(os.path.join(d, name))
    return out

def read(p):
    with open(p, "r", encoding="utf-8") as f:
        return f.read()

def write(p, s):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)

def rel(p):
    return os.path.relpath(p, ROOT)

def _matching_brace(text, open_pos):
    """إيجاد قوس الإغلاق لكتلة Gradle مع تجاهل الأقواس داخل السلاسل."""
    depth = 0
    quote = None
    escaped = False
    for i in range(open_pos, len(text)):
        c = text[i]
        if quote:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == quote:
                quote = None
            continue
        if c in ("'", '"'):
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _ensure_gradle_block(text, block_name, body):
    """إضافة كتلة Gradle داخل android أو إنشاءها إن كانت غائبة."""
    m = re.search(r"\b" + re.escape(block_name) + r"\s*\{", text)
    if not m:
        return text + "\n\n" + block_name + " {\n" + body + "\n}\n"
    open_pos = text.find("{", m.start())
    close_pos = _matching_brace(text, open_pos)
    if close_pos < 0:
        raise ValueError("كتلة Gradle غير مكتملة: " + block_name)
    return text[:close_pos] + "\n" + body + "\n" + text[close_pos:]


def patch_gradle():
    # نضيف MediaPipe ونحذف أي أثر قديم لـ HF_TOKEN من نسخ سابقة.
    # لا نلمس buildFeatures لأنه خاص بمشروع المستخدم ويحتاجه BuildConfig.VIDEO_SERVER_URL.
    app_dir = os.path.join(ROOT, "app")
    targets = [os.path.join(app_dir, n) for n in ("build.gradle.kts", "build.gradle")
               if os.path.isfile(os.path.join(app_dir, n))]
    if not targets:
        FAILED.append("gradle")
        log("FAIL", "app/build.gradle.kts not found!")
        return

    for p in targets:
        s = read(p)
        if "com.google.mediapipe:tasks-genai" not in s:
            m = re.search(r"^dependencies\s*\{", s, re.M)
            if m:
                s = s[:m.end()] + "\n    " + MARK + " " + MEDIAPIPE_DEP + "\n" + s[m.end():]
            else:
                s += "\n\ndependencies {\n    " + MARK + " " + MEDIAPIPE_DEP + "\n}\n"

        # تنظيف إعدادات التوكن التي أضافتها الإصدارات السابقة من هذا السكربت.
        s = re.sub(
            r"(?m)^[ \t]*// LOCAL_AI_HF_TOKEN[ \t]*\n"
            r"[ \t]*buildConfigField\s*(?:\(\s*)?[\"']String[\"']\s*,\s*[\"']HF_TOKEN[\"'][^\n]*\n?",
            "", s,
        )
        write(p, s)
        log("OK", "MediaPipe configured; app token configuration removed in %s" % rel(p))

def patch_manifest():
    for p in find_files("AndroidManifest.xml"):
        s = read(p)
        if "</application>" in s and HTML_MARK not in s:
            tag = ('    %s<uses-native-library android:name="libOpenCL.so" android:required="false"/>\n' % HTML_MARK)
            s = s.replace("</application>", tag + "</application>", 1)
            write(p, s)
            log("OK", "OpenCL native-library declared in %s" % rel(p))

KT_MANAGER = r'''package __PKG__

__MARK__
import android.content.Context
import com.google.mediapipe.tasks.genai.llminference.LlmInference
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL

object LocalAiManager {
    const val MODEL_NAME = "__MODEL_NAME__"
    @Volatile var modelUrl: String = "__MODEL_URL__"
    private var appContext: Context? = null
    @Volatile private var llm: LlmInference? = null

    fun init(context: Context) { if (appContext == null) appContext = context.applicationContext }
    private fun ctx(): Context = appContext ?: throw IllegalStateException("LocalAiManager.init(context) was not called")
    fun modelFile(): File = File(ctx().filesDir, MODEL_NAME)
    fun isModelReady(): Boolean = modelFile().let { it.exists() && it.length() > 100_000_000L }

    @Synchronized
    fun downloadModel(onProgress: ((Int) -> Unit)? = null): Boolean {
        if (isModelReady()) return true
        val target = modelFile()
        val part = File(target.parentFile, "$MODEL_NAME.part")
        var conn: HttpURLConnection? = null
        try {
            var url = URL(modelUrl)
            var redirects = 0
            while (true) {
                conn = (url.openConnection() as HttpURLConnection).apply {
                    connectTimeout = 30_000; readTimeout = 60_000; instanceFollowRedirects = false
                }
                val code = conn.responseCode
                if (code in 300..399 && redirects < 8) {
                    val loc = conn.getHeaderField("Location") ?: break
                    url = URL(url, loc); conn.disconnect(); redirects++; continue
                }
                if (code != HttpURLConnection.HTTP_OK) throw RuntimeException("Model download failed: HTTP $code")
                break
            }
            val total = conn!!.contentLengthLong
            var done = 0L; var lastPct = -1
            conn.inputStream.use { input ->
                FileOutputStream(part).use { out ->
                    val buf = ByteArray(256 * 1024)
                    while (true) {
                        val n = input.read(buf); if (n < 0) break
                        out.write(buf, 0, n); done += n
                        if (total > 0) {
                            val pct = (done * 100 / total).toInt()
                            if (pct != lastPct) { lastPct = pct; onProgress?.invoke(pct) }
                        }
                    }
                }
            }
            if (target.exists()) target.delete()
            if (!part.renameTo(target)) throw RuntimeException("Could not move model into place")
            return true
        } catch (e: Throwable) { part.delete(); throw e } finally { conn?.disconnect() }
    }

    @Synchronized
    private fun engine(): LlmInference {
        llm?.let { return it }
        if (!isModelReady()) throw IllegalStateException("Model file is missing.")
        val options = LlmInference.LlmInferenceOptions.builder()
            .setModelPath(modelFile().absolutePath).setMaxTokens(1024).build()
        val created = LlmInference.createFromOptions(ctx(), options)
        llm = created; return created
    }

    fun generateResponse(prompt: String): String {
        val formatted = "<start_of_turn>user\n$prompt<end_of_turn>\n<start_of_turn>model\n"
        return engine().generateResponse(formatted)
    }
}
'''

def package_of(kt_text):
    m = re.search(r"^\s*package\s+([\w.]+)", kt_text, re.M)
    return m.group(1) if m else None

def create_manager(pkg, directory):
    path = os.path.join(directory, "LocalAiManager.kt")
    if os.path.exists(path) and MARK in read(path):
        # ترقية الملف القديم: حذف أي اعتماد سابق على التوكن أو ترويسة Authorization.
        existing = read(path)
        migrated = re.sub(
            r"(?m)^\s*@Volatile\s+var\s+authToken:\s*String\s*=.*\n", "", existing
        )
        migrated = re.sub(
            r"(?m)^\s*if\s*\(authToken\.isNotEmpty\(\)\)\s*setRequestProperty\(.*\n", "", migrated
        )
        if migrated != existing:
            write(path, migrated)
            log("OK", "removed embedded token handling from %s" % rel(path))
        return path

    code = (KT_MANAGER.replace("__PKG__", pkg)
            .replace("__MARK__", MARK)
            .replace("__MODEL_NAME__", MODEL_NAME)
            .replace("__MODEL_URL__", MODEL_URL))

    write(path, code)
    log("OK", "created %s" % rel(path))
    return path

KT_BRIDGE = '''
    __MARK__
    @JavascriptInterface
    fun askLocalAi(requestId: String, prompt: String) {
        Thread {
            var ok = true
            val text: String = try {
                LocalAiManager.init(applicationContext)
                if (!LocalAiManager.isModelReady()) LocalAiManager.downloadModel()
                LocalAiManager.generateResponse(prompt)
            } catch (e: Throwable) {
                ok = false
                "Local AI error: " + (e.message ?: e.javaClass.simpleName)
            }
            val js = "window.onAiResult(" + org.json.JSONObject.quote(requestId) + "," + ok + "," + org.json.JSONObject.quote(text) + ")"
            runOnUiThread { __WV__?.evaluateJavascript(js, null) }
        }.start()
    }
'''

def detect_webview_name(s):
    m = re.search(r"(?:var|val)\s+(\w+)\s*(?::\s*WebView\??|=\s*WebView\(|=\s*findViewById<WebView>)", s)
    return m.group(1) if m else "webView"

def patch_activities(manager_pkg):
    for name in ACTIVITY_FILES:
        paths = find_files(name)
        for p in paths:
            s = read(p)
            if "askLocalAi" in s or MARK in s: continue
            m = re.search(r"inner\s+class\s+Bridge\b[^{]*\{", s)
            if not m:
                FAILED.append(name)
                continue
            wv = detect_webview_name(s)
            block = KT_BRIDGE.replace("__MARK__", MARK).replace("__WV__", wv)
            s = s[:m.end()] + block + s[m.end():]
            pkg = package_of(s)
            if pkg and manager_pkg and pkg != manager_pkg:
                imp = "import %s.LocalAiManager" % manager_pkg
                if imp not in s:
                    pm = re.search(r"^\s*package\s+[\w.]+\s*$", s, re.M)
                    s = s[:pm.end()] + "\n\n" + imp + s[pm.end():]
            if "import android.webkit.JavascriptInterface" not in s:
                pm = re.search(r"^\s*package\s+[\w.]+\s*$", s, re.M)
                if pm: s = s[:pm.end()] + "\n\nimport android.webkit.JavascriptInterface" + s[pm.end():]
            write(p, s)
            log("OK", "askLocalAi injected into %s" % rel(p))

HTML_BUTTON = ('<button id="btnAiMode" type="button" onclick="window.__aiToggle&&window.__aiToggle()" '
               'title="Local / Cloud" style="margin:0 4px;padding:6px 10px;border-radius:8px;'
               'border:1px solid #888;background:#222;color:#fff;font-size:13px;cursor:pointer">'
               '☁️ سحابي</button>' + HTML_MARK)

JS_BLOCK = r'''
<script>
__MARK__
(function () {
  var BR = '__BRIDGE__';
  var originalOnAiResult = window.onAiResult;
  var mode = 'cloud';
  try { mode = localStorage.getItem('ai_mode') || 'cloud'; } catch (e) {}

  function refresh() {
    var b = document.getElementById('btnAiMode');
    if (!b) return;
    b.textContent = mode === 'local' ? '📱 محلي' : '☁️ سحابي';
    b.setAttribute('aria-pressed', mode === 'local' ? 'true' : 'false');
  }
  
  window.__aiToggle = function () {
    mode = (mode === 'local') ? 'cloud' : 'local';
    try { localStorage.setItem('ai_mode', mode); } catch (e) {}
    refresh();
  };

  window.__aiRoute = function () {
    var a = Array.prototype.slice.call(arguments);
    var b = window[BR];
    if (mode === 'local' && b && typeof b.askLocalAi !== 'undefined') {
      var strs = a.map(function (x) { return String(x); });
      var prompt = strs.reduce(function (x, y) { return y.length > x.length ? y : x; }, '');
      var id = (a.length > 1 && strs[0] !== prompt) ? strs[0] : ('local_' + Date.now());
      return b.askLocalAi(id, prompt);
    }
    return b.askAi.apply(b, a);
  };

  window.onAiResult = function (id, ok, text) {
    if (originalOnAiResult) originalOnAiResult(id, ok, text);
    try { window.dispatchEvent(new CustomEvent('localai', { detail: { id: id, text: text, ok: ok } })); } catch (e) {}
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', refresh);
  else refresh();
})();
</script>
'''

def patch_html():
    for name in HTML_FILES:
        paths = find_files(name)
        for p in paths:
            s = read(p)
            if MARK in s or HTML_MARK in s: continue
            bridge = DEFAULT_BRIDGE_NAME
            mb = re.search(r"\b([A-Za-z_]\w*)\.askAi\s*\(", s)
            if mb: bridge = mb.group(1)
            # قبول Android.askAi و window.Android.askAi دون إنتاج window.window.__aiRoute.
            s, n_calls = re.subn(r"(?:window\.)?\b%s\.askAi\s*\(" % re.escape(bridge), "window.__aiRoute(", s)
            
            placed = False
            # نضع زر التبديل بجانب أحد أزرار كل مختبر، بما فيها أزرار ورشة الروبوتات.
            for bid in ("btnAskAi", "btnGen", "bAsk", "bAi", "aiGo"):

                m = re.search(r"<button\b[^>]*\bid=[\"']%s[\"'][^>]*>.*?</button>" % bid, s, re.S | re.I)
                if m:
                    s = s[:m.end()] + HTML_BUTTON + s[m.end():]
                    placed = True
                    break
            if not placed:
                s = s.replace("</body>", HTML_BUTTON + "\n</body>", 1) if "</body>" in s else s + HTML_BUTTON
                
            js = (JS_BLOCK.replace("__MARK__", MARK).replace("__BRIDGE__", bridge))
            s = s.replace("</body>", js + "</body>", 1) if "</body>" in s else s + js
            write(p, s)
            log("OK", "%s patched" % rel(p))

def main():
    print("Project root:", ROOT)
    patch_gradle()
    patch_manifest()
    manager_pkg = None
    for name in ACTIVITY_FILES:
        ps = find_files(name)
        if ps:
            manager_pkg = package_of(read(ps[0]))
            if manager_pkg:
                create_manager(manager_pkg, os.path.dirname(ps[0]))
                break
    if manager_pkg:
        patch_activities(manager_pkg)
    patch_html()
    
    print("\n==== SUMMARY ====")
    if FAILED:
        print("Required patches failed:", ", ".join(sorted(set(FAILED))))
        sys.exit(1)

if __name__ == "__main__":
    main()
__ZVX_END_local_ai_patch_py__
truncate -s -1 local_ai_patch.py

# ===== FILE: local_models.py =====
cat > local_models.py <<'__ZVX_END_local_models_py__'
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
__ZVX_END_local_models_py__

# ===== FILE: mech_menu_patch.py =====
cat > mech_menu_patch.py <<'__ZVX_END_mech_menu_patch_py__'
# يضيف زر "المختبر الميكانيكي" إلى قائمة الترس في MainScreen.kt
# يعتمد على عنصر "الذاكرة / Memory" الموجود دائماً (لا يحتاج عنصر الإلكترونيات)
import os, re, sys

main = None
for root, _, files in os.walk("app/src/main/java"):
    if "MainScreen.kt" in files:
        main = os.path.join(root, "MainScreen.kt")
        break
if not main:
    print("ERROR: MainScreen.kt not found"); sys.exit(1)

t = open(main, encoding="utf-8").read()
pkg = re.search(r"^package\s+([\w.]+)", t, re.M).group(1)
root_pkg = pkg[:-3] if pkg.endswith(".ui") else pkg

if "MechSimulatorActivity::class" in t:
    # الزر موجود (ربما من mech_patch) - تأكد فقط من الاستيراد
    fq = root_pkg + ".MechSimulatorActivity"
    if fq not in t:
        i = re.search(r"^import ", t, re.M).start()
        t = t[:i] + "import " + fq + "\n" + t[i:]
        open(main, "w", encoding="utf-8").write(t)
        print("+ added missing import", fq)
    else:
        print("= button already present")
    sys.exit(0)

item = '''DropdownMenuItem(
                                    text = { Text(state.language.tr("المختبر الميكانيكي", "Mechanical Lab")) },
                                    leadingIcon = { Icon(Icons.Filled.Build, contentDescription = null) },
                                    onClick = {
                                        showSettingsMenu = false
                                        context.startActivity(
                                            Intent(context, %s.MechSimulatorActivity::class.java)
                                        )
                                    }
                                )
                                ''' % root_pkg

# المرساة: عنصر الذاكرة، وإلا عنصر الحماية من السرقة
m = re.search(r'DropdownMenuItem\(\s*text = \{ Text\(state\.language\.tr\("الذاكرة"', t)
if not m:
    m = re.search(r'DropdownMenuItem\(\s*text = \{ Text\(state\.language\.tr\("محادثة جديدة"', t)
if not m:
    print("ERROR: anchor not found in MainScreen.kt"); sys.exit(1)

t = t[:m.start()] + item + t[m.start():]
imp = "import androidx.compose.material.icons.filled.Build\n"
if imp not in t:
    i = re.search(r"^import ", t, re.M).start()
    t = t[:i] + imp + t[i:]
open(main, "w", encoding="utf-8").write(t)
print("+ Mechanical Lab menu item added to", main)
__ZVX_END_mech_menu_patch_py__

# ===== FILE: menu_items_patch.py =====
cat > menu_items_patch.py <<'__ZVX_END_menu_items_patch_py__'
import os, re, sys

PKG_DIR = "app/src/main/java/com/zevorix/assistant"
MAIN_SCREEN = PKG_DIR + "/ui/MainScreen.kt"

# (marker, label_ar, label_en, emoji, activity)
# استخدام الإيموجي يغني عن أي مكتبة أيقونات ويمنع أخطاء Unresolved reference نهائياً
ITEMS = [
    ("FlightSimActivity",     "مختبر هندسة الطيران", "Aerospace Engineering Lab", "✈️", "FlightSimActivity"),
    ("ArchitectureActivity",  "هندسة المباني",       "Architecture Lab",          "🏛️", "ArchitectureActivity"),
]

def item_code(ar, en, emoji, act):
    return (
        "\n                DropdownMenuItem(\n"
        f'                    text = {{ Text(state.language.tr("{ar}", "{en}")) }},\n'
        f'                    leadingIcon = {{ Text("{emoji}", style = androidx.compose.ui.text.TextStyle(fontSize = androidx.compose.ui.unit.TextUnit(20f, androidx.compose.ui.unit.TextUnitType.Sp))) }},\n'
        "                    onClick = {\n"
        "                        showSettingsMenu = false\n"
        f"                        context.startActivity(android.content.Intent(context, com.zevorix.assistant.{act}::class.java))\n"
        "                    }\n"
        "                )\n"
    )

def matching_paren(s, open_idx):
    """index of ')' matching the '(' at open_idx (skips string literals)."""
    depth, i, in_str = 0, open_idx, False
    while i < len(s):
        c = s[i]
        if in_str:
            if c == "\\": i += 1
            elif c == '"': in_str = False
        else:
            if c == '"': in_str = True
            elif c == "(": depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0: return i
        i += 1
    return -1

def find_insert_point(s):
    # 1) بعد عنصر "Robot Lab" مباشرة
    for marker in ("Robot Lab", "Mechanical Lab"):
        m = s.find(marker)
        if m != -1:
            start = s.rfind("DropdownMenuItem(", 0, m)
            if start != -1:
                end = matching_paren(s, start + len("DropdownMenuItem"))
                if end != -1:
                    return end + 1, f"after '{marker}' item"
    # 2) بداية القائمة (مرساة مرنة بالمسافات)
    m = re.search(r"onDismissRequest\s*=\s*\{\s*showSettingsMenu\s*=\s*false\s*\}\s*\)\s*\{", s)
    if m:
        return m.end(), "start of settings menu (regex)"
    # 3) قبل أول عنصر "Scan apps"
    m = s.find("Scan apps")
    if m != -1:
        start = s.rfind("DropdownMenuItem(", 0, m)
        if start != -1:
            return start, "before 'Scan apps' item"
    return None, None

if not os.path.exists(MAIN_SCREEN):
    print("ERROR: MainScreen.kt not found"); sys.exit(1)

with open(MAIN_SCREEN, "r", encoding="utf-8") as f:
    s = f.read()

added = []
for marker, ar, en, emoji, act in ITEMS:
    if f"{act}::class.java" in s:
        print(f"== {act}: menu item already present"); continue
    pos, how = find_insert_point(s)
    if pos is None:
        print("ERROR: no insertion point found in MainScreen.kt. Region around 'showSettingsMenu':")
        i = s.find("showSettingsMenu")
        print(s[max(0, i-300): i+700] if i != -1 else "(showSettingsMenu not found)")
        sys.exit(1)
    s = s[:pos] + item_code(ar, en, emoji, act) + s[pos:]
    added.append(f"{act} -> {how}")

if "val context" not in s:
    s2 = re.sub(r"(val state by viewModel\.uiState\.collectAsStateWithLifecycle\(\)\n)",
                r"\1    val context = androidx.compose.ui.platform.LocalContext.current\n", s, count=1)
    if s2 == s:
        print("WARNING: 'context' variable not found and could not be added")
    s = s2

with open(MAIN_SCREEN, "w", encoding="utf-8", newline="\n") as f:
    f.write(s)

for a in added: print("OK menu item:", a)

# تحقق نهائي: يجب أن تكون الأنشطة موجودة في القائمة وفي المانيفست
manifest = open("app/src/main/AndroidManifest.xml", encoding="utf-8").read()
for _, _, _, _, act in ITEMS:
    ok_menu = f"{act}::class.java" in s
    ok_man = f".{act}" in manifest
    print(f"CHECK {act}: menu={ok_menu} manifest={ok_man}")
    if not (ok_menu and ok_man): sys.exit(1)
__ZVX_END_menu_items_patch_py__
truncate -s -1 menu_items_patch.py

# ===== FILE: rasp_patch.py =====
cat > rasp_patch.py <<'__ZVX_END_rasp_patch_py__'
import os
import re

PKG_DIR = "app/src/main/java/com/zevorix/assistant"
MANIFEST = "app/src/main/AndroidManifest.xml"
SECURITY_DIR = PKG_DIR + "/security"

print(">> Applying RASP v2 (Anti-Spyware UI + Security Page)...")

# 1) إنشاء محرك الحماية الذاتية (يتحقق ويفتح شاشة التنبيه)
os.makedirs(SECURITY_DIR, exist_ok=True)
monitor_code = r'''package com.zevorix.assistant.security

import android.content.Context
import android.content.Intent
import android.os.Debug
import android.os.Build
import java.io.File
import java.net.Proxy
import java.net.ProxySelector

object SecurityMonitor {
    
    fun startMonitoring(context: Context) {
        val threats = mutableListOf<String>()

        if (isEmulator()) threats.add("تشغيل على محاكي (Emulator)")
        if (isRooted()) threats.add("الهاتف مروت (Root) - يمكن التجسس على البيانات")
        if (isDebuggerConnected()) threats.add("محاولة ربط أداة تصحيح (Debugger)")
        if (isProxySet()) threats.add("شبكة غير آمنة أو برنامج تجسس (Proxy/VPN)")

        // إذا وجد أي خطر، نفتح صفحة التنبيه الأمني فوراً
        if (threats.isNotEmpty()) {
            val intent = Intent(context, SecurityAlertActivity::class.java).apply {
                putStringArrayListExtra("threats", ArrayList(threats))
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
            }
            context.startActivity(intent)
        }
    }

    private fun isEmulator(): Boolean {
        return (Build.FINGERPRINT.startsWith("generic")
                || Build.FINGERPRINT.startsWith("unknown")
                || Build.MODEL.contains("google_sdk")
                || Build.MODEL.contains("Emulator")
                || Build.MODEL.contains("Android SDK built for x86")
                || Build.MANUFACTURER.contains("Genymotion")
                || (Build.BRAND.startsWith("generic") && Build.DEVICE.startsWith("generic"))
                || "google_sdk" == Build.PRODUCT)
    }

    private fun isRooted(): Boolean {
        val paths = arrayOf(
            "/system/app/Superuser.apk", "/sbin/su", "/system/bin/su", "/system/xbin/su",
            "/data/local/xbin/su", "/data/local/bin/su", "/system/sd/xbin/su",
            "/system/bin/failsafe/su", "/data/local/su", "/su/bin/su"
        )
        for (path in paths) { if (File(path).exists()) return true }
        return false
    }

    private fun isDebuggerConnected(): Boolean {
        return Debug.isDebuggerConnected() || Debug.waitingForDebugger()
    }

    private fun isProxySet(): Boolean {
        val proxyAddress = System.getProperty("http.proxyHost")
        val proxyPort = System.getProperty("http.proxyPort")
        if (proxyAddress != null && proxyPort != null) return true
        val proxy = ProxySelector.getDefault()?.select(java.net.URI("https://www.google.com"))
        if (proxy != null && proxy.isNotEmpty() && proxy[0].type() != Proxy.Type.DIRECT) {
            return true
        }
        return false
    }
}
'''
with open(os.path.join(SECURITY_DIR, "SecurityMonitor.kt"), "w", encoding="utf-8") as f:
    f.write(monitor_code)
print(">> Created SecurityMonitor.kt")

# 2) إنشاء شاشة التنبيه الأمني (SecurityAlertActivity)
alert_code = r'''package com.zevorix.assistant.security

import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

class SecurityAlertActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        
        // منع تصوير الشاشة في صفحة التنبيه
        window.setFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE, android.view.WindowManager.LayoutParams.FLAG_SECURE)

        val threats = intent.getStringArrayListExtra("threats") ?: arrayListOf("تهديد غير معروف")

        val scroll = ScrollView(this)
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(50, 150, 50, 50)
            setBackgroundColor(Color.parseColor("#B71C1C")) // لون أحمر داكن
            gravity = Gravity.CENTER_HORIZONTAL
        }

        val title = TextView(this).apply {
            text = "⚠️ تحذير أمني خطير!"
            textSize = 28f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, 40)
        }

        val desc = TextView(this).apply {
            text = "لقد اكتشف النظام محاولة تجسس أو بيئة غير آمنة. لحماية بياناتك ومحادثاتك، قد يتم إيقاف بعض الميزات:"
            textSize = 18f
            setTextColor(Color.parseColor("#FFCDD2"))
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, 30)
        }

        layout.addView(title)
        layout.addView(desc)

        threats.forEach { threat ->
            val tView = TextView(this).apply {
                text = "• $threat"
                textSize = 20f
                setTextColor(Color.WHITE)
                setPadding(0, 10, 0, 10)
                gravity = Gravity.RIGHT
            }
            layout.addView(tView)
        }

        val btn = Button(this).apply {
            text = "أوافق على المخاطرة والمتابعة"
            textSize = 16f
            setBackgroundColor(Color.WHITE)
            setTextColor(Color.parseColor("#B71C1C"))
            setPadding(30, 20, 30, 20)
            setOnClickListener { finish() }
        }
        
        val btnLayout = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        ).apply { setMargins(0, 60, 0, 0) }
        
        layout.addView(btn, btnLayout)
        scroll.addView(layout)
        setContentView(scroll)
    }
}
'''
with open(os.path.join(SECURITY_DIR, "SecurityAlertActivity.kt"), "w", encoding="utf-8") as f:
    f.write(alert_code)
print(">> Created SecurityAlertActivity.kt")

# 3) حقن الحماية في MainActivity
main_activity_path = PKG_DIR + "/MainActivity.kt"
if os.path.exists(main_activity_path):
    with open(main_activity_path, "r", encoding="utf-8") as f:
        code = f.read()
    
    if "SecurityMonitor.startMonitoring" not in code:
        injection = """
        // 🛡️ RASP Protection & Anti-Screen Capture
        window.setFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE, android.view.WindowManager.LayoutParams.FLAG_SECURE)
        com.zevorix.assistant.security.SecurityMonitor.startMonitoring(this)
        """
        code = re.sub(r'(super\.onCreate\(savedInstanceState\))', r'\1\n' + injection, code, count=1)
        with open(main_activity_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(code)
        print(">> Injected RASP into MainActivity (FLAG_SECURE enabled)")
else:
    print("!! WARNING: MainActivity.kt not found")

# 4) تسجيل شاشة التنبيه في المانيفست
if os.path.exists(MANIFEST):
    with open(MANIFEST, "r", encoding="utf-8") as f:
        manifest = f.read()
    
    if "SecurityAlertActivity" not in manifest:
        block = (
            '    <!-- Security Alert Screen -->\n'
            '    <activity\n'
            '        android:name=".security.SecurityAlertActivity"\n'
            '        android:exported="false"\n'
            '        android:theme="@android:style/Theme.Material.NoActionBar" />\n\n'
            '</application>'
        )
        manifest = manifest.replace("</application>", block)
        with open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
            f.write(manifest)
        print(">> Registered SecurityAlertActivity in Manifest")

    if "ACCESS_NETWORK_STATE" not in manifest:
        manifest = manifest.replace("</manifest>", '    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />\n</manifest>')
        with open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
            f.write(manifest)
        print(">> Added ACCESS_NETWORK_STATE permission")

print(">> RASP v2 applied successfully!")
__ZVX_END_rasp_patch_py__
truncate -s -1 rasp_patch.py

# ===== FILE: translator_patch.py =====
cat > translator_patch.py <<'__ZVX_END_translator_patch_py__'
import os
import re

PKG_DIR = "app/src/main/java/com/zevorix/assistant"
MAIN_VM = PKG_DIR + "/viewmodel/MainViewModel.kt"
SPEECH_MGR = PKG_DIR + "/speech/SpeechRecognizerManager.kt"
MAIN_SCREEN = PKG_DIR + "/ui/MainScreen.kt"

PROBLEMS = []


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write(path, content):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def replace_once(file_path, old, new, what):
    """Replace exactly one occurrence. Unlike v1 it NEVER fails silently."""
    if not os.path.exists(file_path):
        PROBLEMS.append(f"{what}: file not found: {file_path}")
        return False
    content = read(file_path)
    if new in content:
        print(f"-- {what}: already applied")
        return True
    n = content.count(old)
    if n != 1:
        PROBLEMS.append(f"{what}: anchor found {n} times in {file_path} (expected 1)")
        return False
    write(file_path, content.replace(old, new, 1))
    print(f"OK {what}")
    return True


print(">> Applying Smart Translator Patch v2 (voice always Auto, loud failures)...")

# 1) TranslatorManager.kt
os.makedirs(PKG_DIR + "/data", exist_ok=True)
translator_mgr_code = r'''package com.zevorix.assistant.data

import android.content.Context
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.State

object TranslatorManager {
    data class LanguageOption(val code: String, val label: String)

    val languages = listOf(
        LanguageOption("auto", "تلقائي"),
        LanguageOption("ar-SA", "العربية"),
        LanguageOption("en-US", "English"),
        LanguageOption("fr-FR", "Français"),
        LanguageOption("es-ES", "Español"),
        LanguageOption("tr-TR", "Türkçe"),
        LanguageOption("de-DE", "Deutsch")
    )

    private const val PREFS = "zevorix_translator"
    private const val KEY_TARGET = "target_language"
    private val cache = object : android.util.LruCache<String, String>(100) {}
    private val _targetLanguage = mutableStateOf("auto")
    val targetLanguage: State<String> get() = _targetLanguage
    @Volatile private var initialized = false

    @Synchronized
    fun initialize(context: Context) {
        if (initialized) return
        val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val saved = prefs.getString(KEY_TARGET, "auto") ?: "auto"
        _targetLanguage.value = languages.firstOrNull { it.code == saved }?.code ?: "auto"
        initialized = true
    }

    fun setTargetLanguage(context: Context, code: String) {
        val safe = languages.firstOrNull { it.code == code }?.code ?: "auto"
        _targetLanguage.value = safe
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putString(KEY_TARGET, safe).apply()
        cache.evictAll()
    }

    fun buildPrompt(text: String, targetLangCode: String = _targetLanguage.value): String {
        if (targetLangCode == "auto") {
            return "You are a professional translator. Detect the source language automatically. " +
                   "If the input is Arabic, translate it into natural English. " +
                   "If the input is not Arabic, translate it into clear Modern Standard Arabic. " +
                   "Return ONLY the translation, without explanations, labels, quotes, or notes.\n\nText:\n$text"
        }
        val target = when (targetLangCode) {
            "ar-SA" -> "Arabic (Modern Standard Arabic)"
            "en-US" -> "English"
            "fr-FR" -> "French"
            "es-ES" -> "Spanish"
            "tr-TR" -> "Turkish"
            "de-DE" -> "German"
            else -> "Arabic"
        }
        return "You are a professional translator. Translate the text into $target. " +
               "Preserve meaning, tone, names, numbers, and formatting. " +
               "Return ONLY the translation, without explanations, labels, quotes, or notes.\n\nText:\n$text"
    }

    fun getCached(text: String, targetLangCode: String = _targetLanguage.value): String? =
        cache.get("$targetLangCode|$text")

    fun cacheResult(text: String, targetLangCode: String, result: String) {
        cache.put("$targetLangCode|$text", result)
    }
}
'''
write(PKG_DIR + "/data/TranslatorManager.kt", translator_mgr_code)
print("OK TranslatorManager.kt written")

# 2) MainViewModel.kt : replace legacy translator block
new_vm_code = r'''    // ---------------- Advanced Translator Mode ----------------
    private val translatorPrefs = application.getSharedPreferences("voice_translator", android.content.Context.MODE_PRIVATE)
    private val _translatorMode = MutableStateFlow(translatorPrefs.getBoolean("enabled", false))
    val translatorMode: StateFlow<Boolean> = _translatorMode.asStateFlow()

    /** لغة الاستماع الأساسية في وضع المترجم (كانت معرّفة في الكتلة القديمة وتستخدمها أجزاء أخرى من الملف). */
    private var translatorPrimary: AppLanguage = AppLanguage.ARABIC

    fun setTranslatorMode(enabled: Boolean) {
        if (_translatorMode.value == enabled) return
        _translatorMode.value = enabled
        translatorPrefs.edit().putBoolean("enabled", enabled).apply()
        val lang = _uiState.value.language
        reply(
            if (enabled) lang.tr("تم تفعيل المترجم الفوري.", "Instant translator is on.")
            else lang.tr("تم إيقاف المترجم.", "Translator is off."),
            lang, speak = false
        )
    }

    private suspend fun handleTranslation(parsed: ParsedCommand, text: String, lang: AppLanguage, speak: Boolean) {
        val typing = parsed is ParsedCommand.TypeText
        val source = (parsed as? ParsedCommand.TypeText)?.prompt ?: text

        // إذا كان الكلام صوتياً نتجاهل الزر ونستخدم "تلقائي" دائماً
        val targetCode = if (typing) {
            com.zevorix.assistant.data.TranslatorManager.targetLanguage.value
        } else {
            "auto"
        }

        // لغة النطق/العرض للترجمة: عكس لغة الكلام (عربي -> إنجليزي، وغير ذلك -> عربي)
        val outLang = if (!typing) {
            if (AppLanguage.detect(source) == AppLanguage.ARABIC) AppLanguage.ENGLISH else AppLanguage.ARABIC
        } else lang

        val cached = com.zevorix.assistant.data.TranslatorManager.getCached(source, targetCode)
        if (cached != null) {
            if (!typing) reply(cached, outLang, speak = speak)
            else reply(lang.tr("الترجمة (من الذاكرة): $cached", "Translation (cached): $cached"), lang, speak = speak)
            return
        }

        if (!ensureQuota(lang, speak)) return
        _uiState.update { it.copy(status = AssistantStatus.PROCESSING, partialText = "") }

        val prompt = com.zevorix.assistant.data.TranslatorManager.buildPrompt(source, targetCode)

        when (val result = ai.ask(prompt, lang)) {
            is AiResult.Success -> {
                val translated = result.text.trim().trim('"', '“', '”', '«', '»').trim()
                com.zevorix.assistant.data.TranslatorManager.cacheResult(source, targetCode, translated)

                if (!typing) {
                    reply(translated, outLang, speak = speak)
                    CreditsManager.recordSuccess()
                    return
                }

                repository.addAssistantMessage("🌐 $translated")
                if (com.zevorix.assistant.service.VoiceAccessibilityService.isRunning) {
                    _backgroundRequests.tryEmit(Unit)
                    delay(700)
                }
                val success = com.zevorix.assistant.service.VoiceAccessibilityService.instance?.performTypeText(translated) == true
                reply(
                    if (success) lang.tr("كتبت الترجمة. قل «أرسل» للإرسال.", "Typed the translation. Say send to send.")
                    else lang.tr("لم أجد حقل كتابة على الشاشة.", "Couldn't find a text field."),
                    lang, speak = speak
                )
                CreditsManager.recordSuccess()
            }
            is AiResult.Error -> replyAiError(result.kind, result.detail, lang, speak)
        }
    }

'''

if not os.path.exists(MAIN_VM):
    PROBLEMS.append(f"MainViewModel: file not found: {MAIN_VM}")
else:
    vm = read(MAIN_VM)
    legacy = re.compile(
        r"    // ---------------- Translator mode ----------------.*?(?=    // ---------------- Screen recording by voice ----------------)",
        re.DOTALL,
    )
    if "Advanced Translator Mode" in vm:
        print("-- MainViewModel translator block: already applied")
    elif legacy.search(vm):
        write(MAIN_VM, legacy.sub(lambda m: new_vm_code, vm))
        print("OK MainViewModel translator block replaced")
    else:
        PROBLEMS.append("MainViewModel: legacy '// ---- Translator mode ----' block not found (markers changed?)")

replace_once(MAIN_VM, "handleTranslation(text, lang, speak)", "handleTranslation(parsed, text, lang, speak)",
             "handleTranslation call site")

# 3) SpeechRecognizerManager.kt : multi-language recognition
ANCHOR = 'putExtra("android.speech.extra.EXTRA_ADDITIONAL_LANGUAGES", arrayOf(extraLanguageTag))'
SPEECH_NEW = (
    ANCHOR + '\n'
    '                val bothLanguages = arrayListOf("ar-SA", "en-US", "fr-FR", "es-ES", "tr-TR", "de-DE")\n'
    '                if (android.os.Build.VERSION.SDK_INT >= 33) {\n'
    '                    putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_DETECTION, true)\n'
    '                    putStringArrayListExtra(RecognizerIntent.EXTRA_LANGUAGE_DETECTION_ALLOWED_LANGUAGES, bothLanguages)\n'
    '                }\n'
    '                if (android.os.Build.VERSION.SDK_INT >= 34) {\n'
    '                    putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_SWITCH, RecognizerIntent.LANGUAGE_SWITCH_BALANCED)\n'
    '                    putStringArrayListExtra(RecognizerIntent.EXTRA_LANGUAGE_SWITCH_ALLOWED_LANGUAGES, bothLanguages)\n'
    '                }'
)
if os.path.exists(SPEECH_MGR) and "EXTRA_LANGUAGE_DETECTION_ALLOWED_LANGUAGES" in read(SPEECH_MGR):
    print("-- SpeechRecognizerManager: already applied")
else:
    replace_once(SPEECH_MGR, ANCHOR, SPEECH_NEW, "SpeechRecognizerManager multi-language")

# 4) MainScreen.kt : language selector
if not os.path.exists(MAIN_SCREEN):
    PROBLEMS.append(f"MainScreen: file not found: {MAIN_SCREEN}")
else:
    screen = read(MAIN_SCREEN)
    if "TranslatorLanguageSelector" in screen:
        print("-- MainScreen selector: already applied")
    else:
        imports_to_add = """
import androidx.compose.foundation.layout.Box
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.platform.LocalContext
import com.zevorix.assistant.data.TranslatorManager
"""
        pkg_match = re.search(r"(?m)^package\s+[^\n]+\n", screen)
        if pkg_match:
            screen = screen[:pkg_match.end()] + imports_to_add + screen[pkg_match.end():]

        _a = "    val state by viewModel.uiState.collectAsStateWithLifecycle()\n"
        if "isTranslatorOn" not in screen and screen.count(_a) >= 1:
            screen = screen.replace(_a, _a + "    val isTranslatorOn by viewModel.translatorMode.collectAsStateWithLifecycle()\n", 1)
        else:
            PROBLEMS.append("MainScreen: 'val state by viewModel.uiState...' anchor not found")

        _b = re.search(r"([ \t]*)if \(!typing\) \{\n", screen)
        if _b and "TranslatorLanguageSelector()" not in screen:
            _ind = _b.group(1)
            screen = (screen[:_b.end()] + _ind + "    if (isTranslatorOn) {\n" + _ind
                      + "        TranslatorLanguageSelector()\n" + _ind + "    }\n" + screen[_b.end():])
        else:
            PROBLEMS.append("MainScreen: 'if (!typing) {' anchor not found")

        screen += r'''

@Composable
private fun TranslatorLanguageSelector() {
    val context = LocalContext.current
    var expanded by remember { mutableStateOf(false) }
    val selectedCode = TranslatorManager.targetLanguage.value
    val selectedLabel = TranslatorManager.languages.firstOrNull { it.code == selectedCode }?.label ?: "تلقائي"

    LaunchedEffect(Unit) {
        TranslatorManager.initialize(context)
    }

    Box(modifier = Modifier.padding(vertical = 4.dp)) {
        OutlinedButton(onClick = { expanded = true }) {
            Text("لغة الترجمة: $selectedLabel")
        }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            TranslatorManager.languages.forEach { option ->
                DropdownMenuItem(
                    text = { Text(option.label) },
                    onClick = {
                        TranslatorManager.setTargetLanguage(context, option.code)
                        expanded = false
                    }
                )
            }
        }
    }
}
'''
        write(MAIN_SCREEN, screen)
        print("OK MainScreen selector added")

# ---------------------------------------------------------------------------
# 5) Verification + diagnostics for the "language lock" bug
# ---------------------------------------------------------------------------
print("\n>> Verifying...")


def has(path, needle):
    return os.path.exists(path) and needle in read(path)


if not has(MAIN_VM, "Advanced Translator Mode"):
    PROBLEMS.append("VERIFY: MainViewModel still has the OLD translator block")
if not has(MAIN_VM, "handleTranslation(parsed, text, lang, speak)"):
    PROBLEMS.append("VERIFY: handleTranslation call site not updated (build will fail)")
if not has(SPEECH_MGR, "EXTRA_LANGUAGE_DETECTION_ALLOWED_LANGUAGES"):
    PROBLEMS.append("VERIFY: recognizer has NO multi-language config -> it stays locked to ONE language")
if not has(MAIN_SCREEN, "TranslatorLanguageSelector()"):
    PROBLEMS.append("VERIFY: selector not shown in MainScreen")

print("\n>> Language-lock suspects (send me these lines if the bug persists):")
pat = re.compile(r"translatorPrimary|extraLanguageTag|RecognizerIntent\.EXTRA_LANGUAGE\b|EXTRA_LANGUAGE,|setLanguage\(|\.language\s*=")
for path in (MAIN_VM, SPEECH_MGR):
    if not os.path.exists(path):
        continue
    for i, line in enumerate(read(path).splitlines(), 1):
        if pat.search(line):
            print(f"   {os.path.basename(path)}:{i}: {line.strip()}")

if PROBLEMS:
    print("\n!! PROBLEMS:")
    for p in PROBLEMS:
        print("   -", p)
else:
    print("\n>> Translator Patch v2 applied with no problems.")
__ZVX_END_translator_patch_py__

# ===== FILE: zip_patch.py =====
cat > zip_patch.py <<'__ZVX_END_zip_patch_py__'
#!/usr/bin/env python3
# Zevorix ZIP patch: makes "Save all as ZIP" far more reliable with free / small AI models.
#  1) reads a file name written OUTSIDE the code fence (e.g. "**index.html**", "### css/style.css", "File: app.js")
#  2) splits ONE code block that merges several files (markers like "// file: a.js", "=== b.css ===") into separate files
#  3) shows the ZIP button even for a single code block
#  4) strengthens the AI instructions (never say "I can't create zip", file name on the fence line, do not truncate)
# Run after `python setup.py`. Safe to run more than once.
from pathlib import Path
import sys

ROOT = Path('.')
PKG = ROOT / 'app/src/main/java/com/zevorix/assistant'
ZIP = PKG / 'data/ZipExporter.kt'
AI = PKG / 'data/AiChatService.kt'
BUBBLE = PKG / 'ui/components/ChatBubble.kt'


def fail(message):
    print('ERROR: ' + message, file=sys.stderr)
    raise SystemExit(1)


for required in (ZIP, AI, BUBBLE):
    if not required.is_file():
        fail(f'Missing generated project file: {required}')


def patch(path, old, new, label, marker):
    text = path.read_text(encoding='utf-8')
    if marker in text:
        return
    if text.count(old) != 1:
        fail(f'{label}: insertion point found {text.count(old)} times in {path.name} (expected 1); refusing to modify blindly')
    path.write_text(text.replace(old, new, 1), encoding='utf-8')


# ---------------------------------------------------------------- 1) ZipExporter helpers
helpers = r'''    private val knownExt = setOf(
        "html", "htm", "css", "js", "jsx", "ts", "tsx", "json", "xml", "md", "txt", "yml", "yaml", "toml", "ini",
        "properties", "gradle", "kts", "kt", "java", "py", "sh", "bat", "php", "sql", "c", "h", "cpp", "hpp", "cs",
        "go", "rs", "swift", "dart", "vue", "svg", "csv"
    )
    private val nameInLine = Regex("[A-Za-z0-9_@\\-./\\\\]+\\.[A-Za-z0-9]{1,10}")
    private val markerWithLabel = Regex(
        "^\\s*(?:<!--|//|/\\*|#|--|={2,}|-{3,})?\\s*(?:file(?:name)?|path|ملف)\\s*[:=]\\s*([A-Za-z0-9_@\\-./\\\\]+\\.[A-Za-z0-9]{1,10})\\s*(?:-->|\\*/|={2,}|-{3,})?\\s*$",
        RegexOption.IGNORE_CASE
    )
    private val markerBanner = Regex(
        "^\\s*(?:={2,}|-{3,}|#{2,})\\s*([A-Za-z0-9_@\\-./\\\\]+\\.[A-Za-z0-9]{1,10})\\s*(?:={2,}|-{3,}|#*)\\s*$"
    )

    private fun hasKnownExt(name: String) = name.substringAfterLast('.', "").lowercase() in knownExt

    private fun markerName(line: String): String? {
        val found = markerWithLabel.find(line)?.groupValues?.get(1) ?: markerBanner.find(line)?.groupValues?.get(1)
        return found?.takeIf { hasKnownExt(it) }
    }

    /** File name written on the line just before a code fence: "**index.html**", "### css/style.css", "File: app.js". */
    fun nameBefore(before: String): String? {
        val line = before.trimEnd().lineSequence().lastOrNull()?.trim().orEmpty()
        if (line.isEmpty() || line.length > 120 || line.startsWith("```")) return null
        val cleaned = line.replace(Regex("[*#`>\"'()\\[\\]:،؛]"), " ").trim()
        if (cleaned.split(Regex("\\s+")).size > 7) return null
        val token = nameInLine.findAll(cleaned).map { it.value }.filter { hasKnownExt(it) }.lastOrNull() ?: return null
        return safePath(token)
    }

    /** One block that merges several files (marker lines such as "// file: a.js") becomes one block per file. */
    fun splitMerged(block: CodeBlock): List<CodeBlock> {
        val lines = block.content.lines()
        val marks = ArrayList<Pair<Int, String>>()
        lines.forEachIndexed { i, l -> markerName(l)?.let { marks.add(i to it) } }
        if (marks.size < 2) return listOf(block)
        if (lines.take(marks[0].first).any { it.isNotBlank() }) return listOf(block)
        val out = ArrayList<CodeBlock>()
        for ((k, mark) in marks.withIndex()) {
            val end = if (k + 1 < marks.size) marks[k + 1].first else lines.size
            val body = lines.subList(mark.first + 1, end).joinToString("\n").trim('\n').trimEnd()
            if (body.isBlank()) continue
            val name = safePath(mark.second) ?: continue
            out.add(block.copy(language = name.substringAfterLast('.', block.language).lowercase(), content = body, isEdit = false, fileName = name))
        }
        return if (out.size >= 2) out else listOf(block)
    }

    fun defaultZipName(): String ='''
patch(ZIP, '    fun defaultZipName(): String =', helpers, 'ZipExporter helpers', 'fun nameBefore(')

# ---------------------------------------------------------------- 2) AiChatService.splitCode
old_blocks = '''        val blocks = fence.findAll(text).map {
            val parsed = ZipExporter.parseFence(it.groupValues[1], it.groupValues[2], it.groupValues[3])
            CodeBlock(
                language = parsed.first,
                content = it.groupValues[3].trimEnd(),
                isEdit = it.groupValues[2].contains("edit", ignoreCase = true),
                fileName = parsed.second
            )
        }.toList()'''
new_blocks = '''        val rawBlocks = fence.findAll(text).map {
            val parsed = ZipExporter.parseFence(it.groupValues[1], it.groupValues[2], it.groupValues[3])
            // Free models often write the file name on the line before the fence instead of on it.
            val named = parsed.second ?: ZipExporter.nameBefore(text.substring(0, it.range.first))
            CodeBlock(
                language = if (parsed.second == null && named != null && parsed.first.isBlank()) named.substringAfterLast('.', "").lowercase() else parsed.first,
                content = it.groupValues[3].trimEnd(),
                isEdit = it.groupValues[2].contains("edit", ignoreCase = true),
                fileName = named
            )
        }.toList()
        // One block that merges several files is split into separate files (not while editing an open file).
        val blocks = if (workingFile == null) rawBlocks.flatMap { ZipExporter.splitMerged(it) } else rawBlocks'''
patch(AI, old_blocks, new_blocks, 'splitCode', 'rawBlocks')

# ---------------------------------------------------------------- 3) stronger AI instructions (Arabic + English)
extra_ar = ('لا تقل أبداً إنك لا تستطيع إنشاء ملف zip: اكتب الملفات ببساطة وسيجمعها التطبيق. '
            'اكتب اسم الملف دائماً على سطر فتح الكتلة (مثل ```html index.html) وليس خارجها، ولا تضع عدة ملفات في كتلة واحدة. '
            'اكتب كل ملف كاملاً دون اختصار، وإن كان المشروع كبيراً فاكتب الملفات الأساسية فقط حتى لا يُقطع الرد.')
extra_en = ("Never say you cannot create a zip file: just write the files and the app packs them. "
            "Always write the file name on the opening fence line (for example ```html index.html), never outside it, and never put several files in one block. "
            "Write every file completely without shortening, and if the project is large write only the essential files so the answer is not cut off.")
patch(AI, 'قابل للحفظ."', 'قابل للحفظ. " + "' + extra_ar + '"', 'Arabic prompt', 'لا تقل أبداً إنك لا تستطيع إنشاء ملف zip')
patch(AI, 'downloadable zip automatically."', 'downloadable zip automatically. " + "' + extra_en + '"', 'English prompt', 'Never say you cannot create a zip file')

# ---------------------------------------------------------------- 4) ChatBubble: ZIP button for one or more files
patch(BUBBLE, '        if (message.code.size > 1) {\n            ZipButton(message.code, language)',
      '        if (message.code.isNotEmpty()) {\n            ZipButton(message.code, language)', 'ZIP button condition', 'message.code.isNotEmpty()) {\n            ZipButton')
patch(BUBBLE,
      'Text(language.tr("حفظ الكل كملف ZIP (${blocks.size} ملفات)", "Save all as ZIP (${blocks.size} files)"))',
      'Text(if (blocks.size == 1) language.tr("حفظ كملف ZIP", "Save as ZIP") else language.tr("حفظ الكل كملف ZIP (${blocks.size} ملفات)", "Save all as ZIP (${blocks.size} files)"))',
      'ZIP button label', 'language.tr("حفظ كملف ZIP"')

print('Zevorix ZIP patch installed: names outside fences, merged-file splitting, ZIP button for 1+ files, stronger AI instructions.')
__ZVX_END_zip_patch_py__

echo "Zevorix bundle: 12 files restored"
