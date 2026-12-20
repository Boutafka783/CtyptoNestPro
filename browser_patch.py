#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
browser_patch.py
يضيف متصفحاً كاملاً داخل التطبيق (BrowserActivity) مبنياً على WebView (محرك Chromium نفسه الذي يعمل به Chrome وBrave):

  * تبويبات متعددة (تبديل / فتح / إغلاق) ونوافذ window.open
  * شريط عنوان ذكي: رابط أو بحث (Google) تلقائياً، وHTTPS افتراضياً
  * رجوع / أمام / تحديث / الرئيسية + شريط تقدّم
  * وضع سطح المكتب لكل تبويب
  * تحميل الملفات (DownloadManager) إلى مجلد التنزيلات
  * رفع الملفات من المواقع، وملء الشاشة للفيديو
  * إذن الكاميرا والميكروفون للمواقع (بعد سؤال المستخدم)
  * المفضلة (تُحفظ محلياً)، مشاركة الرابط، نسخه، فتحه في متصفح خارجي، مسح بيانات التصفح
  * صفحة خطأ مخصصة

أمان: لا يوجد أي JavascriptInterface (فالمواقع الخارجية لا تصل إلى جسور التطبيق)،
وإيقاف الوصول إلى file:// و content://، وحجب javascript: من شريط العنوان.

الإدراج: ينشئ BrowserActivity.kt، يسجّلها في AndroidManifest.xml، ويضيف زر «المتصفح» إلى قائمة الإعدادات في MainScreen.kt.
يجب تشغيله بعد security_menu_patch.py (يحتاج MainScreen.kt)، وهو آمن للتشغيل أكثر من مرة (idempotent).
لا يحتاج أي اعتماديات جديدة (Views عادية + androidx.core الموجودة أصلاً).
"""
import os, re, sys

PKG_DIR = "app/src/main/java/com/zevorix/assistant"
ACTIVITY_FILE = PKG_DIR + "/BrowserActivity.kt"
MAIN_SCREEN = PKG_DIR + "/ui/MainScreen.kt"
MANIFEST = "app/src/main/AndroidManifest.xml"

ACT = "BrowserActivity"
LABEL_AR = "المتصفح"
LABEL_EN = "Browser"
EMOJI = "🌐"
MARKER = "BROWSER_MENU_ITEM_V1"

# ══════════════════════════════════════════════════════════════════════════════
# 1) BrowserActivity.kt
# ══════════════════════════════════════════════════════════════════════════════
ACTIVITY_KT = r'''package com.zevorix.assistant

import android.Manifest
import android.annotation.SuppressLint
import android.app.AlertDialog
import android.app.DownloadManager
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.text.TextUtils
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.webkit.CookieManager
import android.webkit.PermissionRequest
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebStorage
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

/**
 * BROWSER_ACTIVITY_V1
 * متصفح داخل التطبيق مبني على WebView. لا يضيف أي JavascriptInterface عمداً.
 */
class BrowserActivity : ComponentActivity() {

    private class Tab(val web: WebView) {
        var title: String = ""
        var url: String = ""
        var desktop: Boolean = false
    }

    private companion object {
        const val HOME = "https://www.google.com"
        const val SEARCH = "https://www.google.com/search?q="
        const val PREFS = "zv_browser"
        const val KEY_BOOKMARKS = "bookmarks"
        const val BG = 0xFF121212.toInt()
        const val BAR = 0xFF1E1E1E.toInt()
        const val FIELD = 0xFF2C2C2E.toInt()
        const val TXT = 0xFFEDEDED.toInt()
        const val DIM = 0xFF8E8E93.toInt()
        const val ACCENT = 0xFF4DA3FF.toInt()
    }

    private val isAr: Boolean = Locale.getDefault().language == "ar"
    private fun t(ar: String, en: String) = if (isAr) ar else en
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private val tabs = mutableListOf<Tab>()
    private var current = -1

    private lateinit var container: FrameLayout
    private lateinit var urlBar: EditText
    private lateinit var progress: ProgressBar
    private lateinit var tabsBtn: TextView
    private lateinit var backBtn: TextView
    private lateinit var fwdBtn: TextView
    private lateinit var reloadBtn: TextView

    private var customView: View? = null
    private var customCb: WebChromeClient.CustomViewCallback? = null
    private var fileCb: ValueCallback<Array<Uri>>? = null
    private var pendingPerm: PermissionRequest? = null
    private var pendingRes: Array<String> = emptyArray()
    private lateinit var defaultUa: String

    private val fileLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { r ->
        fileCb?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(r.resultCode, r.data))
        fileCb = null
    }

    private val permLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { granted ->
        val req = pendingPerm
        pendingPerm = null
        if (req != null) {
            if (granted.isNotEmpty() && granted.values.all { it }) req.grant(pendingRes) else req.deny()
        }
    }

    // ───────────────────────────────────────────────────────────────── UI
    private fun label(text: String, size: Float = 20f): TextView = TextView(this).apply {
        this.text = text
        textSize = size
        setTextColor(TXT)
        gravity = Gravity.CENTER
    }

    @SuppressLint("SetTextI18n")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        defaultUa = WebSettings.getDefaultUserAgent(this)

        WindowCompat.setDecorFitsSystemWindows(window, false)
        window.statusBarColor = BAR
        window.navigationBarColor = BAR

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(BG)
        }
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val b = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime()
            )
            v.setPadding(b.left, b.top, b.right, b.bottom)
            WindowInsetsCompat.CONSUMED
        }
        WindowCompat.getInsetsController(window, root).isAppearanceLightStatusBars = false
        WindowCompat.getInsetsController(window, root).isAppearanceLightNavigationBars = false

        // ── الشريط العلوي: عنوان + عدد التبويبات + قائمة
        val top = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(BAR)
            setPadding(dp(8), dp(6), dp(8), dp(6))
        }
        urlBar = EditText(this).apply {
            setSingleLine(true)
            hint = t("ابحث أو اكتب عنوان الموقع", "Search or enter address")
            setHintTextColor(DIM)
            setTextColor(TXT)
            textSize = 15f
            setSelectAllOnFocus(true)
            inputType = android.text.InputType.TYPE_CLASS_TEXT or
                android.text.InputType.TYPE_TEXT_VARIATION_URI
            imeOptions = EditorInfo.IME_ACTION_GO
            setPadding(dp(14), 0, dp(14), 0)
            background = GradientDrawable().apply {
                setColor(FIELD)
                cornerRadius = dp(22).toFloat()
            }
            setOnEditorActionListener { _, actionId, ev ->
                if (actionId == EditorInfo.IME_ACTION_GO ||
                    (ev != null && ev.keyCode == KeyEvent.KEYCODE_ENTER && ev.action == KeyEvent.ACTION_DOWN)
                ) {
                    go(text.toString())
                    clearFocus()
                    (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager)
                        .hideSoftInputFromWindow(windowToken, 0)
                    true
                } else false
            }
        }
        top.addView(urlBar, LinearLayout.LayoutParams(0, dp(44), 1f))

        tabsBtn = label("1", 14f).apply {
            background = GradientDrawable().apply {
                setStroke(dp(2), TXT)
                cornerRadius = dp(6).toFloat()
            }
            setOnClickListener { showTabs() }
        }
        top.addView(tabsBtn, LinearLayout.LayoutParams(dp(30), dp(30)).apply {
            marginStart = dp(10); marginEnd = dp(4)
        })
        val menuBtn = label("⋮", 24f).apply { setOnClickListener { showMenu() } }
        top.addView(menuBtn, LinearLayout.LayoutParams(dp(40), dp(44)))
        root.addView(top, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        // ── شريط التقدّم
        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            visibility = View.GONE
            progressTintList = android.content.res.ColorStateList.valueOf(ACCENT)
        }
        root.addView(progress, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(3)))

        // ── منطقة الصفحات
        container = FrameLayout(this).apply { setBackgroundColor(Color.WHITE) }
        root.addView(container, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        // ── الشريط السفلي
        val bottom = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(BAR)
        }
        fun navBtn(text: String, onClick: () -> Unit): TextView = label(text, 22f).apply {
            setOnClickListener { onClick() }
        }
        backBtn = navBtn("◀") { cur()?.web?.let { if (it.canGoBack()) it.goBack() } }
        fwdBtn = navBtn("▶") { cur()?.web?.let { if (it.canGoForward()) it.goForward() } }
        val homeBtn = navBtn("⌂") { go(HOME) }
        reloadBtn = navBtn("⟳") {
            cur()?.web?.let { if (progress.visibility == View.VISIBLE) it.stopLoading() else it.reload() }
        }
        val newBtn = navBtn("＋") { newTab(HOME) }
        for (b in listOf(backBtn, fwdBtn, homeBtn, reloadBtn, newBtn)) {
            bottom.addView(b, LinearLayout.LayoutParams(0, dp(48), 1f))
        }
        root.addView(bottom, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        setContentView(root)

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                when {
                    customView != null -> hideCustomView()
                    urlBar.hasFocus() -> urlBar.clearFocus()
                    cur()?.web?.canGoBack() == true -> cur()!!.web.goBack()
                    tabs.size > 1 -> closeTab(current)
                    else -> finish()
                }
            }
        })

        val start = intent?.dataString
            ?: intent?.getStringExtra("url")
            ?: HOME
        newTab(toUrl(start))
    }

    // ───────────────────────────────────────────────────────────────── التبويبات
    private fun cur(): Tab? = tabs.getOrNull(current)

    @SuppressLint("SetJavaScriptEnabled")
    private fun newTab(url: String?, switch: Boolean = true): Tab {
        val w = WebView(this)
        val tab = Tab(w)
        w.setBackgroundColor(Color.WHITE)
        val s = w.settings
        s.javaScriptEnabled = true
        s.domStorageEnabled = true
        s.allowFileAccess = false
        s.allowContentAccess = false
        s.mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
        s.safeBrowsingEnabled = true
        s.setSupportZoom(true)
        s.builtInZoomControls = true
        s.displayZoomControls = false
        s.useWideViewPort = true
        s.loadWithOverviewMode = true
        s.setSupportMultipleWindows(true)
        s.javaScriptCanOpenWindowsAutomatically = false
        s.mediaPlaybackRequiresUserGesture = true
        CookieManager.getInstance().setAcceptCookie(true)

        w.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                return handleExternal(request.url)
            }

            override fun onPageStarted(view: WebView, u: String?, favicon: android.graphics.Bitmap?) {
                tab.url = u ?: ""
                if (tab === cur()) { showUrl(tab.url); progress.visibility = View.VISIBLE; refreshNav() }
            }

            override fun onPageFinished(view: WebView, u: String?) {
                tab.url = u ?: tab.url
                tab.title = view.title ?: tab.url
                if (tab === cur()) { showUrl(tab.url); progress.visibility = View.GONE; refreshNav() }
                CookieManager.getInstance().flush()
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) showError(view, request.url.toString(), error.description?.toString() ?: "")
            }
        }

        w.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView, p: Int) {
                if (tab === cur()) {
                    progress.progress = p
                    progress.visibility = if (p in 1..99) View.VISIBLE else View.GONE
                    reloadBtn.text = if (p in 1..99) "✕" else "⟳"
                }
            }

            override fun onReceivedTitle(view: WebView, title: String?) {
                tab.title = title ?: ""
            }

            override fun onCreateWindow(
                view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: android.os.Message
            ): Boolean {
                if (!isUserGesture) return false   // حجب النوافذ المنبثقة التلقائية
                val nt = newTab(null)
                (resultMsg.obj as WebView.WebViewTransport).webView = nt.web
                resultMsg.sendToTarget()
                return true
            }

            override fun onCloseWindow(window: WebView) {
                val i = tabs.indexOfFirst { it.web === window }
                if (i >= 0) closeTab(i)
            }

            override fun onShowFileChooser(
                webView: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams
            ): Boolean {
                fileCb?.onReceiveValue(null)
                fileCb = callback
                return try {
                    fileLauncher.launch(params.createIntent())
                    true
                } catch (e: Exception) {
                    fileCb = null
                    callback.onReceiveValue(null)
                    false
                }
            }

            override fun onShowCustomView(view: View, callback: CustomViewCallback) {
                if (customView != null) { callback.onCustomViewHidden(); return }
                customView = view
                customCb = callback
                (window.decorView as FrameLayout).addView(
                    view, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
                )
                WindowInsetsControllerCompat(window, window.decorView).hide(WindowInsetsCompat.Type.systemBars())
            }

            override fun onHideCustomView() { hideCustomView() }

            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread { askSitePermission(request) }
            }
        }

        w.setDownloadListener { dl, ua, cd, mime, _ -> download(dl, ua, cd, mime) }

        tabs.add(tab)
        if (switch) select(tabs.size - 1)
        if (url != null) w.loadUrl(url)
        updateTabCount()
        return tab
    }

    private fun select(i: Int) {
        if (i !in tabs.indices) return
        cur()?.web?.onPause()
        current = i
        val tab = tabs[i]
        container.removeAllViews()
        (tab.web.parent as? ViewGroup)?.removeView(tab.web)
        container.addView(tab.web, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        tab.web.onResume()
        showUrl(tab.url)
        progress.visibility = View.GONE
        refreshNav()
        updateTabCount()
    }

    private fun closeTab(i: Int) {
        if (i !in tabs.indices) return
        val tab = tabs.removeAt(i)
        (tab.web.parent as? ViewGroup)?.removeView(tab.web)
        tab.web.stopLoading()
        tab.web.destroy()
        if (tabs.isEmpty()) { finish(); return }
        current = -1
        select(minOf(i, tabs.size - 1))
    }

    private fun updateTabCount() { tabsBtn.text = tabs.size.toString() }

    private fun refreshNav() {
        val w = cur()?.web
        backBtn.alpha = if (w?.canGoBack() == true) 1f else 0.35f
        fwdBtn.alpha = if (w?.canGoForward() == true) 1f else 0.35f
    }

    private fun showTabs() {
        val names = tabs.mapIndexed { i, tb ->
            (if (i == current) "● " else "○ ") + tb.title.ifBlank { tb.url.ifBlank { t("تبويب جديد", "New tab") } }.take(60)
        }.toMutableList()
        names.add("＋ " + t("تبويب جديد", "New tab"))
        AlertDialog.Builder(this)
            .setTitle(t("التبويبات", "Tabs") + " (${tabs.size})")
            .setItems(names.toTypedArray()) { _, which ->
                if (which == tabs.size) newTab(HOME) else select(which)
            }
            .setNegativeButton(t("إغلاق", "Close"), null)
            .show()
    }

    // ───────────────────────────────────────────────────────────────── التنقل
    private fun toUrl(input: String): String {
        val s = input.trim()
        if (s.isEmpty()) return HOME
        if (Regex("^[a-zA-Z][a-zA-Z0-9+.-]*:").containsMatchIn(s) && s.contains("://")) return s
        val looksLikeHost = !s.contains(' ') &&
            (s.contains('.') || s.startsWith("localhost")) && !s.endsWith(".")
        return if (looksLikeHost) "https://$s" else SEARCH + Uri.encode(s)
    }

    private fun go(input: String) {
        val u = toUrl(input)
        val scheme = Uri.parse(u).scheme?.lowercase()
        if (scheme != "http" && scheme != "https") {
            Toast.makeText(this, t("عنوان غير مدعوم", "Unsupported address"), Toast.LENGTH_SHORT).show()
            return
        }
        cur()?.web?.loadUrl(u)
    }

    private fun showUrl(u: String) {
        if (!urlBar.hasFocus()) urlBar.setText(u)
    }

    /** true = تم التعامل مع الرابط خارج الصفحة (لا يحمّله WebView). */
    private fun handleExternal(uri: Uri): Boolean {
        val scheme = uri.scheme?.lowercase() ?: return true
        return when (scheme) {
            "http", "https", "about" -> false
            "mailto", "tel", "sms", "smsto", "geo", "market" -> { openExternal(Intent(Intent.ACTION_VIEW, uri)); true }
            "intent" -> {
                try {
                    val it = Intent.parseUri(uri.toString(), Intent.URI_INTENT_SCHEME)
                    it.addCategory(Intent.CATEGORY_BROWSABLE)
                    it.component = null
                    it.selector = null
                    openExternal(it)
                } catch (e: Exception) { }
                true
            }
            else -> true   // file: content: javascript: data: وغيرها محجوبة
        }
    }

    private fun openExternal(it: Intent) {
        try {
            it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            startActivity(it)
        } catch (e: Exception) {
            Toast.makeText(this, t("لا يوجد تطبيق لفتح هذا الرابط", "No app can open this link"), Toast.LENGTH_SHORT).show()
        }
    }

    private fun showError(view: WebView, failing: String, desc: String) {
        val esc = TextUtils.htmlEncode(failing)
        val https = if (failing.startsWith("http://"))
            "<p><a href=\"https://" + TextUtils.htmlEncode(failing.removePrefix("http://")) + "\">" +
                t("جرّب HTTPS", "Try HTTPS") + "</a></p>" else ""
        val html = "<html><head><meta name='viewport' content='width=device-width,initial-scale=1'>" +
            "<style>body{background:#121212;color:#ededed;font-family:sans-serif;padding:32px;text-align:center}" +
            "a{color:#4da3ff}small{color:#8e8e93;word-break:break-all}</style></head><body>" +
            "<h2>" + t("تعذّر فتح الصفحة", "Can't open this page") + "</h2>" +
            "<p><small>" + esc + "</small></p><p>" + TextUtils.htmlEncode(desc) + "</p>" +
            "<p><a href=\"" + esc + "\">" + t("إعادة المحاولة", "Retry") + "</a></p>" + https +
            "</body></html>"
        view.loadDataWithBaseURL(failing, html, "text/html", "UTF-8", failing)
    }

    // ───────────────────────────────────────────────────────────────── التحميل والأذونات
    private fun download(url: String, ua: String?, cd: String?, mime: String?) {
        if (!url.startsWith("http")) {
            Toast.makeText(this, t("نوع التحميل غير مدعوم", "Unsupported download"), Toast.LENGTH_SHORT).show()
            return
        }
        val name = URLUtil.guessFileName(url, cd, mime)
        fun build(publicDir: Boolean): DownloadManager.Request {
            val r = DownloadManager.Request(Uri.parse(url))
            if (!mime.isNullOrBlank()) r.setMimeType(mime)
            if (!ua.isNullOrBlank()) r.addRequestHeader("User-Agent", ua)
            CookieManager.getInstance().getCookie(url)?.let { r.addRequestHeader("Cookie", it) }
            r.setTitle(name)
            r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            if (publicDir) r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name)
            else r.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, name)
            return r
        }
        val dm = getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        try {
            try { dm.enqueue(build(true)) } catch (e: SecurityException) { dm.enqueue(build(false)) }
            Toast.makeText(this, t("بدأ التحميل: ", "Downloading: ") + name, Toast.LENGTH_SHORT).show()
        } catch (e: Exception) {
            Toast.makeText(this, t("فشل التحميل", "Download failed"), Toast.LENGTH_SHORT).show()
        }
    }

    private fun askSitePermission(req: PermissionRequest) {
        val wanted = req.resources.filter {
            it == PermissionRequest.RESOURCE_VIDEO_CAPTURE || it == PermissionRequest.RESOURCE_AUDIO_CAPTURE
        }.toTypedArray()
        if (wanted.isEmpty()) { req.deny(); return }
        val host = req.origin?.host ?: ""
        val what = wanted.joinToString(" + ") {
            if (it == PermissionRequest.RESOURCE_VIDEO_CAPTURE) t("الكاميرا", "camera") else t("الميكروفون", "microphone")
        }
        AlertDialog.Builder(this)
            .setMessage(host + "\n" + t("يطلب استخدام ", "wants to use the ") + what)
            .setPositiveButton(t("سماح", "Allow")) { _, _ ->
                val need = mutableListOf<String>()
                for (r in wanted) {
                    val p = if (r == PermissionRequest.RESOURCE_VIDEO_CAPTURE) Manifest.permission.CAMERA else Manifest.permission.RECORD_AUDIO
                    if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) need.add(p)
                }
                if (need.isEmpty()) req.grant(wanted)
                else { pendingPerm = req; pendingRes = wanted; permLauncher.launch(need.toTypedArray()) }
            }
            .setNegativeButton(t("رفض", "Deny")) { _, _ -> req.deny() }
            .setOnCancelListener { req.deny() }
            .show()
    }

    private fun hideCustomView() {
        val v = customView ?: return
        (window.decorView as FrameLayout).removeView(v)
        customView = null
        customCb?.onCustomViewHidden()
        customCb = null
        WindowInsetsControllerCompat(window, window.decorView).show(WindowInsetsCompat.Type.systemBars())
    }

    // ───────────────────────────────────────────────────────────────── القائمة والمفضلة
    private fun prefs() = getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun bookmarks(): MutableList<Pair<String, String>> {
        val out = mutableListOf<Pair<String, String>>()
        try {
            val a = JSONArray(prefs().getString(KEY_BOOKMARKS, "[]"))
            for (i in 0 until a.length()) {
                val o = a.getJSONObject(i)
                out.add(o.getString("t") to o.getString("u"))
            }
        } catch (e: Exception) { }
        return out
    }

    private fun saveBookmarks(list: List<Pair<String, String>>) {
        val a = JSONArray()
        for ((title, u) in list) a.put(JSONObject().put("t", title).put("u", u))
        prefs().edit().putString(KEY_BOOKMARKS, a.toString()).apply()
    }

    private fun showBookmarks() {
        val list = bookmarks()
        if (list.isEmpty()) {
            Toast.makeText(this, t("لا توجد مفضلة بعد", "No bookmarks yet"), Toast.LENGTH_SHORT).show()
            return
        }
        AlertDialog.Builder(this)
            .setTitle(t("المفضلة", "Bookmarks"))
            .setItems(list.map { it.first.ifBlank { it.second }.take(60) }.toTypedArray()) { _, i -> go(list[i].second) }
            .setNeutralButton(t("حذف الكل", "Clear all")) { _, _ -> saveBookmarks(emptyList()) }
            .setNegativeButton(t("إغلاق", "Close"), null)
            .show()
    }

    private fun showMenu() {
        val tab = cur() ?: return
        val items = arrayOf(
            t("تبويب جديد", "New tab"),
            t("إغلاق التبويب", "Close tab"),
            t("إضافة للمفضلة", "Add bookmark"),
            t("المفضلة", "Bookmarks"),
            (if (tab.desktop) "☑ " else "☐ ") + t("نسخة سطح المكتب", "Desktop site"),
            t("مشاركة الرابط", "Share link"),
            t("نسخ الرابط", "Copy link"),
            t("فتح في متصفح خارجي", "Open in external browser"),
            t("مسح بيانات التصفح", "Clear browsing data")
        )
        AlertDialog.Builder(this)
            .setItems(items) { _, which ->
                when (which) {
                    0 -> newTab(HOME)
                    1 -> closeTab(current)
                    2 -> {
                        if (tab.url.startsWith("http")) {
                            val l = bookmarks()
                            if (l.none { it.second == tab.url }) l.add(tab.title to tab.url)
                            saveBookmarks(l)
                            Toast.makeText(this, t("تمت الإضافة", "Bookmarked"), Toast.LENGTH_SHORT).show()
                        }
                    }
                    3 -> showBookmarks()
                    4 -> setDesktop(tab, !tab.desktop)
                    5 -> if (tab.url.isNotBlank()) startActivity(
                        Intent.createChooser(
                            Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, tab.url), null
                        )
                    )
                    6 -> {
                        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        cm.setPrimaryClip(ClipData.newPlainText("url", tab.url))
                        Toast.makeText(this, t("تم النسخ", "Copied"), Toast.LENGTH_SHORT).show()
                    }
                    7 -> if (tab.url.startsWith("http")) openExternal(Intent(Intent.ACTION_VIEW, Uri.parse(tab.url)))
                    8 -> confirmClear()
                }
            }
            .show()
    }

    private fun setDesktop(tab: Tab, on: Boolean) {
        tab.desktop = on
        val s = tab.web.settings
        if (on) {
            val ver = Regex("Chrome/([\\d.]+)").find(defaultUa)?.groupValues?.get(1) ?: "120.0.0.0"
            s.userAgentString = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/$ver Safari/537.36"
        } else {
            s.userAgentString = defaultUa
        }
        s.useWideViewPort = true
        s.loadWithOverviewMode = true
        tab.web.reload()
    }

    private fun confirmClear() {
        AlertDialog.Builder(this)
            .setMessage(t("مسح الكوكيز وذاكرة التخزين المؤقت وسجل التصفح؟", "Clear cookies, cache and history?"))
            .setPositiveButton(t("مسح", "Clear")) { _, _ ->
                CookieManager.getInstance().removeAllCookies(null)
                CookieManager.getInstance().flush()
                WebStorage.getInstance().deleteAllData()
                for (tb in tabs) { tb.web.clearCache(true); tb.web.clearHistory() }
                refreshNav()
                Toast.makeText(this, t("تم المسح", "Cleared"), Toast.LENGTH_SHORT).show()
            }
            .setNegativeButton(t("إلغاء", "Cancel"), null)
            .show()
    }

    // ───────────────────────────────────────────────────────────────── دورة الحياة
    override fun onPause() {
        cur()?.web?.onPause()
        CookieManager.getInstance().flush()
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        cur()?.web?.onResume()
    }

    override fun onDestroy() {
        hideCustomView()
        fileCb?.onReceiveValue(null)
        fileCb = null
        for (tb in tabs) {
            (tb.web.parent as? ViewGroup)?.removeView(tb.web)
            tb.web.stopLoading()
            tb.web.destroy()
        }
        tabs.clear()
        super.onDestroy()
    }
}
'''


def write_activity():
    os.makedirs(PKG_DIR, exist_ok=True)
    if os.path.exists(ACTIVITY_FILE):
        with open(ACTIVITY_FILE, "r", encoding="utf-8") as f:
            if "BROWSER_ACTIVITY_V1" in f.read():
                print("== " + ACT + ".kt already present - skipping")
                return
    with open(ACTIVITY_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(ACTIVITY_KT)
    print(">> Wrote " + ACTIVITY_FILE)


# ══════════════════════════════════════════════════════════════════════════════
# 2) تسجيل النشاط في AndroidManifest.xml
# ══════════════════════════════════════════════════════════════════════════════
def register_activity():
    if not os.path.exists(MANIFEST):
        print("ERROR: manifest not found: " + MANIFEST)
        sys.exit(1)
    with open(MANIFEST, "r", encoding="utf-8") as f:
        manifest = f.read()
    if re.search(r'android:name\s*=\s*"(?:com\.zevorix\.assistant)?\.?' + ACT + r'"', manifest):
        print("== " + ACT + " already declared in manifest - skipping")
        return
    block = (
        "    <!-- " + ACT + " -->\n"
        "    <activity\n"
        '        android:name=".' + ACT + '"\n'
        '        android:exported="false"\n'
        '        android:hardwareAccelerated="true"\n'
        '        android:configChanges="orientation|screenSize|keyboardHidden|screenLayout|smallestScreenSize|uiMode"\n'
        '        android:theme="@style/Theme.VoiceAssistant" />\n\n'
        "</application>"
    )
    if "</application>" not in manifest:
        print("ERROR: </application> not found in manifest")
        sys.exit(1)
    manifest = manifest.replace("</application>", block, 1)
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
        f.write(manifest)
    print(">> Registered " + ACT + " in AndroidManifest.xml")


# ══════════════════════════════════════════════════════════════════════════════
# 3) عنصر القائمة في MainScreen.kt (نفس أسلوب security_menu_patch.py)
# ══════════════════════════════════════════════════════════════════════════════
def item_code():
    return (
        "\n                // " + MARKER + "\n"
        "                DropdownMenuItem(\n"
        '                    text = { Text(state.language.tr("' + LABEL_AR + '", "' + LABEL_EN + '")) },\n'
        '                    leadingIcon = { Text("' + EMOJI + '", style = androidx.compose.ui.text.TextStyle(fontSize = androidx.compose.ui.unit.TextUnit(20f, androidx.compose.ui.unit.TextUnitType.Sp))) },\n'
        "                    onClick = {\n"
        "                        showSettingsMenu = false\n"
        "                        context.startActivity(android.content.Intent(context, com.zevorix.assistant." + ACT + "::class.java))\n"
        "                    }\n"
        "                )\n"
    )


def matching_paren(s, open_idx):
    depth, i, in_str = 0, open_idx, False
    while i < len(s):
        c = s[i]
        if in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


def find_insert_point(s):
    for marker in ("Robot Lab", "Mechanical Lab"):
        m = s.find(marker)
        if m != -1:
            start = s.rfind("DropdownMenuItem(", 0, m)
            if start != -1:
                end = matching_paren(s, start + len("DropdownMenuItem"))
                if end != -1:
                    return end + 1, "after '" + marker + "' item"
    m = re.search(r"onDismissRequest\s*=\s*\{\s*showSettingsMenu\s*=\s*false\s*\}\s*\)\s*\{", s)
    if m:
        return m.end(), "start of settings menu"
    m = s.find("Scan apps")
    if m != -1:
        start = s.rfind("DropdownMenuItem(", 0, m)
        if start != -1:
            return start, "before 'Scan apps' item"
    return None, None


def inject_menu():
    if not os.path.exists(MAIN_SCREEN):
        print("ERROR: MainScreen.kt not found: " + MAIN_SCREEN)
        sys.exit(1)
    with open(MAIN_SCREEN, "r", encoding="utf-8") as f:
        s = f.read()

    if MARKER in s or (ACT + "::class.java") in s:
        print("== " + ACT + ": menu item already present")
    else:
        pos, how = find_insert_point(s)
        if pos is None:
            print("ERROR: no insertion point found in MainScreen.kt")
            sys.exit(1)
        s = s[:pos] + item_code() + s[pos:]
        print("OK menu item: " + ACT + " -> " + how)

    if not re.search(r"\bval\s+context\b", s):
        s2 = re.sub(
            r"(val state by viewModel\.uiState\.collectAsStateWithLifecycle\(\)\n)",
            r"\1    val context = androidx.compose.ui.platform.LocalContext.current\n",
            s, count=1)
        if s2 == s:
            print("ERROR: 'context' variable not found and could not be added")
            sys.exit(1)
        s = s2
        print("OK added: val context")

    with open(MAIN_SCREEN, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    return s


write_activity()
register_activity()
main_src = inject_menu()

# تحقق نهائي
manifest_src = open(MANIFEST, encoding="utf-8").read()
ok_file = os.path.exists(ACTIVITY_FILE)
ok_menu = (ACT + "::class.java") in main_src
ok_man = ("." + ACT) in manifest_src
print("CHECK " + ACT + ": file=" + str(ok_file) + " menu=" + str(ok_menu) + " manifest=" + str(ok_man))
if not (ok_file and ok_menu and ok_man):
    sys.exit(1)
print("Browser patch applied.")
