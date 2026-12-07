/*
 * Estado y lógica de la app: el equivalente de GleeApp (app.py) + MainWindow
 * (window.py) de escritorio, sin interfaz.
 *
 * La interfaz (paquete ui) solo lee este estado y llama a sus funciones. Lo que
 * necesita la Activity (selectores de archivos del sistema, abrir enlaces
 * fuera, avisos) se pide con `events` (UiEvent).
 *
 * Seguir donde lo dejé: cada documento guarda en `positions` (PositionBook de
 * :core) la fracción de lectura y el cursor del editor. Se guarda un segundo
 * después de desplazarse, al cambiar de documento, al cerrarlo y en onPause;
 * se restaura en openUri().
 */
package io.github.nageko8.gleemd

import android.app.Application
import android.net.Uri
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.nageko8.gleemd.core.EditHistory
import io.github.nageko8.gleemd.core.HeadingInfo
import io.github.nageko8.gleemd.core.Snapshot
import io.github.nageko8.gleemd.core.Theme
import io.github.nageko8.gleemd.core.pickPastel
import io.github.nageko8.gleemd.core.themeFromJson
import io.github.nageko8.gleemd.core.themeToJson
import io.github.nageko8.gleemd.data.AppSettings
import io.github.nageko8.gleemd.data.Documents
import io.github.nageko8.gleemd.data.Draft
import io.github.nageko8.gleemd.data.Entry
import io.github.nageko8.gleemd.data.MARKDOWN_EXTENSIONS
import io.github.nageko8.gleemd.data.MAX_FOLDERS
import io.github.nageko8.gleemd.data.MAX_RECENTS
import io.github.nageko8.gleemd.data.Node
import io.github.nageko8.gleemd.data.OpenDoc
import io.github.nageko8.gleemd.data.Store
import io.github.nageko8.gleemd.data.pushFront
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.InputStream
import java.util.concurrent.Executors

/** Peticiones a la Activity. */
sealed interface UiEvent {
    data class SaveAs(val suggestedName: String) : UiEvent
    data class OpenExternal(val uri: Uri) : UiEvent
    data class Message(val text: String) : UiEvent
}

/** Pregunta «¿Guardar los cambios de…?» pendiente, con lo que hay que hacer después. */
data class DiscardPrompt(val name: String, val then: () -> Unit)

/** Milisegundos sin escribir antes de actualizar la vista previa (como DEBOUNCE_MS). */
const val DEBOUNCE_MS = 300L

/** Milisegundos sin desplazarse antes de guardar la posición de lectura. */
const val POSITION_SAVE_DELAY_MS = 1000L

/** Base de las URLs del documento en el WebView (ver ReaderView). */
const val DOC_BASE = "https://gleemd.local/doc/"

class GleeViewModel(app: Application) : AndroidViewModel(app) {
    private val store = Store(app)
    val docs = Documents(app)
    // Un Channel guarda los avisos hasta que la interfaz los recoge (p. ej. al
    // girar la pantalla) y cada uno se entrega una sola vez.
    private val eventChannel = Channel<UiEvent>(Channel.BUFFERED)
    val events = eventChannel.receiveAsFlow()

    /** Escrituras a disco en orden y fuera del hilo principal. */
    private val diskDispatcher = Executors.newSingleThreadExecutor().asCoroutineDispatcher()
    private val diskScope = CoroutineScope(SupervisorJob() + diskDispatcher)

    // ------------------------------------------------------------ globales
    var settings by mutableStateOf(store.loadSettings())
        private set
    var theme: Theme by mutableStateOf(themeFromJson(settings.theme) ?: pickPastel())
        private set
    /** Modo oscuro elegido en la sesión; `null` = el del sistema (no se guarda, como en escritorio). */
    var darkOverride by mutableStateOf<Boolean?>(null)
    /** «Mis paletas». Se leen en segundo plano al arrancar (un archivo por paleta). */
    var palettes by mutableStateOf<List<Theme>>(emptyList())
        private set
    private val positions = store.loadPositions()

    // ----------------------------------------------------------- documento
    /** Documento abierto, o `null` en la bienvenida. */
    var doc by mutableStateOf<OpenDoc?>(null)
        private set
    var text by mutableStateOf(TextFieldValue(""))
        private set
    private var savedText by mutableStateOf("")
    /**
     * Hay cambios sin guardar. derivedStateOf: comparar todo el texto solo
     * cuando cambia, y que la interfaz se recomponga solo cuando cambia el
     * resultado (no con cada tecla).
     */
    val modified: Boolean by derivedStateOf { doc != null && text.text != savedText }
    var editing by mutableStateOf(false)
        private set
    /** Texto que muestra la vista: el del editor con un pequeño retardo. */
    var previewText by mutableStateOf("")
        private set
    /** Cambia cada vez que se abre otro documento (la vista se recarga desde la posición guardada). */
    var docVersion by mutableStateOf(0)
        private set
    /** Posición de lectura actual (fracción 0-1). La vista la incrusta al recargar. */
    var scrollFraction = 0.0
        private set
    private val history = EditHistory()
    var canUndo by mutableStateOf(false)
        private set
    var canRedo by mutableStateOf(false)
        private set

    // ------------------------------------------------------------ interfaz
    var dockVisible by mutableStateOf(true)
    var dockExpanded by mutableStateOf(false)
    var drawerOpen by mutableStateOf(false)
    /** Títulos del documento (índice del panel). Los calcula GleeApp junto al HTML. */
    var headings by mutableStateOf<List<HeadingInfo>>(emptyList())
    /** Id del título de la sección que se está leyendo ("" = ninguno). */
    var currentHeading by mutableStateOf("")
    var searchOpen by mutableStateOf(false)
    var searchQuery by mutableStateOf("")
    var themesOpen by mutableStateOf(false)
    var aboutOpen by mutableStateOf(false)
    /** En pantallas estrechas, en edición: `true` muestra la vista previa en lugar del editor. */
    var narrowPreview by mutableStateOf(false)
    var discardPrompt by mutableStateOf<DiscardPrompt?>(null)
        private set

    // ------------------------------------------------------------- carpetas
    /** Árbol escaneado de cada carpeta del panel, por URI. */
    var trees by mutableStateOf<Map<String, Node>>(emptyMap())
        private set
    /** Subcarpetas desplegadas en esta sesión («uriRaíz|ruta»). */
    var expandedDirs by mutableStateOf<Set<String>>(emptySet())
        private set
    var scanning by mutableStateOf(false)
        private set
    /** Abriendo el último documento al arrancar: no se enseña la bienvenida mientras tanto. */
    var loading by mutableStateOf(false)
        private set

    private var previewJob: Job? = null
    private var scanJob: Job? = null
    private var positionJob: Job? = null
    private var afterSave: (() -> Unit)? = null
    /** Cuenta las aperturas: si llega tarde una lectura de una apertura anterior, se ignora. */
    private var openRequest = 0

    init {
        rescanFolders()
        viewModelScope.launch { palettes = withContext(Dispatchers.IO) { loadPalettesSafely() } }
        val draft = store.loadDraft()
        if (draft != null) {
            restoreDraft(draft)
        } else {
            val last = settings.lastFile
            if (last.isNotEmpty()) {
                loading = true
                openUri(Uri.parse(last), quiet = true)
            }
        }
    }

    /** «Mis paletas» del disco; una carpeta ilegible no debe cerrar la app. */
    private fun loadPalettesSafely(): List<Theme> = runCatching { store.loadPalettes() }.getOrDefault(emptyList())

    /** URIs de las carpetas del panel. */
    private fun folderUris(): List<Uri> = settings.folders.map { Uri.parse(it.uri) }

    /**
     * Recupera los cambios sin guardar que se escribieron en onPause (Android
     * pudo cerrar la app en segundo plano). Es síncrono a propósito: así, si
     * vuelve el resultado de «Guardar como», ya encuentra el texto.
     */
    private fun restoreDraft(draft: Draft) {
        openRequest++  // Una apertura que llegue tarde no debe pisar el borrador.
        val uri = draft.uri.takeIf { it.isNotEmpty() }?.let(Uri::parse)
        val place = uri?.let { u -> runCatching { docs.locate(u, folderUris()) }.getOrNull() }
        doc = OpenDoc(uri, draft.name, place?.first, place?.second ?: "")
        resetText(TextFieldValue(draft.text, TextRange(draft.cursor.coerceIn(0, draft.text.length))))
        savedText = draft.savedText
        previewText = draft.text
        scrollFraction = uri?.let { positions[it.toString()]?.scroll } ?: 0.0
        editing = draft.editing
        docVersion++
    }

    // =================================================== abrir y documentos

    /** Abre `uri` preguntando antes si hay cambios sin guardar. */
    fun requestOpen(uri: Uri, tree: Uri? = null, relDir: String? = null) {
        if (doc?.uri == uri) return
        guard { openUri(uri, tree, relDir) }
    }

    /** Abre `uri` en modo lectura, volviendo a donde se dejó. No pregunta por cambios. */
    fun openUri(uri: Uri, tree: Uri? = null, relDir: String? = null, quiet: Boolean = false) {
        val request = ++openRequest
        viewModelScope.launch {
            val loaded = withContext(Dispatchers.IO) {
                runCatching {
                    val content = docs.read(uri)
                    val name = docs.displayName(uri)
                    val place = if (tree != null) tree to (relDir ?: "")
                    else docs.locate(uri, folderUris())
                    Triple(content, name, place)
                }
            }
            if (request != openRequest) return@launch
            loading = false
            val (content, name, place) = loaded.getOrElse {
                if (!quiet) message("No se pudo abrir el archivo: ${it.message ?: it.javaClass.simpleName}")
                if (quiet) updateSettings { s -> s.copy(lastFile = "") }
                return@launch
            }
            docs.persist(uri)
            savePosition()
            val key = uri.toString()
            val position = positions[key]
            doc = OpenDoc(uri, name, place?.first, place?.second ?: "")
            resetText(TextFieldValue(content, TextRange(position?.cursor?.coerceAtMost(content.length) ?: 0)))
            savedText = content
            previewText = content
            scrollFraction = position?.scroll ?: 0.0
            editing = false
            narrowPreview = false
            dockVisible = true
            docVersion++
            rememberOpened(key, name)
        }
    }

    /** `key` pasa a ser el último documento y el primero de recientes. */
    private fun rememberOpened(key: String, name: String) = updateSettings { s ->
        s.copy(lastFile = key, lastReadFile = key, recents = s.recents.pushFront(Entry(key, name), MAX_RECENTS))
    }

    /** Documento vacío, directamente en modo edición. */
    fun newDocument() {
        openRequest++  // Una apertura que llegue tarde no debe pisar el documento nuevo.
        loading = false
        savePosition()
        doc = OpenDoc(null, "Sin título")
        resetText(TextFieldValue(""))
        savedText = ""
        previewText = ""
        scrollFraction = 0.0
        editing = true
        narrowPreview = false
        dockVisible = true
        docVersion++
    }

    /** Vuelve a la bienvenida. Al reabrir la app se empezará ahí (como Ctrl+W). */
    fun closeDocument() = guard {
        openRequest++
        loading = false
        savePosition()
        doc = null
        editing = false
        resetText(TextFieldValue(""))
        savedText = ""
        updateSettings { it.copy(lastFile = "") }
    }

    fun changeEditMode(value: Boolean) {
        if (value && doc == null) {
            newDocument()
            return
        }
        editing = value
        dockVisible = true
        if (!value) previewText = text.text
    }

    fun onTextChange(value: TextFieldValue) {
        val old = text
        if (value.text != old.text) {
            history.record(Snapshot(old.text, old.selection.start, old.selection.end), value.text)
            updateUndoState()
            text = value
            previewJob?.cancel()
            previewJob = viewModelScope.launch {
                delay(DEBOUNCE_MS)
                previewText = value.text
            }
        } else {
            text = value
        }
    }

    fun undo() = history.undo(snapshot())?.let { restore(it) }
    fun redo() = history.redo(snapshot())?.let { restore(it) }

    private fun snapshot() = Snapshot(text.text, text.selection.start, text.selection.end)

    private fun restore(s: Snapshot) {
        text = TextFieldValue(s.text, TextRange(s.selStart, s.selEnd))
        previewText = s.text
        updateUndoState()
    }

    private fun resetText(value: TextFieldValue) {
        text = value
        history.clear()
        updateUndoState()
    }

    private fun updateUndoState() {
        canUndo = history.canUndo
        canRedo = history.canRedo
    }

    // ================================================================ guardar

    /** Guarda en el documento (o pregunta dónde si es nuevo) y luego hace `then`. */
    fun save(then: (() -> Unit)? = null) {
        val current = doc ?: return
        val uri = current.uri
        if (uri == null) {
            afterSave = then
            send(UiEvent.SaveAs(suggestedFileName()))
            return
        }
        val content = text.text
        viewModelScope.launch {
            val ok = withContext(Dispatchers.IO) { runCatching { docs.write(uri, content) } }
            ok.onSuccess {
                savedText = content
                message("Guardado")
                then?.invoke()
            }.onFailure { error ->
                if (error is SecurityException) {
                    // Pasa con archivos abiertos desde otra app: solo dan permiso de lectura.
                    message("No hay permiso para escribir en este archivo: elige dónde guardarlo")
                    afterSave = then
                    send(UiEvent.SaveAs(suggestedFileName()))
                } else {
                    message("No se pudo guardar: ${error.message ?: error.javaClass.simpleName}")
                }
            }
        }
    }

    fun saveAs() {
        if (doc == null) return
        afterSave = null
        send(UiEvent.SaveAs(suggestedFileName()))
    }

    private fun suggestedFileName(): String = doc?.takeIf { it.uri != null }?.name ?: "sin-titulo.md"

    /** Resultado del selector «Guardar como». `null` si se canceló. */
    fun onSaveAsResult(uri: Uri?) {
        val then = afterSave
        afterSave = null
        if (uri == null) return
        val content = text.text
        val oldKey = doc?.uri?.toString()
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching {
                    docs.write(uri, content)
                    docs.displayName(uri) to docs.locate(uri, folderUris())
                }
            }
            result.onSuccess { (name, place) ->
                docs.persist(uri)
                savePosition()
                val key = uri.toString()
                if (oldKey != null) positions.rename(oldKey, key)
                doc = OpenDoc(uri, name, place?.first, place?.second ?: "")
                savedText = content
                savePosition()
                rememberOpened(key, name)
                message("Guardado como «$name»")
                then?.invoke()
            }.onFailure { message("No se pudo guardar: ${it.message ?: it.javaClass.simpleName}") }
        }
    }

    // ===================================================== cambios sin guardar

    /** Hace `action` si no hay cambios; si los hay, pregunta antes. */
    fun guard(action: () -> Unit) {
        if (!modified) {
            action()
            return
        }
        discardPrompt = DiscardPrompt(doc?.name ?: "Sin título", action)
    }

    fun answerDiscard(choice: DiscardChoice) {
        val prompt = discardPrompt ?: return
        discardPrompt = null
        when (choice) {
            DiscardChoice.SAVE -> save(prompt.then)
            // La acción va directa (sin volver a preguntar). Si falla, por ejemplo
            // al abrir otro archivo, el documento sigue marcado como modificado.
            DiscardChoice.DISCARD -> prompt.then()
            DiscardChoice.CANCEL -> Unit
        }
    }

    // ======================================================= seguir donde lo dejé

    /** Llamado por la vista (puente JS) al dejar de desplazarse. */
    fun onScroll(fraction: Double) {
        scrollFraction = fraction.coerceIn(0.0, 1.0)
        val key = doc?.uri?.toString() ?: return
        positions.set(key, scroll = scrollFraction)
        positionJob?.cancel()
        positionJob = viewModelScope.launch {
            delay(POSITION_SAVE_DELAY_MS)
            savePosition()
        }
    }

    /** Guarda la posición (lectura y cursor) del documento abierto. */
    fun savePosition() {
        positionJob?.cancel()
        val key = doc?.uri?.toString() ?: return
        positions.set(key, scroll = scrollFraction, cursor = text.selection.start)
        val json = positions.toJson()
        diskScope.launch { store.savePositionsJson(json) }
    }

    /** onPause de la Activity: todo a disco, incluido el borrador si hay cambios. */
    fun persist() {
        savePosition()
        val snapshot = settings
        val current = doc
        val draft = if (current != null && modified) {
            Draft(current.uri?.toString().orEmpty(), current.name, text.text, savedText, text.selection.start, editing)
        } else null
        diskScope.launch {
            store.saveSettings(snapshot)
            if (draft != null) store.saveDraft(draft) else store.clearDraft()
        }
    }

    override fun onCleared() {
        // Deja terminar lo pendiente (el ejecutor acaba sus tareas) y luego lo cierra.
        diskDispatcher.close()
    }

    // ================================================================= temas

    fun applyTheme(t: Theme) {
        theme = t
        updateSettings { it.copy(theme = themeToJson(t)) }
    }

    fun setDynamicColor(enabled: Boolean) = updateSettings { it.copy(dynamicColor = enabled) }

    fun toggleDark(currentlyDark: Boolean) {
        darkOverride = !currentlyDark
    }

    fun savePalette(t: Theme, name: String) {
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching { store.savePalette(t, name).let { it to store.loadPalettes() } }
            }
            result.onSuccess { (saved, all) ->
                palettes = all
                applyTheme(saved)
                message("Paleta «${saved.name}» guardada")
            }.onFailure { message("No se pudo guardar la paleta: ${it.message ?: it.javaClass.simpleName}") }
        }
    }

    fun deletePalette(t: Theme) {
        viewModelScope.launch {
            palettes = withContext(Dispatchers.IO) {
                runCatching { store.deletePalette(t) }
                loadPalettesSafely()
            }
            message("Paleta «${t.name}» eliminada")
        }
    }

    fun importPalette(uri: Uri) {
        viewModelScope.launch {
            val parsed = withContext(Dispatchers.IO) {
                runCatching { store.parsePalette(docs.read(uri), "importada") }.getOrNull()
            }
            if (parsed == null) {
                message("El archivo no es una paleta válida")
                return@launch
            }
            savePalette(parsed.copy(id = ""), parsed.name)
        }
    }

    fun exportPalette(uri: Uri, t: Theme) {
        viewModelScope.launch {
            val ok = withContext(Dispatchers.IO) { runCatching { docs.write(uri, store.paletteJson(t)) }.isSuccess }
            message(if (ok) "Paleta exportada" else "No se pudo exportar la paleta")
        }
    }

    // ======================================================== panel lateral

    fun addFolder(tree: Uri) {
        drawerOpen = true
        viewModelScope.launch {
            val name = withContext(Dispatchers.IO) {
                docs.persist(tree)
                docs.treeName(tree)
            }
            val key = tree.toString()
            updateSettings { s ->
                s.copy(
                    folders = s.folders.pushFront(Entry(key, name), MAX_FOLDERS),
                    collapsedFolders = s.collapsedFolders - key,
                )
            }
            rescanFolders()
        }
    }

    fun removeFolder(key: String) {
        docs.release(Uri.parse(key))
        updateSettings { s -> s.copy(folders = s.folders.filter { it.uri != key }, collapsedFolders = s.collapsedFolders - key) }
        trees = trees - key
    }

    /** Vuelve a escanear todas las carpetas. Un escaneo nuevo cancela el anterior. */
    fun rescanFolders() {
        val folders = settings.folders
        scanJob?.cancel()
        scanJob = viewModelScope.launch {
            scanning = true
            try {
                val scanned = withContext(Dispatchers.IO) {
                    folders.mapNotNull { e ->
                        ensureActive()
                        runCatching { docs.scan(Uri.parse(e.uri)) }.getOrNull()?.let { e.uri to it }
                    }.toMap()
                }
                trees = scanned
            } finally {
                if (scanJob == coroutineContext[Job]) scanning = false
            }
        }
    }

    fun isExpanded(rootKey: String, node: Node): Boolean =
        if (node.path.isEmpty()) rootKey !in settings.collapsedFolders else "$rootKey|${node.path}" in expandedDirs

    fun toggleDir(rootKey: String, node: Node) {
        if (node.path.isEmpty()) {
            updateSettings { s ->
                val collapsed = s.collapsedFolders - rootKey
                s.copy(collapsedFolders = if (rootKey in s.collapsedFolders) collapsed else collapsed + rootKey)
            }
        } else {
            val key = "$rootKey|${node.path}"
            expandedDirs = if (key in expandedDirs) expandedDirs - key else expandedDirs + key
        }
    }

    fun openFromTree(rootKey: String, node: Node) {
        drawerOpen = false
        requestOpen(node.uri, Uri.parse(rootKey), node.path.substringBeforeLast('/', ""))
    }

    fun openRecent(entry: Entry) {
        drawerOpen = false
        val uri = Uri.parse(entry.uri)
        viewModelScope.launch {
            val ok = withContext(Dispatchers.IO) { docs.exists(uri) }
            if (ok) requestOpen(uri) else {
                removeRecent(entry.uri)
                message("«${entry.name}» ya no existe o no hay permiso; se quitó de recientes")
            }
        }
    }

    fun removeRecent(key: String) = updateSettings { s -> s.copy(recents = s.recents.filter { it.uri != key }) }

    fun clearRecents() = updateSettings { it.copy(recents = emptyList()) }

    fun setRecentsExpanded(value: Boolean) = updateSettings { it.copy(recentsExpanded = value) }

    fun setSidebarTab(tab: String) = updateSettings { it.copy(sidebarTab = tab) }

    /** «Continuar con…» de la bienvenida: último documento leído. */
    val continueEntry: Entry?
        get() = settings.recents.firstOrNull { it.uri == settings.lastReadFile } ?: settings.recents.firstOrNull()

    val firstRun: Boolean get() = settings.recents.isEmpty() && settings.folders.isEmpty()

    // ================================================================ enlaces

    /** Enlace pulsado en la vista (puente JS). Los #anclas no llegan aquí. */
    fun onLink(href: String) {
        val lower = href.lowercase()
        if (listOf("http://", "https://", "mailto:", "tel:", "geo:").any { lower.startsWith(it) }) {
            send(UiEvent.OpenExternal(Uri.parse(href)))
            return
        }
        val current = doc
        val tree = current?.treeUri
        // `path` sigue codificado como en la URL; normalize lo decodifica una sola vez.
        val path = href.substringBefore('#').substringBefore('?')
        if (current == null || tree == null || path.isEmpty()) {
            message("Para seguir enlaces a otros archivos, abre su carpeta en el panel lateral")
            return
        }
        val dir = current.relDir.split('/').filter { it.isNotEmpty() }.joinToString("/") { Uri.encode(it) }
        val rel = when {
            path.startsWith("/") -> path
            dir.isEmpty() -> path
            else -> "$dir/$path"
        }
        val parts = Documents.normalize(rel)
        if (parts.isNullOrEmpty()) {
            message("El enlace sale de la carpeta abierta")
            return
        }
        val target = parts.joinToString("/")
        viewModelScope.launch {
            val file = withContext(Dispatchers.IO) { docs.resolve(tree, parts) }
            when {
                file == null -> message("No se encontró «${Uri.decode(path)}»")
                MARKDOWN_EXTENSIONS.any { target.lowercase().endsWith(it) } || target.lowercase().endsWith(".txt") ->
                    requestOpen(file.uri, tree, parts.dropLast(1).joinToString("/"))
                else -> send(UiEvent.OpenExternal(file.uri))
            }
        }
    }

    /** URL base del documento en el WebView: las rutas relativas cuelgan de ella. */
    fun baseUrl(): String {
        val dir = doc?.relDir.orEmpty()
        return DOC_BASE + dir.split('/').filter { it.isNotEmpty() }.joinToString("") { Uri.encode(it) + "/" }
    }

    /** Recurso relativo pedido por el WebView (imágenes). Se llama en un hilo de fondo. */
    fun openResource(relPath: String): Pair<String, InputStream>? {
        val tree = doc?.treeUri ?: return null
        val file = docs.resolve(tree, relPath) ?: return null
        val stream = runCatching { docs.open(file.uri) }.getOrNull() ?: return null
        return docs.mimeOf(file.name ?: relPath) to stream
    }

    // ================================================================ buscar

    /** Busca en el editor y selecciona la siguiente (o anterior) coincidencia. */
    fun findInEditor(query: String, forward: Boolean) {
        if (query.isEmpty()) return
        val haystack = text.text
        val sel = text.selection
        val index = if (forward) {
            haystack.indexOf(query, sel.max, ignoreCase = true).takeIf { it >= 0 }
                ?: haystack.indexOf(query, 0, ignoreCase = true)
        } else {
            haystack.lastIndexOf(query, (sel.min - 1).coerceAtLeast(0), ignoreCase = true).takeIf { it >= 0 && it < sel.min }
                ?: haystack.lastIndexOf(query, ignoreCase = true)
        }
        if (index >= 0) text = text.copy(selection = TextRange(index, index + query.length))
        else message("Sin coincidencias")
    }

    // ============================================================= utilidades

    fun message(text: String) {
        send(UiEvent.Message(text))
    }

    private fun updateSettings(change: (AppSettings) -> AppSettings) {
        val old = settings
        settings = change(old)
        val snapshot = settings
        // Android limita los permisos persistentes (128, o 512 desde Android 11):
        // se sueltan los de los documentos que salen de recientes, salvo el abierto.
        val keep = buildSet {
            snapshot.recents.forEach { add(it.uri) }
            snapshot.folders.forEach { add(it.uri) }
            add(snapshot.lastFile)
            doc?.uri?.let { add(it.toString()) }
        }
        val dropped = old.recents.map { it.uri }.filter { it !in keep }
        diskScope.launch {
            dropped.forEach { docs.release(Uri.parse(it)) }
            store.saveSettings(snapshot)
        }
    }

    private fun send(event: UiEvent) {
        eventChannel.trySend(event)
    }
}

enum class DiscardChoice { SAVE, DISCARD, CANCEL }
