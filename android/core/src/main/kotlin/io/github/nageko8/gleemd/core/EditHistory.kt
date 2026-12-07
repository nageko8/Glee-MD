/*
 * Historial de deshacer y rehacer del editor de la app.
 *
 * En escritorio lo da GtkSourceView; en Compose hay que llevarlo a mano. Se
 * guarda una instantánea (texto + selección) antes de cada cambio, pero los
 * cambios seguidos se agrupan: solo se abre un paso nuevo si han pasado más
 * de GROUP_MS desde el último o si se empieza una palabra nueva. Así
 * «deshacer» quita palabras, no letras sueltas.
 *
 * Cada paso guarda el texto entero, así que además de un máximo de pasos hay
 * un máximo de caracteres en total (maxChars): con un documento grande, 200
 * copias ocuparían cientos de MB. Se descartan los pasos más antiguos.
 */
package io.github.nageko8.gleemd.core

data class Snapshot(val text: String, val selStart: Int, val selEnd: Int)

class EditHistory(
    private val maxSteps: Int = 200,
    private val clock: () -> Long = System::currentTimeMillis,
    private val maxChars: Long = 8_000_000,
) {
    private val undoStack = ArrayDeque<Snapshot>()
    private val redoStack = ArrayDeque<Snapshot>()
    private var lastRecord = 0L

    val canUndo: Boolean get() = undoStack.isNotEmpty()
    val canRedo: Boolean get() = redoStack.isNotEmpty()

    /** Llamar antes de aplicar un cambio de texto, con el estado anterior y el nuevo texto. */
    fun record(before: Snapshot, newText: String) {
        val now = clock()
        val wordBoundary = newText.length > before.text.length &&
            newText.getOrNull(before.selStart)?.isWhitespace() == true
        if (undoStack.isEmpty() || now - lastRecord > GROUP_MS || wordBoundary) {
            undoStack.addLast(before)
            if (undoStack.size > maxSteps) undoStack.removeFirst()
        }
        lastRecord = now
        redoStack.clear()
        trim()
    }

    /** Quita los pasos más antiguos mientras se pase de [maxChars] (deja siempre uno). */
    private fun trim() {
        var total = undoStack.sumOf { it.text.length.toLong() } + redoStack.sumOf { it.text.length.toLong() }
        while (total > maxChars && undoStack.size > 1) {
            total -= undoStack.removeFirst().text.length
        }
    }

    /** Estado al que volver al deshacer desde `current`, o `null` si no hay. */
    fun undo(current: Snapshot): Snapshot? {
        val previous = undoStack.removeLastOrNull() ?: return null
        redoStack.addLast(current)
        lastRecord = 0
        return previous
    }

    fun redo(current: Snapshot): Snapshot? {
        val next = redoStack.removeLastOrNull() ?: return null
        undoStack.addLast(current)
        lastRecord = 0
        trim()
        return next
    }

    fun clear() {
        undoStack.clear()
        redoStack.clear()
        lastRecord = 0
    }

    companion object {
        const val GROUP_MS = 800L
    }
}
