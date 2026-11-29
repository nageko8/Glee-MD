// Solo se usa al compilar :core por separado (gradle -p core test), sin el
// SDK de Android. Dentro del proyecto completo, Gradle ignora este archivo.
pluginManagement {
    repositories {
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositories {
        mavenCentral()
        gradlePluginPortal() // Réplica de Maven Central, por si esta falla.
    }
    versionCatalogs {
        create("libs") {
            from(files("../gradle/libs.versions.toml"))
        }
    }
}

rootProject.name = "core"
