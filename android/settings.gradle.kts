pluginManagement {
    repositories {
        google()
        mavenCentral()
        // fallback mirror of Maven Central: shared CI runners are sometimes refused by the main one
        maven("https://maven-central.storage-download.googleapis.com/maven2/")
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven("https://maven-central.storage-download.googleapis.com/maven2/")
    }
}
rootProject.name = "SteamRadar"
include(":app")
