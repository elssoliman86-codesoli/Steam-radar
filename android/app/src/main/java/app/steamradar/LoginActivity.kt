package app.steamradar

import android.annotation.SuppressLint
import android.net.Uri
import android.os.Bundle
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.webkit.CookieManager
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.chaquo.python.Python
import org.json.JSONObject
import org.json.JSONTokener
import java.io.File
import kotlin.concurrent.thread

/**
 * Shows the store's own login page. The password is typed into that page and never reaches Steam Radar.
 * Steam: once the page is signed in, its session cookies are handed to the engine.
 * Epic: the login page is sent to Epic's "authorization code" address (the flow open-source launchers use), and the
 * one-time code it shows is exchanged for tokens by the engine.
 */
class LoginActivity : AppCompatActivity() {
    private lateinit var store: String
    private lateinit var web: WebView
    private lateinit var status: TextView
    @Volatile private var connecting = false

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = intent.getStringExtra("store") ?: return finish()
        val name = if (store == "steam") "Steam" else "Epic Games"
        status = TextView(this).apply {
            text = "Sign in to $name with your email and password (Google sign-in does not work inside apps). Steam Radar never sees your password."
            setTextColor(0xFFB8C2D9.toInt()); textSize = 13f; setPadding(32, 20, 32, 20)
        }
        val done = Button(this).apply { text = "I've signed in"; setOnClickListener { check(true) } }
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL; setBackgroundColor(0xFF111827.toInt())
            addView(status, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f)); addView(done, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
        }
        web = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            webViewClient = object : WebViewClient() {
                override fun onPageFinished(v: WebView, url: String) { CookieManager.getInstance().flush(); check(false, url) }
            }
        }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(0xFF090D18.toInt())
            addView(bar, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)); addView(web, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        }
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(b.left, b.top, b.right, b.bottom); insets
        }
        setContentView(root)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { if (web.canGoBack()) web.goBack() else finish() }
        })
        web.loadUrl(if (store == "steam") "https://store.steampowered.com/login/" else EPIC_LOGIN)
    }

    private fun cookies(): String = CookieManager.getInstance().getCookie(Accounts.COOKIE_URLS.getValue(store)) ?: ""

    /** Looks at the current page. [manual] is the person pressing "I've signed in", which also reports what is missing. */
    private fun check(manual: Boolean, url: String = web.url ?: "") {
        if (connecting) return
        if (store == "steam") {
            if (cookies().contains("steamLoginSecure")) connect(null)
            else if (manual) say("Steam has not signed you in yet. Finish signing in on the page, then try again.")
        } else if (url.contains("/id/api/redirect")) {
            // Epic's page shows {"authorizationCode": "..."} once the person is signed in
            web.evaluateJavascript("document.body ? document.body.innerText : ''") { raw ->
                val code = try {
                    JSONObject(JSONTokener(raw).nextValue() as String).optString("authorizationCode")
                } catch (e: Exception) { "" }
                if (code.isNotBlank()) connect(code)
                else say("Epic did not return a sign-in code. Sign in on the page and press the button again.")
            }
        } else if (manual) {
            say("Checking your Epic sign-in…")
            web.loadUrl(EPIC_REDIRECT_LOGIN)   // already signed in: this shows the code straight away
        }
    }

    private fun say(text: String) = runOnUiThread { status.text = text }

    private fun connect(code: String?) {
        if (connecting) return
        connecting = true
        say("Signing in…")
        val c = cookies()
        thread {
            var ok = false
            var error = ""
            try {
                val res = Python.getInstance().getModule("steam_radar.localserver")
                    .callAttr("connect_account", File(filesDir, "data").absolutePath, store, c, code).toString()
                val j = JSONObject(res)
                ok = j.optBoolean("ok"); error = j.optString("error")
            } catch (e: Exception) { error = "The app could not finish signing in (${e.javaClass.simpleName})." }
            runOnUiThread {
                if (ok) {
                    Toast.makeText(this, "Signed in. Reading your library…", Toast.LENGTH_LONG).show(); finish()
                } else {
                    connecting = false
                    say(error.ifBlank { "Sign-in was not accepted." } + " Try again, or sign in once more on the page.")
                }
            }
        }
    }

    companion object {
        private const val EPIC_REDIRECT = "https://www.epicgames.com/id/api/redirect?clientId=34a02cf8f4414e29b15921876da36f9a&responseType=code"
        private val EPIC_LOGIN = "https://www.epicgames.com/id/login?lang=en-US&redirectUrl=" + Uri.encode(EPIC_REDIRECT)
        private val EPIC_REDIRECT_LOGIN = EPIC_LOGIN
    }
}
