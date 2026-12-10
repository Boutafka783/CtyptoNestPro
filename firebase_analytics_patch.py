#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ==============================================================================
# firebase_analytics_patch.py  —  يضيف Firebase Analytics (GA4) لتطبيق Zevorix
#
# التشغيل (بعد python setup.py، من جذر المشروع الذي أنشأه):
#     python firebase_analytics_patch.py            # المجلد الحالي
#     python firebase_analytics_patch.py <مجلد>      # مجلد المشروع
#
# ماذا يفعل:
#   1) app/build.gradle.kts : إضافة firebase-analytics-ktx
#   2) AnalyticsTracker.kt  : غلاف آمن (لا ينهار التطبيق إن لم يوجد google-services.json)
#   3) VoiceAssistantApp.kt : تهيئة Analytics عند تشغيل التطبيق
#   4) IntentCommandHandler : حدث voice_command لكل أمر صوتي (نوع الأمر فقط، دون نصه)
#
# الأحداث التلقائية بعد الدمج (بلا أي كود): first_open, session_start, user_engagement,
# app_remove ... وهي التي تملأ Users / Active users / Realtime في Firebase Console.
#
# آمن للتشغيل أكثر من مرة (idempotent): كل تعديل يُطبَّق مرة واحدة فقط.
# كل استبدال يتطلب تطابقاً واحداً بالضبط، وإلا يتوقف بخطأ واضح دون كتابة نصف تعديل.
# ==============================================================================
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
PKG_DIR = os.path.join(ROOT, "app", "src", "main", "java", "com", "zevorix", "assistant")


def _read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def replace_once(path, old, new, marker):
    """يستبدل old بـ new مرة واحدة بالضبط؛ يتخطى إن كان marker موجوداً (طُبِّق سابقاً)."""
    if not os.path.exists(path):
        raise SystemExit("FA: file not found: {} (run this from the project root, or pass the folder)".format(path))
    text = _read(path)
    if marker in text:
        print("   = already applied: {}".format(os.path.relpath(path, ROOT)))
        return
    n = text.count(old)
    if n != 1:
        raise SystemExit("FA: expected exactly one match in {}: {!r} (found {})".format(path, old[:70], n))
    _write(path, text.replace(old, new, 1))
    print("   + patched: {}".format(os.path.relpath(path, ROOT)))


# ---- 1) Gradle ---------------------------------------------------------------
replace_once(
    os.path.join(ROOT, "app", "build.gradle.kts"),
    '    implementation("com.google.firebase:firebase-config-ktx:22.1.2")\n',
    '    implementation("com.google.firebase:firebase-config-ktx:22.1.2")\n'
    '    // Firebase Analytics (users / active users / realtime / custom events)\n'
    '    implementation("com.google.firebase:firebase-analytics-ktx:22.1.2")\n',
    "firebase-analytics-ktx",
)

# ---- 2) AnalyticsTracker.kt --------------------------------------------------
tracker_path = os.path.join(PKG_DIR, "AnalyticsTracker.kt")
if os.path.exists(tracker_path):
    print("   = already exists: app/.../AnalyticsTracker.kt")
else:
    if not os.path.isdir(PKG_DIR):
        raise SystemExit("FA: package folder not found: {}".format(PKG_DIR))
    _write(tracker_path, '''package com.zevorix.assistant

import android.content.Context
import android.os.Bundle
import android.util.Log
import com.google.firebase.analytics.FirebaseAnalytics

/**
 * Thin, crash-proof wrapper over Firebase Analytics.
 * Every call is wrapped in runCatching: if Firebase is not configured (no google-services.json),
 * the app keeps working and the events are simply dropped.
 * Only anonymous event names / command TYPES are sent (never the spoken text or any personal data).
 */
object AnalyticsTracker {
    private const val TAG = "AnalyticsTracker"
    @Volatile private var analytics: FirebaseAnalytics? = null

    fun init(context: Context) {
        runCatching { analytics = FirebaseAnalytics.getInstance(context.applicationContext) }
            .onFailure { Log.d(TAG, "analytics disabled: " + it.message) }
    }

    fun log(name: String, params: Map<String, String> = emptyMap()) {
        runCatching {
            val a = analytics ?: return
            val b = Bundle()
            for ((k, v) in params) b.putString(k.take(40), v.take(100))
            a.logEvent(name.take(40), b)
        }
    }

    /** One event per executed voice command; [type] is the command class name (e.g. Call, LaunchApp). */
    fun logCommand(type: String) = log("voice_command", mapOf("type" to type))
}
''')
    print("   + created: app/.../AnalyticsTracker.kt")

# ---- 3) VoiceAssistantApp.kt -------------------------------------------------
replace_once(
    os.path.join(PKG_DIR, "VoiceAssistantApp.kt"),
    "        InstallTracker.trackFirstOpen(this)\n",
    "        InstallTracker.trackFirstOpen(this)\n"
    "        // Firebase Analytics (first_open / session_start / users are collected automatically).\n"
    "        AnalyticsTracker.init(this)\n",
    "AnalyticsTracker.init(this)",
)

# ---- 4) حدث لكل أمر صوتي -----------------------------------------------------
replace_once(
    os.path.join(PKG_DIR, "commands", "IntentCommandHandler.kt"),
    "    suspend fun execute(command: ParsedCommand, lang: AppLanguage): CommandResult = try {\n"
    "        when (command) {\n",
    "    suspend fun execute(command: ParsedCommand, lang: AppLanguage): CommandResult = try {\n"
    "        com.zevorix.assistant.AnalyticsTracker.logCommand(command::class.java.simpleName)\n"
    "        when (command) {\n",
    "AnalyticsTracker.logCommand",
)

print(">> Firebase Analytics patch applied.")
print("   تأكد أن السر GOOGLE_SERVICES_JSON في GitHub يحوي google-services.json لتطبيق Android نفسه (com.zevorix.assistant).")
