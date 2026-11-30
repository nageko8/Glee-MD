"""Conversión de Markdown a un documento HTML completo listo para WebKit.

Flujo::

    texto Markdown ──markdown_to_html()──▶ cuerpo HTML
    cuerpo + Palette ──build_document()──▶ <html> con CSS del tema
                                             + resaltado de código (Pygments)
                                             + script para restaurar el scroll

:func:`render` hace los dos pasos de una vez. La ventana usa :func:`convert`,
que además devuelve la lista de títulos (:class:`Heading`) para el índice del
panel lateral; sus ids son los mismos que lleva el HTML (los pone ``toc``).

Extensiones de Python-Markdown activadas (ver :data:`EXTENSIONS`):

* ``extra``: tablas, bloques de código con ```` ``` ````, notas al pie,
  listas de definición, abreviaturas, atributos, HTML dentro de Markdown...
* ``sane_lists``: listas numeradas y con viñetas que se comportan como se espera.
* ``toc``: ids en los encabezados (para enlaces ``#ancla``) y la marca ``[TOC]``.
* ``codehilite``: resaltado de sintaxis con Pygments en bloques con lenguaje.

Para añadir otra extensión, añádela a :data:`EXTENSIONS` (y su configuración a
:data:`EXTENSION_CONFIGS` si la necesita). Lista de extensiones oficiales:
https://python-markdown.github.io/extensions/

Este módulo no depende de GTK.
"""

from __future__ import annotations

import html
from dataclasses import dataclass

import markdown

from .themes import Palette, preview_css

#: Extensiones de Python-Markdown que se usan al convertir.
EXTENSIONS: list[str] = ["extra", "sane_lists", "toc", "codehilite"]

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
    extensiones (notas al pie, toc) guardan estado entre conversiones.
    """
    md = markdown.Markdown(extensions=EXTENSIONS, extension_configs=EXTENSION_CONFIGS)
    body = md.convert(text)
    return body, _flatten_toc(getattr(md, "toc_tokens", []))


def markdown_to_html(text: str) -> str:
    """Convierte texto Markdown en el HTML del cuerpo (sin ``<html>`` ni ``<head>``)."""
    return convert(text)[0]


def pygments_css(dark: bool) -> str:
    """CSS de Pygments para los bloques ``.codehilite``.

    El fondo lo sobrescribe :func:`gleemd.themes.preview_css` para que el
    código combine con el tema pastel. Si Pygments no está, devuelve "".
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


def build_document(body: str, palette: Palette, title: str = "", scroll_y: float = 0.0) -> str:
    """Envuelve el cuerpo HTML en un documento completo con el CSS del tema.

    Args:
        body: HTML generado por :func:`markdown_to_html`.
        palette: colores del tema activo.
        title: título del documento (``<title>``).
        scroll_y: posición vertical (en píxeles) a la que volver al cargar.
            La vista previa lo usa para no saltar arriba del todo cada vez
            que se re-renderiza mientras escribes.

    El script del final hace tres cosas:

    1. Restaura el scroll a ``scroll_y`` en cuanto la página está lista.
    2. Avisa a Python de la posición del scroll cada vez que cambia, a través
       del manejador ``scroll`` que registra :class:`gleemd.viewer.Viewer`.
    3. Avisa por el manejador ``heading`` del id del título de la sección que
       se está leyendo (el último que ha pasado por arriba de la ventana),
       solo cuando cambia. El índice del panel lo resalta.

    Si la página se abre fuera de la app (sin esos manejadores) no pasa nada.
    """
    css = preview_css(palette) + pygments_css(palette.dark)
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{css}</style>
</head>
<body>
{body}
<script>
(function () {{
  var y = {float(scroll_y)!r};
  function restore() {{ if (y > 0) window.scrollTo(0, y); }}
  if (document.readyState === "loading") {{
    document.addEventListener("DOMContentLoaded", restore);
  }} else {{
    restore();
  }}
  window.addEventListener("load", restore);
  var handlers = (window.webkit && window.webkit.messageHandlers) || {{}};
  var handler = handlers.scroll;
  if (handler) {{
    window.addEventListener("scroll", function () {{ handler.postMessage(window.scrollY); }}, {{ passive: true }});
  }}
  // Sección actual: el último título cuya parte de arriba ya ha pasado
  // (con un margen) por arriba de la ventana.
  var headingHandler = handlers.heading;
  if (headingHandler) {{
    var current = null, pending = false;
    function spy() {{
      pending = false;
      var found = "";
      var list = document.querySelectorAll("h1[id], h2[id], h3[id], h4[id], h5[id], h6[id]");
      for (var i = 0; i < list.length; i++) {{
        if (list[i].getBoundingClientRect().top <= 80) found = list[i].id; else break;
      }}
      if (found !== current) {{ current = found; headingHandler.postMessage(found); }}
    }}
    function schedule() {{ if (!pending) {{ pending = true; window.requestAnimationFrame(spy); }} }}
    window.addEventListener("scroll", schedule, {{ passive: true }});
    window.addEventListener("load", schedule);
    schedule();
  }}
}})();
</script>
</body>
</html>
"""


def render(text: str, palette: Palette, title: str = "", scroll_y: float = 0.0) -> str:
    """Markdown → documento HTML completo. Ver :func:`build_document`."""
    return build_document(markdown_to_html(text), palette, title, scroll_y)
