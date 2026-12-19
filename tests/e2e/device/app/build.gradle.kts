// The e2e suite's device side: a device-owner app whose instrumentation sets up the apps under test.
plugins {
    alias(libs.plugins.android.application)
}

android {
    namespace = "run.otium.e2e"
    compileSdk = 36

    defaultConfig {
        applicationId = "run.otium.e2e"
        minSdk = 33
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
}

kotlin {
    jvmToolchain(21)
}

dependencies {
    androidTestImplementation(libs.androidx.test.runner)
    androidTestImplementation(libs.androidx.test.junit)
    androidTestImplementation(libs.uiautomator)
}
