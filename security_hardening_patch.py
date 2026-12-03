import os
import re
import xml.etree.ElementTree as ET

PKG_DIR = "app/src/main/java/com/zevorix/assistant"
MANIFEST = "app/src/main/AndroidManifest.xml"
BUILD_GRADLE = "app/build.gradle.kts"  # ✅ تم إصلاح المسار هنا (kts بدلاً من groovy)
PROGUARD = "app/proguard-rules.pro"

def read(p):
    if not os.path.exists(p): return ""
    with open(p, "r", encoding="utf-8") as f: return f.read()

def write(p, c):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f: f.write(c)

print(">> Applying Security Hardening Patch (Anti-Decompile + Allow Screenshots)...")

# 1) تأمين المانيفست باستخدام ElementTree
if os.path.exists(MANIFEST):
    ET.register_namespace('android', 'http://schemas.android.com/apk/res/android')
    ET.register_namespace('tools', 'http://schemas.android.com/tools')
    
    tree = ET.parse(MANIFEST)
    root = tree.getroot()
    app_node = root.find('application')
    
    if app_node is not None:
        app_node.set('{http://schemas.android.com/apk/res/android}allowBackup', 'false')
        app_node.set('{http://schemas.android.com/apk/res/android}usesCleartextTraffic', 'false')
        app_node.set('{http://schemas.android.com/tools}replace', 'android:allowBackup,android:usesCleartextTraffic')
        tree.write(MANIFEST, encoding='utf-8', xml_declaration=True)
        print(">> Manifest secured safely with tools:replace")

# 2) تفعيل تشفير الكود (Obfuscation) في Gradle (بصيغة Kotlin DSL)
if os.path.exists(BUILD_GRADLE):
    bg = read(BUILD_GRADLE)
    if "isMinifyEnabled = false" in bg:
        bg = bg.replace("isMinifyEnabled = false", "isMinifyEnabled = true\n            isShrinkResources = true")
        write(BUILD_GRADLE, bg)
        print(">> Enabled R8 code obfuscation and shrinkResources in build.gradle.kts")
    
    # حماية دوال JavascriptInterface من المسح بواسطة R8
    if os.path.exists(PROGUARD):
        pg = read(PROGUARD)
        if "javascriptinterface" not in pg:
            pg += "\n# Keep JavascriptInterfaces for WebView\n-keepclassmembers class * {\n    @android.webkit.JavascriptInterface <methods>;\n}\n"
            write(PROGUARD, pg)
            print(">> Added ProGuard rules to protect JavascriptInterface")

# 3) تحصين ملفات الـ WebView (حقن درع الحماية من XSS)
html_files = [
    "app/src/main/assets/architecture_lab.html",
    "app/src/main/assets/flight_sim.html",
    "app/src/main/assets/circuit_sim.html",
    "app/src/main/assets/mech_sim.html"
]

sanitizer_js = """
// 🛡️ Security Sanitizer (Anti-XSS for AI Output)
function secureAIResponse(html) {
    if (!html) return "";
    return html
        .replace(/<script\\b[^<]*(?:(?!<\\/script>)<[^<]*)*<\\/script>/gi, "")
        .replace(/<iframe\\b[^<]*(?:(?!<\\/iframe>)<[^<]*)*<\\/iframe>/gi, "")
        .replace(/<object\\b[^<]*(?:(?!<\\/object>)<[^<]*)*<\\/object>/gi, "")
        .replace(/<embed\\b[^>]*>/gi, "")
        .replace(/javascript:/gi, "")
        .replace(/on\\w+\\s*=/gi, "");
}
"""

for hf in html_files:
    if os.path.exists(hf):
        h = read(hf)
        if "secureAIResponse" not in h:
            h = h.replace("<script>", "<script>\n" + sanitizer_js, 1)
            h = re.sub(r'container\.innerHTML\s*=\s*([a-zA-Z0-9_]+);', r'container.innerHTML = secureAIResponse(\1);', h)
            h = re.sub(r'stage\.innerHTML\s*=\s*([a-zA-Z0-9_]+);', r'stage.innerHTML = secureAIResponse(\1);', h)
            write(hf, h)
            print(f">> Injected AI Anti-XSS Sanitizer into {hf}")

# 4) السماح بلقطات الشاشة (إزالة FLAG_SECURE من جميع ملفات Kotlin)
print(">> Removing FLAG_SECURE to allow screenshots...")
removed_count = 0
for root, _, files in os.walk(PKG_DIR):
    for fn in files:
        if fn.endswith(".kt"):
            p = os.path.join(root, fn)
            kt = read(p)
            if "FLAG_SECURE" in kt:
                # إزالة السطر الذي يحتوي على FLAG_SECURE بالكامل
                lines = kt.split("\n")
                new_lines = []
                for line in lines:
                    if "FLAG_SECURE" not in line:
                        new_lines.append(line)
                    else:
                        print(f"   -> Removed FLAG_SECURE from {fn}")
                        removed_count += 1
                write(p, "\n".join(new_lines))

if removed_count == 0:
    print("   -> No FLAG_SECURE found (Screenshots were already allowed).")

print(">> Security Hardening Patch applied successfully!")