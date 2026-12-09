// App Android de Glee MD (Jetpack Compose + Material 3).
// La versión se lee de gleemd/__init__.py: la misma que la de escritorio.
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

val gleeVersion: String = Regex("__version__\\s*=\\s*\"([^\"]+)\"")
    .find(rootProject.file("../gleemd/__init__.py").readText())?.groupValues?.get(1) ?: "0.0.0"

/** 0.5.1 → 501; 1.2.3 → 10203. */
fun versionCodeOf(version: String): Int =
    version.split(".").map { it.takeWhile(Char::isDigit).toIntOrNull() ?: 0 }
        .let { (it + listOf(0, 0, 0)).take(3) }
        .let { (major, minor, patch) -> major * 10000 + minor * 100 + patch }

android {
    namespace = "io.github.nageko8.gleemd"
    compileSdk = 35

    defaultConfig {
        applicationId = "io.github.nageko8.gleemd"
        minSdk = 26
        targetSdk = 35
        versionCode = versionCodeOf(gleeVersion)
        versionName = gleeVersion
    }

    // Firma de release: solo si están las variables (las pone el workflow de
    // release con los secretos ANDROID_*; ver android/README.md). Sin ellas,
    // assembleRelease genera un APK sin firmar y assembleDebug no cambia.
    val keystore = System.getenv("ANDROID_KEYSTORE_FILE")
    signingConfigs {
        if (keystore != null) {
            create("release") {
                storeFile = file(keystore)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("ANDROID_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            // R8: quita el código y los recursos que no se usan (sobre todo los
            // miles de iconos de material-icons-extended) y optimiza el resto.
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (keystore != null) signingConfig = signingConfigs.getByName("release")
        }
    }

    // mermaid.min.js no se duplica: se usa el de escritorio (gleemd/vendor).
    sourceSets["main"].assets.srcDir(rootProject.file("../gleemd/vendor"))

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
            excludes += "/META-INF/LICENSE*"
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    implementation(project(":core"))
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.documentfile)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.ui.tooling.preview)
    implementation(libs.compose.material3)
    implementation(libs.compose.material.icons)
    implementation(libs.compose.animation)
    debugImplementation(libs.compose.ui.tooling)
    testImplementation(libs.junit)
}
