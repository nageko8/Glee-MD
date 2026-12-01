/*
 * Persistencia de la app: ajustes, recientes, carpetas, posiciones, paletas y
 * el borrador de cambios sin guardar.
 *
 * Equivalente de settings.py, recent.py, positions.py y palettes.py de
 * escritorio. Todo son archivos JSON en la carpeta privada de la app
 * (Context.filesDir):
 *
 *   settings.json   AppSettings (tema, último archivo, recientes, carpetas...)
 *   positions.json  PositionBook de :core (seguir donde lo dejé)
 *   draft.json      Draft: cambios sin guardar, por si Android cierra la app
 *   palettes/<id>.json «Mis paletas», un archivo por paleta, mismo formato que en
 *                   escritorio (se pueden importar y exportar entre los dos)
 *
 * Si un archivo falta o está corrupto se usan valores por defecto, sin error.
 * Las escrituras son atómicas (archivo temporal + rename).
 */
package io.github.nageko8.gleemd.data

import android.content.Context
import io.github.nageko8.gleemd.core.CUSTOM_PREFIX
import io.github.nageko8.gleemd.core.PositionBook
import io.github.nageko8.gleemd.core.Theme
import io.github.nageko8.gleemd.core.themeFromJson
import io.github.nageko8.gleemd.core.themeToJson
import io.github.nageko8.gleemd.core.toCustom
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import java.io.File
import java.text.Normalizer

/** Número de recientes que se guardan (en el panel se ven MAX_SIDEBAR_RECENTS). */
const val MAX_RECENTS = 20
const val MAX_SIDEBAR_RECENTS = 4
const val MAX_FOLDERS = 10

/** Un documento o carpeta recordado: su URI (content://...) y su nombre visible. */
@Serializable
data class Entry(val uri: String, val name: String)

/**
 * Cambios sin guardar del documento abierto. Se escribe en onPause, para no
 * perderlos si Android cierra la app en segundo plano, y se recupera al volver.
 */
@Serializable
data class Draft(
    /** URI del documento, o "" si es nuevo y aún no tiene archivo. */
    val uri: String = "",
    val name: String = "Sin título",
    /** Texto con los cambios. */
    val text: String = "",
    /** Texto tal como está guardado en el archivo (para saber si hay cambios). */
    val savedText: String = "",
    val cursor: Int = 0,
    val editing: Boolean = true,
)

@Serializable
data class AppSettings(
    /** Último tema aplicado (themeToJson). Vacío la primera vez: un tema pastel al azar. */
    val theme: JsonObject? = null,
    /** Colores del sistema (Material You) en lugar del tema Glee. */
    val dynamicColor: Boolean = false,
    /** Documento abierto al salir; se reabre al arrancar. Vacío si se salió en la bienvenida. */
    val lastFile: String = "",
    /** Último documento leído, para «Continuar con…». */
    val lastReadFile: String = "",
    val recents: List<Entry> = emptyList(),
    val folders: List<Entry> = emptyList(),
    /** Carpetas raíz plegadas en el panel. */
    val collapsedFolders: List<String> = emptyList(),
    val recentsExpanded: Boolean = true,
    /** Pestaña del panel: "files" (recientes y carpetas) o "toc" (índice). */
    val sidebarTab: String = "files",
)

class Store(context: Context) {
    private val dir: File = context.filesDir
    private val settingsFile = File(dir, "settings.json")
    private val positionsFile = File(dir, "positions.json")
    private val draftFile = File(dir, "draft.json")
    private val palettesDir = File(dir, "palettes")

    private val json = Json {
        ignoreUnknownKeys = true
        prettyPrint = true
    }

    fun loadSettings(): AppSettings =
        runCatching { json.decodeFromString(AppSettings.serializer(), settingsFile.readText()) }
            .getOrDefault(AppSettings())

    fun saveSettings(settings: AppSettings) = writeAtomic(settingsFile, json.encodeToString(AppSettings.serializer(), settings))

    fun loadDraft(): Draft? =
        runCatching { json.decodeFromString(Draft.serializer(), draftFile.readText()) }.getOrNull()

    fun saveDraft(draft: Draft) = writeAtomic(draftFile, json.encodeToString(Draft.serializer(), draft))

    fun clearDraft() {
        draftFile.delete()
    }

    fun loadPositions(): PositionBook = PositionBook.fromJson(runCatching { positionsFile.readText() }.getOrNull())

    fun savePositions(book: PositionBook) = savePositionsJson(book.toJson())

    fun savePositionsJson(json: String) = writeAtomic(positionsFile, json)

    // ------------------------------------------------------------ Mis paletas

    /** Paletas del usuario, ordenadas por nombre. Las que no valen se ignoran. */
    fun loadPalettes(): List<Theme> =
        (palettesDir.listFiles { f -> f.extension == "json" } ?: emptyArray())
            .mapNotNull { file -> parsePalette(runCatching { file.readText() }.getOrNull(), file.nameWithoutExtension) }
            .sortedBy { it.name.lowercase() }

    /** Lee una paleta JSON (de un archivo propio o importado). */
    fun parsePalette(text: String?, fileStem: String): Theme? {
        if (text == null) return null
        val element = runCatching { json.parseToJsonElement(text) }.getOrNull() ?: return null
        val theme = themeFromJson(element) ?: return null
        return toCustom(theme).copy(id = CUSTOM_PREFIX + fileStem)
    }

    /**
     * Guarda `theme` como paleta propia. Si ya era una paleta guardada,
     * sobrescribe su archivo; si no, crea uno nuevo con un nombre libre.
     */
    fun savePalette(theme: Theme, name: String): Theme {
        palettesDir.mkdirs()
        val custom = toCustom(theme, name)
        val stem = theme.id.removePrefix(CUSTOM_PREFIX).takeIf { theme.isCustom && it.isNotEmpty() && File(palettesDir, "$it.json").exists() }
            ?: freeStem(slug(name))
        val saved = custom.copy(id = CUSTOM_PREFIX + stem)
        writeAtomic(File(palettesDir, "$stem.json"), json.encodeToString(JsonObject.serializer(), themeToJson(saved)))
        return saved
    }

    fun deletePalette(theme: Theme) {
        File(palettesDir, theme.id.removePrefix(CUSTOM_PREFIX) + ".json").delete()
    }

    /** JSON de cualquier tema como paleta (para exportar). */
    fun paletteJson(theme: Theme): String = json.encodeToString(JsonObject.serializer(), themeToJson(toCustom(theme)))

    private fun freeStem(base: String): String {
        var stem = base
        var n = 2
        while (File(palettesDir, "$stem.json").exists()) stem = "$base-${n++}"
        return stem
    }

    private fun slug(name: String): String {
        val ascii = Normalizer.normalize(name, Normalizer.Form.NFD).replace(Regex("\\p{M}"), "")
        return ascii.lowercase().replace(Regex("[^a-z0-9]+"), "-").trim('-').ifEmpty { "paleta" }
    }

    private fun writeAtomic(file: File, text: String) {
        runCatching {
            file.parentFile?.mkdirs()
            val tmp = File(file.path + ".tmp")
            tmp.writeText(text)
            if (!tmp.renameTo(file)) {
                file.writeText(text)
                tmp.delete()
            }
        }
    }
}

/** Pone `entry` la primera (sin duplicados) y recorta a `max`. */
fun List<Entry>.pushFront(entry: Entry, max: Int): List<Entry> =
    (listOf(entry) + filter { it.uri != entry.uri }).take(max)
