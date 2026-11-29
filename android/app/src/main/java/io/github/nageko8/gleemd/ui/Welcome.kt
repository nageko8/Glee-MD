/*
 * Pantalla de bienvenida (sin documento abierto), equivalente de welcome.py.
 *
 *  * Primera vez (sin recientes ni carpetas): Crear un .md, Abrir carpeta,
 *    Abrir archivo.
 *  * Después: Abrir archivo, Abrir carpeta y Continuar con «último.md».
 *
 * De fondo, unas manchas de color difuminadas con los tonos del tema.
 */
package io.github.nageko8.gleemd.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.MenuBook
import androidx.compose.material.icons.rounded.CreateNewFolder
import androidx.compose.material.icons.rounded.FileOpen
import androidx.compose.material.icons.rounded.PostAdd
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.nageko8.gleemd.GleeViewModel
import io.github.nageko8.gleemd.R

@Composable
fun Welcome(vm: GleeViewModel, actions: DockActions, modifier: Modifier = Modifier) {
    val scheme = MaterialTheme.colorScheme
    Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        // Manchas de color difuminadas (en Android 12+ con desenfoque real).
        Canvas(Modifier.fillMaxSize().blur(80.dp)) {
            drawCircle(scheme.primaryContainer.copy(alpha = 0.55f), radius = size.minDimension * 0.42f, center = Offset(size.width * 0.15f, size.height * 0.2f))
            drawCircle(scheme.tertiary.copy(alpha = 0.18f), radius = size.minDimension * 0.38f, center = Offset(size.width * 0.9f, size.height * 0.55f))
            drawCircle(scheme.secondaryContainer.copy(alpha = 0.45f), radius = size.minDimension * 0.34f, center = Offset(size.width * 0.3f, size.height * 0.92f))
        }
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.widthIn(max = 420.dp).fillMaxWidth().padding(horizontal = 32.dp),
        ) {
            Box(
                Modifier
                    .size(96.dp)
                    .clip(RoundedCornerShape(30.dp))
                    .background(Brush.linearGradient(listOf(scheme.primaryContainer, scheme.surfaceVariant, scheme.tertiaryContainer))),
                contentAlignment = Alignment.Center,
            ) {
                Image(painterResource(R.drawable.ic_launcher_foreground), contentDescription = null, modifier = Modifier.size(96.dp))
            }
            Spacer(Modifier.height(4.dp))
            Text("Glee MD", style = MaterialTheme.typography.displaySmall, fontWeight = FontWeight.SemiBold)
            Text(
                if (vm.firstRun) "Lee y escribe Markdown con tus colores. ¿Por dónde empezamos?"
                else "Hola de nuevo. Sigue donde lo dejaste o abre otra cosa.",
                style = MaterialTheme.typography.bodyLarge,
                color = scheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(12.dp))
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
