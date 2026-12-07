# Reglas de R8 para la versión release de Glee MD.

# El JavaScript del documento llama a los métodos del puente GleeBridge
# (ReaderView.kt) por su nombre: no se pueden renombrar ni quitar.
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}

# Clases @Serializable de kotlinx-serialization (sus serializadores generados).
# La librería trae sus propias reglas; esto cubre las clases de la app.
-keepattributes *Annotation*, InnerClasses
-keepclassmembers @kotlinx.serialization.Serializable class io.github.nageko8.gleemd.** {
    *** Companion;
    kotlinx.serialization.KSerializer serializer(...);
}
-keep,includedescriptorclasses class io.github.nageko8.gleemd.**$$serializer { *; }

# commonmark-java usa ServiceLoader en algunas extensiones; se conservan.
-keep class org.commonmark.** { *; }
-dontwarn org.commonmark.**
