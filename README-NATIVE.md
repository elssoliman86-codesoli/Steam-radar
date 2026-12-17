# Steam Radar Native Android
Native Kotlin + Jetpack Compose app. It calls Steam Store endpoints directly from Android; no backend, Node server, PWA, Capacitor, or API URL configuration is needed.
Build with Android Studio or GitHub Actions -> Build Native Android APK.
Includes Steam search, top sellers, regional store selection (including EGP and UAH), local watchlist and periodic WorkManager price alerts.
Steam storefront endpoints are unofficial and may be rate-limited or changed. WorkManager runs periodic checks no more often than every 15 minutes and Android may defer them for battery optimization.
