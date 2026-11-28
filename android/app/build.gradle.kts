plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "ru.hinworld.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "ru.hinworld.app"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "1.0"
        val serverUrl = (project.findProperty("serverUrl") as String?) ?: ""
        buildConfigField("String", "DEFAULT_SERVER", "\"$serverUrl\"")
        // Адрес по IP работает без домена и без HTTPS (http://IP:порт). Чтобы запретить http, соберите с -PallowHttp=false
        manifestPlaceholders["cleartext"] = (project.findProperty("allowHttp") as String?) ?: "true"
    }
    buildFeatures { buildConfig = true }
    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
}
