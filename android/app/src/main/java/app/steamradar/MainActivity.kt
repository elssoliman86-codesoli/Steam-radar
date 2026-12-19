package app.steamradar

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.res.AssetManager
import android.os.Build
import android.os.Bundle
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import com.chaquo.python.Python
import java.io.File
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {
    private lateinit var web: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this).apply {
            setBackgroundColor(0xFF090D18.toInt())
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            addJavascriptInterface(Bridge(), "SteamRadarAndroid")
            webViewClient = object : WebViewClient() {
                // Anything that isn't our own on-device server (Steam, SteamDB) opens outside the app.
                override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                    if (r.url.host == "127.0.0.1") return false
                    startActivity(Intent(Intent.ACTION_VIEW, r.url)); return true
                }
            }
        }
        setContentView(web)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { if (web.canGoBack()) web.goBack() else finish() }
        })

        thread {
            val url = try {
                val webDir = File(filesDir, "web")
                syncAssets(webDir)
                Python.getInstance().getModule("steam_radar.localserver")
                    .callAttr("start", File(filesDir, "data").absolutePath, webDir.absolutePath, true).toString()
            } catch (e: Exception) { null }
            runOnUiThread {
                if (url != null) web.loadUrl(url)
                else setContentView(TextView(this).apply { text = "Steam Radar couldn't start its local service."; setPadding(48, 96, 48, 48) })
            }
        }
        // Run a due check right away instead of waiting for the next periodic slot.
        WorkManager.getInstance(this).enqueue(OneTimeWorkRequestBuilder<PriceCheckWorker>().build())
    }

    // The signed-in sessions live in the WebView's cookie jar; hand them to the engine again now and then so they stay fresh.
    override fun onResume() {
        super.onResume()
        thread {
            try {
                val py = Python.getInstance().getModule("steam_radar.localserver")
                val dataDir = File(filesDir, "data").absolutePath
                for ((store, url) in Accounts.COOKIE_URLS) {
                    val c = CookieManager.getInstance().getCookie(url)
                    if (!c.isNullOrBlank()) py.callAttr("refresh_session", dataDir, store, c)
                }
            } catch (e: Exception) { /* the engine may still be starting; the next resume retries */ }
        }
    }

    /** Copy the packaged web UI out of the APK so the Python server can serve it from disk. */
    private fun syncAssets(target: File) {
        val stamp = File(filesDir, "web.version")
        val version = packageManager.getPackageInfo(packageName, 0).let { "${it.versionName}-${it.lastUpdateTime}" }
        if (target.exists() && stamp.exists() && stamp.readText() == version) return
        target.deleteRecursively()
        copy(assets, "web", target)
        stamp.writeText(version)
    }

    private fun copy(am: AssetManager, path: String, dest: File) {
        val children = am.list(path) ?: emptyArray()
        if (children.isEmpty()) {
            dest.parentFile?.mkdirs()
            am.open(path).use { i -> dest.outputStream().use { o -> i.copyTo(o) } }
        } else {
            dest.mkdirs()
            for (c in children) copy(am, "$path/$c", File(dest, c))
        }
    }

    inner class Bridge {
        @JavascriptInterface
        fun signIn(store: String) = runOnUiThread {
            if (store in Accounts.COOKIE_URLS.keys) startActivity(Intent(this@MainActivity, LoginActivity::class.java).putExtra("store", store))
        }

        @JavascriptInterface
        fun claimEpic() = runOnUiThread { startActivity(Intent(this@MainActivity, ClaimActivity::class.java)) }

        @JavascriptInterface
        fun claimEpicOne(claimId: Int) = runOnUiThread {
            startActivity(Intent(this@MainActivity, ClaimActivity::class.java).putExtra("only", claimId))
        }

        @JavascriptInterface
        fun signOut(store: String) = runOnUiThread { Accounts.clearSession(store) }

        @JavascriptInterface
        fun requestNotifications() = runOnUiThread {
            if (Build.VERSION.SDK_INT >= 33) requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
            else if (!PriceCheckWorker.canNotify(this@MainActivity)) {
                startActivity(Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, packageName))
            }
        }
    }
}
