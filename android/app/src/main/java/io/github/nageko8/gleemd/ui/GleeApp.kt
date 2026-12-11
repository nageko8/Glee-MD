/*
 * Pantalla principal: une todas las piezas (equivale a la estructura de
 * widgets de window.py).
 *
 *   ModalNavigationDrawer (Sidebar)                 ← panel lateral
 *   └── Box a pantalla completa, color de fondo del tema
 *       ├── Welcome                                 ← sin documento
 *       │   o documento:
 *       │     lectura → ReaderView
 *       │     edición → EditorPane | ReaderView (lado a lado si hay sitio;
 *       │               en pantallas estrechas, uno u otro con un selector)
 *       ├── TopBar opaca (☰, nombre, «•» si hay cambios)      ┐ aparecen y
 *       ├── SearchBar (Buscar)                                │ desaparecen
 *       └── Dock opaco abajo                                  ┘ con un toque
 *
 * En lectura, un toque sobre el documento muestra u oculta la barra y el
 * dock; al desplazarse se ocultan y, si no se toca nada, se ocultan solos.
 */
@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.nageko8.gleemd.ui

import android.app.Activity
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.MenuBook
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.KeyboardArrowUp
import androidx.compose.material.icons.rounded.Menu
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.VerticalDivider
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import io.github.nageko8.gleemd.BuildConfig
import io.github.nageko8.gleemd.DiscardChoice
import io.github.nageko8.gleemd.GleeViewModel
import io.github.nageko8.gleemd.UiEvent
import io.github.nageko8.gleemd.core.Markdown
import io.github.nageko8.gleemd.core.buildDocument
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Todo lo que la interfaz necesita pedir a la Activity. */
interface AppActions : DockActions, ThemeActions {
    fun saveAs(suggestedName: String)
    fun exit()
    fun openExternal(uri: android.net.Uri)
}

/** Segundos sin tocar nada antes de ocultar la barra y el dock en lectura. */
private const val AUTO_HIDE_MS = 4500L

/** Ancho a partir del cual, en edición, se ven editor y vista previa a la vez. */
private val WIDE = 720.dp

@Composable
fun GleeApp(vm: GleeViewModel, actions: AppActions) {
    val dark = vm.darkOverride ?: isSystemInDarkTheme()
    val wide = LocalConfiguration.current.screenWidthDp.dp >= WIDE
    val (scheme, palette) = rememberGleeColors(vm.theme, dark, vm.settings.dynamicColor)
    val snackbar = remember { SnackbarHostState() }
    val reader = remember { ReaderController() }
    val scope = rememberCoroutineScope()

    // Iconos de la barra de estado legibles sobre el fondo del tema.
    val view = LocalView.current
    if (!view.isInEditMode) {
        SideEffect {
            val window = (view.context as Activity).window
            WindowCompat.getInsetsController(window, view).apply {
                isAppearanceLightStatusBars = !dark
                isAppearanceLightNavigationBars = !dark
            }
        }
    }

    // Leyendo (documento abierto, sin editar) la pantalla no se apaga. keepScreenOn
    // solo actúa mientras la ventana está visible: con la app en segundo plano,
    // el sistema vuelve a apagarla con normalidad.
    val reading = vm.doc != null && !vm.editing
    DisposableEffect(view, reading) {
        view.keepScreenOn = reading
        onDispose { view.keepScreenOn = false }
    }

    LaunchedEffect(Unit) {
        vm.events.collect { event ->
            when (event) {
                // En otra corrutina: showSnackbar espera a que el aviso se cierre.
                is UiEvent.Message -> scope.launch {
                    snackbar.currentSnackbarData?.dismiss()
                    snackbar.showSnackbar(event.text)
                }
                is UiEvent.SaveAs -> actions.saveAs(event.suggestedName)
                is UiEvent.OpenExternal -> actions.openExternal(event.uri)
            }
        }
    }

    // Ocultar solos la barra y el dock en lectura si no se toca nada.
    var touches by remember { mutableIntStateOf(0) }
    LaunchedEffect(vm.dockVisible, vm.dockExpanded, vm.editing, vm.searchOpen, vm.doc, touches) {
        if (vm.dockVisible && !vm.dockExpanded && !vm.editing && !vm.searchOpen && vm.doc != null) {
            delay(AUTO_HIDE_MS)
            vm.dockVisible = false
        }
    }

    GleeMaterialTheme(scheme) {
        val drawer = rememberDrawerState(if (vm.drawerOpen) DrawerValue.Open else DrawerValue.Closed)
        // Se compara con targetValue (adónde va la animación), no con el valor
        // actual: si se pulsa ☰ y Atrás muy seguido, la animación contraria se
        // lanza igual y el panel no se queda a medio abrir.
        LaunchedEffect(vm.drawerOpen) {
            if (vm.drawerOpen && drawer.targetValue != DrawerValue.Open) drawer.open()
            if (!vm.drawerOpen && drawer.targetValue != DrawerValue.Closed) drawer.close()
        }
        LaunchedEffect(drawer) {
            snapshotFlow { drawer.currentValue }.collect { vm.drawerOpen = it == DrawerValue.Open }
        }

        // Botón Atrás. El último declarado tiene prioridad: panel, búsqueda,
        // edición (vuelve a lectura, sin perder cambios) y, por último, salir
        // preguntando si hay cambios sin guardar.
        BackHandler(enabled = vm.modified && !vm.editing) { vm.guard { actions.exit() } }
        BackHandler(enabled = vm.editing) { vm.changeEditMode(false) }
        BackHandler(enabled = vm.searchOpen) { closeSearch(vm, reader) }
        BackHandler(enabled = vm.drawerOpen) { vm.drawerOpen = false }

        // Barra superior y dock visibles (en lectura se ocultan al desplazarse).
        val showChrome = vm.dockVisible || vm.editing || vm.doc == null || vm.searchOpen
        ModalNavigationDrawer(
            drawerState = drawer,
            drawerContent = { Sidebar(vm, actions, onHeading = { id -> vm.drawerOpen = false; reader.goTo(id) }) },
            scrimColor = Color.Black.copy(alpha = 0.28f),
            // Deslizar abre el panel solo con el dock a la vista: leyendo, un
            // desplazamiento algo diagonal lo abría y cortaba el scroll del
            // documento. Abierto, se puede cerrar deslizando siempre.
            gesturesEnabled = showChrome || vm.drawerOpen,
        ) {
            Box(Modifier.fillMaxSize().background(palette.bg.toColor())) {
                val onReaderTap: () -> Unit = {
                    touches++
                    if (vm.dockExpanded) vm.dockExpanded = false else vm.dockVisible = !vm.dockVisible
                }

                if (vm.doc == null) {
                    // Mientras se abre el último documento, solo el fondo (sin parpadeo de bienvenida).
                    if (!vm.loading) Welcome(vm, actions, Modifier.statusBarsPadding())
                } else {
                    Box(Modifier.fillMaxSize()) {
                        // Markdown → HTML fuera del hilo principal: con documentos grandes,
                        // escribir no da tirones. Mientras tanto se muestra lo anterior.
                        // La página entera solo se genera con otro documento u otro tema
                        // (con la posición actual); al escribir solo cambia el cuerpo.
                        val page by produceState<ReaderPage?>(null, vm.previewText, palette, vm.docVersion) {
                            val text = vm.previewText
                            val key = vm.docVersion to palette
                            val previous = value
                            val (body, headings) = withContext(Dispatchers.Default) { Markdown.convert(text) }
                            if (headings != vm.headings) vm.headings = headings
                            value = if (previous != null && previous.key == key) {
                                previous.copy(body = body)
                            } else {
                                val title = vm.doc?.name.orEmpty()
                                val scroll = vm.scrollFraction
                                val html = withContext(Dispatchers.Default) { buildDocument(body, palette, title, scroll) }
                                ReaderPage(key, html, body, body)
                            }
                        }
                        val readerView: @Composable (Modifier) -> Unit = { m ->
                            ReaderView(
                                page = page,
                                baseUrl = vm.baseUrl(),
                                modifier = m,
                                controller = reader,
                                scrollFraction = { vm.scrollFraction },
                                onTap = onReaderTap,
                                onScroll = vm::onScroll,
                                onScrolling = { if (!vm.editing && !vm.searchOpen) { vm.dockVisible = false; vm.dockExpanded = false } },
                                onLink = vm::onLink,
                                onHeading = { vm.currentHeading = it },
                                openResource = vm::openResource,
                            )
                        }
                        val editorView: @Composable (Modifier) -> Unit = { m ->
                            EditorPane(vm.text, vm::onTextChange, palette, m)
                        }
                        val chromeTop = Modifier.statusBarsPadding().padding(top = 72.dp)
                        val chromeBottom = Modifier.imePadding().navigationBarsPadding().padding(bottom = 92.dp)
                        when {
                            !vm.editing -> readerView(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.statusBars))
                            wide -> Row(Modifier.fillMaxSize()) {
                                editorView(Modifier.weight(1f).fillMaxHeight().then(chromeTop).then(chromeBottom))
                                VerticalDivider(color = scheme.outlineVariant.copy(alpha = 0.5f))
                                readerView(Modifier.weight(1f).fillMaxHeight().windowInsetsPadding(WindowInsets.statusBars))
                            }
                            vm.narrowPreview -> readerView(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.statusBars))
                            else -> editorView(Modifier.fillMaxSize().then(chromeTop).then(chromeBottom))
                        }
                    }
                }

                // ----------------------------------------------- barra superior
                AnimatedVisibility(
                    visible = showChrome && vm.doc != null,
                    enter = slideInVertically { -it } + fadeIn(),
                    exit = slideOutVertically { -it } + fadeOut(),
                    modifier = Modifier.align(Alignment.TopCenter),
                ) {
                    Column(Modifier.statusBarsPadding().padding(horizontal = 12.dp, vertical = 8.dp).widthIn(max = 720.dp)) {
                        TopBar(vm, narrow = !wide)
                        AnimatedVisibility(vm.searchOpen) { SearchBar(vm, reader) }
                    }
                }

                // ------------------------------------------------------- dock
                AnimatedVisibility(
                    visible = showChrome,
                    enter = slideInVertically { it } + fadeIn(),
                    exit = slideOutVertically { it } + fadeOut(),
                    modifier = Modifier.align(Alignment.BottomCenter),
                ) {
                    Dock(
                        vm, dark, actions,
                        Modifier.imePadding().navigationBarsPadding().padding(horizontal = 12.dp, vertical = 10.dp),
                    )
                }

                SnackbarHost(
                    snackbar,
                    Modifier.align(Alignment.BottomCenter).imePadding().navigationBarsPadding().padding(bottom = 96.dp),
                )
            }
        }

        if (vm.themesOpen) ThemesSheet(vm, dark, actions)
        vm.discardPrompt?.let { prompt -> DiscardDialog(prompt.name, vm::answerDiscard) }
        if (vm.aboutOpen) AboutDialog(onDismiss = { vm.aboutOpen = false }) {
            actions.openExternal(android.net.Uri.parse("https://github.com/nageko8/Glee-MD"))
        }
    }
}

@Composable
private fun TopBar(vm: GleeViewModel, narrow: Boolean) {
    GlassSurface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(24.dp)) {
        Row(Modifier.padding(horizontal = 4.dp, vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = { vm.drawerOpen = true }) { Icon(Icons.Rounded.Menu, "Panel lateral") }
            Column(Modifier.weight(1f).padding(end = 8.dp)) {
                Text(
                    (if (vm.modified) "• " else "") + (vm.doc?.name ?: ""),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    if (vm.editing) "Edición" else "Lectura",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            if (vm.editing && narrow) {
                SingleChoiceSegmentedButtonRow(Modifier.width(112.dp).padding(end = 6.dp)) {
                    SegmentedButton(
                        selected = !vm.narrowPreview,
                        onClick = { vm.narrowPreview = false },
                        shape = SegmentedButtonDefaults.itemShape(0, 2),
                        icon = {},
                    ) { Icon(Icons.Rounded.Edit, "Editor") }
                    SegmentedButton(
                        selected = vm.narrowPreview,
                        onClick = { vm.narrowPreview = true },
                        shape = SegmentedButtonDefaults.itemShape(1, 2),
                        icon = {},
                    ) { Icon(Icons.AutoMirrored.Rounded.MenuBook, "Vista previa") }
                }
            }
        }
    }
}

/**
 * MaterialTheme con el color del texto por defecto sacado de la paleta. Sin
 * esto, lo que no está dentro de un Surface (títulos, iconos sobre fondos
 * translúcidos) sale negro, que en modo oscuro casi no se ve.
 */
@Composable
private fun GleeMaterialTheme(scheme: ColorScheme, content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, shapes = GleeShapes) {
        CompositionLocalProvider(LocalContentColor provides scheme.onSurface, content = content)
    }
}

/** Cierra la búsqueda y quita los resaltados (también con el botón Atrás). */
private fun closeSearch(vm: GleeViewModel, reader: ReaderController) {
    vm.searchOpen = false
    vm.searchQuery = ""
    reader.clear()
}

@Composable
private fun SearchBar(vm: GleeViewModel, reader: ReaderController) {
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    val find: (Boolean) -> Unit = { forward ->
        if (vm.editing && !vm.narrowPreview) vm.findInEditor(vm.searchQuery, forward) else reader.find(vm.searchQuery, forward)
    }
    val close = { closeSearch(vm, reader) }
    GlassSurface(Modifier.fillMaxWidth().padding(top = 8.dp), shape = RoundedCornerShape(24.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(horizontal = 4.dp)) {
            Icon(Icons.Rounded.Search, null, Modifier.padding(start = 12.dp))
            TextField(
                value = vm.searchQuery,
                onValueChange = {
                    vm.searchQuery = it
                    if (!vm.editing || vm.narrowPreview) reader.find(it)
                },
                placeholder = { Text("Buscar en el documento") },
                singleLine = true,
                colors = TextFieldDefaults.colors(
                    focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent,
                    focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent,
                ),
                modifier = Modifier.weight(1f).focusRequester(focus),
            )
            IconButton(onClick = { find(false) }) { Icon(Icons.Rounded.KeyboardArrowUp, "Anterior") }
            IconButton(onClick = { find(true) }) { Icon(Icons.Rounded.KeyboardArrowDown, "Siguiente") }
            IconButton(onClick = close) { Icon(Icons.Rounded.Close, "Cerrar la búsqueda") }
        }
    }
}

@Composable
private fun DiscardDialog(name: String, answer: (DiscardChoice) -> Unit) {
    AlertDialog(
        onDismissRequest = { answer(DiscardChoice.CANCEL) },
        title = { Text("¿Guardar los cambios de «$name»?") },
        text = { Text("Si no los guardas, se perderán.") },
        confirmButton = { TextButton(onClick = { answer(DiscardChoice.SAVE) }) { Text("Guardar") } },
        dismissButton = {
            Row {
                TextButton(onClick = { answer(DiscardChoice.DISCARD) }) { Text("Descartar") }
                Spacer(Modifier.width(4.dp))
                TextButton(onClick = { answer(DiscardChoice.CANCEL) }) { Text("Cancelar") }
            }
        },
    )
}

@Composable
private fun AboutDialog(onDismiss: () -> Unit, onSource: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Glee MD ${BuildConfig.VERSION_NAME}") },
        text = {
            Text(
                "Lector y editor de Markdown con temas de colores.\n\n" +
                    "Licencia GPLv3 o posterior. Resaltado de código con highlight.js (BSD-3), " +
                    "diagramas con Mermaid (MIT) y Markdown con commonmark-java (BSD-2).",
            )
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Cerrar") } },
        dismissButton = { TextButton(onClick = onSource) { Text("Código fuente") } },
    )
}
