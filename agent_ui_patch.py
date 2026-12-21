#!/usr/bin/env python3
"""AGENT UI V1: ربط وكيل التطبيق (AgentRunner) بشاشة المحادثة.

يُشغَّل من جذر المشروع بعد كل ترقيعات Kotlin (بعد Admin Stats وقبل Google Play compliance).
يتطلب أن يكون agent_core_patch.py قد أنشأ AgentService.kt و AgentRunner.kt.
آمن لإعادة التشغيل: كل ملف يحمل علامة ZV-AGENT-UI V1 فلا يُعدَّل مرتين.
إن لم يجد موضع حقن بالضبط (تغيّر هيكل الملف) يتوقف برسالة واضحة دون أن يكتب شيئاً ناقصاً.

ما يضيفه:
  MainUiState.kt   : agentMode + agentConfirm
  MainViewModel.kt : toggleAgentMode / answerAgentConfirm / runAgent (+ تنفيذ AgentHost: صورة، فيديو، موسيقى)
                     وخطاف في process(): الطلب غير المفهوم كأمر هاتف يذهب للوكيل عند تفعيل الوضع
  MainScreen.kt    : عنصر "وضع الوكيل" في قائمة الإعدادات + حوار تأكيد الأدوات المكلفة
"""
import glob
import os
import sys

MARK = "ZV-AGENT-UI V1"


def die(msg):
    sys.exit("agent_ui_patch: " + msg)


def find_one(name, sub=None):
    """sub: اسم المجلد الأب المطلوب. ضروري لأن حزمة zevorix_bundle.sh تنسخ نسخة قديمة صغيرة من
    MainViewModel.kt إلى جذر الحزمة (assistant/MainViewModel.kt) بجانب النسخة الحقيقية في viewmodel/."""
    hits = [p for p in glob.glob("app/src/main/java/**/" + name, recursive=True) if os.path.isfile(p)]
    if sub:
        hits = [p for p in hits if os.path.basename(os.path.dirname(p)) == sub]
    if len(hits) != 1:
        die("%s%s: وجدت %d ملفاً (المتوقع 1): %s - شغّل الباتش من جذر المشروع بعد setup.py"
            % (sub + "/" if sub else "", name, len(hits), ", ".join(hits)))
    return hits[0]


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, s):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


PENDING = {}   # path -> new text; nothing is written until every anchor was found


def replace_once(src, old, new, label):
    n = src.count(old)
    if n != 1:
        die("موضع الحقن '%s' وُجد %d مرة (المتوقع 1) - تغيّر هيكل الملف؟ أوقفت بأمان." % (label, n))
    return src.replace(old, new, 1)


# ---------------------------------------------------------------------------
# تحقق مسبق: ملفا الوكيل موجودان
# ---------------------------------------------------------------------------
find_one("AgentRunner.kt")
find_one("AgentService.kt")

# ---------------------------------------------------------------------------
# 1) MainUiState.kt
# ---------------------------------------------------------------------------
p_state = find_one("MainUiState.kt", "viewmodel")
s = read(p_state)
if MARK not in s:
    s = replace_once(
        s,
        "    val showPaywall: Boolean = false\n)",
        "    val showPaywall: Boolean = false,\n"
        "    /* " + MARK + " */\n"
        "    /** Agent mode: requests the phone parser does not understand go to the app agent (tools: labs, apps, search, image/video/music). */\n"
        "    val agentMode: Boolean = false,\n"
        "    /** Text of the confirmation dialog the agent is waiting on (null = none). */\n"
        "    val agentConfirm: String? = null\n)",
        "MainUiState.showPaywall",
    )
    PENDING[p_state] = s

# ---------------------------------------------------------------------------
# 2) MainViewModel.kt
# ---------------------------------------------------------------------------
VM_MEMBERS = r'''    // ---------------- /* ZV-AGENT-UI V1 */ App agent ----------------
    private var agentConfirmDeferred: kotlinx.coroutines.CompletableDeferred<Boolean>? = null

    // Agent mode is remembered between launches (ON by default; the user's last choice wins).
    private val agentPrefs = getApplication<Application>().getSharedPreferences("zv_agent", android.content.Context.MODE_PRIVATE)

    init {
        _uiState.update { it.copy(agentMode = agentPrefs.getBoolean("agent_mode", true)) }
    }

    fun toggleAgentMode() {
        val on = !_uiState.value.agentMode
        agentPrefs.edit().putBoolean("agent_mode", on).apply()
        _uiState.update { it.copy(agentMode = on) }
        val lang = _uiState.value.language
        repository.addAssistantMessage(
            if (on) lang.tr(
                "تم تفعيل وضع الوكيل. اطلب ما تريد وسأستعمل أدوات التطبيق (الورشات، فتح التطبيقات، البحث، توليد الصور والفيديو والموسيقى).",
                "Agent mode is on. Ask for what you want and I will use the app's tools (labs, open apps, web search, image / video / music generation)."
            ) else lang.tr("تم إيقاف وضع الوكيل.", "Agent mode is off.")
        )
    }

    fun answerAgentConfirm(ok: Boolean) {
        agentConfirmDeferred?.complete(ok)
        agentConfirmDeferred = null
        _uiState.update { it.copy(agentConfirm = null) }
    }

    /** One progress bubble at the end of the chat (replaced on every step). */
    private fun agentShowStep(line: String) {
        repository.removeLastPlaceholder()
        repository.addAssistantPlaceholder(line)
    }

    /** Shared by video and music: device id + license, then the same request the normal chat path sends. */
    private suspend fun agentMedia(lang: AppLanguage, call: suspend (String, String) -> AiResult): String {
        val app = getApplication<Application>()
        val deviceId = CreditsManager.currentDeviceId().ifBlank {
            withContext(Dispatchers.IO) {
                android.provider.Settings.Secure.getString(
                    app.contentResolver,
                    android.provider.Settings.Secure.ANDROID_ID
                ).orEmpty()
            }
        }
        val licenseKey = com.zevorix.assistant.data.LicenseManager.getRequestKey()
        return when (val r = call(deviceId, licenseKey)) {
            is AiResult.Success -> {
                repository.removeLastPlaceholder()
                repository.addAssistantMessage(r.text)
                repository.addAssistantPlaceholder(lang.tr("الوكيل يعمل...", "Agent is working..."))
                CreditsManager.syncWithCloud()
                "ok: request accepted, the result will appear in the chat when it is ready"
            }
            is AiResult.Error -> {
                if (r.kind == AiError.INSUFFICIENT_CREDITS) openPaywall()
                "error: " + r.kind
            }
        }
    }

    private suspend fun runAgent(text: String, lang: AppLanguage, speak: Boolean) {
        repository.addAssistantPlaceholder(lang.tr("الوكيل يعمل...", "Agent is working..."))
        val host = object : com.zevorix.assistant.data.AgentHost {
            override suspend fun confirm(message: String): Boolean {
                val d = kotlinx.coroutines.CompletableDeferred<Boolean>()
                agentConfirmDeferred = d
                _uiState.update { it.copy(agentConfirm = message) }
                return d.await()
            }

            override fun progress(line: String) {
                agentShowStep(line)
            }

            override suspend fun generateImage(prompt: String): String =
                when (val r = ai.generateImage(prompt)) {
                    is ImageResult.Success -> {
                        val path = withContext(Dispatchers.IO) { saveImage(r.bytes) }
                        if (path == null) {
                            "error: could not save the image"
                        } else {
                            repository.removeLastPlaceholder()
                            repository.addAssistantMessage(lang.tr("تفضل، هذه هي الصورة.", "Here is your image."), imagePath = path)
                            repository.addAssistantPlaceholder(lang.tr("الوكيل يعمل...", "Agent is working..."))
                            CreditsManager.recordSuccess(2)
                            "ok: image generated and shown in the chat"
                        }
                    }
                    is ImageResult.Error -> {
                        if (r.kind == AiError.INSUFFICIENT_CREDITS) openPaywall()
                        "error: image generation failed (" + r.kind + ")"
                    }
                }

            override suspend fun generateVideo(prompt: String, model: String?): String =
                agentMedia(lang) { did, key -> ai.generateVideoRequest(prompt, did, key, lang) }

            override suspend fun generateMusic(prompt: String): String =
                agentMedia(lang) { did, key -> ai.generateMusicRequest(prompt, did, key, lang) }
        }
        try {
            val answer = com.zevorix.assistant.data.AgentRunner.run(
                getApplication<Application>(), text, if (lang == AppLanguage.ENGLISH) "en" else "ar", host
            )
            reply(answer, lang, speak = speak)
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            reply(lang.tr("حدث خطأ في الوكيل.", "The agent hit an error."), lang, speak = speak)
        } finally {
            agentConfirmDeferred?.complete(false)
            agentConfirmDeferred = null
            _uiState.update { it.copy(agentConfirm = null) }
        }
    }

'''

p_vm = find_one("MainViewModel.kt", "viewmodel")
s = read(p_vm)
if MARK not in s:
    # (a) الأعضاء: قبل openPaywall
    s = replace_once(s, "    fun openPaywall() {\n", VM_MEMBERS + "    fun openPaywall() {\n", "MainViewModel.openPaywall")
    # (b) الخطاف: قبل فرع Unknown الرئيسي (بعد معالجات الأوامر المحلية، فتبقى أوامر الهاتف محلية)
    s = replace_once(
        s,
        "            if (parsed is ParsedCommand.Unknown) {\n                if (isImageRequest(text)) {\n",
        "            // " + MARK + ": agent mode -> the app agent handles what the phone parser did not understand\n"
        "            if (parsed is ParsedCommand.Unknown && _uiState.value.agentMode) {\n"
        "                runAgent(text, lang, speak)\n"
        "                return@launch\n"
        "            }\n\n"
        "            if (parsed is ParsedCommand.Unknown) {\n                if (isImageRequest(text)) {\n",
        "MainViewModel.process Unknown branch",
    )
    PENDING[p_vm] = s

# ---------------------------------------------------------------------------
# 3) MainScreen.kt
# ---------------------------------------------------------------------------
MENU_ITEM = r'''                                // ZV-AGENT-UI V1
                                DropdownMenuItem(
                                    text = {
                                        Text(
                                            if (state.agentMode) state.language.tr("وضع الوكيل: مفعّل (اضغط للإيقاف)", "Agent mode: ON (tap to turn off)")
                                            else state.language.tr("وضع الوكيل", "Agent mode")
                                        )
                                    },
                                    leadingIcon = { Text("🤖") },
                                    onClick = {
                                        showSettingsMenu = false
                                        viewModel.toggleAgentMode()
                                    }
                                )
'''

DIALOG = r'''        // ZV-AGENT-UI V1: the agent asks before an expensive action (image / video / music)
        state.agentConfirm?.let { agentMsg ->
            AlertDialog(
                onDismissRequest = { viewModel.answerAgentConfirm(false) },
                title = { Text(state.language.tr("تأكيد الوكيل", "Agent confirmation")) },
                text = { Text(agentMsg) },
                confirmButton = {
                    TextButton(onClick = { viewModel.answerAgentConfirm(true) }) { Text(state.language.tr("نعم", "Yes")) }
                },
                dismissButton = {
                    TextButton(onClick = { viewModel.answerAgentConfirm(false) }) { Text(state.language.tr("لا", "No")) }
                }
            )
        }
'''

p_screen = find_one("MainScreen.kt", "ui")
s = read(p_screen)
if MARK not in s:
    s = replace_once(s, "                                // APP_BUILDER_MENU_V1\n", MENU_ITEM + "                                // APP_BUILDER_MENU_V1\n", "MainScreen menu (APP_BUILDER_MENU_V1)")
    s = replace_once(
        s,
        "        val paymentOnForSheet by com.zevorix.assistant.data.PaymentConfigManager.isPaymentEnabled.collectAsStateWithLifecycle()\n",
        DIALOG + "        val paymentOnForSheet by com.zevorix.assistant.data.PaymentConfigManager.isPaymentEnabled.collectAsStateWithLifecycle()\n",
        "MainScreen dialog (paymentOnForSheet)",
    )
    PENDING[p_screen] = s

for _p, _txt in PENDING.items():
    write(_p, _txt)
    print(">> agent_ui: wrote", _p)
print(">> AGENT UI V1 applied")
