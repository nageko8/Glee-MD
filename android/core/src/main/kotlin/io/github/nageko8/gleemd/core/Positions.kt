/*
 * Seguir donde lo dejé: posición de lectura y del cursor de cada documento.
 *
 * Equivalente de gleemd/positions.py. La clave es la URI del documento (en
 * Android no hay rutas: los archivos llegan como content://...). Se guarda
 * como JSON:
 *
 *     {"content://...": {"scroll": 0.42, "cursor": 1234, "t": 1764400000000}}
 *
 *  * scroll: fracción 0-1 del recorrido de la vista de lectura (en escritorio
 *    son píxeles; aquí una fracción sobrevive a girar la pantalla).
 *  * cursor: posición del cursor del editor, en caracteres.
 *  * t: cuándo se guardó (milisegundos). Se conservan las MAX_POSITIONS más
 *    recientes.
 *
 * Sin dependencias de Android: la app solo lee y escribe el texto JSON.
 */
package io.github.nageko8.gleemd.core

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

const val MAX_POSITIONS = 200

@Serializable
data class Position(val scroll: Double = 0.0, val cursor: Int = 0, val t: Long = 0)

class PositionBook(
    private val maxItems: Int = MAX_POSITIONS,
    private val clock: () -> Long = System::currentTimeMillis,
) {
    private val items = LinkedHashMap<String, Position>()

    val size: Int get() = items.size
    val keys: Set<String> get() = items.keys

    operator fun get(key: String): Position? = items[key]

    /** Recuerda la posición de `key`; lo que sea `null` se deja como estaba. */
    fun set(key: String, scroll: Double? = null, cursor: Int? = null) {
        val old = items[key] ?: Position()
        items[key] = Position(
            scroll = (scroll ?: old.scroll).coerceIn(0.0, 1.0),
            cursor = maxOf(0, cursor ?: old.cursor),
            t = clock(),
        )
        trim()
    }

    fun forget(key: String) {
        items.remove(key)
    }

    /** Cambia la clave de una posición (al «Guardar como…»). */
    fun rename(from: String, to: String) {
        items.remove(from)?.let { items[to] = it.copy(t = clock()) }
    }

    fun toJson(): String = json.encodeToString(items as Map<String, Position>)

    private fun trim() {
        if (items.size <= maxItems) return
        val keep = items.entries.sortedByDescending { it.value.t }.take(maxItems).map { it.key }.toSet()
        items.keys.retainAll(keep)
    }

    companion object {
        private val json = Json { ignoreUnknownKeys = true }

        /** Lee el JSON guardado. Si está mal, devuelve un libro vacío (nunca lanza). */
        fun fromJson(text: String?, maxItems: Int = MAX_POSITIONS, clock: () -> Long = System::currentTimeMillis): PositionBook {
            val book = PositionBook(maxItems, clock)
            if (text.isNullOrBlank()) return book
            val element = runCatching { json.parseToJsonElement(text) }.getOrNull() as? kotlinx.serialization.json.JsonObject
                ?: return book
            for ((key, value) in element) {
                val p = runCatching { json.decodeFromJsonElement(Position.serializer(), value) }.getOrNull() ?: continue
                book.items[key] = p.copy(scroll = p.scroll.coerceIn(0.0, 1.0), cursor = maxOf(0, p.cursor))
            }
            book.trim()
            return book
        }
    }
}
