/*
 * Material 3 a partir de la paleta Glee activa.
 *
 * En escritorio themes.gtk_css() colorea la interfaz GTK con la paleta; aquí
 * se construye un ColorScheme de Material 3 con esos colores, así un tema de
 * Glee pinta la app entera (panel, dock, diálogos) y no solo el documento.
 *
 * Con «Color del sistema (Material You)» (Android 12+) se hace al revés: se
 * parte del esquema dinámico del sistema y se saca de él una Palette para el
 * documento, para que todo combine con el fondo de pantalla.
 */
package io.github.nageko8.gleemd.ui

import android.os.Build
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import io.github.nageko8.gleemd.core.Palette
import io.github.nageko8.gleemd.core.Theme

/** `#rrggbb` → Color. */
fun String.toColor(): Color = Color(android.graphics.Color.parseColor(this))

/** Color → `#rrggbb`. */
fun Color.toHex(): String = String.format("#%06x", toArgb() and 0xFFFFFF)

/** Esquinas grandes y redondeadas en toda la app. */
val GleeShapes = Shapes(
    extraSmall = RoundedCornerShape(8.dp),
    small = RoundedCornerShape(12.dp),
    medium = RoundedCornerShape(18.dp),
    large = RoundedCornerShape(24.dp),
    extraLarge = RoundedCornerShape(32.dp),
)

/** ColorScheme de Material 3 con los colores de una paleta Glee. */
fun Palette.toColorScheme(): ColorScheme {
    val bg = bg.toColor()
    val surface = surface.toColor()
    val text = text.toColor()
    val muted = muted.toColor()
    val accent = accent.toColor()
    val heading = heading.toColor()
    val link = link.toColor()
    val border = border.toColor()
    fun mix(f: Float) = lerp(bg, surface, f)
    return if (dark) {
        darkColorScheme(
            primary = heading, onPrimary = bg, primaryContainer = accent, onPrimaryContainer = text,
            secondary = link, onSecondary = bg, secondaryContainer = accent, onSecondaryContainer = text,
            tertiary = link, onTertiary = bg, tertiaryContainer = accent, onTertiaryContainer = text,
            background = bg, onBackground = text, surface = bg, onSurface = text,
            surfaceVariant = surface, onSurfaceVariant = muted, surfaceTint = heading,
            outline = border, outlineVariant = border,
            surfaceContainerLowest = mix(0f), surfaceContainerLow = mix(0.35f), surfaceContainer = mix(0.6f),
            surfaceContainerHigh = mix(0.85f), surfaceContainerHighest = surface,
            inverseSurface = text, inverseOnSurface = bg, inversePrimary = accent,
        )
    } else {
        lightColorScheme(
            primary = heading, onPrimary = bg, primaryContainer = accent, onPrimaryContainer = text,
            secondary = link, onSecondary = bg, secondaryContainer = accent, onSecondaryContainer = text,
            tertiary = link, onTertiary = bg, tertiaryContainer = accent, onTertiaryContainer = text,
            background = bg, onBackground = text, surface = bg, onSurface = text,
            surfaceVariant = surface, onSurfaceVariant = muted, surfaceTint = heading,
            outline = border, outlineVariant = border,
            surfaceContainerLowest = mix(0f), surfaceContainerLow = mix(0.35f), surfaceContainer = mix(0.6f),
            surfaceContainerHigh = mix(0.85f), surfaceContainerHighest = surface,
            inverseSurface = text, inverseOnSurface = bg, inversePrimary = accent,
        )
    }
}

/** Paleta del documento a partir de un esquema de Material (color dinámico). */
fun ColorScheme.toPalette(dark: Boolean) = Palette(
    bg = surface.toHex(),
    surface = surfaceContainerHigh.toHex(),
    text = onSurface.toHex(),
    muted = onSurfaceVariant.toHex(),
    accent = primaryContainer.toHex(),
    heading = primary.toHex(),
    link = tertiary.toHex(),
    codeBg = surfaceContainer.toHex(),
    border = outlineVariant.toHex(),
    dark = dark,
)

val dynamicColorAvailable: Boolean get() = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S

/** Esquema de la interfaz y paleta del documento para el tema y el modo actuales. */
@Composable
fun rememberGleeColors(theme: Theme, dark: Boolean, dynamic: Boolean): Pair<ColorScheme, Palette> {
    val context = LocalContext.current
    return remember(theme, dark, dynamic) {
        if (dynamic && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val scheme = if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
            scheme to scheme.toPalette(dark)
        } else {
            val palette = theme.palette(dark)
            palette.toColorScheme() to palette
        }
    }
}
