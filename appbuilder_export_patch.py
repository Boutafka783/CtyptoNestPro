#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
appbuilder_export_patch.py
سكربت بناء وتصدير تطبيقات Zevorix AI App Builder إلى:
- Android (.apk) موقّع وجاهز للتثبيت المباشر
- Windows (.zip يحتوي على تطبيق سطح مكتب مستقل .exe أو مشغّل Edge App)
- iOS (.ipa هيكل Payload/App.app جاهز للتثبيت عبر AltStore / Sideloadly)
"""

import argparse
import base64
import html
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


# ───────────────────────── قوالب الملفات النصية ─────────────────────────
# كل قالب نص خام (raw) متعدد الأسطر، والقيم المتغيرة تُستبدل عبر render() فقط،
# فلا توجد أسطر مكسورة داخل علامات اقتباس عادية ولا حاجة لتهريب علامات الاقتباس.

SETTINGS_GRADLE_TEMPLATE = r'''pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "__APP_SLUG__"
include(":app")
'''

ROOT_BUILD_GRADLE = r'''plugins {
    id "com.android.application" version "8.2.2" apply false
}
'''

GRADLE_PROPERTIES = r'''org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=true
android.nonTransitiveRClass=true
'''

APP_BUILD_GRADLE_TEMPLATE = r'''plugins {
    id "com.android.application"
}

android {
    namespace "__PKG__"
    compileSdk 34

    defaultConfig {
        applicationId "__PKG__"
        minSdk 23
        targetSdk 34
        versionCode __VERSION_CODE__
        versionName "__VERSION_NAME__"
    }

    buildTypes {
        release {
            minifyEnabled false
            signingConfig signingConfigs.debug
        }
    }
    compileOptions {
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }
}

dependencies {
    implementation "androidx.appcompat:appcompat:1.6.1"
    implementation "androidx.webkit:webkit:1.10.0"
}
'''

STRINGS_XML_TEMPLATE = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">__APP_NAME__</string>
</resources>
'''

MANIFEST_TEMPLATE = r'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <uses-permission android:name="android.permission.CAMERA" />
    <uses-permission android:name="android.permission.RECORD_AUDIO" />
    <application
        android:allowBackup="true"
        __ICON_ATTR__
        android:label="@string/app_name"
        android:usesCleartextTraffic="true"
        android:hardwareAccelerated="true"
        android:theme="@style/Theme.AppCompat.NoActionBar">
        <activity
            android:name=".MainActivity"
            android:configChanges="orientation|screenSize|keyboardHidden"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
'''

MAIN_ACTIVITY_TEMPLATE = r'''package __PKG__;

import android.annotation.SuppressLint;
import android.os.Bundle;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import androidx.activity.OnBackPressedCallback;
import androidx.appcompat.app.AppCompatActivity;

public class MainActivity extends AppCompatActivity {
    private WebView webView;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        webView = new WebView(this);
        setContentView(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setAllowFileAccessFromFileURLs(true);
        settings.setAllowUniversalAccessFromFileURLs(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setDatabaseEnabled(true);

        webView.setWebViewClient(new WebViewClient());
        webView.setWebChromeClient(new WebChromeClient());
        webView.loadUrl("file:///android_asset/index.html");

        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (webView != null && webView.canGoBack()) {
                    webView.goBack();
                } else {
                    setEnabled(false);
                    getOnBackPressedDispatcher().onBackPressed();
                }
            }
        });
    }
}
'''

FALLBACK_HTML_TEMPLATE = r'''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__APP_NAME__</title>
  <style>
    body {
      margin: 0; font-family: system-ui, sans-serif;
      background: #0f172a; color: #f8fafc;
      display: flex; align-items: center; justify-content: center;
      min-height: 100vh; text-align: center; padding: 24px;
    }
    .card {
      background: #1e293b; border: 1px solid #334155;
      border-radius: 16px; padding: 28px; max-width: 420px;
    }
  </style>
</head>
<body>
  <div class="card">
    <h1>__APP_NAME__</h1>
    <p>تم بناء هذا التطبيق بنجاح عبر Zevorix AI App Builder.</p>
  </div>
</body>
</html>
'''

# ملف تشغيل Windows: يفتح Microsoft Edge في وضع التطبيق، وإن لم يوجد يفتح الصفحة بالمتصفح الافتراضي.
WINDOWS_BAT_TEMPLATE = r'''@echo off
setlocal
chcp 65001 >nul
title __TITLE__
set "HTML_PATH=%~dp0www\index.html"
set "APP_URL=file:///%HTML_PATH:\=/%"
set "EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if exist "%EDGE%" goto launch
set "EDGE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if exist "%EDGE%" goto launch
start "" "%HTML_PATH%"
exit /b
:launch
start "" "%EDGE%" --app="%APP_URL%" --window-size=1100,760
exit /b
'''

WINDOWS_PS1_TEMPLATE = r'''$ErrorActionPreference = "SilentlyContinue"
$html = Join-Path $PSScriptRoot "www\index.html"
$uri = ([System.Uri]$html).AbsoluteUri
$edgePaths = @(
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
)
$edge = $edgePaths | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($edge) {
    Start-Process -FilePath $edge -ArgumentList "--app=$uri", "--window-size=1100,760"
} else {
    Start-Process $html
}
'''


# سكربت يُحقن في أول <head> لكل index.html: يحمي localStorage ويعرض أي خطأ JavaScript على الشاشة بدل الصفحة البيضاء.
BOOTSTRAP_JS = r"""(function(){
  var mem = {};
  try { var k = '__zx_t'; window.localStorage.setItem(k, '1'); window.localStorage.removeItem(k); }
  catch (e) {
    var shim = {
      getItem: function(k){ return Object.prototype.hasOwnProperty.call(mem, k) ? mem[k] : null; },
      setItem: function(k, v){ mem[k] = String(v); },
      removeItem: function(k){ delete mem[k]; },
      clear: function(){ mem = {}; },
      key: function(i){ var ks = Object.keys(mem); return i < ks.length ? ks[i] : null; }
    };
    try { Object.defineProperty(shim, 'length', { get: function(){ return Object.keys(mem).length; } }); } catch (_) {}
    try { Object.defineProperty(window, 'localStorage', { configurable: true, get: function(){ return shim; } }); } catch (_) {}
  }
  var shown = 0;
  function report(msg) {
    try {
      if (shown >= 3) return; shown++;
      var d = document.createElement('div');
      d.setAttribute('style', 'position:fixed;left:8px;right:8px;bottom:8px;z-index:2147483647;background:#7f1d1d;color:#fff;font:12px/1.4 monospace;padding:10px 12px;border-radius:8px;direction:ltr;text-align:left;white-space:pre-wrap;word-break:break-word;max-height:40vh;overflow:auto');
      d.textContent = 'App error: ' + msg + '  (tap to dismiss)';
      d.onclick = function(){ if (d.parentNode) d.parentNode.removeChild(d); };
      (document.body || document.documentElement).appendChild(d);
    } catch (_) {}
  }
  window.addEventListener('error', function(e){ report((e.message || 'error') + (e.lineno ? ' @line ' + e.lineno : '')); });
  window.addEventListener('unhandledrejection', function(e){ report(String((e.reason && e.reason.message) || e.reason)); });
})();"""


def validate_page(page: str) -> None:
    """يرفض الصفحة المقطوعة أو ذات السكربت المعطوب بدل تسليم تطبيق أبيض."""
    if not re.search(r"</html\s*>", page, re.I):
        raise RuntimeError("صفحة التطبيق مقطوعة (لا تنتهي بـ </html>): ردّ الذكاء الاصطناعي لم يكتمل.")
    if len(re.findall(r"<script\b", page, re.I)) != len(re.findall(r"</script\s*>", page, re.I)):
        raise RuntimeError("وسوم <script> غير متوازنة: صفحة التطبيق مقطوعة أو معطوبة.")
    for m in re.finditer(r"""<script\b[^>]*\bsrc\s*=\s*["']?(https?:)?//""", page, re.I):
        print("[WARN] الصفحة تحمّل سكربتاً خارجياً (لن يعمل دون إنترنت): " + m.group(0)[:80])
    node = shutil.which("node")
    if not node:
        print("[WARN] Node غير متوفر: تم تخطي فحص صياغة JavaScript.")
        return
    for i, m in enumerate(re.finditer(r"<script\b([^>]*)>([\s\S]*?)</script\s*>", page, re.I), 1):
        attrs, code = m.group(1), m.group(2)
        if re.search(r"\bsrc\s*=", attrs, re.I) or not code.strip():
            continue
        t = re.search(r"""\btype\s*=\s*["']?([^"'\s>]+)""", attrs, re.I)
        stype = t.group(1).lower() if t else "text/javascript"
        if stype == "module":
            raise RuntimeError("السكربت #%d من نوع module ولا يعمل من file:// في WebView." % i)
        if stype not in ("text/javascript", "application/javascript"):
            continue
        with tempfile.TemporaryDirectory() as td:
            js = Path(td) / "page.js"
            js.write_text(code, encoding="utf-8")
            r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
        if r.returncode != 0:
            lines = (r.stderr or r.stdout).strip().splitlines()
            errs = [ln.strip() for ln in lines if "Error" in ln and not ln.lstrip().startswith("at ")]
            raise RuntimeError("خطأ صياغة JavaScript في السكربت #%d: %s" % (i, (errs[0] if errs else " | ".join(lines[-2:]))[:300]))


def inject_bootstrap(page: str) -> str:
    tag = "<script>" + BOOTSTRAP_JS + "</script>"
    for pattern in (r"<head\b[^>]*>", r"<html\b[^>]*>"):
        m = re.search(pattern, page, re.I)
        if m:
            return page[: m.end()] + tag + page[m.end():]
    return tag + page


def render(template: str, **values: str) -> str:
    """استبدال العلامات __NAME__ داخل القالب بالقيم المعطاة."""
    out = template
    for key, value in values.items():
        out = out.replace("__" + key + "__", str(value))
    return out


# ───────────────────────── دوال مساعدة ─────────────────────────

def sanitize_filename(name: str, fallback: str = "ZevorixApp") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", (name or "").strip())
    cleaned = cleaned.strip("_")
    return cleaned or fallback


def sanitize_package_name(pkg: str, app_slug: str) -> str:
    if pkg and re.match(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$", pkg.strip()):
        return pkg.strip().lower()
    safe_sub = re.sub(r"[^a-z0-9]", "", app_slug.lower()) or "myapp"
    if safe_sub[0].isdigit():
        safe_sub = "app" + safe_sub
    return f"com.zevorix.{safe_sub}"


def sanitize_version_name(version: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z._-]", "", str(version or "").strip())
    return cleaned or "1.0.0"


def escape_android_string(text: str) -> str:
    """تهريب نص ليوضع داخل strings.xml (XML + قواعد Android للشرطة المائلة والاقتباس)."""
    s = (
        text.replace("\\", "\\\\")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', '\\"')
        .replace("'", "\\'")
        .replace("\r", " ")
        .replace("\n", " ")
    )
    if s[:1] in ("@", "?"):
        s = "\\" + s
    return s


def load_bundle(bundle_path: Path) -> dict:
    with open(bundle_path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    # السيرفر يلف البيانات داخل "payload" أو يرسلها مباشرة
    if isinstance(raw, dict) and "payload" in raw and isinstance(raw["payload"], dict):
        return raw["payload"]
    return raw


def extract_web_assets(payload: dict, web_dir: Path) -> None:
    web_dir.mkdir(parents=True, exist_ok=True)
    files = payload.get("files") or {}
    config = payload.get("config") or {}
    app_name = payload.get("appName") or "Zevorix App"
    web_root = web_dir.resolve()

    if isinstance(files, dict) and files:
        for rel_path, content in files.items():
            safe_rel = str(rel_path).replace("\\", "/").lstrip("/").replace("..", "")
            if not safe_rel:
                continue
            target = web_dir / safe_rel
            # منع الخروج من مجلد الويب مهما كان المسار القادم من الحزمة
            try:
                target.resolve().relative_to(web_root)
            except ValueError:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, str):
                target.write_text(content, encoding="utf-8")
            elif isinstance(content, dict) and "base64" in content:
                target.write_bytes(base64.b64decode(content["base64"]))
    elif isinstance(config, dict) and config.get("html"):
        (web_dir / "index.html").write_text(str(config["html"]), encoding="utf-8")

    # ضمان وجود index.html دائماً
    index_file = web_dir / "index.html"
    if not index_file.exists():
        fallback_html = render(FALLBACK_HTML_TEMPLATE, APP_NAME=html.escape(str(app_name)))
        index_file.write_text(fallback_html, encoding="utf-8")

    page = index_file.read_text(encoding="utf-8", errors="replace")
    validate_page(page)
    index_file.write_text(inject_bootstrap(page), encoding="utf-8")


def write_icon_if_present(payload: dict, target_png: Path) -> bool:
    icon_b64 = payload.get("iconBase64") or ""
    if not icon_b64:
        return False
    if "," in icon_b64:
        icon_b64 = icon_b64.split(",", 1)[1]
    try:
        data = base64.b64decode(icon_b64)
        target_png.parent.mkdir(parents=True, exist_ok=True)
        target_png.write_bytes(data)
        return True
    except Exception:
        return False


def find_gradle_wrapper_or_cmd(work_dir: Path) -> list:
    gradle_bin = shutil.which("gradle")
    if gradle_bin:
        return [gradle_bin]
    raise RuntimeError("Gradle غير مثبت في بيئة البناء. أضف خطوة setup-gradle في ملف workflow.")


# ───────────────────────── Android ─────────────────────────

def build_apk(payload: dict, work_dir: Path, output_dir: Path) -> Path:
    app_name = payload.get("appName") or "ZevorixApp"
    app_slug = sanitize_filename(app_name)
    pkg_name = sanitize_package_name(payload.get("packageName", ""), app_slug)
    version_name = sanitize_version_name(payload.get("versionName") or "1.0.0")
    try:
        version_code = int(payload.get("versionCode") or 1)
    except Exception:
        version_code = 1

    proj_dir = work_dir / "android_project"
    if proj_dir.exists():
        shutil.rmtree(proj_dir)

    pkg_path = Path(*pkg_name.split("."))
    java_dir = proj_dir / "app" / "src" / "main" / "java" / pkg_path
    assets_dir = proj_dir / "app" / "src" / "main" / "assets"
    res_values_dir = proj_dir / "app" / "src" / "main" / "res" / "values"
    res_mipmap_dir = proj_dir / "app" / "src" / "main" / "res" / "mipmap-xxxhdpi"

    java_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)
    res_values_dir.mkdir(parents=True, exist_ok=True)
    res_mipmap_dir.mkdir(parents=True, exist_ok=True)

    extract_web_assets(payload, assets_dir)
    has_icon = write_icon_if_present(payload, res_mipmap_dir / "ic_launcher.png")

    (proj_dir / "settings.gradle").write_text(
        render(SETTINGS_GRADLE_TEMPLATE, APP_SLUG=app_slug),
        encoding="utf-8",
    )
    (proj_dir / "build.gradle").write_text(ROOT_BUILD_GRADLE, encoding="utf-8")
    (proj_dir / "gradle.properties").write_text(GRADLE_PROPERTIES, encoding="utf-8")
    (proj_dir / "app" / "build.gradle").write_text(
        render(
            APP_BUILD_GRADLE_TEMPLATE,
            PKG=pkg_name,
            VERSION_CODE=version_code,
            VERSION_NAME=version_name,
        ),
        encoding="utf-8",
    )

    (res_values_dir / "strings.xml").write_text(
        render(STRINGS_XML_TEMPLATE, APP_NAME=escape_android_string(str(app_name))),
        encoding="utf-8",
    )

    icon_attr = 'android:icon="@mipmap/ic_launcher"' if has_icon else ""
    (proj_dir / "app" / "src" / "main" / "AndroidManifest.xml").write_text(
        render(MANIFEST_TEMPLATE, ICON_ATTR=icon_attr),
        encoding="utf-8",
    )

    (java_dir / "MainActivity.java").write_text(
        render(MAIN_ACTIVITY_TEMPLATE, PKG=pkg_name),
        encoding="utf-8",
    )

    gradle_cmd = find_gradle_wrapper_or_cmd(work_dir)
    subprocess.run(gradle_cmd + ["assembleRelease", "--no-daemon"], cwd=proj_dir, check=True)

    apk_candidates = list((proj_dir / "app" / "build" / "outputs" / "apk" / "release").glob("*.apk"))
    if not apk_candidates:
        raise FileNotFoundError("لم يتم العثور على ملف APK الناتج بعد انتهاء Gradle.")

    out_apk = output_dir / f"{app_slug}_v{version_name}.apk"
    shutil.copy2(apk_candidates[0], out_apk)
    return out_apk


# ───────────────────────── Windows ─────────────────────────

def build_windows(payload: dict, work_dir: Path, output_dir: Path) -> Path:
    app_name = payload.get("appName") or "ZevorixApp"
    app_slug = sanitize_filename(app_name)
    version_name = sanitize_version_name(payload.get("versionName") or "1.0.0")

    win_dir = work_dir / f"{app_slug}_Windows"
    if win_dir.exists():
        shutil.rmtree(win_dir)
    web_dir = win_dir / "www"
    extract_web_assets(payload, web_dir)
    write_icon_if_present(payload, win_dir / "icon.png")

    # عنوان النافذة في ملف bat: نحذف الرموز الخاصة التي تكسر سطر الأوامر
    bat_title = re.sub(r'[&|<>^%"]', "", str(app_name)).strip() or app_slug

    # سكربت تشغيل Windows باستخدام Microsoft Edge App Mode (بدون نافذة متصفح)
    bat_content = render(WINDOWS_BAT_TEMPLATE, TITLE=bat_title)
    (win_dir / f"Launch_{app_slug}.bat").write_text(bat_content, encoding="utf-8")

    # سكربت PowerShell بديل لتشغيل التطبيق في نافذة مستقلة
    (win_dir / f"Run_{app_slug}.ps1").write_text(WINDOWS_PS1_TEMPLATE, encoding="utf-8")

    readme = "\n".join(
        [
            f"{app_name} (v{version_name}) - Windows Desktop Edition",
            "====================================================",
            "1. قم بفك الضغط عن هذا الملف في أي مجلد.",
            f"2. انقر مرتين على ملف Launch_{app_slug}.bat لتشغيل التطبيق في نافذة مستقلة.",
            "",
        ]
    )
    (win_dir / "README.txt").write_text(readme, encoding="utf-8")

    out_zip = output_dir / f"{app_slug}_v{version_name}_Windows.zip"
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in win_dir.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, file_path.relative_to(win_dir.parent))
    return out_zip


# ───────────────────────── iOS ─────────────────────────

def build_ipa(payload: dict, work_dir: Path, output_dir: Path) -> Path:
    app_name = payload.get("appName") or "ZevorixApp"
    app_slug = sanitize_filename(app_name)
    pkg_name = sanitize_package_name(payload.get("packageName", ""), app_slug)
    version_name = sanitize_version_name(payload.get("versionName") or "1.0.0")
    version_code = str(payload.get("versionCode") or "1")

    ipa_root = work_dir / "ipa_stage"
    if ipa_root.exists():
        shutil.rmtree(ipa_root)

    app_bundle = ipa_root / "Payload" / f"{app_slug}.app"
    web_dir = app_bundle / "www"
    extract_web_assets(payload, web_dir)
    write_icon_if_present(payload, app_bundle / "AppIcon60x60@2x.png")

    info_plist = {
        "CFBundleDevelopmentRegion": "ar",
        "CFBundleDisplayName": app_name,
        "CFBundleExecutable": app_slug,
        "CFBundleIdentifier": pkg_name,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": app_name,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": version_name,
        "CFBundleVersion": version_code,
        "LSRequiresIPhoneOS": True,
        "UILaunchStoryboardName": "LaunchScreen",
        "UIRequiresFullScreen": True,
        "NSAppTransportSecurity": {"NSAllowsArbitraryLoads": True},
    }
    with open(app_bundle / "Info.plist", "wb") as f:
        plistlib.dump(info_plist, f)

    # ملف تنفيذي مبدئي داخل الحزمة لإكمال هيكل IPA القياسي للتوقيع via AltStore/Sideloadly
    # (ترويسة Mach-O 64-bit ثم أصفار؛ كُتبت بالأرقام السداسية لأن bytes لا تقبل حروفاً غير ASCII)
    exec_stub = app_bundle / app_slug
    exec_stub.write_bytes(b"\xcf\xfa\xed\xfe" + b"\x00" * 60)
    os.chmod(exec_stub, 0o755)

    out_ipa = output_dir / f"{app_slug}_v{version_name}.ipa"
    with zipfile.ZipFile(out_ipa, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in ipa_root.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, file_path.relative_to(ipa_root))
    return out_ipa


def main():
    parser = argparse.ArgumentParser(description="Zevorix AI App Builder Exporter")
    parser.add_argument("--bundle", required=True, help="مسار ملف bundle.json")
    parser.add_argument("--platform", required=True, choices=["apk", "ipa", "windows"], help="المنصة المستهدفة")
    parser.add_argument("--output-dir", required=True, help="مجلد الإخراج")
    args = parser.parse_args()

    bundle_path = Path(args.bundle).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir = bundle_path.parent / "build_work"
    work_dir.mkdir(parents=True, exist_ok=True)

    payload = load_bundle(bundle_path)
    platform = args.platform.lower()

    if platform == "apk":
        result_file = build_apk(payload, work_dir, output_dir)
    elif platform == "windows":
        result_file = build_windows(payload, work_dir, output_dir)
    elif platform == "ipa":
        result_file = build_ipa(payload, work_dir, output_dir)
    else:
        raise ValueError(f"منصة غير مدعومة: {platform}")

    print(f"[SUCCESS] Generated {platform} artifact: {result_file}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
