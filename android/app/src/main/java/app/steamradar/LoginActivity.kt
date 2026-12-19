package app.steamradar

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.net.Uri
import android.os.Bundle
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.chaquo.python.Python
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/**
 * Shows the store's own login page. The password is typed into that page and never reaches Steam Radar;
 * once the page is signed in, only the session cookies (and for Epic a one-time exchange code) are handed to the engine.
 */
class LoginActivity : AppCompatActivity() {
    private lateinit var store: String
    private lateinit var web: WebView
    @Volatile private var connecting = false

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = intent.getStringExtra("store") ?: return finish()
        val name = if (store == "steam") "Steam" else "Epic Games"
        val note = TextView(this).apply {
            text = "Sign in to $name with your email and password. Google sign-in does not work inside apps. Steam Radar never sees your password."
            setTextColor(0xFFB8C2D9.toInt()); setBackgroundColor(0xFF111827.toInt()); textSize = 13f; setPadding(32, 24, 32, 24)
        }
        web = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            addJavascriptInterface(Code(), "SRLogin")
            webViewClient = object : WebViewClient() {
                override fun onPageFinished(v: WebView, url: String) = pageFinished(url)
                override fun onPageStarted(v: WebView, url: String, icon: Bitmap?) = Unit
            }
        }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(0xFF090D18.toInt())
            addView(note, LinearLayout.LayoutParams(MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
            addView(web, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        }
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(b.left, b.top, b.right, b.bottom); insets
        }
        setContentView(root)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { if (web.canGoBack()) web.goBack() else finish() }
        })
        web.loadUrl(
            if (store == "steam") "https://store.steampowered.com/login/"
            else "https://www.epicgames.com/id/login?lang=en-US&noHostRedirect=true&redirectUrl=" + Uri.encode("https://www.epicgames.com/account/personal"))
    }

    private fun cookies(): String = CookieManager.getInstance().getCookie(Accounts.COOKIE_URLS.getValue(store)) ?: ""

    private fun pageFinished(url: String) {
        CookieManager.getInstance().flush()
        if (connecting) return
        if (store == "steam") {
            if (cookies().contains("steamLoginSecure")) connect(null, true)
        } else if (url.startsWith("https://www.epicgames.com/") && !url.contains("/id/")) {
            // Signed in on Epic's own page: ask it for a one-time exchange code from inside the page.
            web.evaluateJavascript("""
                (function () {
                  function done(c) { try { SRLogin.code(c || ''); } catch (e) {} }
                  fetch('/id/api/csrf', { credentials: 'include' }).then(function () {
                    var m = document.cookie.match(/XSRF-TOKEN=([^;]+)/);
                    return fetch('/id/api/exchange/generate', { method: 'POST', credentials: 'include',
                      headers: { 'X-XSRF-TOKEN': m ? decodeURIComponent(m[1]) : '', 'Content-Type': 'application/json' } });
                  }).then(function (r) { return r.ok ? r.json() : {}; }).then(function (j) { done(j.code); }).catch(function () { done(''); });
                })();
            """.trimIndent(), null)
        }
    }

    inner class Code {
        @JavascriptInterface
        fun code(c: String) = runOnUiThread { if (!connecting) connect(c.ifBlank { null }, silent = c.isBlank()) }
    }

    private fun connect(code: String?, silent: Boolean) {
        val c = cookies()
        if (c.isBlank()) return
        connecting = true
        thread {
            var ok = false
            var error = ""
            try {
                val res = Python.getInstance().getModule("steam_radar.localserver")
                    .callAttr("connect_account", File(filesDir, "data").absolutePath, store, c, code).toString()
                val j = JSONObject(res)
                ok = j.optBoolean("ok"); error = j.optString("error")
            } catch (e: Exception) {
                runOnUiThread { connecting = false; if (!silent) Toast.makeText(this, "Could not finish signing in", Toast.LENGTH_LONG).show() }
                return@thread
            }
            runOnUiThread {
                if (ok) {
                    Toast.makeText(this, "Signed in. Reading your library…", Toast.LENGTH_LONG).show(); finish()
                } else {
                    connecting = false
                    if (!silent) Toast.makeText(this, error.ifBlank { "Sign-in was not accepted" }, Toast.LENGTH_LONG).show()
                }
            }
        }
    }
}
