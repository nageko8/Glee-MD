/*
 * Pantalla de bienvenida (sin documento abierto), equivalente de welcome.py.
 * Solo muestra los botones: sin logo ni textos, para que quede despejada.
 *
 *  * Primera vez (sin recientes ni carpetas): Crear un .md, Abrir carpeta,
 *    Abrir archivo.
 *  * Después: Abrir archivo, Abrir carpeta y Continuar con «último.md».
 *
 * El fondo es el color sólido del tema (lo pinta GleeApp).
 */
package io.github.nageko8.gleemd.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.MenuBook
import androidx.compose.material.icons.rounded.CreateNewFolder
import androidx.compose.material.icons.rounded.FileOpen
import androidx.compose.material.icons.rounded.PostAdd
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.nageko8.gleemd.GleeViewModel

@Composable
fun Welcome(vm: GleeViewModel, actions: DockActions, modifier: Modifier = Modifier) {
    Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.widthIn(max = 420.dp).fillMaxWidth().padding(horizontal = 32.dp),
        ) {
            val last = vm.continueEntry
            if (vm.firstRun || last == null) {
                WelcomeButton(Icons.Rounded.PostAdd, "Crear un .md", primary = true) { vm.newDocument() }
                WelcomeButton(Icons.Rounded.CreateNewFolder, "Abrir carpeta") { actions.pickFolder() }
                WelcomeButton(Icons.Rounded.FileOpen, "Abrir archivo", outlined = true) { actions.pickDocument() }
            } else {
                WelcomeButton(Icons.AutoMirrored.Rounded.MenuBook, "Continuar con «${last.name}»", primary = true) { vm.openRecent(last) }
                WelcomeButton(Icons.Rounded.FileOpen, "Abrir archivo") { actions.pickDocument() }
                WelcomeButton(Icons.Rounded.CreateNewFolder, "Abrir carpeta", outlined = true) { actions.pickFolder() }
            }
        }
    }
}

@Composable
private fun WelcomeButton(
    icon: ImageVector,
    label: String,
    primary: Boolean = false,
    outlined: Boolean = false,
    onClick: () -> Unit,
) {
    val content: @Composable () -> Unit = {
        Icon(icon, null)
        Spacer(Modifier.size(10.dp))
        Text(label, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
    val modifier = Modifier.fillMaxWidth().height(56.dp)
    when {
        primary -> Button(onClick = onClick, modifier = modifier) { content() }
        outlined -> OutlinedButton(onClick = onClick, modifier = modifier) { content() }
        else -> FilledTonalButton(onClick = onClick, modifier = modifier) { content() }
    }
}
