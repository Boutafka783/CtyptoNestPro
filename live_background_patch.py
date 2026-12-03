#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
live_background_patch.py  —  زر «يعمل بالخلفية» داخل شاشة لايف.

شغّله بعد  python setup.py  (من جذر المشروع):   python live_background_patch.py
أو الصقه كما هو في آخر setup.py (يستعمل write_file و _replace_once إن وُجدتا).
لا يتعارض مع hands_free_patch.py: يعمل قبله أو بعده.

ماذا يفعل:
  - زر 🔒 داخل شاشة لايف. عند تفعيله تنتقل المحادثة نفسها إلى خدمة أمامية (LiveBackgroundService)
    فتستمر والشاشة مقفلة أو التطبيق مغلق أو مفتوح، بلا أي نغمة، وبلا حدّ للصمت ولا مهلة زمنية.
  - لا تتوقف إلا بإطفاء الزر (من الشاشة أو من زر «إيقاف» في الإشعار).
  - لا يحتاج أذونات جديدة: يستعمل خدمة من نوع microphone (مصرّح بها أصلاً) ويعلن الخدمة في الـ Manifest.
"""
import os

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

_LB_PKG = "app/src/main/java/com/zevorix/assistant"
_LB_ENGINE = _LB_PKG + "/speech/LiveVoiceEngine.kt"
_LB_SCREEN = _LB_PKG + "/ui/components/LiveVoiceScreen.kt"
_LB_MANIFEST = "app/src/main/AndroidManifest.xml"

for _p in (_LB_ENGINE, _LB_SCREEN, _LB_MANIFEST):
    if not os.path.exists(_p):
        raise RuntimeError("LIVE-BG: {} not found - run setup.py (with the LIVE section) first.".format(_p))

# ---- 0) المحرك: وضع «مستمر» (لا يستسلم للصمت أبداً). لا يلمس المواضع التي يعدّلها hands_free_patch ----
_lb_engine_text = open(_LB_ENGINE, encoding="utf-8").read()
if "var persistent" not in _lb_engine_text:
    _replace_once(
        _LB_ENGINE,
        "    private var silentStrikes = 0\n",
        "    private var silentStrikes = 0\n"
        "\n"
        "    /** Background Live (the button): never rests by itself, keeps listening until its owner stops it. */\n"
        "    var persistent: Boolean = false\n",
    )
    _replace_once(
        _LB_ENGINE,
        "    private fun retryOrRest() {\n",
        "    private fun retryOrRest() {\n"
        "        if (persistent) silentStrikes = 0\n",
    )

# ---- 1) المتحكم المشترك بين الشاشة والخدمة ----
write_file(_LB_PKG + "/service/LiveBackground.kt", r'''package com.zevorix.assistant.service

import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat
import com.zevorix.assistant.speech.LiveVoiceEngine
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Background Live switch. While it is on, the live conversation engine lives inside [LiveBackgroundService]
 * (a foreground microphone service), so it keeps going with the screen locked or the app closed.
 * The Live screen observes [engine]: non-null means the switch is on, and the screen shows and drives that same engine.
 */
object LiveBackground {
    private val _engine = MutableStateFlow<LiveVoiceEngine?>(null)
    val engine: StateFlow<LiveVoiceEngine?> = _engine.asStateFlow()

    fun isOn(): Boolean = _engine.value != null

    /** Call it while the app is on screen (Android only lets a microphone service start from the foreground). */
    fun start(context: Context): Boolean {
        val app = context.applicationContext
        if (!WakeWordService.hasMicPermission(app)) return false
        return try {
            ContextCompat.startForegroundService(app, Intent(app, LiveBackgroundService::class.java))
            true
        } catch (e: Exception) {
            false
        }
    }

    fun stop(context: Context) {
        val app = context.applicationContext
        try {
            app.stopService(Intent(app, LiveBackgroundService::class.java))
        } catch (_: Exception) { }
    }

    internal fun attach(e: LiveVoiceEngine) {
        _engine.value = e
    }

    internal fun detach() {
        _engine.value = null
    }
}
''')

# ---- 2) الخدمة الأمامية التي تحمل المحرك (بلا أي نغمة) ----
write_file(_LB_PKG + "/service/LiveBackgroundService.kt", r'''package com.zevorix.assistant.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import com.zevorix.assistant.speech.LiveStatus
import com.zevorix.assistant.speech.LiveVoiceEngine

/**
 * Runs the Live conversation with no Activity: screen locked, app closed or open. It makes NO tone or beep at all
 * (no confirmation sound, no goodbye sound), has no silence limit and no time limit; it stops only when the Live
 * button is switched off or the notification's Stop button is pressed.
 */
class LiveBackgroundService : Service() {

    companion object {
        const val ACTION_STOP = "com.zevorix.assistant.LIVE_BACKGROUND_STOP"
        private const val CHANNEL_ID = "va_live_background"
        private const val NOTIFICATION_ID = 7020
        private const val START_DELAY_MS = 700L        // lets the screen's own engine release the microphone first
        private const val WATCHDOG_MS = 5_000L
        private const val WATCHDOG_IDLE_TICKS = 3      // idle this long (15 s) = the engine stopped by itself: wake it
        private const val WAKE_LOCK_MS = 4 * 60 * 60_000L
    }

    private val handler = Handler(Looper.getMainLooper())
    private var engine: LiveVoiceEngine? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var idleTicks = 0
    private var destroyed = false

    private val watchdog = object : Runnable {
        override fun run() {
            if (destroyed) return
            val e = engine
            if (e != null) {
                if (e.state.value.status == LiveStatus.IDLE) {
                    idleTicks++
                    if (idleTicks >= WATCHDOG_IDLE_TICKS) {
                        idleTicks = 0
                        e.onMicTap() // IDLE -> listens again
                    }
                } else {
                    idleTicks = 0
                }
            }
            renewWakeLock()
            handler.postDelayed(this, WATCHDOG_MS)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (!WakeWordService.hasMicPermission(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        // Must be called within a few seconds of startForegroundService().
        try {
            val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
            } else {
                0
            }
            ServiceCompat.startForeground(this, NOTIFICATION_ID, buildNotification(), type)
        } catch (e: Exception) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (engine != null) return START_NOT_STICKY // already running

        WakeWordService.setMicBusy(true) // the wake-word loop must not fight over the microphone
        acquireWakeLock()
        val e = LiveVoiceEngine(applicationContext, ProactiveScheduler.language(applicationContext))
        e.persistent = true
        engine = e
        LiveBackground.attach(e)
        handler.postDelayed({ if (!destroyed) e.start() }, START_DELAY_MS)
        handler.postDelayed(watchdog, WATCHDOG_MS)
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        destroyed = true
        handler.removeCallbacksAndMessages(null)
        val e = engine
        engine = null
        // The engine is stopped first so the microphone is free when the screen (if open) starts its own engine again.
        try { e?.end() } catch (_: Exception) { }
        LiveBackground.detach()
        WakeWordService.setMicBusy(false)
        try { wakeLock?.takeIf { it.isHeld }?.release() } catch (_: Exception) { }
        wakeLock = null
        super.onDestroy()
    }

    // ------------------------------------------------------------------ helpers

    private fun acquireWakeLock() {
        try {
            val pm = getSystemService(PowerManager::class.java)
            wakeLock = pm?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "zevorix:livebg")?.apply {
                setReferenceCounted(false)
                acquire(WAKE_LOCK_MS)
            }
        } catch (_: Exception) { }
    }

    private fun renewWakeLock() {
        try {
            val lock = wakeLock
            if (lock != null && !lock.isHeld) lock.acquire(WAKE_LOCK_MS)
        } catch (_: Exception) { }
    }

    private fun buildNotification(): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && nm.getNotificationChannel(CHANNEL_ID) == null) {
            val channel = NotificationChannel(CHANNEL_ID, "Live (background)", NotificationManager.IMPORTANCE_LOW)
            channel.setSound(null, null)
            channel.enableVibration(false)
            channel.setShowBadge(false)
            nm.createNotificationChannel(channel)
        }
        val lang = ProactiveScheduler.language(this)
        val open = packageManager.getLaunchIntentForPackage(packageName)?.let {
            PendingIntent.getActivity(this, 0, it, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        }
        val stop = PendingIntent.getService(
            this, 1,
            Intent(this, LiveBackgroundService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle(lang.tr("لايف يعمل في الخلفية", "Live is running in the background"))
            .setContentText(lang.tr("المحادثة مستمرة حتى توقفها.", "The conversation continues until you stop it."))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setContentIntent(open)
            .addAction(android.R.drawable.ic_media_pause, lang.tr("إيقاف", "Stop"), stop)
            .build()
    }
}
''')

# ---- 3) إعلان الخدمة في الـ Manifest (نوع microphone كخدمة الاستدعاء الصوتي) ----
_lb_manifest_text = open(_LB_MANIFEST, encoding="utf-8").read()
if "LiveBackgroundService" not in _lb_manifest_text:
    _replace_once(
        _LB_MANIFEST,
        '<service android:name=".service.WakeWordService" android:exported="false" android:foregroundServiceType="microphone" />\n',
        '<service android:name=".service.WakeWordService" android:exported="false" android:foregroundServiceType="microphone" />\n'
        '\n'
        '        <!-- Live in the background (the Live screen button): microphone service, no sounds -->\n'
        '        <service android:name=".service.LiveBackgroundService" android:exported="false" android:foregroundServiceType="microphone" />\n',
    )

# ---- 4) شاشة لايف: الزر + استعمال محرك الخدمة عند التفعيل ----
if "LiveBackground" not in open(_LB_SCREEN, encoding="utf-8").read():
    _replace_once(
        _LB_SCREEN,
        "import com.zevorix.assistant.speech.HumanVoices\n",
        "import android.content.Context\n"
        "import android.content.Intent\n"
        "import android.os.PowerManager\n"
        "import android.provider.Settings\n"
        "import com.zevorix.assistant.service.LiveBackground\n"
        "import com.zevorix.assistant.speech.HumanVoices\n",
    )
    # the engine: the service's one while the switch is on, otherwise the screen's own (as before)
    _replace_once(
        _LB_SCREEN,
        "    val engine = remember { LiveVoiceEngine(context, phoneLanguage) }\n"
        "    val st by engine.state.collectAsState()\n",
        "    // Background Live: while the switch is on, the engine lives in LiveBackgroundService (screen locked / app closed)\n"
        "    // and this screen only shows and drives that same engine. Otherwise the screen owns its own engine, as before.\n"
        "    val bgEngine by LiveBackground.engine.collectAsState()\n"
        "    val bgOn = bgEngine != null\n"
        "    val localEngine = remember(bgOn) {\n"
        "        if (bgOn) null else LiveVoiceEngine(context, phoneLanguage)\n"
        "    }\n"
        "    val engine = bgEngine ?: localEngine!!\n"
        "    val batteryFree = remember(bgOn) { isBatteryFree(context) }\n"
        "    val st by engine.state.collectAsState()\n",
    )
    _replace_once(
        _LB_SCREEN,
        "    DisposableEffect(engine) {\n"
        "        engine.start()\n"
        "        onDispose { engine.end() }\n"
        "    }\n",
        "    DisposableEffect(localEngine) {\n"
        "        localEngine?.start()\n"
        "        onDispose { localEngine?.end() }\n"
        "    }\n",
    )
    # while the background switch is on the screen may lock normally
    _replace_once(
        _LB_SCREEN,
        "        DisposableEffect(view) {\n"
        "            view.keepScreenOn = true\n",
        "        DisposableEffect(view, bgOn) {\n"
        "            view.keepScreenOn = !bgOn\n",
    )
    # the switch itself
    _replace_once(
        _LB_SCREEN,
        '                // Voice picker: tap a voice to hear it; "Mix" changes the voice with every reply.\n',
        '                // Background Live: the same conversation keeps going with the screen locked or the app closed, until switched off.\n'
        '                Row(\n'
        '                    horizontalArrangement = Arrangement.spacedBy(8.dp),\n'
        '                    modifier = Modifier\n'
        '                        .fillMaxWidth()\n'
        '                        .padding(top = 12.dp)\n'
        '                        .horizontalScroll(rememberScrollState())\n'
        '                ) {\n'
        '                    VoiceChip(\n'
        '                        text = language.tr("🔒 يعمل بالخلفية", "🔒 Keep running in background"),\n'
        '                        selected = bgOn,\n'
        '                        onClick = { if (bgOn) LiveBackground.stop(context) else LiveBackground.start(context) }\n'
        '                    )\n'
        '                    if (bgOn && !batteryFree) {\n'
        '                        VoiceChip(\n'
        '                            text = language.tr("🔋 استثناء البطارية", "🔋 Battery: allow"),\n'
        '                            selected = false,\n'
        '                            onClick = { openBatterySettings(context) }\n'
        '                        )\n'
        '                    }\n'
        '                }\n'
        '                if (bgOn) {\n'
        '                    Text(\n'
        '                        text = language.tr(\n'
        '                            "المحادثة مستمرة حتى لو أُقفلت الشاشة أو أُغلق التطبيق، ولا تتوقف إلا بإطفاء هذا الزر.",\n'
        '                            "The conversation keeps going with the screen locked or the app closed, until you switch this off."\n'
        '                        ),\n'
        '                        color = Color.White.copy(alpha = 0.6f),\n'
        '                        fontSize = 12.sp,\n'
        '                        textAlign = TextAlign.Center,\n'
        '                        modifier = Modifier.padding(top = 6.dp)\n'
        '                    )\n'
        '                }\n'
        '\n'
        '                // Voice picker: tap a voice to hear it; "Mix" changes the voice with every reply.\n',
    )
    # helpers
    _replace_once(
        _LB_SCREEN,
        "@Composable\n"
        "private fun VoiceChip(text: String, selected: Boolean, onClick: () -> Unit) {\n",
        "/** True when the system already lets the app run without battery limits (needed for very long background talks). */\n"
        "private fun isBatteryFree(context: Context): Boolean = try {\n"
        "    context.getSystemService(PowerManager::class.java)?.isIgnoringBatteryOptimizations(context.packageName) ?: true\n"
        "} catch (_: Exception) {\n"
        "    true\n"
        "}\n"
        "\n"
        "private fun openBatterySettings(context: Context) {\n"
        "    try {\n"
        "        context.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))\n"
        "    } catch (_: Exception) { }\n"
        "}\n"
        "\n"
        "@Composable\n"
        "private fun VoiceChip(text: String, selected: Boolean, onClick: () -> Unit) {\n",
    )

_lb_check_screen = open(_LB_SCREEN, encoding="utf-8").read()
if not (
    os.path.exists(_LB_PKG + "/service/LiveBackgroundService.kt")
    and "LiveBackground.start(context)" in _lb_check_screen
    and "var persistent" in open(_LB_ENGINE, encoding="utf-8").read()
    and "LiveBackgroundService" in open(_LB_MANIFEST, encoding="utf-8").read()
):
    raise RuntimeError("LIVE-BG: wiring is incomplete.")

print(">> LIVE-BG applied: the 🔒 button inside Live moves the conversation to a foreground microphone service "
      "(no sounds, no silence or time limit) that runs with the screen locked or the app closed until the button is switched off.")
