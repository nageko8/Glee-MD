/*
 * Panel lateral (cajón de navegación), equivalente de gleemd/sidebar.py.
 *
 *  * «Recientes» arriba: los MAX_SIDEBAR_RECENTS últimos, plegable, con botón
 *    para vaciar. Mantener pulsado → Quitar de recientes.
 *  * «Carpetas» debajo: un árbol por carpeta con sus .md, estilo VS Code. Un
 *    toque pliega o despliega una carpeta o abre un archivo. Mantener pulsada
 *    una carpeta raíz → Quitar del panel. + añade otra carpeta y ↻ las vuelve
 *    a escanear.
 *  * Pestañas «Archivos» (lo anterior) e «Índice»: los títulos del documento
 *    con sangría por nivel; un toque cierra el panel y salta al título, y la
 *    sección que se lee va resaltada. Se recuerda la última pestaña.
 *
 * Se abre con ☰ en la barra superior, con «Panel» en el dock o deslizando
 * desde el borde izquierdo (esto último solo con el dock a la vista, para que
 * no se abra sin querer al leer).
 */
@file:OptIn(ExperimentalFoundationApi::class, ExperimentalMaterial3Api::class)

package io.github.nageko8.gleemd.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.FolderOpen
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.SecondaryTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.nageko8.gleemd.GleeViewModel
import io.github.nageko8.gleemd.data.MAX_SIDEBAR_RECENTS
import io.github.nageko8.gleemd.data.Node

/**
 * @param onHeading toque en un título del índice (la app cierra el panel y salta).
 */
@Composable
fun Sidebar(vm: GleeViewModel, actions: DockActions, onHeading: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val tab = if (vm.settings.sidebarTab == "toc") 1 else 0
    ModalDrawerSheet(
        drawerContainerColor = scheme.surfaceContainerLow.copy(alpha = 0.94f),
        // Con un fondo translúcido Material no sabe qué color va encima y usa
        // negro: en modo oscuro los iconos (˅, ↻, +) casi no se veían.
        drawerContentColor = scheme.onSurface,
        drawerShape = RoundedCornerShape(topEnd = 32.dp, bottomEnd = 32.dp),
        windowInsets = WindowInsets(0, 0, 0, 0),
    ) {
        Column(Modifier.windowInsetsPadding(WindowInsets.systemBars)) {
            SecondaryTabRow(
                selectedTabIndex = tab,
                containerColor = Color.Transparent,
                modifier = Modifier.padding(horizontal = 12.dp).padding(top = 8.dp),
            ) {
                Tab(selected = tab == 0, onClick = { vm.setSidebarTab("files") }, text = { Text("Archivos") })
                Tab(selected = tab == 1, onClick = { vm.setSidebarTab("toc") }, text = { Text("Índice") })
            }
            LazyColumn(Modifier.padding(horizontal = 12.dp)) {
                item { Spacer(Modifier.height(8.dp)) }
                if (tab == 0) {
                    recents(vm)
                    folders(vm, actions)
                } else {
                    toc(vm, onHeading)
                }
                item { Spacer(Modifier.height(24.dp)) }
            }
        }
    }
}

/** Índice: los títulos del documento con sangría según el nivel. */
private fun LazyListScope.toc(vm: GleeViewModel, onHeading: (String) -> Unit) {
    val headings = vm.headings
    when {
        vm.doc == null -> item { Hint("Abre un documento para ver su índice") }
        headings.isEmpty() -> item { Hint("Este documento no tiene títulos") }
        else -> {
            val minLevel = headings.minOf { it.level }
            itemsIndexed(headings, key = { i, h -> "h:$i:" + h.id }) { _, h ->
                Row_(
                    icon = null,
                    label = h.title,
                    selected = h.id == vm.currentHeading,
                    depth = h.level - minLevel,
                    onClick = { onHeading(h.id) },
                    onLongClick = null,
                    bold = h.level == minLevel,
                )
            }
        }
    }
}

private fun LazyListScope.recents(vm: GleeViewModel) {
    val expanded = vm.settings.recentsExpanded
    val recents = vm.settings.recents.take(MAX_SIDEBAR_RECENTS)
    item {
        SectionHeader(
            icon = Icons.Rounded.History,
            title = "Recientes",
            expanded = expanded,
            onToggle = { vm.setRecentsExpanded(!expanded) },
        ) {
            if (recents.isNotEmpty()) {
                IconButton(onClick = { vm.clearRecents() }) { Icon(Icons.Rounded.DeleteSweep, "Vaciar recientes") }
            }
        }
    }
    if (!expanded) return
    if (recents.isEmpty()) {
        item { Hint("Aún no has abierto ningún archivo") }
    }
    items(recents, key = { "r:" + it.uri }) { entry ->
        var menu by remember { mutableStateOf(false) }
        Box {
            Row_(
                icon = Icons.Rounded.Description,
                label = entry.name,
                selected = vm.doc?.uri?.toString() == entry.uri,
                depth = 0,
                onClick = { vm.openRecent(entry) },
                onLongClick = { menu = true },
            )
            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                DropdownMenuItem(text = { Text("Quitar de recientes") }, onClick = { menu = false; vm.removeRecent(entry.uri) })
            }
        }
    }
}

private fun LazyListScope.folders(vm: GleeViewModel, actions: DockActions) {
    item {
        SectionHeader(icon = Icons.Rounded.Folder, title = "Carpetas", expanded = null, onToggle = null) {
            IconButton(onClick = { vm.rescanFolders() }) { Icon(Icons.Rounded.Refresh, "Volver a escanear") }
            IconButton(onClick = { actions.pickFolder() }) { Icon(Icons.Rounded.Add, "Abrir carpeta") }
        }
    }
    if (vm.scanning) item { LinearProgressIndicator(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp)) }
    val folders = vm.settings.folders
    if (folders.isEmpty()) item { Hint("Pulsa + para añadir una carpeta de notas") }
    for (folder in folders) {
        val root = vm.trees[folder.uri] ?: Node(folder.name, android.net.Uri.parse(folder.uri), true, "")
        val rows = mutableListOf<Pair<Node, Int>>()
        fun collect(node: Node, depth: Int) {
            rows += node to depth
            if (node.isDir && vm.isExpanded(folder.uri, node)) node.children.forEach { collect(it, depth + 1) }
        }
        collect(root, 0)
        items(rows, key = { (node, _) -> "f:" + folder.uri + "|" + node.path }) { (node, depth) ->
            var menu by remember { mutableStateOf(false) }
            Box {
                Row_(
                    icon = when {
                        !node.isDir -> Icons.Rounded.Description
                        vm.isExpanded(folder.uri, node) -> Icons.Rounded.FolderOpen
                        else -> Icons.Rounded.Folder
                    },
                    label = node.name,
                    selected = !node.isDir && vm.doc?.uri == node.uri,
                    depth = depth,
                    chevron = if (node.isDir) vm.isExpanded(folder.uri, node) else null,
                    bold = node.path.isEmpty(),
                    onClick = { if (node.isDir) vm.toggleDir(folder.uri, node) else vm.openFromTree(folder.uri, node) },
                    onLongClick = if (node.path.isEmpty()) ({ menu = true }) else null,
                )
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    DropdownMenuItem(text = { Text("Quitar del panel") }, onClick = { menu = false; vm.removeFolder(folder.uri) })
                }
            }
        }
    }
}

@Composable
private fun SectionHeader(
    icon: ImageVector,
    title: String,
    expanded: Boolean?,
    onToggle: (() -> Unit)?,
    trailing: @Composable () -> Unit,
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 12.dp)
            .clip(RoundedCornerShape(16.dp))
            .combinedClickable(enabled = onToggle != null, onClick = { onToggle?.invoke() })
            .padding(start = 12.dp, top = 4.dp, bottom = 4.dp),
    ) {
        Icon(icon, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(20.dp))
        Spacer(Modifier.width(10.dp))
        Text(title, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary, modifier = Modifier.weight(1f))
        trailing()
        if (expanded != null) {
            Icon(
                if (expanded) Icons.Rounded.ExpandMore else Icons.AutoMirrored.Rounded.KeyboardArrowRight,
                contentDescription = if (expanded) "Plegar" else "Desplegar",
                modifier = Modifier.padding(end = 12.dp),
            )
        }
    }
}

/** Fila del panel (reciente, carpeta o archivo), con sangría según la profundidad. */
@Composable
private fun Row_(
    icon: ImageVector?,
    label: String,
    selected: Boolean,
    depth: Int,
    onClick: () -> Unit,
    onLongClick: (() -> Unit)?,
    chevron: Boolean? = null,
    bold: Boolean = false,
) {
    val scheme = MaterialTheme.colorScheme
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Start,
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 1.dp)
            .clip(RoundedCornerShape(50))
            .background(if (selected) scheme.secondaryContainer else Color.Transparent)
            .combinedClickable(onClick = onClick, onLongClick = onLongClick)
            .padding(start = (12 + depth * 16).dp, end = 12.dp, top = 10.dp, bottom = 10.dp),
    ) {
        if (chevron != null) {
            Icon(
                if (chevron) Icons.Rounded.ExpandMore else Icons.AutoMirrored.Rounded.KeyboardArrowRight,
                null,
                modifier = Modifier.size(18.dp),
                tint = scheme.onSurfaceVariant,
            )
            Spacer(Modifier.width(4.dp))
        }
        if (icon != null) {
            Icon(icon, null, modifier = Modifier.size(20.dp), tint = if (selected) scheme.onSecondaryContainer else scheme.onSurfaceVariant)
            Spacer(Modifier.width(12.dp))
        }
        Text(
            label,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            style = MaterialTheme.typography.bodyLarge,
            fontWeight = if (bold || selected) FontWeight.SemiBold else FontWeight.Normal,
            color = if (selected) scheme.onSecondaryContainer else scheme.onSurface,
        )
    }
}

@Composable
private fun Hint(text: String) {
    Text(
        text,
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(start = 16.dp, top = 6.dp, bottom = 6.dp),
    )
}
