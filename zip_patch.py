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
