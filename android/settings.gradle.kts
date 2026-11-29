// Glee MD para Android: módulo de lógica pura (:core, Kotlin/JVM, probado
// con JUnit) y la app Compose (:app), que depende de él.
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "GleeMD"

include(":core", ":app")
// La app necesita el SDK de Android. :core también es una compilación
// independiente (core/settings.gradle.kts), para probarla sin SDK:
//   gradle -p core test
