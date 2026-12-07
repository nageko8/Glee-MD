/*
 * Markdown → documento HTML completo para el WebView de la app.
 *
 * Equivalente de gleemd/renderer.py. En escritorio se usa Python-Markdown; aquí,
 * commonmark-java con las extensiones más parecidas:
 *
 *  * tablas, tachado, autoenlaces y casillas `- [ ]` (estilo GitHub),
 *  * notas al pie,
 *  * ids en los encabezados (enlaces `#ancla`) y la marca `[TOC]`, que se
 *    sustituye por un índice de los encabezados.
 *
 * El resaltado de código lo hace highlight.js dentro del WebView (en
 * escritorio, Pygments): buildDocument() enlaza el script y su CSS.
 *
 * Seguridad: el HTML dentro del Markdown se respeta (como en escritorio), pero
 * una Content-Security-Policy solo deja ejecutar los scripts de la app (con un
 * nonce aleatorio por documento) y prohíbe fetch/XHR. Así un .md descargado no
 * puede ejecutar JavaScript, leer otros archivos de la carpeta ni enviarlos fuera.
 *
 * Seguir donde lo dejé: el documento lleva incrustada la posición de lectura
 * (fracción 0-1 del recorrido, así sirve aunque se gire la pantalla o cambie
 * el tamaño de letra) y un script que la restaura y avisa de cada cambio a la
 * app por el puente `GleeBridge` (ver ReaderView.kt).
 *
 * Índice: Markdown.convert() devuelve también los títulos (HeadingInfo, con los
 * mismos ids que el HTML). El script avisa por `GleeBridge.onHeading` del título
 * de la sección que se lee y define `gleeGoTo(id)` para saltar a uno.
 *
 * Sin recargar: el cuerpo va en `<main id="glee-body">`. Al escribir, la app
 * llama a `gleeSetBody(html)`, que cambia solo el cuerpo (sin recargar la
 * página, volver a cargar highlight.js ni moverse), y `gleeRestore(f)` lleva a
 * la fracción `f` (un WebView nuevo, por ejemplo al entrar en edición).
 */
package io.github.nageko8.gleemd.core

import org.commonmark.Extension
import org.commonmark.ext.autolink.AutolinkExtension
import org.commonmark.ext.footnotes.FootnotesExtension
import org.commonmark.ext.gfm.strikethrough.StrikethroughExtension
import org.commonmark.ext.gfm.tables.TablesExtension
import org.commonmark.ext.heading.anchor.HeadingAnchorExtension
import org.commonmark.ext.heading.anchor.IdGenerator
import org.commonmark.ext.task.list.items.TaskListItemsExtension
import org.commonmark.node.AbstractVisitor
import org.commonmark.node.Code
import org.commonmark.node.Heading
import org.commonmark.node.HtmlBlock
import org.commonmark.node.Node
import org.commonmark.node.Paragraph
import org.commonmark.node.Text
import org.commonmark.parser.Parser
import org.commonmark.renderer.html.HtmlRenderer

/** Un título del documento: nivel (1 = `#`), texto plano e id en el HTML. */
data class HeadingInfo(val level: Int, val title: String, val id: String)

object Markdown {
    private val extensions: List<Extension> = listOf(
        TablesExtension.create(),
        StrikethroughExtension.create(),
        AutolinkExtension.create(),
        HeadingAnchorExtension.create(),
        TaskListItemsExtension.create(),
        FootnotesExtension.create(),
    )
    private val parser: Parser = Parser.builder().extensions(extensions).build()
    private val renderer: HtmlRenderer = HtmlRenderer.builder().extensions(extensions).build()

    /** Markdown → HTML del cuerpo (sin `<html>` ni `<head>`). */
    fun toHtml(text: String): String = convert(text).first

    /**
     * Markdown → HTML del cuerpo y títulos del documento (para el índice del
     * panel). Los ids de los títulos son los mismos que lleva el HTML.
     */
    fun convert(text: String): Pair<String, List<HeadingInfo>> {
        val document = parser.parse(text)
        val headings = replaceToc(document)
        return renderer.render(document) to headings
    }

    /** Solo los títulos de [text]. */
    fun headings(text: String): List<HeadingInfo> = convert(text).second

    /**
     * Sustituye cada párrafo que solo contiene `[TOC]` por un índice de
     * encabezados. Devuelve los títulos del documento.
     */
    private fun replaceToc(document: Node): List<HeadingInfo> {
        val nodes = mutableListOf<Heading>()
        val tocs = mutableListOf<Paragraph>()
        document.accept(object : AbstractVisitor() {
            override fun visit(heading: Heading) {
                nodes += heading
            }

            override fun visit(paragraph: Paragraph) {
                val only = paragraph.firstChild
                if (only is Text && only.next == null && only.literal.trim() == "[TOC]") tocs += paragraph
                else visitChildren(paragraph)
            }
        })
        // Los mismos ids que pone HeadingAnchorExtension (mismo generador y orden).
        val ids = IdGenerator.builder().build()
        val headings = nodes.map { h ->
            val title = plainText(h)
            HeadingInfo(h.level, title, ids.generateId(title))
        }
        if (tocs.isEmpty()) return headings
        val html = buildString {
            append("<div class=\"toc\"><ul>")
            for (h in headings) {
                append("<li style=\"margin-left:${(h.level - 1) * 1.2}em\"><a href=\"#")
                append(escape(h.id)).append("\">").append(escape(h.title)).append("</a></li>")
            }
            append("</ul></div>")
        }
        for (p in tocs) {
            val block = HtmlBlock()
            block.literal = html
            p.insertBefore(block)
            p.unlink()
        }
        return headings
    }

    private fun plainText(node: Node): String = buildString {
        var child = node.firstChild
        while (child != null) {
            when (child) {
                is Text -> append(child.literal)
                is Code -> append(child.literal)
                else -> append(plainText(child))
            }
            child = child.next
        }
    }
}

/** Escapa `& < > "` para meter texto en HTML. */
fun escape(s: String): String =
    s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;")

/**
 * Documento HTML completo con el CSS del tema, highlight.js y el script de
 * scroll, toques y enlaces.
 *
 * @param scrollFraction posición de lectura a restaurar (0 = arriba, 1 = final).
 * @param assetBase URL desde la que el WebView sirve `highlight.min.js` y los
 *   estilos `hljs-light.css` / `hljs-dark.css`.
 */
fun buildDocument(
    body: String,
    palette: Palette,
    title: String = "",
    scrollFraction: Double = 0.0,
    assetBase: String = "https://gleemd.local/_assets/",
): String {
    val hljsCss = if (palette.dark) "hljs-dark.css" else "hljs-light.css"
    val nonce = newNonce()
    // Scripts: solo los nuestros (nonce). Nada de fetch/XHR, formularios ni <base>.
    // Imágenes: las de la carpeta del documento, http(s) y data:.
    val csp = "default-src 'none'; script-src 'nonce-$nonce'; style-src 'unsafe-inline' $assetBase; " +
        "img-src https: http: data:; media-src https: http: data:; font-src data: $assetBase; " +
        "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'; object-src 'none'"
    val fraction = scrollFraction.coerceIn(0.0, 1.0)
    return """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="$csp">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>${escape(title)}</title>
<link rel="stylesheet" href="$assetBase$hljsCss">
<style>${previewCss(palette)}</style>
</head>
<body>
<main id="glee-body">
$body
</main>
<script nonce="$nonce" src="${assetBase}highlight.min.js"></script>
<script nonce="$nonce">
(function () {
  var bridge = window.GleeBridge;
  function highlight() {
    if (!window.hljs) return;
    document.querySelectorAll("pre code").forEach(function (el) {
      if (/language-/.test(el.className)) { window.hljs.highlightElement(el); } else { el.classList.add("hljs"); }
    });
  }
  highlight();
  // Seguir donde lo dejé: restaurar la fracción guardada.
  var target = $fraction;
  function range() { return Math.max(0, document.documentElement.scrollHeight - window.innerHeight); }
  var expectedY = -1;  // Posición puesta por restore(): no es un desplazamiento del usuario.
  function restore() {
    if (target > 0) { window.scrollTo(0, target * range()); expectedY = window.scrollY; }
  }
  if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", restore); } else { restore(); }
  // Las imágenes cambian la altura al cargar: se vuelve a restaurar al final.
  window.addEventListener("load", function () { restore(); target = 0; });
  var timer = 0, lastHint = 0;
  window.addEventListener("scroll", function () {
    var mine = Math.abs(window.scrollY - expectedY) < 2;
    if (!mine) target = 0;  // El usuario manda: no volver a restaurar.
    if (!bridge) return;
    clearTimeout(timer);
    timer = setTimeout(function () {
      var r = range();
      bridge.onScroll(r > 0 ? window.scrollY / r : 0);
    }, 150);
    var now = Date.now();
    if (!mine && now - lastHint > 400) { lastHint = now; bridge.onScrolling(); }
  }, { passive: true });
  // Índice: avisar del título de la sección que se lee (el último que ha
  // pasado por arriba) y saltar a un título desde la app (gleeGoTo).
  var currentHeading = null, spyPending = false;
  function spy() {
    spyPending = false;
    var found = "";
    var list = document.querySelectorAll("h1[id], h2[id], h3[id], h4[id], h5[id], h6[id]");
    for (var i = 0; i < list.length; i++) {
      if (list[i].getBoundingClientRect().top <= 80) found = list[i].id; else break;
    }
    if (found !== currentHeading) { currentHeading = found; if (bridge) bridge.onHeading(found); }
  }
  function scheduleSpy() { if (!spyPending) { spyPending = true; window.requestAnimationFrame(spy); } }
  window.addEventListener("scroll", scheduleSpy, { passive: true });
  window.addEventListener("load", scheduleSpy);
  scheduleSpy();
  window.gleeGoTo = function (id) {
    var el = document.getElementById(id);
    if (el) { target = 0; el.scrollIntoView({ block: "start" }); }
  };
  // Vista previa al escribir: cambiar el cuerpo sin recargar ni moverse.
  window.gleeSetBody = function (html) {
    var top = window.scrollY;
    target = 0;
    document.getElementById("glee-body").innerHTML = html;
    highlight();
    window.scrollTo(0, top);
    scheduleSpy();
  };
  // Llevar a una fracción concreta (0-1) del recorrido.
  window.gleeRestore = function (fraction) {
    target = Math.max(0, Math.min(1, fraction));
    if (target > 0) { restore(); } else { window.scrollTo(0, 0); }
  };
  // Un toque fuera de un enlace muestra u oculta el dock; los enlaces los decide la app.
  document.addEventListener("click", function (e) {
    var a = e.target.closest ? e.target.closest("a") : null;
    if (a) {
      var href = a.getAttribute("href") || "";
      if (href.charAt(0) === "#") return;
      e.preventDefault();
      if (bridge) bridge.openLink(href);
      return;
    }
    if (e.target.closest && e.target.closest("input")) return;
    var sel = window.getSelection();
    if (sel && String(sel).length > 0) return;
    if (bridge) bridge.onTap();
  });
})();
</script>
</body>
</html>
"""
}

/** Valor aleatorio para el nonce de la Content-Security-Policy. */
private fun newNonce(): String {
    val bytes = ByteArray(16)
    java.security.SecureRandom().nextBytes(bytes)
    return java.util.Base64.getEncoder().withoutPadding().encodeToString(bytes)
}

/** Markdown → documento HTML completo. */
fun render(text: String, palette: Palette, title: String = "", scrollFraction: Double = 0.0): String =
    buildDocument(Markdown.toHtml(text), palette, title, scrollFraction)
