// Lógica de Glee MD sin Android (temas, Markdown → HTML, posiciones).
// Es el equivalente de los módulos sin GTK de la versión de escritorio y se
// prueba con JUnit en cualquier JVM: ./gradlew :core:test
plugins {
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    api(libs.kotlinx.serialization.json)
    implementation(libs.commonmark)
    implementation(libs.commonmark.tables)
    implementation(libs.commonmark.strikethrough)
    implementation(libs.commonmark.autolink)
    implementation(libs.commonmark.heading.anchor)
    implementation(libs.commonmark.task.list)
    implementation(libs.commonmark.footnotes)
    testImplementation(kotlin("test"))
    testImplementation(libs.junit)
}
