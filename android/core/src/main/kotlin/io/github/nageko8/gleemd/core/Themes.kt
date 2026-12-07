/*
 * Temas de color de Glee MD: paletas, packs, temas aleatorios, paletas del
 * usuario, contraste WCAG y CSS del documento.
 *
 * Es un port directo de gleemd/themes.py (versión de escritorio). Los números
 * de diseño son los mismos, así que un tema se ve igual en Debian y en Android,
 * y las paletas del usuario usan el mismo JSON: se pueden pasar de uno a otro.
 *
 * Diferencia conocida: los temas aleatorios usan el generador de Kotlin, así
 * que una misma semilla no da exactamente los mismos colores que en Python.
 *
 * Para añadir un tema, añade una línea a NORMAL_THEMES o PASTEL_THEMES aquí
 * Y en gleemd/themes.py (ver docs/ARQUITECTURA.md, «App Android»).
 */
package io.github.nageko8.gleemd.core

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.random.Random

/** Familias de temas (ver gleemd/themes.py). */
object Family {
    const val NORMAL = "normal"
    const val PASTEL = "pastel"
    const val RANDOM = "random"
    const val CUSTOM = "custom"
    val ALL = listOf(NORMAL, PASTEL, RANDOM, CUSTOM)
}

const val RANDOM_NORMAL_ID = "color-aleatorio"
const val RANDOM_PALETTE_ID = "paleta-aleatoria"
const val CUSTOM_PREFIX = "custom:"

/** Contraste mínimo del texto normal y del resto de textos sobre `surface`. */
const val MIN_CONTRAST_TEXT = 7.0
const val MIN_CONTRAST_OTHER = 4.5

/** Colores concretos (`#rrggbb`) de una variante clara u oscura. */
data class Palette(
    val bg: String,
    val surface: String,
    val text: String,
    val muted: String,
    val accent: String,
    val heading: String,
    val link: String,
    val codeBg: String,
    val border: String,
    val dark: Boolean,
) {
    /** Color de un rol por su nombre JSON (`bg`, `code_bg`...). */
    operator fun get(role: String): String = when (role) {
        "bg" -> bg
        "surface" -> surface
        "text" -> text
        "muted" -> muted
        "accent" -> accent
        "heading" -> heading
        "link" -> link
        "code_bg" -> codeBg
        "border" -> border
        else -> throw IllegalArgumentException("Rol desconocido: $role")
    }

    /** Copia con un color cambiado. */
    fun with(role: String, color: String): Palette {
        val c = color.lowercase()
        return when (role) {
            "bg" -> copy(bg = c)
            "surface" -> copy(surface = c)
            "text" -> copy(text = c)
            "muted" -> copy(muted = c)
            "accent" -> copy(accent = c)
            "heading" -> copy(heading = c)
            "link" -> copy(link = c)
            "code_bg" -> copy(codeBg = c)
            "border" -> copy(border = c)
            else -> throw IllegalArgumentException("Rol desconocido: $role")
        }
    }
}

/** Roles de color en el orden del editor de paletas, con su nombre visible. */
val COLOR_ROLES = listOf("bg", "surface", "text", "muted", "accent", "heading", "link", "code_bg", "border")
val COLOR_LABELS = mapOf(
    "bg" to "Fondo",
    "surface" to "Panel y superficies",
    "text" to "Texto",
    "muted" to "Texto secundario",
    "accent" to "Acento y selección",
    "heading" to "Títulos",
    "link" to "Enlaces",
    "code_bg" to "Fondo del código",
    "border" to "Bordes",
)

private val HEX_RE = Regex("^#[0-9a-fA-F]{6}$")

/** Tema con nombre del que salen una variante clara y otra oscura. */
data class Theme(
    val id: String,
    val name: String,
    val family: String,
    val hue: Double = 0.0,
    val saturation: Double = 1.0,
    val seed: Long = 0,
    val customLight: Palette? = null,
    val customDark: Palette? = null,
) {
    val isCustom: Boolean get() = family == Family.CUSTOM

    fun palette(dark: Boolean): Palette {
        if (isCustom && customLight != null && customDark != null) return if (dark) customDark else customLight
        return when (family) {
            Family.PASTEL -> palettePastel(hue, dark)
            Family.RANDOM -> paletteRandom(seed, dark)
            else -> paletteNormal(hue, dark, saturation)
        }
    }
}

val NORMAL_THEMES = listOf(
    Theme("azul", "Azul", Family.NORMAL, 215.0),
    Theme("verde", "Verde", Family.NORMAL, 140.0),
    Theme("rojo", "Rojo", Family.NORMAL, 355.0),
    Theme("naranja", "Naranja", Family.NORMAL, 26.0),
    Theme("amarillo", "Amarillo", Family.NORMAL, 46.0),
    Theme("morado", "Morado", Family.NORMAL, 275.0),
    Theme("turquesa", "Turquesa", Family.NORMAL, 178.0),
    Theme("magenta", "Magenta", Family.NORMAL, 320.0),
    Theme("grafito", "Grafito", Family.NORMAL, 215.0, saturation = 0.15),
    Theme("sepia", "Sepia", Family.NORMAL, 32.0, saturation = 0.5),
)

val PASTEL_THEMES = listOf(
    Theme("lavanda", "Lavanda", Family.PASTEL, 265.0),
    Theme("menta", "Menta", Family.PASTEL, 150.0),
    Theme("melocoton", "Melocotón", Family.PASTEL, 22.0),
    Theme("cielo", "Cielo", Family.PASTEL, 205.0),
    Theme("rosa", "Rosa", Family.PASTEL, 335.0),
    Theme("limon", "Limón", Family.PASTEL, 55.0),
)

val THEMES = NORMAL_THEMES + PASTEL_THEMES

// ------------------------------------------------------------------ colores

/** HSL → `#rrggbb`. `h` en grados; `s` y `l` de 0 a 100 (se recortan). */
fun hsl(h: Double, s: Double, l: Double): String {
    val ss = s.coerceIn(0.0, 100.0) / 100.0
    val ll = l.coerceIn(0.0, 100.0) / 100.0
    val hh = ((h % 360.0) + 360.0) % 360.0
    val c = (1 - abs(2 * ll - 1)) * ss
    val x = c * (1 - abs((hh / 60.0) % 2 - 1))
    val m = ll - c / 2
    val (r, g, b) = when {
        hh < 60 -> Triple(c, x, 0.0)
        hh < 120 -> Triple(x, c, 0.0)
        hh < 180 -> Triple(0.0, c, x)
        hh < 240 -> Triple(0.0, x, c)
        hh < 300 -> Triple(x, 0.0, c)
        else -> Triple(c, 0.0, x)
    }
    fun hex(v: Double) = ((v + m) * 255).roundToInt().coerceIn(0, 255).toString(16).padStart(2, '0')
    return "#" + hex(r) + hex(g) + hex(b)
}

/** Luminancia relativa WCAG (0 = negro, 1 = blanco). */
fun relativeLuminance(hex: String): Double {
    fun channel(c: Double) = if (c <= 0.03928) c / 12.92 else ((c + 0.055) / 1.055).pow(2.4)
    val r = channel(hex.substring(1, 3).toInt(16) / 255.0)
    val g = channel(hex.substring(3, 5).toInt(16) / 255.0)
    val b = channel(hex.substring(5, 7).toInt(16) / 255.0)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** Contraste WCAG entre dos colores (1 a 21). */
fun contrast(a: String, b: String): Double {
    val la = relativeLuminance(a)
    val lb = relativeLuminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)
}

/** Color HSL oscurecido o aclarado de 2 en 2 hasta contrastar `target` con `ref`. */
fun readable(h: Double, s: Double, l: Double, ref: String, target: Double): String {
    val step = if (relativeLuminance(ref) > 0.18) -2.0 else 2.0
    var light = l
    var color = hsl(h, s, light)
    while (contrast(color, ref) < target && light > 0.0 && light < 100.0) {
        light += step
        color = hsl(h, s, light)
    }
    return color
}

private data class Hsl(val h: Double, val s: Double, val l: Double)

private fun build(
    bg: String, surface: String, accent: String, codeBg: String, border: String,
    text: Hsl, muted: Hsl, heading: Hsl, link: Hsl, dark: Boolean,
) = Palette(
    bg = bg,
    surface = surface,
    text = readable(text.h, text.s, text.l, surface, MIN_CONTRAST_TEXT),
    muted = readable(muted.h, muted.s, muted.l, surface, MIN_CONTRAST_OTHER),
    accent = accent,
    heading = readable(heading.h, heading.s, heading.l, surface, MIN_CONTRAST_OTHER),
    link = readable(link.h, link.s, link.l, surface, MIN_CONTRAST_OTHER),
    codeBg = codeBg,
    border = border,
    dark = dark,
)

fun palettePastel(hue: Double, dark: Boolean): Palette = if (dark) {
    build(
        bg = hsl(hue, 16.0, 13.0), surface = hsl(hue, 16.0, 17.0), accent = hsl(hue, 35.0, 32.0),
        codeBg = hsl(hue, 16.0, 19.0), border = hsl(hue, 14.0, 27.0),
        text = Hsl(hue, 25.0, 88.0), muted = Hsl(hue, 12.0, 64.0),
        heading = Hsl(hue, 70.0, 82.0), link = Hsl(hue + 20, 75.0, 78.0), dark = true,
    )
} else {
    build(
        bg = hsl(hue, 70.0, 98.0), surface = hsl(hue, 50.0, 93.0), accent = hsl(hue, 60.0, 84.0),
        codeBg = hsl(hue, 45.0, 94.0), border = hsl(hue, 30.0, 84.0),
        text = Hsl(hue, 20.0, 18.0), muted = Hsl(hue, 12.0, 42.0),
        heading = Hsl(hue, 45.0, 32.0), link = Hsl(hue + 20, 55.0, 36.0), dark = false,
    )
}

fun paletteNormal(hue: Double, dark: Boolean, saturation: Double = 1.0): Palette {
    val s = saturation
    return if (dark) {
        build(
            bg = hsl(hue, 22 * s, 11.0), surface = hsl(hue, 32 * s, 17.0), accent = hsl(hue, 65 * s, 36.0),
            codeBg = hsl(hue, 22 * s, 16.0), border = hsl(hue, 22 * s, 27.0),
            text = Hsl(hue, 12 * s, 90.0), muted = Hsl(hue, 10 * s, 64.0),
            heading = Hsl(hue, 85 * s, 68.0), link = Hsl(hue + 25, 90 * s, 70.0), dark = true,
        )
    } else {
        build(
            bg = hsl(hue, 30 * s, 98.0), surface = hsl(hue, 55 * s, 88.0), accent = hsl(hue, 80 * s, 72.0),
            codeBg = hsl(hue, 35 * s, 93.0), border = hsl(hue, 40 * s, 78.0),
            text = Hsl(hue, 30 * s, 12.0), muted = Hsl(hue, 15 * s, 36.0),
            heading = Hsl(hue, 85 * s, 30.0), link = Hsl(hue + 25, 85 * s, 32.0), dark = false,
        )
    }
}

fun paletteRandom(seed: Long, dark: Boolean): Palette {
    val rnd = Random(seed)
    fun uniform(a: Double, b: Double) = a + (b - a) * rnd.nextDouble()
    val bgH = uniform(0.0, 360.0)
    val textH = uniform(0.0, 360.0)
    val headH = uniform(0.0, 360.0)
    val linkH = uniform(0.0, 360.0)
    val accH = uniform(0.0, 360.0)
    val bgS = uniform(25.0, 75.0)
    val textS = uniform(10.0, 45.0)
    val headS = uniform(55.0, 90.0)
    val linkS = uniform(60.0, 95.0)
    val accS = uniform(45.0, 85.0)
    return if (dark) {
        val bgL = uniform(9.0, 14.0)
        build(
            bg = hsl(bgH, bgS * 0.5, bgL), surface = hsl(bgH, bgS * 0.6, bgL + 5),
            accent = hsl(accH, accS * 0.7, 34.0), codeBg = hsl(bgH, bgS * 0.5, bgL + 4),
            border = hsl(bgH, bgS * 0.4, bgL + 15),
            text = Hsl(textH, textS, 89.0), muted = Hsl(textH, textS * 0.5, 66.0),
            heading = Hsl(headH, headS, 72.0), link = Hsl(linkH, linkS, 72.0), dark = true,
        )
    } else {
        val bgL = uniform(94.0, 98.0)
        build(
            bg = hsl(bgH, bgS, bgL), surface = hsl(bgH, bgS, bgL - 7),
            accent = hsl(accH, accS, 76.0), codeBg = hsl(bgH, bgS * 0.8, bgL - 3),
            border = hsl(bgH, bgS * 0.6, 80.0),
            text = Hsl(textH, textS, 13.0), muted = Hsl(textH, textS * 0.6, 36.0),
            heading = Hsl(headH, headS, 30.0), link = Hsl(linkH, linkS, 30.0), dark = false,
        )
    }
}

// ---------------------------------------------------------- temas aleatorios

fun newSeed(): Long = Random.nextLong(1, 1L shl 31)

fun randomHue(seed: Long): Double = Random(seed).nextDouble() * 360.0

/** Color normal con tono al azar. */
fun randomNormal(seed: Long = newSeed()) =
    Theme(RANDOM_NORMAL_ID, "Color aleatorio", Family.NORMAL, randomHue(seed), seed = seed)

/** Uno de los temas de PASTEL_THEMES al azar: el de la primera vez (como pick_pastel en escritorio). */
fun pickPastel(seed: Long = newSeed()): Theme = PASTEL_THEMES[Random(seed).nextInt(PASTEL_THEMES.size)]

/** Paleta con cada color al azar (botón «Aleatorizar»). */
fun randomPalette(seed: Long = newSeed()) =
    Theme(RANDOM_PALETTE_ID, "Paleta aleatoria", Family.RANDOM, seed = seed)

fun findTheme(id: String): Theme? = THEMES.firstOrNull { it.id == id }

// ------------------------------------------------------- paletas del usuario

fun customTheme(name: String, light: Palette, dark: Palette, id: String = ""): Theme =
    Theme(
        id.ifEmpty { CUSTOM_PREFIX }, name, Family.CUSTOM,
        customLight = light.copy(dark = false), customDark = dark.copy(dark = true),
    )

fun toCustom(theme: Theme, name: String? = null): Theme =
    if (theme.isCustom) theme.copy(name = name ?: theme.name)
    else customTheme(name ?: theme.name, theme.palette(false), theme.palette(true))

fun withColor(theme: Theme, dark: Boolean, role: String, color: String): Theme {
    val custom = toCustom(theme)
    return if (dark) custom.copy(customDark = custom.customDark!!.with(role, color))
    else custom.copy(customLight = custom.customLight!!.with(role, color))
}

fun paletteToJson(p: Palette): JsonObject = buildJsonObject { COLOR_ROLES.forEach { put(it, p[it]) } }

fun paletteFromJson(data: JsonElement?, dark: Boolean): Palette? {
    if (data !is JsonObject) return null
    val c = COLOR_ROLES.associateWith { role ->
        val v = (data[role] as? JsonPrimitive)?.takeIf { it.isString }?.content
        if (v == null || !HEX_RE.matches(v)) return null
        v.lowercase()
    }
    return Palette(
        c.getValue("bg"), c.getValue("surface"), c.getValue("text"), c.getValue("muted"), c.getValue("accent"),
        c.getValue("heading"), c.getValue("link"), c.getValue("code_bg"), c.getValue("border"), dark,
    )
}

/** Tema → JSON, con el mismo formato que `theme_to_dict` en Python. */
fun themeToJson(theme: Theme): JsonObject = buildJsonObject {
    put("id", theme.id)
    put("name", theme.name)
    put("family", theme.family)
    if (theme.isCustom) {
        put("light", paletteToJson(theme.customLight!!))
        put("dark", paletteToJson(theme.customDark!!))
    } else {
        put("hue", theme.hue)
        put("saturation", theme.saturation)
        put("seed", theme.seed)
    }
}

/** JSON → tema (como `theme_from_dict`). `null` si los datos no valen. */
fun themeFromJson(data: JsonElement?): Theme? {
    if (data !is JsonObject) return null
    fun str(key: String) = (data[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
    val family = str("family") ?: if ("light" in data || "dark" in data) Family.CUSTOM else return null
    val name = str("name")?.trim()
    val id = str("id") ?: ""
    if (family !in Family.ALL || name.isNullOrEmpty()) return null
    if (family == Family.CUSTOM) {
        val light = paletteFromJson(data["light"], false)
        val dark = paletteFromJson(data["dark"], true)
        if (light == null && dark == null) return null
        return customTheme(name, light ?: dark!!.copy(dark = false), dark ?: light!!.copy(dark = true), id)
    }
    findTheme(id)?.let { return it }
    val hue = (data["hue"] as? JsonPrimitive)?.doubleOrNull ?: 0.0
    val saturation = (data["saturation"] as? JsonPrimitive)?.doubleOrNull ?: 1.0
    val seed = (data["seed"] as? JsonPrimitive)?.let { it.longOrNull ?: it.doubleOrNull?.toLong() } ?: 0L
    return Theme(id.ifEmpty { family }, name, family, ((hue % 360) + 360) % 360, saturation.coerceIn(0.0, 1.0), seed)
}

// ----------------------------------------------------------------------- CSS

/**
 * CSS del documento: el de `preview_css()` de escritorio, adaptado al móvil
 * (márgenes más pequeños y ancho fluido) y con espacio abajo para el dock.
 */
fun previewCss(p: Palette): String = """
:root { color-scheme: ${if (p.dark) "dark" else "light"}; }
html, body { background: ${p.bg}; color: ${p.text}; }
body {
  font-family: "Noto Sans", Roboto, system-ui, sans-serif;
  font-size: 17px;
  line-height: 1.65;
  max-width: 820px;
  margin: 0 auto;
  padding: calc(env(safe-area-inset-top, 0px) + 72px) 20px 160px;
  word-wrap: break-word;
  -webkit-tap-highlight-color: transparent;
}
h1, h2, h3, h4, h5, h6 { color: ${p.heading}; line-height: 1.25; margin: 1.6em 0 0.6em; }
h1 { font-size: 1.9em; border-bottom: 2px solid ${p.accent}; padding-bottom: .25em; }
h2 { font-size: 1.45em; border-bottom: 1px solid ${p.border}; padding-bottom: .2em; }
h3 { font-size: 1.2em; }
body > :first-child, #glee-body > :first-child { margin-top: 0; }
a { color: ${p.link}; text-decoration: none; border-bottom: 1px dotted ${p.link}; }
p, ul, ol, blockquote, pre, table { margin: 0 0 1em; }
li + li { margin-top: .25em; }
li.task-list-item { list-style: none; margin-left: -1.3em; }
blockquote {
  margin-left: 0; padding: .4em 1em;
  border-left: 4px solid ${p.accent};
  background: ${p.surface};
  color: ${p.muted};
  border-radius: 0 12px 12px 0;
}
blockquote > :last-child { margin-bottom: 0; }
code, pre { font-family: "JetBrains Mono", "Roboto Mono", "Noto Sans Mono", monospace; font-size: .88em; }
:not(pre) > code { background: ${p.codeBg}; padding: .1em .35em; border-radius: 6px; border: 1px solid ${p.border}; }
pre { background: ${p.codeBg} !important; border: 1px solid ${p.border}; border-radius: 14px;
      padding: 12px 14px; overflow-x: auto; line-height: 1.45; }
pre code.hljs { background: transparent !important; padding: 0; }
table { border-collapse: collapse; display: block; overflow-x: auto; }
th, td { border: 1px solid ${p.border}; padding: 6px 12px; }
th { background: ${p.surface}; color: ${p.heading}; }
tr:nth-child(even) td { background: ${p.codeBg}; }
hr { border: none; border-top: 2px dashed ${p.border}; margin: 2em 0; }
img { max-width: 100%; border-radius: 10px; }
::selection { background: ${p.accent}; }
.toc { background: ${p.surface}; border-radius: 14px; padding: .5em 1em; display: inline-block; }
.footnotes { font-size: .9em; color: ${p.muted}; }
""".trimIndent()

// ------------------------------------------------- editor de paletas (avisos)

/** Contraste por debajo del cual el editor de paletas avisa (no impide guardar). */
const val WARN_TEXT = 4.5
const val WARN_OTHER = 3.0

/** Combinaciones con poco contraste, como texto para mostrar (igual que en escritorio). */
fun contrastWarnings(p: Palette): List<String> {
    val checks = listOf(Triple("text", "bg", WARN_TEXT), Triple("text", "surface", WARN_TEXT)) +
        listOf("muted", "heading", "link").map { Triple(it, "bg", WARN_OTHER) }
    return checks.mapNotNull { (fg, bg, minimum) ->
        val ratio = contrast(p[fg], p[bg])
        if (ratio < minimum) {
            "${COLOR_LABELS.getValue(fg)} sobre ${COLOR_LABELS.getValue(bg).lowercase()} (${"%.1f".format(ratio)}:1)"
        } else null
    }
}

/** Nombre inicial al editar o guardar un tema como paleta propia. */
fun suggestedName(theme: Theme): String = when {
    theme.isCustom -> theme.name
    theme.family == Family.RANDOM || theme.id == RANDOM_NORMAL_ID -> "Mi paleta"
    else -> "${theme.name} personalizado"
}

/** Texto de la vista previa del editor de paletas. */
val SAMPLE_MD = """
# Título de ejemplo

Texto normal con **negrita**, *cursiva*, un [enlace](#ejemplo) y `código`.

## Subtítulo

> Una cita, con el borde del color de acento.

- Primer elemento
- Segundo elemento

```python
def saludar(nombre):
    return f"Hola, {nombre}"
```

| Tema | Familia |
|------|---------|
| Azul | Colores |
| Menta | Pastel |
""".trimIndent()
