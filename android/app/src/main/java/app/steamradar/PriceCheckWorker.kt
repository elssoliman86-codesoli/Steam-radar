package app.steamradar

import android.Manifest
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.chaquo.python.Python
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray

class PriceCheckWorker(private val ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        try {
            val dataDir = ctx.filesDir.resolve("data").absolutePath
            val server = Python.getInstance().getModule("steam_radar.localserver")
            server.callAttr("background_check", dataDir)
            // Leave alerts queued until notifications are allowed, so none are lost.
            if (canNotify(ctx)) {
                val alerts = JSONArray(server.callAttr("take_notifications", dataDir).toString())
                for (i in 0 until alerts.length()) show(alerts.getJSONObject(i))
            }
            Result.success()
        } catch (e: Exception) {
            if (runAttemptCount < 3) Result.retry() else Result.failure()
        }
    }

    private fun show(a: org.json.JSONObject) {
        val url = a.optString("url")
        val target = if (url.isBlank()) Intent(ctx, MainActivity::class.java) else Intent(Intent.ACTION_VIEW, Uri.parse(url))
        val open = PendingIntent.getActivity(
            ctx, a.getInt("id"), target, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val body = a.getString("body")
        val n = NotificationCompat.Builder(ctx, App.CHANNEL)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle(a.getString("title"))
            .setContentText(body.lineSequence().take(2).joinToString(" · "))
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setContentIntent(open).setAutoCancel(true).setPriority(NotificationCompat.PRIORITY_HIGH)
            .build()
        @Suppress("MissingPermission")
        NotificationManagerCompat.from(ctx).notify(a.getInt("id"), n)
    }

    companion object {
        fun canNotify(c: Context): Boolean =
            NotificationManagerCompat.from(c).areNotificationsEnabled() &&
                (Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(c, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED)
    }
}
