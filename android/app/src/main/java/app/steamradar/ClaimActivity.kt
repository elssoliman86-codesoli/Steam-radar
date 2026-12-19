package app.steamradar

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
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
import androidx.webkit.WebMessageCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.chaquo.python.Python
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/**
 * Claims this week's free Epic games by walking through Epic's own store page in a visible WebView, signed in with the
 * session from Settings. A script injected into Epic's pages presses the buttons a person would press. It only goes
 * ahead when the page offers the game as "Get" and the order total is 0. A captcha is left for the person to solve.
 */
class ClaimActivity : AppCompatActivity() {
    private class Job(val id: Int, val title: String, val url: String)

    private lateinit var web: WebView
    private lateinit var status: TextView
    private val ui = Handler(Looper.getMainLooper())
    private val jobs = mutableListOf<Job>()
    private var index = -1
    private var claimed = 0
    private var jobOpen = false
    private val timeout = Runnable { finishJob("failed", "Timed out. Epic may need you to finish this step yourself.") }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        status = TextView(this).apply {
            text = "Getting your free games ready…"; textSize = 14f
            setTextColor(0xFFE8EDF7.toInt()); setBackgroundColor(0xFF111827.toInt()); setPadding(32, 24, 32, 24)
        }
        val cancel = Button(this).apply { text = "Stop"; setOnClickListener { finish() } }
        web = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            CookieManager.getInstance().setAcceptThirdPartyCookies(this, true)   // the captcha is served by a third party
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                    val h = r.url.host ?: return true
                    return !(r.url.scheme == "https" && (h.endsWith("epicgames.com") || h.endsWith("hcaptcha.com")))
                }
                override fun onPageStarted(v: WebView, url: String, icon: Bitmap?) {
                    if (url.contains("/id/login")) { // signed out: nothing can be claimed until the person signs in again
                        Toast.makeText(this@ClaimActivity, "Epic sign-in expired. Sign in again in Settings.", Toast.LENGTH_LONG).show()
                        finish()
                    }
                }
            }
        }
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL
            setBackgroundColor(0xFF111827.toInt())
            addView(status, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f)); addView(cancel, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
        }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(0xFF090D18.toInt())
            addView(row, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)); addView(web, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        }
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(b.left, b.top, b.right, b.bottom); insets
        }
        setContentView(root)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) { override fun handleOnBackPressed() { finish() } })

        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT) || !WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            Toast.makeText(this, "Update Android System WebView from Google Play to claim automatically.", Toast.LENGTH_LONG).show()
            return finish()
        }
        val origins = setOf("https://store.epicgames.com", "https://www.epicgames.com")
        WebViewCompat.addWebMessageListener(web, "SRClaim", origins) { _, message: WebMessageCompat, _, _, _ -> onReport(message.data ?: "") }
        WebViewCompat.addDocumentStartJavaScript(web, SCRIPT, origins)

        thread {
            val list = try {
                JSONArray(Python.getInstance().getModule("steam_radar.localserver")
                    .callAttr("pending_epic_claims", File(filesDir, "data").absolutePath).toString())
            } catch (e: Exception) { JSONArray() }
            runOnUiThread {
                val only = intent.getIntExtra("only", -1)
                for (i in 0 until list.length()) list.getJSONObject(i).let {
                    if (only == -1 || it.getInt("id") == only) jobs += Job(it.getInt("id"), it.getString("title"), it.optString("url"))
                }
                next()
            }
        }
    }

    override fun onDestroy() { ui.removeCallbacksAndMessages(null); super.onDestroy() }

    private fun next() {
        index++
        if (index >= jobs.size) {
            status.text = if (jobs.isEmpty()) "Nothing to claim right now." else "Done. Claimed $claimed of ${jobs.size}."
            ui.postDelayed({ finish() }, 2500); return
        }
        val j = jobs[index]
        if (!j.url.contains("/p/")) { // a search link rather than the game's own page: nothing the script can safely do
            jobOpen = true; finishJob("failed", "No direct store page for this game"); return
        }
        jobOpen = true
        status.text = "Claiming ${index + 1} of ${jobs.size}: ${j.title}"
        web.loadUrl(j.url)
        ui.postDelayed(timeout, 150_000)
    }

    private fun onReport(raw: String) = runOnUiThread {
        if (!jobOpen) return@runOnUiThread
        val m = try { JSONObject(raw) } catch (e: Exception) { return@runOnUiThread }
        val msg = m.optString("msg")
        when (val s = m.optString("status")) {
            "progress" -> {   // for example a captcha: give the person more time
                status.text = "${jobs[index].title}: $msg"
                ui.removeCallbacks(timeout); ui.postDelayed(timeout, 240_000)
            }
            "claimed", "owned", "failed" -> finishJob(s, msg)
        }
    }

    private fun finishJob(result: String, message: String) {
        if (!jobOpen) return
        jobOpen = false
        ui.removeCallbacks(timeout)
        val j = jobs[index]
        if (result == "claimed" || result == "owned") claimed++
        thread {
            try {
                Python.getInstance().getModule("steam_radar.localserver")
                    .callAttr("claim_result", File(filesDir, "data").absolutePath, j.id, result, message)
            } catch (e: Exception) { /* the claim stays listed and can be tried again */ }
        }
        status.text = when (result) { "failed" -> "${j.title}: $message"; "owned" -> "${j.title} is already yours"; else -> "${j.title} claimed" }
        ui.postDelayed({ next() }, 2000)
    }

    companion object {
        /** Runs in every frame of Epic's pages. Reports through SRClaim.postMessage({status, msg}). */
        private val SCRIPT = """
(function () {
  if (window.__srClaim) return; window.__srClaim = true;
  var isTop = window.top === window, sawGet = false, last = {};
  function send(s, m) { try { SRClaim.postMessage(JSON.stringify({ status: s, msg: m || '' })); } catch (e) {} }
  function text(el) { return ((el && (el.innerText || el.textContent)) || '').replace(/\s+/g, ' ').trim(); }
  function visible(el) { return !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length)); }
  function press(el, key) { var t = Date.now(); if (last[key] && t - last[key] < 4000) return; last[key] = t; el.click(); }
  function button(re) {
    var bs = document.querySelectorAll('button, [role=button]');
    for (var i = 0; i < bs.length; i++) if (visible(bs[i]) && !bs[i].disabled && re.test(text(bs[i]))) return bs[i];
    return null;
  }
  // every "Total" in the order summary must be zero before Place Order is pressed
  function totalIsZero(body) {
    var re = /\btotal\b\D{0,12}?([0-9][0-9.,]*)/gi, m, n = 0;
    while ((m = re.exec(body)) !== null) { n++; if (!/^[0.,]*$/.test(m[1])) return false; }
    return n > 0;
  }
  function step() {
    if (!document.body) return;
    var body = text(document.body);
    if (/thanks for your order/i.test(body)) { send('claimed'); return; }
    var place = button(/^place order${'$'}/i);
    if (place) {
      if (totalIsZero(body)) press(place, 'place');
      else send('progress', 'Waiting for the order summary to show a total of 0');
      return;
    }
    if (!isTop) return;
    if (document.querySelector('#h_captcha_challenge_checkout_free_prod iframe')) { send('progress', 'Solve the captcha to continue'); return; }
    var cta = document.querySelector('button[data-testid="purchase-cta-button"]');
    if (cta && visible(cta)) {
      var t = text(cta);
      if (/in library|owned/i.test(t)) { send('owned'); return; }
      if (/^get${'$'}/i.test(t)) { sawGet = true; press(cta, 'cta'); }
      else if (!sawGet) { send('failed', 'Not free right now (the page offers: ' + t + ')'); return; }
    }
    var cont = button(/^continue${'$'}/i); if (cont) press(cont, 'continue');
    if (!sawGet) return;
    var yes = button(/^yes, buy now${'$'}/i); if (yes) press(yes, 'yes');
    var agree = document.querySelector('input#agree'); if (agree && !agree.checked) agree.click();
    var accept = button(/^accept${'$'}/i); if (accept) press(accept, 'accept');
  }
  setInterval(step, 1200);
})();
"""
    }
}
