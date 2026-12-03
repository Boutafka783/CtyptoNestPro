# -*- coding: utf-8 -*-
"""
Microcontroller flasher patch (v3).

Adds a "MCU Flasher (USB)" item to the settings menu and a new screen that can program:
  ESP32 / S2 / S3 / C3 / C6, ESP8266, Arduino Uno/Nano (AVR), STM32 (UART bootloader),
  Raspberry Pi Pico (UF2).

IMPORTANT: this patch never deletes or overwrites any existing project file. Every class it
adds has an "Mcu" prefix so it cannot clash with files already in the repo (for example the
UsbSerialManager.kt / Esp32FlashActivity.kt that RobotStudioActivity depends on).
"""
import os
import re
import sys

PKG = 'app/src/main/java/com/zevorix/assistant'
SERVICE_DIR = os.path.join(PKG, 'service')
APP_GRADLE = 'app/build.gradle.kts'
SETTINGS_GRADLE = 'settings.gradle.kts'
MANIFEST = 'app/src/main/AndroidManifest.xml'
MAIN_SCREEN = os.path.join(PKG, 'ui', 'MainScreen.kt')
MENU_MARKER = 'MCU_FLASH_MENU_V3'


def read(path):
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def write(path, text):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def fail(msg):
    print('❌ ERROR: ' + msg)
    sys.exit(1)


def matching_paren(s, open_idx):
    depth, i, in_str = 0, open_idx, False
    while i < len(s):
        c = s[i]
        if in_str:
            if c == '\\':
                i += 1
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


# ───────────────────────── 1. JitPack ─────────────────────────
if not os.path.exists(SETTINGS_GRADLE):
    fail(SETTINGS_GRADLE + ' not found')
sg = read(SETTINGS_GRADLE)
if 'jitpack.io' not in sg:
    i = sg.find('dependencyResolutionManagement')
    j = sg.find('repositories {', i) if i != -1 else -1
    if j == -1:
        fail('dependencyResolutionManagement.repositories not found in settings.gradle.kts')
    j += len('repositories {')
    sg = (sg[:j]
          + '\n        maven {\n            url = uri("https://jitpack.io")\n'
            '            content { includeGroup("com.github.mik3y") }\n        }'
          + sg[j:])
    write(SETTINGS_GRADLE, sg)
    print('✅ Added JitPack repository')
else:
    print('✅ JitPack already present')

# ───────────────────────── 2. usb-serial-for-android ─────────────────────────
if not os.path.exists(APP_GRADLE):
    fail(APP_GRADLE + ' not found')
g = read(APP_GRADLE)
DEP = '    implementation("com.github.mik3y:usb-serial-for-android:3.7.0")\n'
if 'usb-serial-for-android' not in g:
    m = re.search(r'^[ \t]*implementation\("com\.squareup\.okhttp3:okhttp:[^"]*"\)[ \t]*\n', g, re.M)
    if not m:
        m = re.search(r'^dependencies\s*\{[ \t]*\n', g, re.M)
    if not m:
        fail('no dependencies { } block in app/build.gradle.kts')
    g = g[:m.end()] + DEP + g[m.end():]
    write(APP_GRADLE, g)
    print('✅ Added usb-serial-for-android dependency')
else:
    print('✅ usb-serial-for-android already present')

# ───────────────────────── 3. Kotlin sources (all new, all Mcu-prefixed) ─────────────────────────
MCU_CHIP = r'''package com.zevorix.assistant.service

enum class McuFamily { ESP32, ESP_NEW, ESP8266, AVR, STM32, UF2 }

enum class McuChip(
    val title: String,
    val family: McuFamily,
    val baud: Int,
    val defaultOffset: Long,
    val extension: String,
    val noteAr: String,
    val noteEn: String,
    val appLimit: Int = 0
) {
    ESP32(
        "ESP32", McuFamily.ESP32, 115200, 0x10000, ".bin",
        "ملف التطبيق عند 0x10000، والملف المدمج (merged) عند 0x0.",
        "App .bin at 0x10000, merged image at 0x0."
    ),
    ESP32_S2(
        "ESP32-S2", McuFamily.ESP_NEW, 115200, 0x10000, ".bin",
        "عبر USB الأصلي: اضغط BOOT ثم RESET قبل الحرق.",
        "On native USB: hold BOOT, tap RESET, then flash."
    ),
    ESP32_S3(
        "ESP32-S3", McuFamily.ESP_NEW, 115200, 0x10000, ".bin",
        "عبر USB الأصلي: اضغط BOOT ثم RESET قبل الحرق.",
        "On native USB: hold BOOT, tap RESET, then flash."
    ),
    ESP32_C3(
        "ESP32-C3", McuFamily.ESP_NEW, 115200, 0x10000, ".bin",
        "عبر USB الأصلي: اضغط BOOT ثم RESET قبل الحرق.",
        "On native USB: hold BOOT, tap RESET, then flash."
    ),
    ESP32_C6(
        "ESP32-C6", McuFamily.ESP_NEW, 115200, 0x10000, ".bin",
        "عبر USB الأصلي: اضغط BOOT ثم RESET قبل الحرق.",
        "On native USB: hold BOOT, tap RESET, then flash."
    ),
    ESP8266(
        "ESP8266 (NodeMCU / Wemos)", McuFamily.ESP8266, 115200, 0x0, ".bin",
        "ملف Sketch .bin يُحرق عند 0x0.",
        "Sketch .bin is flashed at 0x0."
    ),
    ARDUINO_UNO(
        "Arduino Uno / Nano (bootloader جديد)", McuFamily.AVR, 115200, 0, ".hex",
        "استخدم ملف .hex العادي (وليس with_bootloader).",
        "Use the plain .hex (not with_bootloader).", 0x7E00
    ),
    ARDUINO_NANO_OLD(
        "Arduino Nano (bootloader قديم)", McuFamily.AVR, 57600, 0, ".hex",
        "للوحات Nano القديمة وبعض النسخ المقلّدة (57600).",
        "For old Nano boards and many clones (57600 baud).", 0x7800
    ),
    STM32(
        "STM32 (UART bootloader)", McuFamily.STM32, 57600, 0x08000000, ".bin",
        "ضع BOOT0=1 ثم اضغط RESET. يتم مسح الذاكرة بالكامل. ملف .bin خام فقط.",
        "Set BOOT0=1 and press RESET. The whole flash is erased. Raw .bin only."
    ),
    PICO(
        "Raspberry Pi Pico (UF2)", McuFamily.UF2, 0, 0, ".uf2",
        "اضغط BOOTSEL أثناء التوصيل، ثم احفظ الملف داخل قرص RPI-RP2.",
        "Hold BOOTSEL while plugging in, then save the file onto the RPI-RP2 drive."
    );

    val isEsp: Boolean
        get() = family == McuFamily.ESP32 || family == McuFamily.ESP_NEW || family == McuFamily.ESP8266
    val usesOffset: Boolean
        get() = isEsp || family == McuFamily.STM32
}
'''

MCU_SERIAL = r'''package com.zevorix.assistant.service

import com.hoho.android.usbserial.driver.UsbSerialPort

/** Buffered reader on top of a usb-serial port (never loses bytes that arrive together). */
internal class McuSerialReader(private val port: UsbSerialPort) {
    private val buf = ByteArray(4096)
    private val queue = java.util.ArrayDeque<Byte>()

    private fun fill(timeoutMs: Int) {
        val n = port.read(buf, timeoutMs)
        for (i in 0 until n) queue.addLast(buf[i])
    }

    /** Next byte (0..255) or -1 on timeout. */
    fun readByte(timeoutMs: Int): Int {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (queue.isEmpty()) {
            val remaining = (deadline - System.currentTimeMillis()).toInt()
            if (remaining <= 0) return -1
            fill(minOf(remaining, 100))
        }
        return queue.removeFirst().toInt() and 0xFF
    }

    fun readExact(n: Int, timeoutMs: Int): ByteArray? {
        val out = ByteArray(n)
        val deadline = System.currentTimeMillis() + timeoutMs
        for (i in 0 until n) {
            val b = readByte((deadline - System.currentTimeMillis()).toInt())
            if (b < 0) return null
            out[i] = b.toByte()
        }
        return out
    }

    fun clear() {
        queue.clear()
        try { port.purgeHwBuffers(true, true) } catch (ignored: Exception) { }
        try { while (port.read(buf, 30) > 0) { } } catch (ignored: Exception) { }
    }

    fun write(data: ByteArray, timeoutMs: Int = 5000) {
        port.write(data, timeoutMs)
    }
}

internal fun mcuSetLines(port: UsbSerialPort, dtr: Boolean, rts: Boolean) {
    try { port.dtr = dtr } catch (ignored: Exception) { }
    try { port.rts = rts } catch (ignored: Exception) { }
}
'''

MCU_ESP = r'''package com.zevorix.assistant.service

import com.hoho.android.usbserial.driver.UsbSerialPort
import java.io.ByteArrayOutputStream
import java.security.MessageDigest

/** ESP32 family + ESP8266 ROM bootloader protocol (SLIP, SYNC, FLASH_BEGIN/DATA/END, MD5). */
internal class McuEspFlasher(
    private val port: UsbSerialPort,
    private val chip: McuChip,
    private val check: () -> Unit
) {
    private class RomException(message: String) : Exception(message)

    private val io = McuSerialReader(port)

    private companion object {
        const val BLOCK = 0x400
        const val FLASH_SIZE = 4 * 1024 * 1024
        const val CMD_FLASH_BEGIN = 0x02
        const val CMD_FLASH_DATA = 0x03
        const val CMD_FLASH_END = 0x04
        const val CMD_SYNC = 0x08
        const val CMD_SPI_SET_PARAMS = 0x0B
        const val CMD_SPI_ATTACH = 0x0D
        const val CMD_SPI_FLASH_MD5 = 0x13
    }

    fun flash(firmware: ByteArray, offset: Int, onProgress: (String, Int) -> Unit): Boolean {
        val image = pad4(firmware)

        var connected = false
        for (attempt in 0 until 6) {
            check()
            onProgress("Connecting to ${chip.title} (${attempt + 1}/6)...", -1)
            when (attempt % 3) {
                0 -> classicReset()
                1 -> usbJtagReset()
                else -> Unit
            }
            if (sync()) { connected = true; break }
        }
        if (!connected) {
            onProgress("Could not sync with the chip. Hold BOOT, press RESET, then try again.", 0)
            return false
        }

        onProgress("Connected. Preparing flash...", 0)
        if (chip.family != McuFamily.ESP8266) {
            command(CMD_SPI_ATTACH, le32(0) + le32(0))
        }
        val params = le32(0) + le32(FLASH_SIZE) + le32(0x10000) + le32(0x1000) + le32(0x100) + le32(0xFFFF)
        if (chip.family == McuFamily.ESP8266) {
            try { command(CMD_SPI_SET_PARAMS, params) } catch (ignored: RomException) { }
        } else {
            command(CMD_SPI_SET_PARAMS, params)
        }

        val blocks = (image.size + BLOCK - 1) / BLOCK
        val eraseSize = if (chip.family == McuFamily.ESP8266) esp8266EraseSize(offset, image.size) else image.size
        var begin = le32(eraseSize) + le32(blocks) + le32(BLOCK) + le32(offset)
        if (chip.family == McuFamily.ESP_NEW) begin += le32(0)
        val eraseTimeout = maxOf(3000L, 30000L * image.size / (1024 * 1024)).toInt()
        onProgress("Erasing flash...", 0)
        command(CMD_FLASH_BEGIN, begin, 0, eraseTimeout)

        for (seq in 0 until blocks) {
            check()
            val start = seq * BLOCK
            val block = ByteArray(BLOCK) { 0xFF.toByte() }
            System.arraycopy(image, start, block, 0, minOf(BLOCK, image.size - start))
            var chk = 0xEF
            for (b in block) chk = chk xor (b.toInt() and 0xFF)
            command(CMD_FLASH_DATA, le32(BLOCK) + le32(seq) + le32(0) + le32(0) + block, chk, 5000)
            val pct = ((seq + 1) * 100) / blocks
            onProgress("Flashing... $pct%", pct)
        }

        onProgress("Verifying...", 100)
        val verified = if (chip.family == McuFamily.ESP8266) null else verifyMd5(image, offset)

        try { command(CMD_FLASH_END, le32(1), 0, 3000) } catch (ignored: Exception) { }
        hardReset()

        return when (verified) {
            true -> { onProgress("Flashing successful ✅ (MD5 verified)", 100); true }
            null -> { onProgress("Flashing finished ✅ (verification not available)", 100); true }
            false -> { onProgress("Flashed, but MD5 verification FAILED ❌ — try again", 100); false }
        }
    }

    // ───────── reset strategies ─────────
    private fun classicReset() {
        mcuSetLines(port, dtr = false, rts = true)
        Thread.sleep(100)
        mcuSetLines(port, dtr = true, rts = false)
        Thread.sleep(50)
        mcuSetLines(port, dtr = false, rts = false)
        Thread.sleep(50)
    }

    private fun usbJtagReset() {
        mcuSetLines(port, dtr = false, rts = false)
        Thread.sleep(100)
        mcuSetLines(port, dtr = true, rts = false)
        Thread.sleep(100)
        mcuSetLines(port, dtr = false, rts = true)
        Thread.sleep(100)
        mcuSetLines(port, dtr = false, rts = false)
        Thread.sleep(50)
    }

    private fun hardReset() {
        mcuSetLines(port, dtr = false, rts = true)
        Thread.sleep(100)
        mcuSetLines(port, dtr = false, rts = false)
    }

    // ───────── protocol ─────────
    private fun le32(v: Int): ByteArray = byteArrayOf(
        (v and 0xFF).toByte(), ((v shr 8) and 0xFF).toByte(),
        ((v shr 16) and 0xFF).toByte(), ((v shr 24) and 0xFF).toByte()
    )

    private fun pad4(src: ByteArray): ByteArray {
        if (src.size % 4 == 0) return src
        val out = ByteArray(src.size + (4 - src.size % 4)) { 0xFF.toByte() }
        System.arraycopy(src, 0, out, 0, src.size)
        return out
    }

    private fun esp8266EraseSize(offset: Int, size: Int): Int {
        val sectorsPerBlock = 16
        val sectorSize = 4096
        val numSectors = (size + sectorSize - 1) / sectorSize
        val startSector = offset / sectorSize
        var headSectors = sectorsPerBlock - (startSector % sectorsPerBlock)
        if (numSectors < headSectors) headSectors = numSectors
        return if (numSectors < 2 * headSectors) (numSectors + 1) / 2 * sectorSize
        else (numSectors - headSectors) * sectorSize
    }

    private fun slipEncode(data: ByteArray): ByteArray {
        val out = ByteArrayOutputStream(data.size + 16)
        out.write(0xC0)
        for (b in data) {
            when (b.toInt() and 0xFF) {
                0xC0 -> { out.write(0xDB); out.write(0xDC) }
                0xDB -> { out.write(0xDB); out.write(0xDD) }
                else -> out.write(b.toInt() and 0xFF)
            }
        }
        out.write(0xC0)
        return out.toByteArray()
    }

    private fun readFrame(timeoutMs: Int): ByteArray? {
        val deadline = System.currentTimeMillis() + timeoutMs
        val frame = ByteArrayOutputStream()
        var inFrame = false
        var escape = false
        while (true) {
            val remaining = (deadline - System.currentTimeMillis()).toInt()
            if (remaining <= 0) return null
            val b = io.readByte(minOf(remaining, 100))
            if (b < 0) continue
            if (!inFrame) {
                if (b == 0xC0) { inFrame = true; frame.reset(); escape = false }
                continue
            }
            when {
                b == 0xC0 -> if (frame.size() > 0) return frame.toByteArray()
                escape -> { frame.write(if (b == 0xDD) 0xDB else 0xC0); escape = false }
                b == 0xDB -> escape = true
                else -> frame.write(b)
            }
        }
    }

    /** Sends a command; returns the response payload without the 2 status bytes. */
    private fun command(op: Int, data: ByteArray, checksum: Int = 0, timeoutMs: Int = 3000): ByteArray {
        val pkt = ByteArray(8 + data.size)
        pkt[0] = 0
        pkt[1] = op.toByte()
        pkt[2] = (data.size and 0xFF).toByte()
        pkt[3] = ((data.size shr 8) and 0xFF).toByte()
        System.arraycopy(le32(checksum), 0, pkt, 4, 4)
        System.arraycopy(data, 0, pkt, 8, data.size)
        io.write(slipEncode(pkt))

        val deadline = System.currentTimeMillis() + timeoutMs
        while (true) {
            val remaining = (deadline - System.currentTimeMillis()).toInt()
            if (remaining <= 0) break
            val frame = readFrame(remaining) ?: break
            if (frame.size < 10) continue
            if ((frame[0].toInt() and 0xFF) != 1 || (frame[1].toInt() and 0xFF) != op) continue
            val payload = frame.copyOfRange(8, frame.size)
            val status = payload[payload.size - 2].toInt() and 0xFF
            val error = payload[payload.size - 1].toInt() and 0xFF
            if (status != 0) throw RomException("ROM error 0x%02X on command 0x%02X".format(error, op))
            return payload.copyOfRange(0, payload.size - 2)
        }
        throw RomException("Timeout on command 0x%02X".format(op))
    }

    private fun sync(): Boolean {
        val data = ByteArray(36)
        data[0] = 0x07; data[1] = 0x07; data[2] = 0x12; data[3] = 0x20
        for (i in 4 until 36) data[i] = 0x55
        io.clear()
        repeat(7) {
            try {
                command(CMD_SYNC, data, 0, 300)
                Thread.sleep(100)
                io.clear()
                return true
            } catch (ignored: RomException) { }
        }
        return false
    }

    /** true = match, false = mismatch, null = could not verify. */
    private fun verifyMd5(image: ByteArray, offset: Int): Boolean? {
        return try {
            val expected = MessageDigest.getInstance("MD5").digest(image)
                .joinToString("") { "%02x".format(it) }
            val timeout = maxOf(5000L, 8000L * image.size / (1024 * 1024)).toInt()
            val resp = command(CMD_SPI_FLASH_MD5, le32(offset) + le32(image.size) + le32(0) + le32(0), 0, timeout)
            val actual = if (resp.size >= 32) String(resp, 0, 32, Charsets.US_ASCII).lowercase()
            else resp.joinToString("") { "%02x".format(it) }
            actual == expected
        } catch (ignored: Exception) {
            null
        }
    }
}
'''

MCU_AVR = r'''package com.zevorix.assistant.service

import com.hoho.android.usbserial.driver.UsbSerialPort

/** Arduino Uno / Nano (ATmega328P) over the STK500v1 bootloader (Optiboot). */
internal class McuAvrFlasher(
    private val port: UsbSerialPort,
    private val check: () -> Unit
) {
    private val io = McuSerialReader(port)

    private companion object {
        const val PAGE = 128
    }

    fun flash(hexBytes: ByteArray, appLimit: Int, onProgress: (String, Int) -> Unit): Boolean {
        val image = try {
            parseIntelHex(String(hexBytes, Charsets.US_ASCII))
        } catch (e: IllegalArgumentException) {
            onProgress("Invalid HEX file: ${e.message}", 0)
            return false
        }
        if (image.isEmpty()) { onProgress("The HEX file is empty", 0); return false }
        if (appLimit > 0 && image.size > appLimit) {
            onProgress("Image is ${image.size} bytes and would overwrite the bootloader (limit $appLimit). Use the plain .hex, not with_bootloader.", 0)
            return false
        }

        if (!connect(onProgress)) {
            onProgress("No answer from the bootloader. Check the board type / baud and try again.", 0)
            return false
        }

        io.write(byteArrayOf(0x75, 0x20))
        val sig = io.readExact(5, 500)
        if (sig == null || sig[0].toInt() != 0x14 || sig[4].toInt() != 0x10) {
            onProgress("Could not read the chip signature", 0)
            return false
        }
        if ((sig[1].toInt() and 0xFF) != 0x1E) {
            onProgress("Unexpected signature ${"%02X%02X%02X".format(sig[1], sig[2], sig[3])} (not an AVR)", 0)
            return false
        }
        onProgress("Chip signature ${"%02X%02X%02X".format(sig[1], sig[2], sig[3])}", 0)

        val pages = (image.size + PAGE - 1) / PAGE
        for (p in 0 until pages) {
            check()
            val addr = p * PAGE
            loadAddress(addr)
            val cmd = ByteArray(4 + PAGE + 1)
            cmd[0] = 0x64
            cmd[1] = (PAGE shr 8).toByte()
            cmd[2] = (PAGE and 0xFF).toByte()
            cmd[3] = 0x46
            for (i in 0 until PAGE) cmd[4 + i] = 0xFF.toByte()
            System.arraycopy(image, addr, cmd, 4, minOf(PAGE, image.size - addr))
            cmd[4 + PAGE] = 0x20
            io.write(cmd)
            expectOk("write page $p")
            val pct = ((p + 1) * 100) / pages
            onProgress("Flashing... $pct%", pct)
        }

        onProgress("Verifying...", 100)
        for (p in 0 until pages) {
            check()
            val addr = p * PAGE
            loadAddress(addr)
            io.write(byteArrayOf(0x74, (PAGE shr 8).toByte(), (PAGE and 0xFF).toByte(), 0x46, 0x20))
            val r = io.readExact(PAGE + 2, 1000)
            if (r == null || r[0].toInt() != 0x14 || r[PAGE + 1].toInt() != 0x10) {
                onProgress("Verification failed (no reply on page $p)", 100)
                return false
            }
            val len = minOf(PAGE, image.size - addr)
            for (i in 0 until len) {
                if (r[1 + i] != image[addr + i]) {
                    onProgress("Verification FAILED at 0x%04X ❌".format(addr + i), 100)
                    return false
                }
            }
        }

        io.write(byteArrayOf(0x51, 0x20))
        try { expectOk("leave programming mode") } catch (ignored: Exception) { }
        onProgress("Flashing successful ✅ (verified)", 100)
        return true
    }

    private fun connect(onProgress: (String, Int) -> Unit): Boolean {
        for (attempt in 1..6) {
            check()
            onProgress("Resetting the board ($attempt/6)...", -1)
            mcuSetLines(port, dtr = true, rts = true)
            Thread.sleep(250)
            mcuSetLines(port, dtr = false, rts = false)
            Thread.sleep(60)
            io.clear()
            repeat(8) {
                io.write(byteArrayOf(0x30, 0x20))
                val r = io.readExact(2, 150)
                if (r != null && r[0].toInt() == 0x14 && r[1].toInt() == 0x10) return true
                Thread.sleep(30)
                io.clear()
            }
        }
        return false
    }

    private fun loadAddress(byteAddr: Int) {
        val w = byteAddr / 2
        io.write(byteArrayOf(0x55, (w and 0xFF).toByte(), ((w shr 8) and 0xFF).toByte(), 0x20))
        expectOk("load address")
    }

    private fun expectOk(what: String) {
        val r = io.readExact(2, 1000)
        if (r == null || r[0].toInt() != 0x14 || r[1].toInt() != 0x10) {
            throw IllegalStateException("Bootloader did not acknowledge ($what)")
        }
    }

    private fun parseIntelHex(text: String): ByteArray {
        val mem = ByteArray(1 shl 20) { 0xFF.toByte() }
        var maxEnd = 0
        var base = 0
        for (raw in text.lineSequence()) {
            val line = raw.trim()
            if (line.isEmpty()) continue
            if (line[0] != ':') throw IllegalArgumentException("line does not start with ':'")
            if (line.length < 11 || line.length % 2 == 0) throw IllegalArgumentException("bad record length")
            val bytes = IntArray((line.length - 1) / 2) { line.substring(1 + it * 2, 3 + it * 2).toInt(16) }
            val len = bytes[0]
            if (bytes.size != len + 5) throw IllegalArgumentException("bad record size")
            if ((bytes.sum() and 0xFF) != 0) throw IllegalArgumentException("checksum error")
            val addr = (bytes[1] shl 8) or bytes[2]
            when (bytes[3]) {
                0x00 -> for (i in 0 until len) {
                    val pos = base + addr + i
                    if (pos >= mem.size) throw IllegalArgumentException("address out of range")
                    mem[pos] = bytes[4 + i].toByte()
                    if (pos + 1 > maxEnd) maxEnd = pos + 1
                }
                0x01 -> return mem.copyOf(maxEnd)
                0x02 -> base = ((bytes[4] shl 8) or bytes[5]) shl 4
                0x04 -> base = ((bytes[4] shl 8) or bytes[5]) shl 16
                else -> Unit
            }
        }
        return mem.copyOf(maxEnd)
    }
}
'''

MCU_STM32 = r'''package com.zevorix.assistant.service

import com.hoho.android.usbserial.driver.UsbSerialPort

/** STM32 system bootloader over UART (AN3155): 8E1, mass erase, write, read-back verify, go. */
internal class McuStm32Flasher(
    private val port: UsbSerialPort,
    private val check: () -> Unit
) {
    private val io = McuSerialReader(port)

    private companion object {
        const val ACK = 0x79
        const val NACK = 0x1F
    }

    fun flash(firmware: ByteArray, address: Int, onProgress: (String, Int) -> Unit): Boolean {
        if (!connect(onProgress)) {
            onProgress("No answer from the STM32 bootloader. Set BOOT0=1, press RESET and try again (UART 8E1).", 0)
            return false
        }

        onProgress("Reading bootloader info...", 0)
        sendCmd(0x00, "GET")
        val n = io.readByte(1000)
        if (n < 0) throw IllegalStateException("No answer to GET")
        val info = io.readExact(n + 1, 1000) ?: throw IllegalStateException("Short answer to GET")
        waitAck("GET end")
        val cmds = HashSet<Int>()
        for (i in 1 until info.size) cmds.add(info[i].toInt() and 0xFF)

        sendCmd(0x02, "GET ID")
        val idLen = io.readByte(1000)
        if (idLen < 0) throw IllegalStateException("No answer to GET ID")
        val id = io.readExact(idLen + 1, 1000) ?: throw IllegalStateException("Short answer to GET ID")
        waitAck("GET ID end")
        val pid = if (id.size >= 2) ((id[0].toInt() and 0xFF) shl 8) or (id[1].toInt() and 0xFF) else 0
        onProgress("Chip ID 0x%04X. Erasing flash (full chip)...".format(pid), -1)

        check()
        if (cmds.contains(0x44)) {
            sendCmd(0x44, "Extended Erase")
            io.write(byteArrayOf(0xFF.toByte(), 0xFF.toByte(), 0x00))
            waitAck("mass erase", 60000)
        } else if (cmds.contains(0x43)) {
            sendCmd(0x43, "Erase")
            io.write(byteArrayOf(0xFF.toByte(), 0x00))
            waitAck("mass erase", 60000)
        } else {
            throw IllegalStateException("The bootloader has no erase command")
        }

        val data = pad4(firmware)
        var off = 0
        while (off < data.size) {
            check()
            val len = minOf(256, data.size - off)
            sendCmd(0x31, "Write")
            io.write(addrFrame(address + off))
            waitAck("write address")
            val frame = ByteArray(len + 2)
            frame[0] = (len - 1).toByte()
            System.arraycopy(data, off, frame, 1, len)
            var x = frame[0].toInt() and 0xFF
            for (i in 1..len) x = x xor (frame[i].toInt() and 0xFF)
            frame[len + 1] = x.toByte()
            io.write(frame)
            waitAck("write data", 5000)
            off += len
            val pct = (off * 100) / data.size
            onProgress("Flashing... $pct%", pct)
        }

        onProgress("Verifying...", 100)
        off = 0
        while (off < data.size) {
            check()
            val len = minOf(256, data.size - off)
            sendCmd(0x11, "Read")
            io.write(addrFrame(address + off))
            waitAck("read address")
            io.write(byteArrayOf((len - 1).toByte(), ((len - 1) xor 0xFF).toByte()))
            waitAck("read length")
            val got = io.readExact(len, 2000) ?: throw IllegalStateException("Read-back timeout")
            for (i in 0 until len) {
                if (got[i] != data[off + i]) {
                    onProgress("Verification FAILED at 0x%08X ❌".format(address + off + i), 100)
                    return false
                }
            }
            off += len
        }

        try {
            sendCmd(0x21, "Go")
            io.write(addrFrame(address))
            waitAck("go address")
        } catch (ignored: Exception) { }
        onProgress("Flashing successful ✅ (verified). Set BOOT0=0 and reset if the app does not start.", 100)
        return true
    }

    private fun connect(onProgress: (String, Int) -> Unit): Boolean {
        for (attempt in 1..6) {
            check()
            onProgress("Connecting to the STM32 bootloader ($attempt/6)...", -1)
            if (attempt <= 3) {
                mcuSetLines(port, dtr = true, rts = true)
                Thread.sleep(100)
                mcuSetLines(port, dtr = true, rts = false)
                Thread.sleep(150)
            }
            io.clear()
            io.write(byteArrayOf(0x7F))
            val r = io.readByte(600)
            if (r == ACK || r == NACK) return true
        }
        return false
    }

    private fun waitAck(what: String, timeoutMs: Int = 2000) {
        val b = io.readByte(timeoutMs)
        if (b == ACK) return
        if (b == NACK) throw IllegalStateException("STM32 rejected the request ($what) — read-out protection or unsupported command")
        if (b < 0) throw IllegalStateException("No answer from the STM32 ($what)")
        throw IllegalStateException("Unexpected reply 0x%02X ($what)".format(b))
    }

    private fun sendCmd(cmd: Int, what: String) {
        io.write(byteArrayOf(cmd.toByte(), (cmd xor 0xFF).toByte()))
        waitAck(what)
    }

    private fun addrFrame(addr: Int): ByteArray {
        val a = byteArrayOf(
            (addr ushr 24).toByte(), (addr ushr 16).toByte(), (addr ushr 8).toByte(), addr.toByte()
        )
        var x = 0
        for (b in a) x = x xor (b.toInt() and 0xFF)
        return a + x.toByte()
    }

    private fun pad4(src: ByteArray): ByteArray {
        if (src.size % 4 == 0) return src
        val out = ByteArray(src.size + (4 - src.size % 4)) { 0xFF.toByte() }
        System.arraycopy(src, 0, out, 0, src.size)
        return out
    }
}
'''

MCU_UF2 = r'''package com.zevorix.assistant.service

import android.content.Context
import android.net.Uri

object McuUf2Writer {
    fun isValid(b: ByteArray): Boolean {
        if (b.size < 512 || b.size % 512 != 0) return false
        fun u32(o: Int): Long =
            (b[o].toLong() and 0xFF) or ((b[o + 1].toLong() and 0xFF) shl 8) or
                ((b[o + 2].toLong() and 0xFF) shl 16) or ((b[o + 3].toLong() and 0xFF) shl 24)
        return u32(0) == 0x0A324655L && u32(4) == 0x9E5D5157L && u32(508) == 0x0AB16F30L
    }

    /** Writes the UF2 file to the drive the user picked. The board reboots by itself when done. */
    fun write(context: Context, dest: Uri, bytes: ByteArray) {
        var wrote = false
        try {
            context.contentResolver.openOutputStream(dest, "w")?.use { os ->
                os.write(bytes)
                wrote = true
                os.flush()
            } ?: throw IllegalStateException("Could not open the destination")
        } catch (e: Exception) {
            // The board unmounts itself right after the copy, which can make close() fail.
            if (!wrote) throw e
        }
    }
}
'''

MCU_MANAGER = r'''package com.zevorix.assistant.service

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbManager
import android.os.Build
import androidx.core.content.ContextCompat
import com.hoho.android.usbserial.driver.UsbSerialPort
import com.hoho.android.usbserial.driver.UsbSerialProber
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlin.coroutines.resume

/** Opens the USB serial device (asking for permission) and runs the flasher for the chosen chip. */
class McuFlashManager(context: Context) {

    private val ctx: Context = context.applicationContext

    private companion object {
        const val ACTION_USB_PERMISSION = "com.zevorix.assistant.MCU_USB_PERMISSION"
    }

    /** [onProgress] receives a message and a percentage (0..100, or -1 when indeterminate). */
    suspend fun flash(
        chip: McuChip,
        firmware: ByteArray,
        offset: Int,
        onProgress: (String, Int) -> Unit
    ): Boolean = withContext(Dispatchers.IO) {
        var port: UsbSerialPort? = null
        try {
            onProgress("Searching for USB device...", -1)
            val manager = ctx.getSystemService(Context.USB_SERVICE) as UsbManager
            val driver = UsbSerialProber.getDefaultProber().findAllDrivers(manager).firstOrNull()
            if (driver == null) {
                onProgress("No USB serial device found. Connect the board with an OTG cable.", 0)
                return@withContext false
            }
            if (!ensurePermission(manager, driver.device)) {
                onProgress("USB permission denied", 0)
                return@withContext false
            }
            val connection = manager.openDevice(driver.device)
            if (connection == null) {
                onProgress("Could not open the USB device", 0)
                return@withContext false
            }
            val p = driver.ports[0]
            port = p
            p.open(connection)
            val parity = if (chip.family == McuFamily.STM32) UsbSerialPort.PARITY_EVEN else UsbSerialPort.PARITY_NONE
            p.setParameters(chip.baud, 8, UsbSerialPort.STOPBITS_1, parity)

            val check: () -> Unit = { ensureActive() }
            when (chip.family) {
                McuFamily.ESP32, McuFamily.ESP_NEW, McuFamily.ESP8266 ->
                    McuEspFlasher(p, chip, check).flash(firmware, offset, onProgress)
                McuFamily.AVR ->
                    McuAvrFlasher(p, check).flash(firmware, chip.appLimit, onProgress)
                McuFamily.STM32 ->
                    McuStm32Flasher(p, check).flash(firmware, offset, onProgress)
                McuFamily.UF2 -> {
                    onProgress("UF2 boards are copied as a file, not over serial", 0)
                    false
                }
            }
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            onProgress("Error: ${e.message}", 0)
            false
        } finally {
            try { port?.close() } catch (ignored: Exception) { }
        }
    }

    private suspend fun ensurePermission(manager: UsbManager, device: UsbDevice): Boolean {
        if (manager.hasPermission(device)) return true
        return suspendCancellableCoroutine { cont ->
            val receiver = object : BroadcastReceiver() {
                override fun onReceive(c: Context, intent: Intent) {
                    if (intent.action != ACTION_USB_PERMISSION) return
                    try { ctx.unregisterReceiver(this) } catch (ignored: Exception) { }
                    val granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false)
                    if (cont.isActive) cont.resume(granted)
                }
            }
            ContextCompat.registerReceiver(
                ctx, receiver, IntentFilter(ACTION_USB_PERMISSION), ContextCompat.RECEIVER_NOT_EXPORTED
            )
            var flags = PendingIntent.FLAG_UPDATE_CURRENT
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) flags = flags or PendingIntent.FLAG_MUTABLE
            val pi = PendingIntent.getBroadcast(
                ctx, 0, Intent(ACTION_USB_PERMISSION).setPackage(ctx.packageName), flags
            )
            cont.invokeOnCancellation { try { ctx.unregisterReceiver(receiver) } catch (ignored: Exception) { } }
            manager.requestPermission(device, pi)
        }
    }
}
'''

MCU_ACTIVITY = r'''package com.zevorix.assistant

import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.zevorix.assistant.service.McuChip
import com.zevorix.assistant.service.McuFamily
import com.zevorix.assistant.service.McuFlashManager
import com.zevorix.assistant.service.McuUf2Writer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

class McuFlashActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) { McuFlashScreen() }
            }
        }
    }
}

@Composable
fun McuFlashScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val manager = remember { McuFlashManager(context) }
    val ar = remember { Locale.getDefault().language == "ar" }
    fun tr(a: String, e: String) = if (ar) a else e

    var chip by remember { mutableStateOf(McuChip.ESP32) }
    var menuOpen by remember { mutableStateOf(false) }
    var fileUri by remember { mutableStateOf<Uri?>(null) }
    var fileName by remember { mutableStateOf("") }
    var offsetText by remember { mutableStateOf("0x10000") }
    var isFlashing by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var percent by remember { mutableIntStateOf(0) }
    var pendingUf2 by remember { mutableStateOf<ByteArray?>(null) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            fileUri = uri
            val queried: String? = try {
                context.contentResolver.query(uri, null, null, null, null)?.use { c ->
                    val idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                    if (idx >= 0 && c.moveToFirst()) c.getString(idx) else null
                }
            } catch (ignored: Exception) { null }
            fileName = queried ?: (uri.lastPathSegment ?: "firmware")
            status = tr("تم تحميل الملف", "File loaded")
            percent = 0
        }
    }

    val saver = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/octet-stream")
    ) { dest ->
        val data = pendingUf2
        if (dest == null || data == null) {
            status = tr("تم الإلغاء", "Cancelled")
        } else {
            scope.launch {
                isFlashing = true
                status = tr("جارٍ النسخ إلى اللوحة...", "Copying to the board...")
                try {
                    withContext(Dispatchers.IO) { McuUf2Writer.write(context, dest, data) }
                    percent = 100
                    status = tr("تم النسخ ✅ ستعيد اللوحة التشغيل تلقائياً", "Copied ✅ the board reboots by itself")
                } catch (e: Exception) {
                    status = "Error: ${e.message}"
                } finally {
                    isFlashing = false
                    pendingUf2 = null
                }
            }
        }
    }

    fun validate(c: McuChip, b: ByteArray): String? {
        when (c.family) {
            McuFamily.ESP32, McuFamily.ESP_NEW, McuFamily.ESP8266 ->
                if (b[0] != 0xE9.toByte()) return tr("ليس ملف ESP صالحاً (لا يبدأ بـ 0xE9)", "Not a valid ESP image (missing 0xE9 header)")
            McuFamily.AVR ->
                if (b[0] != ':'.code.toByte()) return tr("يجب أن يكون ملف .hex", "A .hex file is required")
            McuFamily.STM32 ->
                if (b[0] == ':'.code.toByte() || (b.size >= 4 && b[0] == 0x7F.toByte() && b[1] == 'E'.code.toByte()))
                    return tr("استخدم ملف .bin خام (وليس hex أو elf)", "Use a raw .bin (not hex or elf)")
            McuFamily.UF2 ->
                if (!McuUf2Writer.isValid(b)) return tr("ليس ملف UF2 صالحاً", "Not a valid UF2 file")
        }
        return null
    }

    fun startFlash() {
        val uri = fileUri
        if (uri == null) { status = tr("اختر ملفاً أولاً", "Select a file first"); return }
        var offset = 0L
        if (chip.usesOffset) {
            val parsed = offsetText.removePrefix("0x").removePrefix("0X").toLongOrNull(16)
            if (parsed == null) {
                status = tr("عنوان غير صالح", "Invalid offset")
                return
            }
            val ok = if (chip.family == McuFamily.STM32) {
                parsed in 0x08000000L..0x083FFFFFL && parsed % 4L == 0L
            } else {
                parsed in 0L..0xFFFFFFL && parsed % 0x1000L == 0L
            }
            if (!ok) {
                status = tr("عنوان غير صالح", "Invalid offset")
                return
            }
            offset = parsed
        }
        isFlashing = true
        percent = 0
        scope.launch {
            try {
                val bytes = withContext(Dispatchers.IO) {
                    context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                }
                if (bytes == null || bytes.isEmpty()) throw Exception(tr("الملف فارغ", "Empty file"))
                val err = validate(chip, bytes)
                if (err != null) throw Exception(err)
                if (chip.family == McuFamily.UF2) {
                    pendingUf2 = bytes
                    status = tr("اختر قرص RPI-RP2 واضغط حفظ", "Pick the RPI-RP2 drive and tap Save")
                    saver.launch("firmware.uf2")
                } else {
                    manager.flash(chip, bytes, offset.toInt()) { msg, pct ->
                        status = msg
                        if (pct >= 0) percent = pct
                    }
                }
            } catch (e: Exception) {
                status = "Error: ${e.message}"
            } finally {
                isFlashing = false
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Text("🔌 " + tr("برمجة المتحكمات عبر USB", "Microcontroller USB Flasher"), style = MaterialTheme.typography.headlineSmall)
        Spacer(Modifier.height(16.dp))

        Box {
            OutlinedButton(onClick = { menuOpen = true }, enabled = !isFlashing) {
                Text(chip.title + "  ▾")
            }
            DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                McuChip.entries.forEach { c ->
                    DropdownMenuItem(
                        text = { Text(c.title) },
                        onClick = {
                            chip = c
                            offsetText = "0x%X".format(c.defaultOffset)
                            menuOpen = false
                        }
                    )
                }
            }
        }
        Spacer(Modifier.height(8.dp))
        Text(tr(chip.noteAr, chip.noteEn), style = MaterialTheme.typography.bodySmall)

        Spacer(Modifier.height(20.dp))
        OutlinedButton(onClick = { picker.launch("*/*") }, enabled = !isFlashing) {
            Text(tr("اختيار ملف ", "Select ") + chip.extension)
        }
        Spacer(Modifier.height(8.dp))
        Text(if (fileName.isEmpty()) tr("لم يتم اختيار ملف", "No file selected") else fileName)

        if (chip.usesOffset) {
            Spacer(Modifier.height(16.dp))
            OutlinedTextField(
                value = offsetText,
                onValueChange = { offsetText = it.trim() },
                label = { Text(tr("عنوان الحرق (hex)", "Flash address (hex)")) },
                singleLine = true,
                enabled = !isFlashing,
                modifier = Modifier.fillMaxWidth()
            )
        }

        Spacer(Modifier.height(16.dp))
        Button(enabled = !isFlashing, onClick = { startFlash() }) {
            Text(
                if (isFlashing) tr("جارٍ العمل...", "Working...")
                else if (chip.family == McuFamily.UF2) tr("نسخ إلى Pico", "Copy to Pico")
                else tr("برمجة اللوحة", "Flash board")
            )
        }

        Spacer(Modifier.height(24.dp))
        if (isFlashing || percent > 0) {
            LinearProgressIndicator(progress = { percent / 100f }, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(12.dp))
        }
        Text(status)
    }
}
'''

for name, code in (
    ('McuChip.kt', MCU_CHIP),
    ('McuSerial.kt', MCU_SERIAL),
    ('McuEspFlasher.kt', MCU_ESP),
    ('McuAvrFlasher.kt', MCU_AVR),
    ('McuStm32Flasher.kt', MCU_STM32),
    ('McuUf2Writer.kt', MCU_UF2),
    ('McuFlashManager.kt', MCU_MANAGER),
):
    write(os.path.join(SERVICE_DIR, name), code)
write(os.path.join(PKG, 'McuFlashActivity.kt'), MCU_ACTIVITY)
print('✅ Wrote Mcu* Kotlin sources (no existing file touched)')

# ───────────────────────── 4. AndroidManifest.xml ─────────────────────────
if not os.path.exists(MANIFEST):
    fail(MANIFEST + ' not found')
m = read(MANIFEST)
if 'android.hardware.usb.host' not in m:
    m = m.replace('<application',
                  '<uses-feature android:name="android.hardware.usb.host" android:required="false" />\n\n    <application', 1)
if 'McuFlashActivity' not in m:
    act = ('        <activity\n'
           '            android:name=".McuFlashActivity"\n'
           '            android:exported="false"\n'
           '            android:configChanges="orientation|screenSize|keyboardHidden|screenLayout|smallestScreenSize|uiMode"\n'
           '            android:theme="@style/Theme.VoiceAssistant" />\n')
    if '</application>' not in m:
        fail('</application> not found in manifest')
    m = m.replace('</application>', act + '    </application>', 1)
write(MANIFEST, m)
print('✅ Updated AndroidManifest.xml')

# ───────────────────────── 5. Menu item ─────────────────────────
if not os.path.exists(MAIN_SCREEN):
    fail(MAIN_SCREEN + ' not found')
s = read(MAIN_SCREEN)

ITEM = (
    '                                // ' + MENU_MARKER + '\n'
    '                                val mcuCtx = androidx.compose.ui.platform.LocalContext.current\n'
    '                                DropdownMenuItem(\n'
    '                                    text = { Text(state.language.tr("برمجة المتحكمات (USB)", "MCU Flasher (USB)")) },\n'
    '                                    leadingIcon = { Text("🔌") },\n'
    '                                    onClick = {\n'
    '                                        showSettingsMenu = false\n'
    '                                        mcuCtx.startActivity(\n'
    '                                            android.content.Intent(mcuCtx, com.zevorix.assistant.McuFlashActivity::class.java)\n'
    '                                        )\n'
    '                                    }\n'
    '                                )\n'
    '                                HorizontalDivider()\n'
)

if MENU_MARKER in s or 'McuFlashActivity::class.java' in s:
    print('✅ MCU menu item already present')
else:
    pat = re.compile(
        r'DropdownMenu\(\s*expanded\s*=\s*showSettingsMenu\s*,\s*'
        r'onDismissRequest\s*=\s*\{\s*showSettingsMenu\s*=\s*false\s*\}\s*\)\s*\{[ \t]*\n'
    )
    mm = pat.search(s)
    if mm:
        s = s[:mm.end()] + ITEM + s[mm.end():]
        how = 'top of the settings menu'
    else:
        pos = None
        for marker in ('Robot Lab', 'Mechanical Lab'):
            k = s.find(marker)
            if k != -1:
                st = s.rfind('DropdownMenuItem(', 0, k)
                if st != -1:
                    e = matching_paren(s, st + len('DropdownMenuItem'))
                    if e != -1:
                        pos = e + 1
                        break
        if pos is None:
            fail('could not find the settings DropdownMenu in MainScreen.kt')
        s = s[:pos] + '\n' + ITEM + s[pos:]
        how = 'after the Lab item'
    write(MAIN_SCREEN, s)
    print('✅ Injected MCU Flasher menu item (' + how + ')')

print('🎉 MCU flasher patch v3 integrated!')
