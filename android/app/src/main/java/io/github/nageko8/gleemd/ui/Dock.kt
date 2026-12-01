/*
 * Dock flotante: las opciones que en escritorio están en el menú
 * superior (Archivo, Editar, Ver, Ayuda).
 *
 *  * En lectura, un toque sobre el documento lo muestra u oculta (y se oculta
 *    solo al desplazarse o tras unos segundos). En edición está siempre visible,
 *    encima del teclado.
 *  * La fila principal tiene las acciones más usadas; «Más» la amplía con una
 *    animación a una cuadrícula con el resto (Archivo completo, Acerca de...).
 *
 * Aspecto: superficie opaca del color del tema, borde fino claro y sombra
 * suave, con esquinas muy redondeadas.
 */
@file:OptIn(ExperimentalLayoutApi::class)

package io.github.nageko8.gleemd.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.MenuBook
import androidx.compose.material.icons.automirrored.rounded.Redo
import androidx.compose.material.icons.automirrored.rounded.Undo
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.CreateNewFolder
import androidx.compose.material.icons.rounded.DarkMode
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.FileOpen
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.LightMode
import androidx.compose.material.icons.rounded.Menu
import androidx.compose.material.icons.rounded.MoreHoriz
import androidx.compose.material.icons.rounded.Palette
import androidx.compose.material.icons.rounded.PostAdd
import androidx.compose.material.icons.rounded.Save
import androidx.compose.material.icons.rounded.SaveAs
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.nageko8.gleemd.GleeViewModel

/** Lo que el dock necesita pedir a la Activity (selectores del sistema). */
interface DockActions {
    fun pickDocument()
    fun pickFolder()
}

/** Superficie opaca común al dock, la barra superior y la búsqueda (sin transparencia: se lee mejor encima del texto). */
@Composable
fun GlassSurface(
    modifier: Modifier = Modifier,
    shape: androidx.compose.ui.graphics.Shape = RoundedCornerShape(28.dp),
    content: @Composable () -> Unit,
) {
    val scheme = MaterialTheme.colorScheme
    Surface(
        modifier = modifier,
        shape = shape,
        color = scheme.surfaceContainerHigh,
        contentColor = scheme.onSurface,
        border = BorderStroke(1.dp, Color.White.copy(alpha = if (scheme.surface.luminanceIsDark()) 0.10f else 0.55f)),
        shadowElevation = 10.dp,
        content = content,
    )
}

private fun Color.luminanceIsDark(): Boolean = (0.299 * red + 0.587 * green + 0.114 * blue) < 0.5

@Composable
fun Dock(vm: GleeViewModel, dark: Boolean, actions: DockActions, modifier: Modifier = Modifier) {
    val hasDoc = vm.doc != null
    GlassSurface(modifier = modifier.widthIn(max = 560.dp).fillMaxWidth()) {
        Column(
            Modifier
                .animateContentSize(spring(dampingRatio = 0.8f, stiffness = 500f))
                .padding(horizontal = 8.dp, vertical = 6.dp),
        ) {
            AnimatedVisibility(
                visible = vm.dockExpanded,
                enter = expandVertically() + fadeIn(),
                exit = shrinkVertically() + fadeOut(),
            ) {
                Column {
                    DockSection("Archivo") {
                        DockItem(Icons.Rounded.PostAdd, "Nuevo") { vm.guard { vm.newDocument() } }
                        DockItem(Icons.Rounded.FileOpen, "Abrir") { vm.guard { actions.pickDocument() } }
                        DockItem(Icons.Rounded.CreateNewFolder, "Carpeta") { actions.pickFolder() }
                        DockItem(Icons.Rounded.Save, "Guardar", enabled = hasDoc) { vm.save() }
                        DockItem(Icons.Rounded.SaveAs, "Guardar como", enabled = hasDoc) { vm.saveAs() }
                        DockItem(Icons.Rounded.Close, "Cerrar", enabled = hasDoc) { vm.closeDocument() }
                    }
                    DockSection("Ver y ayuda") {
                        DockItem(Icons.Rounded.Menu, "Panel") { vm.drawerOpen = true }
                        DockItem(Icons.Rounded.Palette, "Temas") { vm.themesOpen = true }
                        DockItem(if (dark) Icons.Rounded.LightMode else Icons.Rounded.DarkMode, if (dark) "Claro" else "Oscuro") {
                            vm.toggleDark(dark)
                        }
                        DockItem(Icons.Rounded.Info, "Acerca de") { vm.aboutOpen = true }
                    }
                    HorizontalDivider(Modifier.padding(vertical = 4.dp), color = MaterialTheme.colorScheme.outline.copy(alpha = 0.3f))
                }
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                val w = Modifier.weight(1f)
                if (vm.editing) {
                    DockItem(Icons.AutoMirrored.Rounded.MenuBook, "Leer", highlighted = true, modifier = w) { vm.changeEditMode(false) }
                    DockItem(Icons.AutoMirrored.Rounded.Undo, "Deshacer", enabled = vm.canUndo, modifier = w) { vm.undo() }
                    DockItem(Icons.AutoMirrored.Rounded.Redo, "Rehacer", enabled = vm.canRedo, modifier = w) { vm.redo() }
                    DockItem(Icons.Rounded.Search, "Buscar", modifier = w) { vm.searchOpen = !vm.searchOpen }
                    DockItem(Icons.Rounded.Save, "Guardar", highlighted = vm.modified, modifier = w) { vm.save() }
                } else {
                    DockItem(Icons.Rounded.Menu, "Panel", modifier = w) { vm.drawerOpen = true }
                    DockItem(Icons.Rounded.Edit, "Editar", highlighted = true, modifier = w) { vm.changeEditMode(true) }
                    DockItem(Icons.Rounded.Search, "Buscar", enabled = hasDoc, modifier = w) { vm.searchOpen = !vm.searchOpen }
                    DockItem(Icons.Rounded.Palette, "Temas", modifier = w) { vm.themesOpen = true }
                    DockItem(if (dark) Icons.Rounded.LightMode else Icons.Rounded.DarkMode, if (dark) "Claro" else "Oscuro", modifier = w) {
                        vm.toggleDark(dark)
                    }
                }
                DockItem(if (vm.dockExpanded) Icons.Rounded.ExpandMore else Icons.Rounded.MoreHoriz, if (vm.dockExpanded) "Menos" else "Más", modifier = w) {
                    vm.dockExpanded = !vm.dockExpanded
                }
            }
        }
    }
}

@Composable
private fun DockSection(title: String, content: @Composable () -> Unit) {
    Text(
        title.uppercase(),
        style = MaterialTheme.typography.labelSmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(start = 10.dp, top = 6.dp, bottom = 2.dp),
        letterSpacing = 1.2.sp,
    )
    FlowRow(horizontalArrangement = Arrangement.spacedBy(2.dp)) { content() }
}

/** Botón del dock: icono en una píldora y una etiqueta corta debajo. */
@Composable
private fun DockItem(
    icon: ImageVector,
    label: String,
    enabled: Boolean = true,
    highlighted: Boolean = false,
    modifier: Modifier = Modifier.width(64.dp),
    onClick: () -> Unit,
) {
    val scheme = MaterialTheme.colorScheme
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = modifier
            .clip(RoundedCornerShape(18.dp))
            .clickable(enabled = enabled, onClick = onClick)
            .padding(vertical = 6.dp)
            .alpha(if (enabled) 1f else 0.38f),
    ) {
        Box(
            contentAlignment = Alignment.Center,
            modifier = Modifier
                .size(width = 48.dp, height = 32.dp)
                .clip(CircleShape)
                .background(if (highlighted) scheme.primaryContainer else Color.Transparent),
        ) {
            Icon(icon, contentDescription = label, tint = if (highlighted) scheme.onPrimaryContainer else scheme.onSurface)
        }
        Spacer(Modifier.height(2.dp))
        Text(
            label,
            style = MaterialTheme.typography.labelSmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            textAlign = TextAlign.Center,
        )
    }
}
