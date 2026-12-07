/*
 * Hoja de temas, equivalente de themes_dialog.py y palette_editor.py.
 *
 *  * Colores y Pastel: tarjetas con una miniatura del tema. En el móvil un
 *    toque aplica el tema directamente (se ve al momento detrás de la hoja).
 *  * Aleatorizar: paleta con cada color al azar, siempre legible.
 *  * Mis paletas: Guardar el tema actual, Editar sus colores (variantes clara y
 *    oscura, con aviso de contraste y vista previa), Importar y, manteniendo
 *    pulsada una tarjeta, Exportar o Eliminar. El JSON es el mismo que en
 *    escritorio.
 *  * Color del sistema (Material You), en Android 12 o posterior.
 */
@file:OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)

package io.github.nageko8.gleemd.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.FileUpload
import androidx.compose.material.icons.rounded.Save
import androidx.compose.material.icons.rounded.Shuffle
import androidx.compose.material.icons.rounded.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SecondaryTabRow
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import io.github.nageko8.gleemd.GleeViewModel
import io.github.nageko8.gleemd.core.COLOR_LABELS
import io.github.nageko8.gleemd.core.COLOR_ROLES
import io.github.nageko8.gleemd.core.NORMAL_THEMES
import io.github.nageko8.gleemd.core.PASTEL_THEMES
import io.github.nageko8.gleemd.core.Palette
import io.github.nageko8.gleemd.core.SAMPLE_MD
import io.github.nageko8.gleemd.core.Theme
import io.github.nageko8.gleemd.core.contrastWarnings
import io.github.nageko8.gleemd.core.hsl
import io.github.nageko8.gleemd.core.randomPalette
import io.github.nageko8.gleemd.core.render
import io.github.nageko8.gleemd.core.suggestedName
import io.github.nageko8.gleemd.core.toCustom
import io.github.nageko8.gleemd.core.withColor

interface ThemeActions {
    fun importPalette()
    fun exportPalette(theme: Theme)
}

@Composable
fun ThemesSheet(vm: GleeViewModel, dark: Boolean, actions: ThemeActions) {
    val sheet = rememberModalBottomSheetState(skipPartiallyExpanded = false)
    var editing by remember { mutableStateOf<Theme?>(null) }
    var naming by remember { mutableStateOf<Theme?>(null) }
    val current = vm.theme
    val dynamic = vm.settings.dynamicColor && dynamicColorAvailable

    ModalBottomSheet(
        onDismissRequest = { vm.themesOpen = false },
        sheetState = sheet,
        containerColor = MaterialTheme.colorScheme.surfaceContainerLow.copy(alpha = 0.97f),
        contentColor = MaterialTheme.colorScheme.onSurface,
    ) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
            Row(Modifier.padding(horizontal = 24.dp), verticalAlignment = Alignment.CenterVertically) {
                Text("Temas", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
                AssistChip(onClick = { vm.toggleDark(dark) }, label = { Text(if (dark) "Modo claro" else "Modo oscuro") })
            }
            if (dynamicColorAvailable) {
                Row(
                    Modifier.fillMaxWidth().clickable { vm.setDynamicColor(!vm.settings.dynamicColor) }.padding(horizontal = 24.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text("Color del sistema", style = MaterialTheme.typography.titleSmall)
                        Text("Material You: colores sacados de tu fondo de pantalla", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Switch(checked = vm.settings.dynamicColor, onCheckedChange = { vm.setDynamicColor(it) })
                }
            }
            val pick: (Theme) -> Unit = { t ->
                if (dynamic) vm.setDynamicColor(false)
                vm.applyTheme(t)
            }
            ThemeRow("Colores", NORMAL_THEMES, current, dark, dynamic, pick)
            ThemeRow("Pastel", PASTEL_THEMES, current, dark, dynamic, pick)

            SectionTitle("Aleatoria")
            Row(Modifier.padding(horizontal = 24.dp), verticalAlignment = Alignment.CenterVertically) {
                if (current.family == io.github.nageko8.gleemd.core.Family.RANDOM) {
                    ThemeCard(current, dark, selected = !dynamic) { pick(current) }
                    Spacer(Modifier.width(12.dp))
                }
                FilledTonalButton(onClick = { pick(randomPalette()) }) {
                    Icon(Icons.Rounded.Shuffle, null)
                    Spacer(Modifier.width(8.dp))
                    Text("Aleatorizar")
                }
            }

            SectionTitle("Mis paletas")
            if (vm.palettes.isEmpty()) {
                Text(
                    "Guarda el tema actual o una buena paleta aleatoria para tenerla aquí.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(horizontal = 24.dp),
                )
            } else {
                LazyRow(contentPadding = PaddingValues(horizontal = 24.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    items(vm.palettes, key = { it.id }) { t ->
                        var menu by remember { mutableStateOf(false) }
                        Box {
                            ThemeCard(t, dark, selected = !dynamic && current.id == t.id, onLongClick = { menu = true }) { pick(t) }
                            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                                DropdownMenuItem(text = { Text("Exportar…") }, onClick = { menu = false; actions.exportPalette(t) })
                                DropdownMenuItem(text = { Text("Eliminar") }, onClick = { menu = false; vm.deletePalette(t) })
                            }
                        }
                    }
                }
            }
            Row(
                Modifier.padding(horizontal = 24.dp, vertical = 12.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                FilledTonalButton(onClick = { naming = current }, contentPadding = PaddingValues(horizontal = 14.dp)) {
                    Icon(Icons.Rounded.Save, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("Guardar…")
                }
                FilledTonalButton(onClick = { editing = current }, contentPadding = PaddingValues(horizontal = 14.dp)) {
                    Icon(Icons.Rounded.Edit, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("Editar…")
                }
                FilledTonalButton(onClick = { actions.importPalette() }, contentPadding = PaddingValues(horizontal = 14.dp)) {
                    Icon(Icons.Rounded.FileUpload, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("Importar")
                }
            }
        }
    }

    naming?.let { t ->
        NameDialog(initial = suggestedName(t), onDismiss = { naming = null }) { name ->
            naming = null
            vm.savePalette(t, name)
        }
    }
    editing?.let { t ->
        PaletteEditor(t, startDark = dark, onDismiss = { editing = null }) { edited, name ->
            editing = null
            vm.savePalette(edited, name)
        }
    }
}

@Composable
private fun SectionTitle(text: String) {
    Text(
        text,
        style = MaterialTheme.typography.titleSmall,
        color = MaterialTheme.colorScheme.primary,
        modifier = Modifier.padding(start = 24.dp, top = 20.dp, bottom = 10.dp),
    )
}

@Composable
private fun ThemeRow(title: String, themes: List<Theme>, current: Theme, dark: Boolean, dynamic: Boolean, pick: (Theme) -> Unit) {
    SectionTitle(title)
    LazyRow(contentPadding = PaddingValues(horizontal = 24.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        items(themes, key = { it.id }) { t -> ThemeCard(t, dark, selected = !dynamic && current.id == t.id) { pick(t) } }
    }
}

/** Miniatura de un tema: un «documento» con sus colores y una fila de muestras. */
@Composable
private fun ThemeCard(theme: Theme, dark: Boolean, selected: Boolean, onLongClick: (() -> Unit)? = null, onClick: () -> Unit) {
    val p = remember(theme, dark) { theme.palette(dark) }
    val scheme = MaterialTheme.colorScheme
    Column(
        Modifier
            .width(116.dp)
            .clip(RoundedCornerShape(22.dp))
            .combinedClickable(onClick = onClick, onLongClick = onLongClick)
            .padding(4.dp),
    ) {
        Box(
            Modifier
                .fillMaxWidth()
                .height(84.dp)
                .clip(RoundedCornerShape(18.dp))
                .background(p.bg.toColor())
                .border(
                    if (selected) BorderStroke(3.dp, scheme.primary) else BorderStroke(1.dp, p.border.toColor()),
                    RoundedCornerShape(18.dp),
                )
                .padding(10.dp),
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text("Aa", color = p.heading.toColor(), fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium)
                Box(Modifier.fillMaxWidth(0.9f).height(4.dp).clip(CircleShape).background(p.text.toColor().copy(alpha = 0.7f)))
                Box(Modifier.fillMaxWidth(0.6f).height(4.dp).clip(CircleShape).background(p.link.toColor()))
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    listOf(p.surface, p.accent, p.codeBg).forEach {
                        Box(Modifier.size(12.dp).clip(CircleShape).background(it.toColor()).border(1.dp, p.border.toColor(), CircleShape))
                    }
                }
            }
            if (selected) {
                Icon(
                    Icons.Rounded.Check, null, tint = scheme.onPrimary,
                    modifier = Modifier.align(Alignment.TopEnd).size(20.dp).clip(CircleShape).background(scheme.primary).padding(2.dp),
                )
            }
        }
        Text(
            theme.name, style = MaterialTheme.typography.labelLarge, maxLines = 1, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(start = 6.dp, top = 6.dp),
        )
    }
}

@Composable
private fun NameDialog(initial: String, onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var name by remember { mutableStateOf(initial) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Guardar paleta") },
        text = { OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Nombre") }, singleLine = true) },
        confirmButton = { TextButton(enabled = name.isNotBlank(), onClick = { onSave(name.trim()) }) { Text("Guardar") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
    )
}

// ------------------------------------------------------------ editor de paletas

/**
 * Editor de los colores de una paleta (variantes clara y oscura por separado),
 * con vista previa en directo y aviso si algún texto queda con poco contraste.
 */
@Composable
private fun PaletteEditor(theme: Theme, startDark: Boolean, onDismiss: () -> Unit, onSave: (Theme, String) -> Unit) {
    var edited by remember { mutableStateOf(toCustom(theme)) }
    var dark by remember { mutableStateOf(startDark) }
    var name by remember { mutableStateOf(suggestedName(theme)) }
    var role by remember { mutableStateOf<String?>(null) }
    val p = edited.palette(dark)
    val warnings = remember(p) { contrastWarnings(p) }

    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(
            shape = RoundedCornerShape(28.dp),
            color = MaterialTheme.colorScheme.surfaceContainerHigh,
            modifier = Modifier.padding(16.dp).fillMaxWidth().heightIn(max = 760.dp),
        ) {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(vertical = 20.dp)) {
                Text("Editar paleta", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.padding(horizontal = 24.dp))
                OutlinedTextField(
                    value = name, onValueChange = { name = it }, label = { Text("Nombre") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 12.dp),
                )
                SecondaryTabRow(selectedTabIndex = if (dark) 1 else 0, containerColor = Color.Transparent) {
                    Tab(selected = !dark, onClick = { dark = false }, text = { Text("Claro") })
                    Tab(selected = dark, onClick = { dark = true }, text = { Text("Oscuro") })
                }
                // Vista previa con el mismo renderizado que los documentos.
                ReaderView(
                    // Página fija: cada paleta es una página entera (sin gleeSetBody).
                    page = remember(p) { render(SAMPLE_MD, p, "Vista previa").let { ReaderPage(p, it, "", "") } },
                    baseUrl = "https://gleemd.local/doc/",
                    modifier = Modifier.fillMaxWidth().height(220.dp).padding(horizontal = 16.dp, vertical = 12.dp).clip(RoundedCornerShape(18.dp)),
                )
                for (r in COLOR_ROLES) {
                    Row(
                        Modifier.fillMaxWidth().clickable { role = r }.padding(horizontal = 24.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Box(Modifier.size(32.dp).clip(CircleShape).background(p[r].toColor()).border(1.dp, MaterialTheme.colorScheme.outline, CircleShape))
                        Spacer(Modifier.width(16.dp))
                        Text(COLOR_LABELS.getValue(r), modifier = Modifier.weight(1f))
                        Text(p[r], fontFamily = FontFamily.Monospace, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                if (warnings.isNotEmpty()) {
                    Row(Modifier.padding(horizontal = 24.dp, vertical = 8.dp), verticalAlignment = Alignment.Top) {
                        Icon(Icons.Rounded.Warning, null, tint = MaterialTheme.colorScheme.error)
                        Spacer(Modifier.width(8.dp))
                        Text(
                            "Poco contraste: " + warnings.joinToString("; "),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.error,
                        )
                    }
                }
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), horizontalArrangement = Arrangement.End) {
                    TextButton(onClick = onDismiss) { Text("Cancelar") }
                    Spacer(Modifier.width(8.dp))
                    Button(enabled = name.isNotBlank(), onClick = { onSave(edited, name.trim()) }) { Text("Guardar") }
                }
            }
        }
    }

    role?.let { r ->
        ColorPicker(initial = p[r], title = COLOR_LABELS.getValue(r), onDismiss = { role = null }) { color ->
            role = null
            edited = withColor(edited, dark, r, color)
        }
    }
}

/** HSL (0-360, 0-100, 0-100) de un color `#rrggbb`. */
private fun hexToHsl(hex: String): Triple<Float, Float, Float> {
    val r = hex.substring(1, 3).toInt(16) / 255f
    val g = hex.substring(3, 5).toInt(16) / 255f
    val b = hex.substring(5, 7).toInt(16) / 255f
    val max = maxOf(r, g, b)
    val min = minOf(r, g, b)
    val l = (max + min) / 2
    if (max == min) return Triple(0f, 0f, l * 100)
    val d = max - min
    val s = if (l > 0.5f) d / (2 - max - min) else d / (max + min)
    val h = when (max) {
        r -> ((g - b) / d + (if (g < b) 6 else 0))
        g -> ((b - r) / d + 2)
        else -> ((r - g) / d + 4)
    } * 60
    return Triple(h, s * 100, l * 100)
}

private val HEX = Regex("^#[0-9a-fA-F]{6}$")

/** Selector de color con tono, saturación y luminosidad, o el código #rrggbb. */
@Composable
private fun ColorPicker(initial: String, title: String, onDismiss: () -> Unit, onPick: (String) -> Unit) {
    val start = remember { hexToHsl(initial) }
    var h by remember { mutableFloatStateOf(start.first) }
    var s by remember { mutableFloatStateOf(start.second) }
    var l by remember { mutableFloatStateOf(start.third) }
    var hexText by remember { mutableStateOf(initial) }
    val color = if (HEX.matches(hexText)) hexText.lowercase() else hsl(h.toDouble(), s.toDouble(), l.toDouble())
    fun fromSliders() {
        hexText = hsl(h.toDouble(), s.toDouble(), l.toDouble())
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column {
                Box(Modifier.fillMaxWidth().height(56.dp).clip(RoundedCornerShape(16.dp)).background(color.toColor()))
                Spacer(Modifier.height(12.dp))
                Text("Tono", style = MaterialTheme.typography.labelMedium)
                Slider(value = h, onValueChange = { h = it; fromSliders() }, valueRange = 0f..360f)
                Text("Saturación", style = MaterialTheme.typography.labelMedium)
                Slider(value = s, onValueChange = { s = it; fromSliders() }, valueRange = 0f..100f)
                Text("Luminosidad", style = MaterialTheme.typography.labelMedium)
                Slider(value = l, onValueChange = { l = it; fromSliders() }, valueRange = 0f..100f)
                OutlinedTextField(
                    value = hexText,
                    onValueChange = { text ->
                        hexText = text.trim()
                        if (HEX.matches(hexText)) hexToHsl(hexText).let { (a, b, c) -> h = a; s = b; l = c }
                    },
                    label = { Text("Código") },
                    singleLine = true,
                    isError = !HEX.matches(hexText),
                    keyboardOptions = KeyboardOptions.Default,
                )
            }
        },
        confirmButton = { TextButton(enabled = HEX.matches(hexText), onClick = { onPick(hexText.lowercase()) }) { Text("Aceptar") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
    )
}
