package ru.hinworld.app

import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.text.InputType
import android.view.ViewGroup
import android.Manifest
import android.content.pm.PackageManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity

/**
 * Оболочка над сайтом Хин-мира. Весь контент, аккаунт, чат, магазин и
 * галерея живут на сервере, поэтому всё синхронизируется с сайтом, десктопом и ботом.
 */
class MainActivity : AppCompatActivity() {

    private lateinit var web: WebView
    private var pendingChooser: ValueCallback<Array<Uri>>? = null

    private val pickImage =
        registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
            pendingChooser?.onReceiveValue(if (uri != null) arrayOf(uri) else null)
            pendingChooser = null
        }

    private var pendingPerm: PermissionRequest? = null

    // микрофон для голосовых сообщений и звонков: сначала системный запрос, потом разрешение странице
    private val askMic =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
            pendingPerm?.let { if (ok) it.grant(it.resources) else it.deny() }
            pendingPerm = null
        }

    private val prefs by lazy { getSharedPreferences("hin", MODE_PRIVATE) }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        web = WebView(this).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
            )
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            addJavascriptInterface(Bridge(), "HinApp")
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                    val host = Uri.parse(serverUrl() ?: "").host
                    if (host != null && r.url.host == host) return false
                    // внешние ссылки (например, Telegram) открываем в системе
                    startActivity(Intent(Intent.ACTION_VIEW, r.url))
                    return true
                }

                // нет сети: вместо системной ошибки показываем понятную страницу с кнопкой «Повторить»
                override fun onReceivedError(v: WebView, r: WebResourceRequest, e: WebResourceError) {
                    if (!r.isForMainFrame) return
                    v.loadDataWithBaseURL(null, OFFLINE_PAGE, "text/html", "utf-8", null)
                }
            }
            webChromeClient = object : WebChromeClient() {
                override fun onPermissionRequest(req: PermissionRequest) {
                    runOnUiThread {
                        val wantsMic = req.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)
                        if (!wantsMic) { req.deny(); return@runOnUiThread }
                        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                            req.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                        } else {
                            pendingPerm?.deny()
                            pendingPerm = req
                            askMic.launch(Manifest.permission.RECORD_AUDIO)
                        }
                    }
                }

                override fun onShowFileChooser(
                    w: WebView, cb: ValueCallback<Array<Uri>>, p: FileChooserParams
                ): Boolean {
                    pendingChooser?.onReceiveValue(null)
                    pendingChooser = cb
                    pickImage.launch("image/*")
                    return true
                }
            }
        }
        setContentView(web)

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (web.canGoBack()) web.goBack() else finish()
            }
        })

        val url = serverUrl()
        if (url == null) askServer() else web.loadUrl(url)
    }

    private fun serverUrl(): String? =
        prefs.getString("server", null) ?: BuildConfig.DEFAULT_SERVER.takeIf { it.isNotEmpty() }

    private fun askServer() {
        val input = EditText(this).apply {
            hint = "https://адрес  или  http://192.168.1.5:5000"
            inputType = InputType.TYPE_TEXT_VARIATION_URI
            setText(serverUrl() ?: "")
        }
        AlertDialog.Builder(this)
            .setTitle("Адрес сервера")
            .setView(input)
            .setCancelable(serverUrl() != null)
            .setPositiveButton("Подключиться") { _, _ ->
                var u = input.text.toString().trim().trimEnd('/')
                if (u.isNotEmpty()) {
                    if (!u.startsWith("http://") && !u.startsWith("https://")) {
                        // адрес по IP или с портом (192.168.1.5:5000, 203.0.113.7:8080) - без шифрования, домен получает https
                        val plain = Regex("^(\\d{1,3}\\.){3}\\d{1,3}(:\\d+)?(/.*)?$|^localhost(:\\d+)?$|^[^/]+:\\d+$").containsMatchIn(u)
                        u = (if (plain) "http://" else "https://") + u
                    }
                    prefs.edit().putString("server", u).apply()
                    web.loadUrl(u)
                } else {
                    Toast.makeText(this, "Введите адрес", Toast.LENGTH_SHORT).show()
                    askServer()
                }
            }
            .show()
    }

    companion object {
        const val OFFLINE_PAGE = """<meta name=viewport content="width=device-width,initial-scale=1">
<body style="font-family:sans-serif;text-align:center;padding:18vh 24px;background:#faf8f4;color:#17171f">
<h2>Нет связи с сервером</h2><p>Проверьте интернет (Wi-Fi или мобильную сеть) и попробуйте снова.</p>
<p><button style="font-size:1.1em;padding:12px 28px;border:0;border-radius:99px;background:#d2382b;color:#fff" onclick="HinApp.retry()">Повторить</button></p>
<p><a href="#" onclick="HinApp.changeServer();return false">Сменить адрес сервера</a></p>"""
    }

    inner class Bridge {
        @JavascriptInterface
        fun retry() {
            runOnUiThread { serverUrl()?.let { web.loadUrl(it) } }
        }

        // сайт сообщает, что адрес сменился (или задан постоянный домен): запоминаем новый и открываем его
        @JavascriptInterface
        fun moved(url: String) {
            if (!Regex("^https://[A-Za-z0-9.-]{4,100}$").matches(url)) return
            prefs.edit().putString("server", url).apply()
            runOnUiThread { web.loadUrl(url) }
        }

        @JavascriptInterface
        fun changeServer() {
            runOnUiThread { askServer() }
        }
    }
}
