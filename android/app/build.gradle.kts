plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "app.steamradar"
    compileSdk = 35

    defaultConfig {
        applicationId = "app.steamradar"
        minSdk = 24
        targetSdk = 35
        // every CI build gets a higher version, so a new APK always counts as an update
        val build = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionCode = build
        versionName = "1.0.$build"
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
    }

    // One fixed signing key, so every build is signed the same way and a new APK installs over the old one.
    // (Android refuses to update an app that was signed with a different key.) This is a personal app, not a store release.
    signingConfigs {
        getByName("debug") {
            storeFile = file("steamradar-debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            // Signed with the debug key unless you configure your own, so the APK installs directly.
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

chaquopy {
    defaultConfig {
        version = "3.13"
        pip { install("certifi") }
    }
    sourceSets {
        getByName("main") { srcDir("../../backend/core") }   // the same engine the web server uses
    }
}

// Copy the built web UI (frontend/dist) into the APK's assets under web/ before every build
val copyWeb by tasks.registering(Copy::class) {
    val dist = file("../../frontend/dist")
    doFirst { check(dist.resolve("index.html").exists()) { "Build the web UI first: cd frontend && npm ci && npm run build" } }
    from(dist)
    into(file("src/main/assets/web"))
}
tasks.named("preBuild") { dependsOn(copyWeb) }

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.work:work-runtime-ktx:2.10.0")
    implementation("androidx.webkit:webkit:1.12.1")
}
