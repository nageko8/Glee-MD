/*
 * Única Activity de Glee MD.
 *
 *  * Dibuja la app de borde a borde (edge-to-edge) con GleeApp.
 *  * Registra los selectores del sistema (abrir, abrir carpeta, guardar como,
 *    importar y exportar paletas) y se los ofrece a la interfaz (AppActions).
 *  * Recibe los .md que se abren desde otras apps (VIEW/EDIT). Con
 *    launchMode="singleTask" llegan a la instancia ya abierta, como en
 *    escritorio.
 *  * Atajos de teclado físico iguales a los de escritorio (app.py, ACCELERATORS).
 *  * En onPause guarda la posición de lectura y los ajustes.
 */
package io.github.nageko8.gleemd

import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.os.Bundle
import android.view.KeyEvent
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import io.github.nageko8.gleemd.core.Theme
import io.github.nageko8.gleemd.ui.AppActions
import io.github.nageko8.gleemd.ui.GleeApp

class MainActivity : ComponentActivity() {
    private val vm: GleeViewModel by viewModels()

    /** Tipos que se ofrecen al abrir: muchos gestores dan los .md como octet-stream. */
    private val openTypes = arrayOf("text/markdown", "text/x-markdown", "text/plain", "application/octet-stream")

    private val openDocument = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri?.let { vm.openUri(it) }
    }
    private val openFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        uri?.let { vm.addFolder(it) }
    }
    private val createDocument = registerForActivityResult(ActivityResultContracts.CreateDocument("text/markdown")) { uri ->
        vm.onSaveAsResult(uri)
    }
    private val importPaletteLauncher = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri?.let { vm.importPalette(it) }
    }
    private var exporting: Theme? = null
    private val exportPaletteLauncher = registerForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        val theme = exporting
        exporting = null
        if (uri != null && theme != null) vm.exportPalette(uri, theme)
    }

    private val actions = object : AppActions {
        override fun pickDocument() = openDocument.launch(openTypes)
        override fun pickFolder() = openFolder.launch(null)
        override fun saveAs(suggestedName: String) = createDocument.launch(suggestedName)
        override fun importPalette() = importPaletteLauncher.launch(arrayOf("application/json", "text/plain", "application/octet-stream"))
        override fun exportPalette(theme: Theme) {
            exporting = theme
            val stem = theme.name.lowercase().replace(Regex("[^\\p{L}\\p{N}]+"), "-").trim('-').ifEmpty { "paleta" }
            exportPaletteLauncher.launch("$stem.json")
        }

        override fun openExternal(uri: Uri) {
            val intent = Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            try {
                startActivity(intent)
            } catch (_: ActivityNotFoundException) {
                Toast.makeText(this@MainActivity, "No hay ninguna app para abrir esto", Toast.LENGTH_SHORT).show()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) handleIntent(intent)
        setContent {
            // Atrás con cambios sin guardar: preguntar antes de salir.
            BackHandler(enabled = vm.modified && !vm.drawerOpen) { vm.guard { finish() } }
            BackHandler(enabled = vm.drawerOpen) { vm.drawerOpen = false }
            BackHandler(enabled = vm.searchOpen && !vm.drawerOpen) { vm.searchOpen = false }
            GleeApp(vm, actions)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    override fun onPause() {
        super.onPause()
        vm.persist()
    }

    /** Un .md abierto desde otra app (gestor de archivos, correo...). */
    private fun handleIntent(intent: Intent?) {
        if (intent == null) return
        if (intent.action != Intent.ACTION_VIEW && intent.action != Intent.ACTION_EDIT) return
        val uri = intent.data ?: return
        vm.requestOpen(uri)
    }

    // -------------------------------------------------------------- atajos

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0 && handleShortcut(event)) return true
        return super.dispatchKeyEvent(event)
    }

    private fun systemDark(): Boolean =
        (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES

    /** Los mismos atajos que en escritorio. */
    private fun handleShortcut(e: KeyEvent): Boolean {
        if (e.keyCode == KeyEvent.KEYCODE_F9) {
            vm.drawerOpen = !vm.drawerOpen
            return true
        }
        if (!e.isCtrlPressed) return false
        val shift = e.isShiftPressed
        val hasDoc = vm.doc != null
        when (e.keyCode) {
            KeyEvent.KEYCODE_N -> vm.guard { vm.newDocument() }
            KeyEvent.KEYCODE_O -> if (shift) actions.pickFolder() else vm.guard { actions.pickDocument() }
            KeyEvent.KEYCODE_S -> if (shift) vm.saveAs() else vm.save()
            KeyEvent.KEYCODE_W -> if (hasDoc) vm.closeDocument()
            KeyEvent.KEYCODE_E -> vm.changeEditMode(!vm.editing)
            KeyEvent.KEYCODE_Z -> if (!vm.editing) return false else if (shift) vm.redo() else vm.undo()
            KeyEvent.KEYCODE_Y -> if (!vm.editing) return false else vm.redo()
            KeyEvent.KEYCODE_F -> if (hasDoc) vm.searchOpen = !vm.searchOpen
            KeyEvent.KEYCODE_T -> vm.themesOpen = true
            KeyEvent.KEYCODE_D -> if (shift) vm.toggleDark(vm.darkOverride ?: systemDark()) else return false
            KeyEvent.KEYCODE_Q -> vm.guard { finish() }
            else -> return false
        }
        return true
    }
}
