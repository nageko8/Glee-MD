// Pruebas de :core: las mismas ideas que tests/test_core.py de escritorio.
package io.github.nageko8.gleemd.core

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class ThemesTest {
    private fun assertReadable(p: Palette) {
        for (bg in listOf(p.bg, p.surface)) {
            assertTrue(contrast(p.text, bg) >= MIN_CONTRAST_TEXT, "texto ${p.text} sobre $bg")
            for (c in listOf(p.heading, p.link, p.muted)) {
                assertTrue(contrast(c, bg) >= MIN_CONTRAST_OTHER, "$c sobre $bg")
            }
        }
    }

    @Test fun hslColoresBasicos() {
        assertEquals("#ff0000", hsl(0.0, 100.0, 50.0))
        assertEquals("#00ff00", hsl(120.0, 100.0, 50.0))
        assertEquals("#0000ff", hsl(240.0, 100.0, 50.0))
        assertEquals("#ffffff", hsl(0.0, 0.0, 100.0))
        assertEquals("#000000", hsl(77.0, 50.0, 0.0))
    }

    @Test fun contrasteDeReferencia() {
        assertEquals(21.0, contrast("#000000", "#ffffff"), 0.01)
        assertEquals(1.0, contrast("#777777", "#777777"), 0.0001)
    }

    @Test fun temasFijosLegibles() {
        for (t in THEMES) for (dark in listOf(false, true)) assertReadable(t.palette(dark))
    }

    @Test fun temasAleatoriosLegiblesYDeterministas() {
        for (seed in 1L..300L) for (dark in listOf(false, true)) {
            assertReadable(randomPalette(seed).palette(dark))
            assertReadable(randomNormal(seed).palette(dark))
        }
        assertEquals(randomPalette(42).palette(true), randomPalette(42).palette(true))
    }

    @Test fun idsUnicos() {
        assertEquals(THEMES.size, THEMES.map { it.id }.toSet().size)
    }

    @Test fun jsonIdaYVuelta() {
        for (t in THEMES + randomPalette(7) + toCustom(findTheme("menta")!!, "Mía")) {
            val back = themeFromJson(themeToJson(t))
            assertNotNull(back)
            assertEquals(t.palette(false), back.palette(false))
            assertEquals(t.palette(true), back.palette(true))
        }
    }

    @Test fun jsonDeEscritorioCompatible() {
        // Una paleta exportada por la versión de Debian con una sola variante.
        val text = """{"name": "Otoño", "light": {"bg": "#FFF8F0", "surface": "#f5e6d3", "text": "#2b1d0e",
            "muted": "#6b5444", "accent": "#e8b27d", "heading": "#8a3b12", "link": "#9c4a1a",
            "code_bg": "#f8ecdf", "border": "#d9bfa3"}}"""
        val t = themeFromJson(Json.parseToJsonElement(text))
        assertNotNull(t)
        assertTrue(t.isCustom)
        assertEquals("#fff8f0", t.palette(true).bg)
        assertTrue(t.palette(true).dark)
    }

    @Test fun jsonMaloDevuelveNull() {
        assertNull(themeFromJson(Json.parseToJsonElement("[1,2]")))
        assertNull(themeFromJson(Json.parseToJsonElement("""{"family":"normal","name":""}""")))
        assertNull(themeFromJson(Json.parseToJsonElement("""{"name":"x","light":{"bg":"rojo"}}""")))
    }

    @Test fun primeraVezUnPastelDelPack() {
        for (seed in 1L..29L) assertTrue(pickPastel(seed) in PASTEL_THEMES)
        assertEquals(pickPastel(3), pickPastel(3))
        assertTrue((1L..59L).map { pickPastel(it).id }.toSet().size > 1)
    }

    @Test fun withColorCreaPaletaPropia() {
        val t = withColor(findTheme("azul")!!, dark = true, role = "link", color = "#ABCDEF")
        assertTrue(t.isCustom)
        assertEquals("#abcdef", t.palette(true).link)
        assertEquals(findTheme("azul")!!.palette(false), t.palette(false))
    }
}

class MarkdownTest {
    @Test fun funcionesBasicas() {
        val html = Markdown.toHtml(
            "# Título\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n~~no~~ https://example.com\n\n" +
                "- [x] hecho\n\nNota[^1]\n\n[^1]: pie\n\n```python\nprint(1)\n```\n"
        )
        assertTrue("<h1 id=\"título\"" in html || "<h1 id=\"titulo\"" in html, html)
        assertTrue("<table>" in html)
        assertTrue("<del>no</del>" in html)
        assertTrue("href=\"https://example.com\"" in html)
        assertTrue("type=\"checkbox\"" in html)
        assertTrue("footnote" in html)
        assertTrue("class=\"language-python\"" in html)
    }

    @Test fun indiceToc() {
        val html = Markdown.toHtml("[TOC]\n\n# Uno\n\n## Dos dos\n")
        assertTrue("class=\"toc\"" in html, html)
        assertTrue("href=\"#dos-dos\"" in html, html)
        assertTrue("id=\"dos-dos\"" in html, html)
    }

    @Test fun titulosConIdsDelHtml() {
        val (html, headings) = Markdown.convert(
            "[TOC]\n\n# Uno\n\nTexto.\n\n### Tres & *más* `código`\n\n## Uno\n\n```\n# no es título\n```\n",
        )
        assertEquals(listOf(1, 3, 2), headings.map { it.level })
        assertEquals("Uno", headings[0].title)
        assertEquals("Tres & más código", headings[1].title)
        assertTrue(headings[0].id != headings[2].id)
        for (h in headings) {
            assertTrue("id=\"${h.id}\"" in html, html)
            assertTrue("href=\"#${escape(h.id)}\"" in html, html)
        }
        assertEquals(emptyList<HeadingInfo>(), Markdown.headings("Solo un párrafo."))
    }

    @Test fun documentoAvisaDelTituloActual() {
        val doc = render("# Hola", findTheme("azul")!!.palette(false))
        assertTrue("bridge.onHeading" in doc)
        assertTrue("window.gleeGoTo" in doc)
    }

    @Test fun bloquesMermaid() {
        val html = Markdown.toHtml("```mermaid\ngraph TD\n  A-->B & <x>\n```\n\n```kotlin\nval x = 1\n```\n")
        assertTrue("<pre class=\"mermaid\">graph TD\n  A--&gt;B &amp; &lt;x&gt;\n</pre>" in html)
        assertTrue("language-kotlin" in html)
        assertTrue("language-mermaid" !in html)
    }

    @Test fun documentoCargaMermaidConColoresDelTema() {
        val p = findTheme("azul")!!.palette(true)
        val doc = render("hola", p)
        assertTrue("mermaid.min.js" in doc)
        val config = Json.parseToJsonElement(mermaidConfig(p)) as JsonObject
        val vars = config["themeVariables"] as JsonObject
        assertEquals("\"${p.accent}\"", vars["primaryColor"].toString())
        assertEquals("true", vars["darkMode"].toString())
        assertEquals("\"strict\"", config["securityLevel"].toString())
    }

    @Test fun documentoSeActualizaSinRecargar() {
        val doc = render("hola", findTheme("azul")!!.palette(false))
        assertTrue("<main id=\"glee-body\">" in doc)
        assertTrue("window.gleeSetBody" in doc)
        assertTrue("window.gleeRestore" in doc)
    }

    @Test fun documentoConTemaYScroll() {
        val p = findTheme("azul")!!.palette(false)
        val doc = render("hola <b>", p, "a<b>.md", 0.5)
        assertTrue(p.bg in doc)
        assertTrue("var target = 0.5;" in doc)
        assertTrue("<title>a&lt;b&gt;.md</title>" in doc)
        assertTrue("hljs-light.css" in doc)
        assertTrue("hljs-dark.css" in render("x", p.copy(dark = true)))
    }

    @Test fun soloSeEjecutanLosScriptsDeLaApp() {
        val p = findTheme("azul")!!.palette(false)
        val doc = render("<script>alert(1)</script>\n\n<img src=x onerror=alert(2)>", p)
        val nonce = Regex("'nonce-([^']+)'").find(doc)!!.groupValues[1]
        assertTrue("Content-Security-Policy" in doc)
        assertTrue("connect-src 'none'" in doc)
        assertTrue("script-src 'nonce-$nonce'" in doc)
        // Los dos scripts de la app llevan el nonce; el del documento no.
        assertEquals(2, doc.windowed("<script nonce=\"$nonce\"".length).count { it == "<script nonce=\"$nonce\"" })
        assertTrue("<script>alert(1)</script>" in doc)
        // Cada documento tiene un nonce distinto.
        assertTrue(nonce !in render("x", p))
    }
}

class PositionsTest {
    @Test fun idaYVuelta() {
        val book = PositionBook()
        assertNull(book["content://a"])
        book.set("content://a", scroll = 0.25, cursor = 10)
        book.set("content://a", cursor = 12)
        val again = PositionBook.fromJson(book.toJson())
        assertEquals(Position(0.25, 12, again["content://a"]!!.t), again["content://a"])
        again.rename("content://a", "content://b")
        assertNull(again["content://a"])
        assertEquals(0.25, again["content://b"]!!.scroll)
    }

    @Test fun seQuedaConLasMasRecientes() {
        var now = 0L
        val book = PositionBook(maxItems = 3, clock = { now++ })
        for (k in listOf("a", "b", "c", "d", "e")) book.set(k, scroll = 0.1)
        assertEquals(setOf("c", "d", "e"), book.keys)
    }

    @Test fun toleraJsonMalo() {
        assertEquals(0, PositionBook.fromJson("{roto").size)
        assertEquals(0, PositionBook.fromJson("[1]").size)
        val book = PositionBook.fromJson("""{"ok": {"scroll": 3, "cursor": -4, "t": 1}, "mal": {"scroll": "x"}, "n": 5}""")
        assertEquals(setOf("ok"), book.keys)
        assertEquals(1.0, book["ok"]!!.scroll)
        assertEquals(0, book["ok"]!!.cursor)
    }
}

class EditHistoryTest {
    @Test fun agrupaYDeshace() {
        var now = 0L
        val h = EditHistory(clock = { now })
        val s0 = Snapshot("", 0, 0)
        h.record(s0, "h")
        now += 100
        h.record(Snapshot("h", 1, 1), "ho")       // mismo paso
        now += 100
        h.record(Snapshot("ho", 2, 2), "ho ")     // palabra nueva: paso nuevo
        now += 2000
        h.record(Snapshot("ho ", 3, 3), "ho m")   // pausa larga: paso nuevo
        var cur = Snapshot("ho m", 4, 4)
        cur = h.undo(cur)!!
        assertEquals("ho ", cur.text)
        cur = h.undo(cur)!!
        assertEquals("ho", cur.text)
        cur = h.undo(cur)!!
        assertEquals("", cur.text)
        assertNull(h.undo(cur))
        cur = h.redo(cur)!!
        assertEquals("ho", cur.text)
        h.record(cur, "hoy")
        assertNull(h.redo(Snapshot("hoy", 3, 3)))
    }

    @Test fun limitaLosCaracteres() {
        var now = 0L
        val h = EditHistory(clock = { now }, maxChars = 25)
        var text = ""
        for (i in 0 until 10) {
            now += 2000  // Un paso nuevo cada vez.
            val next = text + "x"
            h.record(Snapshot(text, text.length, text.length), next)
            text = next
        }
        // Pasos guardados: "", "x", ..., "xxxxxxxxx" (45 caracteres). Con el
        // límite de 25 solo quedan los más nuevos.
        var cur = Snapshot(text, text.length, text.length)
        var steps = 0
        while (true) {
            cur = h.undo(cur) ?: break
            steps++
        }
        assertEquals(3, steps)  // 9 + 8 + 7 = 24 ≤ 25
        assertEquals("xxxxxxx", cur.text)
    }
}
