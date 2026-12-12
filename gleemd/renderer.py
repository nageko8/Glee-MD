"""Conversión de Markdown a un documento HTML completo listo para WebKit.

Flujo::

    texto Markdown ──convert()──▶ cuerpo HTML + títulos
    cuerpo + Palette ──build_document()──▶ <html> con CSS del tema
                                             + resaltado de código (Pygments)
                                             + Content-Security-Policy (CSP)
                                             + script de scroll, índice y gleeSetBody()

:func:`render` hace los dos pasos de una vez. La ventana usa :func:`convert`,
que además devuelve la lista de títulos (:class:`Heading`) para el índice del
panel lateral; sus ids son los mismos que lleva el HTML (los pone ``toc``).
Al escribir, la ventana no vuelve a cargar el documento: manda el cuerpo nuevo
a ``gleeSetBody()`` (ver :func:`build_document`).

Extensiones de Python-Markdown activadas (ver :data:`EXTENSIONS`):

* ``extra``: tablas, bloques de código con ```` ``` ````, notas al pie,
  listas de definición, abreviaturas, atributos, HTML dentro de Markdown...
* ``sane_lists``: listas numeradas y con viñetas que se comportan como se espera.
* ``toc``: ids en los encabezados (para enlaces ``#ancla``) y la marca ``[TOC]``.
* ``codehilite``: resaltado de sintaxis con Pygments en bloques con lenguaje.
* :class:`MermaidExtension` (propia): los bloques ```` ```mermaid ```` salen
  como ``<pre class="mermaid">`` con el texto del diagrama, sin colorear.

Diagramas Mermaid: el documento carga ``vendor/mermaid.min.js`` (incluido en
el paquete, sin red) solo si tiene algún diagrama, y lo dibuja con los colores
del tema (ver :func:`mermaid_config`). Si el diagrama tiene un error, se queda
el texto con el mensaje encima.

Para añadir otra extensión, añádela a :data:`EXTENSIONS` (y su configuración a
:data:`EXTENSION_CONFIGS` si la necesita). Lista de extensiones oficiales:
https://python-markdown.github.io/extensions/

Este módulo no depende de GTK.
"""

from __future__ import annotations

import html
import json
import re
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import markdown
from markdown.extensions import Extension
from markdown.extensions.fenced_code import FencedBlockPreprocessor
from markdown.preprocessors import Preprocessor

from .themes import Palette, preview_css

#: Archivo de Mermaid incluido con la app (licencia MIT, ver
#: ``vendor/LICENSE-mermaid.txt``). Si no está, los diagramas se ven como texto.
MERMAID_JS = Path(__file__).resolve().parent / "vendor" / "mermaid.min.js"


class _MermaidPreprocessor(Preprocessor):
    """Cambia cada bloque ```` ```mermaid ```` por ``<pre class="mermaid">``.

    Va antes que ``fenced_code`` para que Pygments no lo toque. El HTML se
    guarda en el ``htmlStash`` de Python-Markdown, así no se procesa como
    Markdown. El texto va escapado: Mermaid lee el ``textContent``.

    Los bloques se buscan con la misma expresión regular que ``fenced_code``
    (``FENCED_BLOCK_RE``) y en el mismo orden: así solo es un diagrama lo que
    Python-Markdown trataría como un bloque de código propio. Un
    ```` ```mermaid ```` que va de ejemplo *dentro* de otro bloque (por
    ejemplo, un ```` ````markdown ````) sigue siendo código.
    """

    FENCED_BLOCK_RE = FencedBlockPreprocessor.FENCED_BLOCK_RE

    def run(self, lines: list[str]) -> list[str]:
        text = "\n".join(lines)

        def replace(match: re.Match) -> str:
            if match.group("lang") != "mermaid":
                return match.group(0)  # Otro bloque de código: tal cual.
            code = match.group("code")
            placeholder = self.md.htmlStash.store(f'<pre class="mermaid">{html.escape(code)}</pre>')
            return f"\n{placeholder}\n"

        return self.FENCED_BLOCK_RE.sub(replace, text).split("\n")


class MermaidExtension(Extension):
    """Extensión de Python-Markdown para los bloques ```` ```mermaid ````."""

    def extendMarkdown(self, md: markdown.Markdown) -> None:
        # fenced_code va con prioridad 25: este preprocesador, antes (26).
        md.preprocessors.register(_MermaidPreprocessor(md), "glee_mermaid", 26)


#: Extensiones de Python-Markdown que se usan al convertir.
EXTENSIONS: list = ["extra", "sane_lists", "toc", "codehilite", MermaidExtension()]

#: Opciones de cada extensión.
EXTENSION_CONFIGS: dict[str, dict] = {
    # guess_lang=False: no intentar adivinar el lenguaje de bloques sin
    # etiqueta (adivina mal a menudo y colorea texto normal).
    "codehilite": {"guess_lang": False, "css_class": "codehilite"},
    "toc": {"permalink": False},
}

#: Estilos de Pygments para el código. Se prueba en orden hasta encontrar uno
#: instalado (los nombres disponibles dependen de la versión de Pygments).
PYGMENTS_STYLES_LIGHT = ["friendly", "default"]
PYGMENTS_STYLES_DARK = ["github-dark", "monokai", "native", "default"]


@dataclass(frozen=True)
class Heading:
    """Un título del documento, para el índice del panel lateral."""

    level: int  #: 1 para ``#``, 2 para ``##``...
    title: str  #: texto plano del título
    id: str  #: id del elemento en el HTML (destino de ``#ancla``)


def _flatten_toc(tokens: list[dict]) -> list[Heading]:
    """Aplana ``Markdown.toc_tokens`` (anidado) en una lista en orden de aparición."""
    result: list[Heading] = []
    for token in tokens:
        result.append(Heading(int(token["level"]), html.unescape(token["name"]), token["id"]))
        result.extend(_flatten_toc(token.get("children", [])))
    return result


def convert(text: str) -> tuple[str, list[Heading]]:
    """Convierte Markdown en el HTML del cuerpo y la lista de títulos.

    Se crea un objeto ``Markdown`` nuevo en cada llamada porque algunas
    extensiones guardan estado entre conversiones. ``Markdown.reset()`` no
    basta: en Python-Markdown 3.5 (Debian 12, Ubuntu 24.04) las abreviaturas
    (``*[HTML]: ...``) de un documento seguirían aplicándose en el siguiente.
    Crearlo cuesta unos 2 ms, poco frente al resto del render.
    """
    md = markdown.Markdown(extensions=EXTENSIONS, extension_configs=EXTENSION_CONFIGS)
    body = md.convert(text)
    return body, _flatten_toc(getattr(md, "toc_tokens", []))


def markdown_to_html(text: str) -> str:
    """Convierte texto Markdown en el HTML del cuerpo (sin ``<html>`` ni ``<head>``)."""
    return convert(text)[0]


@lru_cache(maxsize=2)
def pygments_css(dark: bool) -> str:
    """CSS de Pygments para los bloques ``.codehilite``.

    El fondo lo sobrescribe :func:`gleemd.themes.preview_css` para que el
    código combine con el tema pastel. Si Pygments no está, devuelve "".
    Se calcula una vez por modo (caché).
    """
    try:
        from pygments.formatters import HtmlFormatter
        from pygments.util import ClassNotFound
    except ImportError:
        return ""
    for style in PYGMENTS_STYLES_DARK if dark else PYGMENTS_STYLES_LIGHT:
        try:
            return HtmlFormatter(style=style).get_style_defs(".codehilite")
        except ClassNotFound:
            continue
    return ""


#: Content-Security-Policy del documento. ``{nonce}`` se cambia por uno
#: aleatorio en cada documento: solo se ejecutan los scripts de la app, y nada
#: puede hacer fetch/XHR ni enviar formularios. Las imágenes pueden venir del
#: disco (``file:``), de la web o de ``data:``.
CSP = (
    "default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; "
    "img-src file: https: http: data:; media-src file: https: http: data:; font-src file: data:; "
    "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'; object-src 'none'"
)

#: id del elemento que contiene el cuerpo del documento (ver ``gleeSetBody``).
BODY_ID = "glee-body"


def mermaid_config(palette: Palette) -> dict:
    """Configuración de ``mermaid.initialize()`` con los colores del tema.

    Usa el tema ``base`` de Mermaid, el único que admite colores propios; del
    resto de colores (flechas, notas, filas...) los deriva Mermaid. Con
    ``securityLevel: strict`` el texto de los diagramas no puede meter HTML
    ni enlaces ``javascript:``.
    """
    return {
        "startOnLoad": False,
        "securityLevel": "strict",
        "suppressErrorRendering": True,
        "theme": "base",
        "fontFamily": "inherit",
        "themeVariables": {
            "darkMode": palette.dark,
            "background": palette.bg,
            "fontFamily": "inherit",
            "primaryColor": palette.accent,
            "primaryTextColor": palette.text,
            "primaryBorderColor": palette.heading,
            "secondaryColor": palette.surface,
            "tertiaryColor": palette.code_bg,
            "lineColor": palette.muted,
            "textColor": palette.text,
            "mainBkg": palette.accent,
            "nodeBorder": palette.heading,
            "clusterBkg": palette.surface,
            "clusterBorder": palette.border,
            "noteBkgColor": palette.surface,
            "noteTextColor": palette.text,
            "noteBorderColor": palette.border,
            "edgeLabelBackground": palette.bg,
        },
    }


#: CSS de los diagramas. ``.glee-ok``: ya dibujado (sin el recuadro del
#: código). ``.glee-error``: el texto, con el mensaje de error encima.
MERMAID_CSS = """
pre.mermaid.glee-ok { background: transparent !important; border: none; padding: 0;
  font: inherit; text-align: center; white-space: normal; overflow-x: auto; }
pre.mermaid.glee-ok svg { max-width: 100%; height: auto; }
pre.mermaid.glee-error::before { content: attr(data-error); display: block; white-space: pre-wrap;
  margin-bottom: .6em; padding-bottom: .4em; border-bottom: 1px dashed currentColor; opacity: .75; }
"""

#: JavaScript que dibuja los diagramas Mermaid (lo mismo que en Android, en
#: ``core/Markdown.kt``). Espera ``mermaidSrc`` (URL de mermaid.min.js, o ""
#: si no está) y ``mermaidConfig``. Define ``renderMermaid()``, que dibuja los
#: ``pre.mermaid`` nuevos y devuelve una promesa que se cumple al terminar.
#: Guarda el SVG de cada texto: al escribir, los diagramas que no cambian se
#: ponen al momento, sin parpadeo ni saltos.
MERMAID_JS_CODE = """
  var nonce = (document.currentScript && document.currentScript.nonce) || "";
  var mermaidCache = {}, mermaidCacheSize = 0, mermaidCount = 0, mermaidLoading = null;
  function loadMermaid() {
    if (!mermaidLoading) mermaidLoading = new Promise(function (ok, fail) {
      var s = document.createElement("script");
      s.nonce = nonce;
      s.src = mermaidSrc;
      s.onload = function () { window.mermaid.initialize(mermaidConfig); ok(window.mermaid); };
      s.onerror = fail;
      document.head.appendChild(s);
    });
    return mermaidLoading;
  }
  function showMermaid(el, entry) {
    if (entry.svg) {
      el.innerHTML = entry.svg;
      el.classList.add("glee-ok");
    } else {
      el.classList.add("glee-error");
      el.setAttribute("data-error", entry.error);
    }
  }
  function renderMermaid() {
    var todo = [];
    var list = document.querySelectorAll("pre.mermaid:not([data-glee])");
    for (var i = 0; i < list.length; i++) {
      var el = list[i], src = el.textContent;
      el.setAttribute("data-glee", "");
      if (Object.prototype.hasOwnProperty.call(mermaidCache, src)) showMermaid(el, mermaidCache[src]);
      else todo.push([el, src]);
    }
    if (!todo.length || !mermaidSrc) return Promise.resolve();
    if (mermaidCacheSize > 200) { mermaidCache = {}; mermaidCacheSize = 0; }
    return loadMermaid().then(function (m) {
      // De uno en uno: Mermaid no admite dibujar varios a la vez.
      return todo.reduce(function (prev, item) {
        return prev.then(function () {
          var id = "glee-mermaid-" + (++mermaidCount);
          return m.render(id, item[1]).then(function (r) {
            return { svg: r.svg };
          }, function (err) {
            var tmp = document.getElementById("d" + id);
            if (tmp) tmp.remove();
            return { error: "Mermaid: " + ((err && err.message) || err) };
          }).then(function (entry) {
            mermaidCache[item[1]] = entry;
            mermaidCacheSize++;
            showMermaid(item[0], entry);
          });
        });
      }, Promise.resolve());
    }).catch(function () {});  // Sin mermaid.min.js: se queda el texto.
  }
"""


def build_document(body: str, palette: Palette, title: str = "", scroll_y: float = 0.0) -> str:
    """Envuelve el cuerpo HTML en un documento completo con el CSS del tema.

    Args:
        body: HTML generado por :func:`convert`.
        palette: colores del tema activo.
        title: título del documento (``<title>``).
        scroll_y: posición vertical (en píxeles) a la que volver al cargar.

    Seguridad: el HTML que venga dentro del Markdown se respeta, pero la
    :data:`CSP` solo deja ejecutar el script de la app (lleva el nonce). Así un
    ``.md`` con ``<script>`` u ``onerror=`` no ejecuta nada ni puede leer otros
    archivos del disco.

    El cuerpo va dentro de ``<main id="glee-body">``. El script del final:

    1. Restaura el scroll a ``scroll_y`` en cuanto la página está lista, y otra
       vez al terminar de cargar las imágenes, salvo que el usuario ya se haya
       movido.
    2. Avisa a Python de la posición del scroll cada vez que cambia, a través
       del manejador ``scroll`` que registra :class:`gleemd.viewer.Viewer`.
    3. Avisa por el manejador ``heading`` del id del título de la sección que
       se está leyendo (el último que ha pasado por arriba de la ventana),
       solo cuando cambia. El índice del panel lo resalta.
    4. Define ``gleeSetBody(html)``: cambia solo el cuerpo, sin recargar la
       página ni moverse. La vista previa lo usa al escribir
       (:meth:`gleemd.viewer.Viewer.update_body`).
    5. Dibuja los diagramas Mermaid (:data:`MERMAID_JS_CODE`), al cargar y
       tras cada ``gleeSetBody``. ``mermaid.min.js`` lleva el mismo nonce.

    Si la página se abre fuera de la app (sin esos manejadores) no pasa nada.
    """
    css = preview_css(palette) + pygments_css(palette.dark) + MERMAID_CSS
    nonce = secrets.token_urlsafe(16)
    mermaid_src = MERMAID_JS.as_uri() if MERMAID_JS.is_file() else ""
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP.format(nonce=nonce)}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{css}</style>
</head>
<body>
<main id="{BODY_ID}">
{body}
</main>
<script nonce="{nonce}">
(function () {{
  var mermaidSrc = {json.dumps(mermaid_src)};
  var mermaidConfig = {json.dumps(mermaid_config(palette))};
{MERMAID_JS_CODE}
  var firstMermaid = renderMermaid();
  var y = {float(scroll_y)!r};
  var expectedY = -1;  // Posición puesta por restore(): no la ha movido el usuario.
  function restore() {{ if (y > 0) {{ window.scrollTo(0, y); expectedY = window.scrollY; }} }}
  if (document.readyState === "loading") {{
    document.addEventListener("DOMContentLoaded", restore);
  }} else {{
    restore();
  }}
  // Las imágenes y los diagramas cambian la altura al cargar: se restaura
  // otra vez al final.
  window.addEventListener("load", function () {{
    restore();
    firstMermaid.then(function () {{ restore(); y = 0; }});
  }});
  var handlers = (window.webkit && window.webkit.messageHandlers) || {{}};
  var handler = handlers.scroll;
  window.addEventListener("scroll", function () {{
    if (Math.abs(window.scrollY - expectedY) >= 2) y = 0;  // El usuario manda.
    if (handler) handler.postMessage(window.scrollY);
  }}, {{ passive: true }});
  // Sección actual: el último título cuya parte de arriba ya ha pasado
  // (con un margen) por arriba de la ventana.
  var headingHandler = handlers.heading;
  var current = null, pending = false;
  function spy() {{
    pending = false;
    var found = "";
    var list = document.querySelectorAll("h1[id], h2[id], h3[id], h4[id], h5[id], h6[id]");
    for (var i = 0; i < list.length; i++) {{
      if (list[i].getBoundingClientRect().top <= 80) found = list[i].id; else break;
    }}
    if (found !== current) {{ current = found; if (headingHandler) headingHandler.postMessage(found); }}
  }}
  function schedule() {{ if (!pending) {{ pending = true; window.requestAnimationFrame(spy); }} }}
  window.addEventListener("scroll", schedule, {{ passive: true }});
  window.addEventListener("load", schedule);
  schedule();
  // Vista previa al escribir: cambiar el cuerpo sin recargar ni saltar.
  window.gleeSetBody = function (html) {{
    var top = window.scrollY;
    y = 0;
    document.getElementById("{BODY_ID}").innerHTML = html;
    renderMermaid();
    window.scrollTo(0, top);
    schedule();
  }};
}})();
</script>
</body>
</html>
"""


def render(text: str, palette: Palette, title: str = "", scroll_y: float = 0.0) -> str:
    """Markdown → documento HTML completo. Ver :func:`build_document`."""
    return build_document(markdown_to_html(text), palette, title, scroll_y)
