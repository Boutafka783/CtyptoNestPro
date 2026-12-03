#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hands_free_patch.py  —  شغّله بعد  python setup.py  (من جذر المشروع):   python hands_free_patch.py
ويصلح أيضاً إن ألصقته في آخر setup.py (يستعمل دوال setup.py إن وُجدت).
"""
import os
import sys

if "write_file" not in globals():
    def write_file(path, content):
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)

if "_replace_once" not in globals():
    def _replace_once(path, old, new):
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        if text.count(old) != 1:
            raise RuntimeError("Expected exactly one match in {}: {!r} (found {})".format(path, old[:70], text.count(old)))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace(old, new, 1))

# ==============================================================================
# «حدثني» = اللايف (Live) في الخلفية، حتى والشاشة مقفلة
#  - WakeWordService (الخدمة الأمامية الموجودة أصلاً) يلتقط الكلمة «حدثني» بحدود كلمة صارمة (لا يلتقط «تحدثني»)
#  - بدل الاستدعاء الصوتي القديم: تشغّل HandsFreeSession محرك اللايف نفسه (LiveVoiceEngine) بلا أي واجهة:
#    نفس الأصوات البشرية، المقاطعة بالصوت، الاستماع بالعربية والإنجليزية معاً، والرد بلغة المستخدم.
#  - تنتهي بالصمت 3 جولات متتالية، أو بقول «توقف / شكراً / bye»، أو بفتح التطبيق، أو بعد 10 دقائق بلا كلام
#  - إن قيلت «حدثني عن X» في جملة واحدة يُرسل «عن X» فوراً كأول سؤال
#  - الكلمتان القديمتان («يا مساعد» / zevorix) تبقيان على سلوكهما القديم (فتح التطبيق)
# شغّله بعد setup.py (يحتاج LiveVoiceEngine.kt الذي ينشئه setup.py) ولا يلزم تعديل الـ Manifest.
# ==============================================================================
_HF_PKG = "app/src/main/java/com/zevorix/assistant"
_HF_WW = _HF_PKG + "/service/WakeWordService.kt"
_HF_LIVE = _HF_PKG + "/speech/LiveVoiceEngine.kt"

# ---- 0) محرك اللايف: خطافات للتشغيل بلا واجهة (الشاشة مقفلة). كلها اختيارية ولا تغيّر شاشة اللايف العادية ----
# ENGINE HOOKS BEGIN
if not os.path.exists(_HF_LIVE):
    raise RuntimeError("HANDS-FREE: LiveVoiceEngine.kt not found - run setup.py (with the LIVE section) first.")
if "var onRest" not in open(_HF_LIVE, encoding="utf-8").read():
    # (a) public hooks
    _replace_once(
        _HF_LIVE,
        "    val state: StateFlow<LiveState> = _state.asStateFlow()\n",
        "    val state: StateFlow<LiveState> = _state.asStateFlow()\n"
        "\n"
        "    // ---- Headless use (the wake word «حدثني» runs this engine inside a service with the screen off) ----\n"
        "    /** Silent listening rounds in a row before the engine gives up (a screen waits for a microphone tap instead). */\n"
        "    var maxSilentStrikes: Int = MAX_SILENT_STRIKES\n"
        "\n"
        "    /** Called when the engine can no longer continue by itself (too much silence, no microphone permission, no balance). */\n"
        "    var onRest: (() -> Unit)? = null\n"
        "\n"
        "    /** Return true to consume what the user said instead of sending it to the AI (for example «stop»). */\n"
        "    var interceptUtterance: ((String) -> Boolean)? = null\n"
        "\n"
        "    private var closing: (() -> Unit)? = null\n",
    )
    # (b) start with a first sentence already said («حدثني عن ...»)
    _replace_once(
        _HF_LIVE,
        "    fun start() {\n"
        "        if (active) return\n"
        "        active = true\n"
        "        silentStrikes = 0\n"
        "        _state.update { it.copy(humanOk = VoiceSettings.canUseHuman(app)) }\n"
        "        startListening()\n"
        "    }\n",
        "    fun start(firstQuery: String = \"\") {\n"
        "        if (active) return\n"
        "        active = true\n"
        "        silentStrikes = 0\n"
        "        _state.update { it.copy(humanOk = VoiceSettings.canUseHuman(app)) }\n"
        "        if (firstQuery.isNotBlank()) handleUtterance(firstQuery) else startListening()\n"
        "    }\n"
        "\n"
        "    /** Says a last sentence and then calls [then] instead of listening again (headless sessions: the goodbye). */\n"
        "    fun sayAndClose(text: String, then: () -> Unit) {\n"
        "        if (!active) {\n"
        "            then()\n"
        "            return\n"
        "        }\n"
        "        turn++\n"
        "        chatJob?.cancel()\n"
        "        recognizer.cancel()\n"
        "        unmuteEarcons()\n"
        "        pending.setLength(0)\n"
        "        streamDone = true\n"
        "        replySaved = true\n"
        "        closing = then\n"
        "        speakPiece(text)\n"
        "    }\n",
    )
    # (c) a sentence like «stop» can be consumed by the owner of the engine
    _replace_once(
        _HF_LIVE,
        "    private fun handleUtterance(raw: String) {\n"
        "        val clean = raw.trim()\n",
        "    private fun handleUtterance(raw: String) {\n"
        "        val clean = raw.trim()\n"
        "        if (clean.isNotEmpty() && interceptUtterance?.invoke(clean) == true) return\n",
    )
    # (d) too much silence: a headless owner ends the session; a screen keeps waiting for the microphone tap
    _replace_once(
        _HF_LIVE,
        "        silentStrikes++\n"
        "        if (silentStrikes >= MAX_SILENT_STRIKES) {\n",
        "        silentStrikes++\n"
        "        if (silentStrikes >= maxSilentStrikes) {\n"
        "            val rest = onRest\n"
        "            if (rest != null) {\n"
        "                _state.update { it.copy(status = LiveStatus.IDLE, partial = \"\") }\n"
        "                rest()\n"
        "                return\n"
        "            }\n",
    )
    # (e) other dead ends also tell the owner (no recognizer, no microphone permission, no balance)
    _replace_once(
        _HF_LIVE,
        "            _state.update { it.copy(status = LiveStatus.IDLE) }\n"
        "            return\n"
        "        }\n"
        "        stopSpeaking()\n",
        "            _state.update { it.copy(status = LiveStatus.IDLE) }\n"
        "            onRest?.invoke()\n"
        "            return\n"
        "        }\n"
        "        stopSpeaking()\n",
    )
    _replace_once(
        _HF_LIVE,
        "        if (code == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {\n"
        "            _state.update { it.copy(status = LiveStatus.IDLE) }\n",
        "        if (code == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {\n"
        "            _state.update { it.copy(status = LiveStatus.IDLE) }\n"
        "            onRest?.invoke()\n",
    )
    _replace_once(
        _HF_LIVE,
        "AiError.BAD_KEY) {\n",
        "AiError.BAD_KEY) {\n"
        "                        onRest?.invoke()\n",
    )
    # (f) after the closing sentence: no more listening, tell the owner; the user cannot interrupt the goodbye
    _replace_once(
        _HF_LIVE,
        "    private fun finishTurn() {\n"
        "        speaking = false\n"
        "        bargeIn.stop()\n",
        "    private fun finishTurn() {\n"
        "        speaking = false\n"
        "        bargeIn.stop()\n"
        "        val closer = closing\n"
        "        if (closer != null) {\n"
        "            closing = null\n"
        "            _state.update { it.copy(status = LiveStatus.IDLE) }\n"
        "            closer()\n"
        "            return\n"
        "        }\n",
    )
    _replace_once(
        _HF_LIVE,
        "        if (!active || _state.value.status != LiveStatus.SPEAKING) return\n",
        "        if (!active || _state.value.status != LiveStatus.SPEAKING) return\n"
        "        if (closing != null) return\n",
    )
# ENGINE HOOKS END

write_file(_HF_PKG + "/service/HandsFreeSession.kt", r'''package com.zevorix.assistant.service

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import com.zevorix.assistant.speech.LiveVoiceEngine
import com.zevorix.assistant.viewmodel.AppLanguage

/**
 * «حدثني» opens the LIVE conversation in the background: this class owns a [LiveVoiceEngine] (the same engine as the
 * full-screen Live: human voices, barge-in, Arabic + English listening, replies in the user's language) and runs it
 * with NO Activity, inside [WakeWordService] (a foreground microphone service), so it works with the screen locked.
 * Everything runs on the main thread.
 */
class HandsFreeSession(
    context: Context,
    private val firstQuery: String,
    private val onFinished: () -> Unit
) {

    companion object {
        private const val PREFS = "hands_free"
        private const val KEY_ENABLED = "enabled"
        private const val MAX_SILENT_ROUNDS = 3
        private const val IDLE_LIMIT_MS = 10 * 60_000L
        private const val GOODBYE_LIMIT_MS = 8_000L

        private val STOP_WORDS = listOf("توقف", "كفى", "شكرا", "الى اللقاء", "مع السلامة", "وداعا", "stop", "bye", "goodbye", "thank you")

        // «حدثني» as a WHOLE word (so «تحدثني» does not match). Used on text already passed through normalize().
        private val keywordRegex = Regex("(?<![\\p{L}])حد[ثت]ني(?![\\p{L}])")

        fun isEnabled(context: Context): Boolean =
            context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_ENABLED, true)

        fun setEnabled(context: Context, value: Boolean) {
            context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit().putBoolean(KEY_ENABLED, value).apply()
        }

        /** null = the text does not contain the keyword; otherwise whatever was said after it (may be empty). */
        fun queryAfterKeyword(heard: String): String? {
            val t = WakeWordService.normalize(heard)
            val m = keywordRegex.find(t) ?: return null
            return t.substring(m.range.last + 1).trim(' ', ',', '.', '،', '؟', '?', '!')
        }

    }

    private val appContext = context.applicationContext
    private val handler = Handler(Looper.getMainLooper())
    private val audio = appContext.getSystemService(AudioManager::class.java)
    private val engine = LiveVoiceEngine(appContext, ProactiveScheduler.language(appContext))

    private var focusRequest: AudioFocusRequest? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var finished = false

    private val idleTimeout = Runnable { finish() }

    // ------------------------------------------------------------------ lifecycle

    fun start() {
        acquireWakeLock()
        requestFocus()
        beep()
        resetIdleTimer()
        engine.maxSilentStrikes = MAX_SILENT_ROUNDS
        engine.onRest = {
            handler.post {
                if (!finished) {
                    beep()
                    finish()
                }
            }
        }
        engine.interceptUtterance = { text ->
            if (isStop(text)) {
                handler.post { goodbye(text) }
                true
            } else {
                resetIdleTimer()
                false
            }
        }
        // The short pause lets the confirmation beep be heard before the engine mutes the system sounds to listen.
        handler.postDelayed({ if (!finished) engine.start(firstQuery) }, 350L)
    }

    /** Stops quietly (the app came to the screen, or the service is being destroyed). Does not call onFinished. */
    fun cancel() {
        if (!finished) shutdown()
    }

    private fun finish() {
        if (finished) return
        shutdown()
        onFinished()
    }

    private fun shutdown() {
        finished = true
        handler.removeCallbacksAndMessages(null)
        engine.onRest = null
        engine.interceptUtterance = null
        try { engine.end() } catch (_: Exception) { }
        abandonFocus()
        try { wakeLock?.takeIf { it.isHeld }?.release() } catch (_: Exception) { }
        wakeLock = null
    }

    private fun resetIdleTimer() {
        handler.removeCallbacks(idleTimeout)
        handler.postDelayed(idleTimeout, IDLE_LIMIT_MS)
    }

    // ------------------------------------------------------------------ stop words

    private fun isStop(text: String): Boolean {
        val t = WakeWordService.normalize(text)
        if (t.split(' ').size > 4) return false
        return STOP_WORDS.any { t.contains(WakeWordService.normalize(it)) }
    }

    /** Says goodbye in the language the user used, then ends (a watchdog ends it anyway if the voice never reports back). */
    private fun goodbye(heard: String) {
        if (finished) return
        handler.removeCallbacks(idleTimeout)
        handler.postDelayed({ finish() }, GOODBYE_LIMIT_MS)
        engine.sayAndClose(AppLanguage.detect(heard).tr("حسناً، إلى اللقاء.", "Okay, goodbye.")) { finish() }
    }

    // ------------------------------------------------------------------ system helpers

    private fun beep() {
        try {
            val tone = ToneGenerator(AudioManager.STREAM_MUSIC, 70)
            tone.startTone(ToneGenerator.TONE_PROP_ACK, 120)
            handler.postDelayed({ try { tone.release() } catch (_: Exception) { } }, 400L)
        } catch (_: Exception) { }
    }

    private fun acquireWakeLock() {
        try {
            val pm = appContext.getSystemService(PowerManager::class.java)
            wakeLock = pm?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "zevorix:handsfree")?.apply {
                setReferenceCounted(false)
                acquire(IDLE_LIMIT_MS + 30_000L)
            }
        } catch (_: Exception) { }
    }

    private fun requestFocus() {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                val req = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                    .setAudioAttributes(
                        AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_ASSISTANT)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                            .build()
                    )
                    .build()
                focusRequest = req
                audio?.requestAudioFocus(req)
            } else {
                @Suppress("DEPRECATION")
                audio?.requestAudioFocus(null, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
            }
        } catch (_: Exception) { }
    }

    private fun abandonFocus() {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                focusRequest?.let { audio?.abandonAudioFocusRequest(it) }
            } else {
                @Suppress("DEPRECATION")
                audio?.abandonAudioFocus(null)
            }
        } catch (_: Exception) { }
        focusRequest = null
    }
}
''')

# ---- 1) الكلمة «حدثني» (بحدود كلمة، وتقبل حدتني) ضمن مطابقات الاستدعاء ----
_replace_once(
    _HF_WW,
    '            Regex("ز[يا]?[فڤ]و?ر[ي]?[كق]س")\n',
    '            Regex("ز[يا]?[فڤ]و?ر[ي]?[كق]س"),\n'
    '            Regex("(?<![\\\\p{L}])حد[ثت]ني(?![\\\\p{L}])")\n',
)

# ---- 2) عند سماع «حدثني» ابدأ الجلسة الصوتية بدل فتح الواجهة ----
_replace_once(
    _HF_WW,
    '        if (texts.none { containsWakeWord(it) }) return false\n'
    '        onWakeWord()\n'
    '        return true\n',
    '        val heard = texts.firstOrNull { containsWakeWord(it) } ?: return false\n'
    '        if (!startHandsFree(heard)) onWakeWord()\n'
    '        return true\n',
)
_replace_once(
    _HF_WW,
    '    private fun onWakeWord() {\n',
    '    private var session: HandsFreeSession? = null\n'
    '\n'
    '    /** @return true when the keyword was «حدثني» and a hands-free conversation started (no Activity is opened). */\n'
    '    private fun startHandsFree(heard: String): Boolean {\n'
    '        if (session != null || !HandsFreeSession.isEnabled(this)) return false\n'
    '        val firstQuery = HandsFreeSession.queryAfterKeyword(heard) ?: return false\n'
    '        pauseListening()\n'
    '        val s = HandsFreeSession(this, firstQuery) {\n'
    '            session = null\n'
    '            resumeListening()\n'
    '        }\n'
    '        session = s\n'
    '        s.start()\n'
    '        return true\n'
    '    }\n'
    '\n'
    '    private fun onWakeWord() {\n',
)

# ---- 3) لا تتصادم الجلسة مع حلقة انتظار الكلمة ----
_replace_once(
    _HF_WW,
    '        if (destroyed || visibleActivities > 0 || micBusy) return\n',
    '        if (destroyed || visibleActivities > 0 || micBusy || session != null) return\n',
)
_replace_once(
    _HF_WW,
    '        if (visibleActivities > 0 || micBusy) pauseListening() else resumeListening()\n',
    '        if (visibleActivities > 0) {\n'
    '            session?.cancel() // the app is on screen: it owns the microphone now\n'
    '            session = null\n'
    '        }\n'
    '        if (visibleActivities > 0 || micBusy) pauseListening() else resumeListening()\n',
)
_replace_once(
    _HF_WW,
    '    override fun onDestroy() {\n        destroyed = true\n',
    '    override fun onDestroy() {\n        session?.cancel()\n        session = null\n        destroyed = true\n',
)

if not (
    os.path.exists(_HF_PKG + "/service/HandsFreeSession.kt")
    and "startHandsFree(heard)" in open(_HF_WW, encoding="utf-8").read()
    and "session != null) return" in open(_HF_WW, encoding="utf-8").read()
    and "sayAndClose" in open(_HF_LIVE, encoding="utf-8").read()
):
    raise RuntimeError("HANDS-FREE: wiring is incomplete.")

print(">> HANDS-FREE applied: say «حدثني» (even with the phone locked) -> the LIVE conversation runs in the background inside WakeWordService "
      "(HandsFreeSession.kt + LiveVoiceEngine); stop with «توقف / شكراً» or after 3 silent rounds.")
