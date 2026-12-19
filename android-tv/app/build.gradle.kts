plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "com.tvshuffle.tv"
    compileSdk = 35

    defaultConfig {
        // Change applicationId and the strings in res/values/branding.xml to rebrand.
        applicationId = "com.tvshuffle.tv"
        minSdk = 26
        targetSdk = 35
        versionCode = 14
        versionName = "0.4.0"
    }

    // Two editions from one codebase, installable side by side:
    //  standard = TVShuffle, follows every service's rules (hand-off + "Did you finish?").
    //  auto     = TVShuffle Auto, personal build with Autopilot: watches Android's "now playing" information
    //             to notice when a show ends and opens the next program by itself. Not for app stores.
    flavorDimensions += "edition"
    productFlavors {
        create("standard") {
            dimension = "edition"
            buildConfigField("boolean", "AUTOPILOT", "false")
        }
        create("auto") {
            dimension = "edition"
            applicationIdSuffix = ".auto"
            versionNameSuffix = "-auto"
            buildConfigField("boolean", "AUTOPILOT", "true")
        }
    }

    signingConfigs {
        // Shared DEBUG key so every build (CI or local) can update the app already on the TV.
        // Not a secret and not for store releases; a private release key is needed before any publishing.
        getByName("debug") {
            storeFile = file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }

    buildTypes {
        debug {
            signingConfig = signingConfigs.getByName("debug")
        }
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

dependencies {
    val bom = platform(libs.compose.bom)
    implementation(bom)
    implementation(libs.compose.ui)
    implementation(libs.compose.foundation)
    implementation(libs.compose.ui.tooling.preview)
    debugImplementation(libs.compose.ui.tooling)
    implementation(libs.tv.material)
    implementation(libs.activity.compose)
    implementation(libs.lifecycle.viewmodel.compose)
    implementation(libs.lifecycle.runtime.compose)
    implementation(libs.datastore.preferences)
    implementation(libs.coroutines.android)
    implementation(libs.serialization.json)
    implementation(libs.okhttp)
    implementation(libs.coil.compose)

    testImplementation(libs.junit)
    testImplementation(libs.okhttp.mockwebserver)
    testImplementation(libs.coroutines.test)
}
