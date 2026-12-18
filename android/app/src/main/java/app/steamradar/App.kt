package app.steamradar

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.os.Build
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.util.concurrent.TimeUnit

class App : Application() {
    override fun onCreate() {
        super.onCreate()
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        if (Build.VERSION.SDK_INT >= 26) {
            val channel = NotificationChannel(CHANNEL, getString(R.string.channel_alerts), NotificationManager.IMPORTANCE_HIGH)
            channel.description = getString(R.string.channel_alerts_desc)
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
        // Android runs this about every 15 minutes at best; Python decides whether a check is due
        // from the interval chosen in Settings, so a longer interval simply skips runs.
        val request = PeriodicWorkRequestBuilder<PriceCheckWorker>(15, TimeUnit.MINUTES)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        WorkManager.getInstance(this).enqueueUniquePeriodicWork("price-check", ExistingPeriodicWorkPolicy.KEEP, request)
    }

    companion object { const val CHANNEL = "alerts" }
}
