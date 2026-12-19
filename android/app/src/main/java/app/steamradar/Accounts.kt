package app.steamradar

import android.webkit.CookieManager

/** Where each store keeps its signed-in session, and how to remove it again. */
object Accounts {
    val COOKIE_URLS = mapOf("steam" to "https://store.steampowered.com", "epic" to "https://www.epicgames.com")
    private val CLEAR_URLS = mapOf(
        "steam" to listOf("https://store.steampowered.com", "https://steamcommunity.com", "https://help.steampowered.com", "https://login.steampowered.com"),
        "epic" to listOf("https://www.epicgames.com", "https://store.epicgames.com", "https://epicgames.com"))

    /** Delete the store's cookies one by one. removeAllCookies() would also drop the app's own session cookie. */
    fun clearSession(store: String) {
        val cm = CookieManager.getInstance()
        for (url in CLEAR_URLS[store] ?: return) {
            val host = url.removePrefix("https://")
            val names = (cm.getCookie(url) ?: "").split(";").map { it.trim().substringBefore("=") }.filter { it.isNotEmpty() }
            for (n in names) {
                cm.setCookie(url, "$n=; Max-Age=0; Path=/")
                cm.setCookie(url, "$n=; Max-Age=0; Path=/; Domain=$host")
                cm.setCookie(url, "$n=; Max-Age=0; Path=/; Domain=.${host.substringAfter("www.").substringAfter("store.")}")
            }
        }
        cm.flush()
    }
}
