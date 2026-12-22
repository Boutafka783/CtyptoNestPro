#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# model_notice_patch.py — shows a short on-screen message with the model that really answered.
#   python model_notice_patch.py [project dir]      (run after all other patches; safe to run twice)
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
PKG = os.path.join(ROOT, "app", "src", "main", "java", "com", "zevorix", "assistant")
SERVICE = os.path.join(PKG, "data", "AiChatService.kt")
APP = os.path.join(PKG, "VoiceAssistantApp.kt")
CALL = "com.zevorix.assistant.data.ModelNotice."

KOTLIN = '''package com.zevorix.assistant.data

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.widget.Toast
import org.json.JSONObject

/** MODEL_NOTICE_V1 — "actualModel" is the name OpenRouter returned; without it the server's choice is shown. */
object ModelNotice {
    private var app: Context? = null
    fun init(context: Context) { app = context.applicationContext }

    fun show(info: JSONObject?) {
        val ctx = app ?: return
        if (info == null) return
        val actual = info.optString("actualModel", "")
        val model = actual.ifBlank { info.optString("model", "") }
        if (model.isBlank()) return
        val source = if (actual.isBlank()) "Server" else "OpenRouter"
        val switched = if (info.optBoolean("switched")) " (switched)" else ""
        Handler(Looper.getMainLooper()).post {
            Toast.makeText(ctx, "$source: $model$switched", Toast.LENGTH_LONG).show()
        }
    }
}
'''


def patch(path, rules):
    """rules: (line prefix, code to add, add before the line?, minimum matches)"""
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if CALL in text:
        print("   = already applied:", os.path.basename(path))
        return
    lines = text.split("\n")
    for prefix, code, before, minimum in rules:
        out, hits = [], 0
        for line in lines:
            if line.strip().startswith(prefix):
                added = line[:len(line) - len(line.lstrip())] + CALL + code
                out += [added, line] if before else [line, added]
                hits += 1
            else:
                out.append(line)
        if hits < minimum:
            raise SystemExit("MODEL_NOTICE: expected {}+ matches of {!r} in {}, found {}".format(minimum, prefix, path, hits))
        lines = out
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("   + patched:", os.path.basename(path))


with open(os.path.join(PKG, "data", "ModelNotice.kt"), "w", encoding="utf-8", newline="\n") as f:
    f.write(KOTLIN)
patch(SERVICE, [
    # streaming replies (main chat + live conversation)
    ('val chunk = json.optString("text")', 'show(json.optJSONObject("meta"))', True, 2),
    # non-streaming replies
    ('val full = json.optString("text", "").trim()', "show(json)", False, 1),
])
patch(APP, [("AiSettings.init(this)", "init(this)", False, 1)])
print(">> Model notice added.")
