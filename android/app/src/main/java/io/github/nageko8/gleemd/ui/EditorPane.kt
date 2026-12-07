/*
 * Editor de Markdown (modo edición), equivalente de gleemd/editor.py.
 *
 * Un BasicTextField monoespaciado con un resaltado ligero de la sintaxis
 * (encabezados, negrita, cursiva, código, enlaces, citas, listas) hecho con
 * una VisualTransformation: solo cambia cómo se pinta el texto, no el texto.
 * Deshacer y rehacer los lleva el ViewModel (EditHistory de :core).
 *
 * El cursor empieza donde se dejó (seguir donde lo dejé): el ViewModel lo
 * pone en la selección del TextFieldValue y el campo se desplaza hasta él al
 * recibir el foco.
 */
package io.github.nageko8.gleemd.ui

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.OffsetMapping
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.input.TransformedText
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.nageko8.gleemd.core.Palette

/** Colores del resaltado, sacados de la paleta. */
private data class MdColors(
    val heading: Color, val link: Color, val muted: Color, val codeBg: Color,
)

/** Resaltado de Markdown por expresiones regulares (sin tocar el texto). */
private class MarkdownHighlight(private val c: MdColors) : VisualTransformation {
    // Compose llama a filter() en cada recomposición, aunque el texto no cambie
    // (por ejemplo, al mover el cursor): se guarda el último resultado.
    private var lastText: String? = null
    private var lastResult: AnnotatedString? = null

    override fun filter(text: AnnotatedString): TransformedText {
        val result = lastResult?.takeIf { lastText == text.text } ?: highlight(text.text).also {
            lastText = text.text
            lastResult = it
        }
        return TransformedText(result, OffsetMapping.Identity)
    }

    private fun highlight(src: String): AnnotatedString = buildAnnotatedString {
        append(src)
        if (src.length > MAX_HIGHLIGHT) return@buildAnnotatedString // Documentos enormes: sin colores.
        val heading = SpanStyle(color = c.heading, fontWeight = FontWeight.Bold)
        val code = SpanStyle(background = c.codeBg, color = c.heading)
        // Bloques de código ``` ... ```: se pintan enteros y no se resalta nada dentro.
        val fenced = mutableListOf<IntRange>()
        FENCE.findAll(src).forEach { m ->
            fenced += m.range
            addStyle(SpanStyle(background = c.codeBg, color = c.muted), m.range.first, m.range.last + 1)
        }
        fun free(r: IntRange) = fenced.none { r.first in it }
        fun style(regex: Regex, s: SpanStyle, group: Int = 0) = regex.findAll(src).forEach { m ->
            val r = m.groups[group]?.range ?: return@forEach
            if (free(r)) addStyle(s, r.first, r.last + 1)
        }
        style(HEADING, heading)
        style(QUOTE, SpanStyle(color = c.muted, fontStyle = FontStyle.Italic))
        style(LIST, SpanStyle(color = c.link, fontWeight = FontWeight.Bold), 1)
        style(HR, SpanStyle(color = c.muted))
        style(BOLD, SpanStyle(fontWeight = FontWeight.Bold))
        style(ITALIC, SpanStyle(fontStyle = FontStyle.Italic))
        style(INLINE_CODE, code)
        style(LINK, SpanStyle(color = c.link))
    }

    companion object {
        /**
         * Por encima de esto, sin colores: el resaltado se calcula en el hilo
         * principal con cada cambio y con textos largos se notaría al teclear.
         */
        const val MAX_HIGHLIGHT = 30_000
        val FENCE = Regex("^```.*?^```[^\\n]*$", setOf(RegexOption.MULTILINE, RegexOption.DOT_MATCHES_ALL))
        val HEADING = Regex("^#{1,6} .*$", RegexOption.MULTILINE)
        val QUOTE = Regex("^>.*$", RegexOption.MULTILINE)
        val LIST = Regex("^\\s*([-*+]|\\d+[.)])\\s", RegexOption.MULTILINE)
        val HR = Regex("^(-{3,}|\\*{3,}|_{3,})\\s*$", RegexOption.MULTILINE)
        val BOLD = Regex("(\\*\\*|__)(?=\\S).+?(?<=\\S)\\1")
        val ITALIC = Regex("(?<![*_\\w])([*_])(?=\\S)[^*_\\n]+?(?<=\\S)\\1(?![*_\\w])")
        val INLINE_CODE = Regex("`[^`\\n]+`")
        val LINK = Regex("!?\\[[^\\]\\n]*]\\([^)\\n]*\\)|<https?://[^>\\s]+>")
    }
}

@Composable
fun EditorPane(
    value: TextFieldValue,
    onValueChange: (TextFieldValue) -> Unit,
    palette: Palette,
    modifier: Modifier = Modifier,
) {
    val colors = remember(palette) {
        MdColors(
            heading = palette.heading.toColor(), link = palette.link.toColor(), muted = palette.muted.toColor(),
            codeBg = palette.codeBg.toColor(),
        )
    }
    val transformation = remember(colors) { MarkdownHighlight(colors) }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }

    BasicTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = modifier
            .fillMaxSize()
            .padding(horizontal = 16.dp, vertical = 8.dp)
            .focusRequester(focus),
        textStyle = TextStyle(
            fontFamily = FontFamily.Monospace,
            fontSize = 15.sp,
            lineHeight = 23.sp,
            color = palette.text.toColor(),
        ),
        cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
        visualTransformation = transformation,
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
    )
}
