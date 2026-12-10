plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

if (file("google-services.json").exists()) {
    apply(plugin = "com.google.gms.google-services")
}

android {
    val demoPatientHost = providers.gradleProperty("patientApiHost").orElse("127.0.0.1").get()
    namespace = "pk.pulsepak.mobile"
    compileSdk {
        version = release(36) { minorApiLevel = 1 }
    }

    defaultConfig {
        applicationId = "pk.pulsepak.mobile"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
    }

    buildFeatures { compose = true; buildConfig = true }
    buildTypes {
        getByName("debug") {
            val demoPatientPort = if (demoPatientHost == "127.0.0.1") 8001 else 8015
            buildConfigField("String", "PATIENT_API_BASE_URL", "\"http://$demoPatientHost:$demoPatientPort\"")
        }
        getByName("release") {
            buildConfigField("String", "PATIENT_API_BASE_URL", "\"\"")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation(platform("com.google.firebase:firebase-bom:34.9.0"))
    implementation("com.google.firebase:firebase-auth")
    implementation(platform("androidx.compose:compose-bom:2025.08.00"))
    implementation("androidx.activity:activity-compose:1.12.0")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui-tooling-preview")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
