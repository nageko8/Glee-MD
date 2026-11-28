"""Temas de color pastel: paletas, tema aleatorio y generación de CSS.

Idea general
------------
Cada tema se define con **un único tono** (``hue``, de 0 a 360 grados en el
círculo cromático). A partir de ese tono, :func:`palette_from_hue` calcula
todos los colores que necesita la aplicación usando el modelo HSL
(tono, saturación, luminosidad):

* En la variante **clara**, los fondos tienen luminosidad muy alta (93-98 %)
  y saturación moderada: eso es lo que hace que un color se vea "pastel".
* En la variante **oscura**, los fondos son grises casi neutros teñidos del
  tono, y los acentos (encabezados, enlaces) son pasteles claros, que
  destacan sobre fondo oscuro sin cansar la vista.

Así todos los temas son coherentes entre sí y añadir uno nuevo consiste en
elegir un tono y un nombre (ver :data:`THEMES`).

El tema **aleatorio** elige el tono con un generador pseudoaleatorio a partir
de una *semilla* guardada en la configuración. Mientras la semilla no cambie,
el color es el mismo en cada arranque; "Generar otro pastel aleatorio" solo
cambia la semilla.

Este módulo no depende de GTK, así que se puede probar con pytest.
"""

from __future__ import annotations

import colorsys
import random
from dataclasses import dataclass

#: Identificador del tema aleatorio (se guarda tal cual en la configuración).
RANDOM_THEME_ID = "aleatorio"


@dataclass(frozen=True)
class Palette:
    """Conjunto de colores concretos (en formato ``#rrggbb``) de una variante.

    Atributos:
        bg: fondo principal del documento y del editor.
        surface: fondo de superficies secundarias (panel lateral, barra).
        text: color del texto normal.
        muted: texto secundario (rutas en recientes, pies, citas).
        accent: color de acento suave (selección, fila activa, bordes de cita).
        heading: color de los encabezados.
        link: color de los enlaces.
        code_bg: fondo de bloques y fragmentos de código.
        border: líneas separadoras y bordes de tablas.
        dark: ``True`` si es una variante oscura.
    """

    bg: str
    surface: str
    text: str
    muted: str
    accent: str
    heading: str
    link: str
    code_bg: str
    border: str
    dark: bool


@dataclass(frozen=True)
class Theme:
    """Tema con nombre: un tono base del que salen la variante clara y la oscura."""

    id: str
    name: str
    hue: float

    def palette(self, dark: bool) -> Palette:
        """Devuelve la paleta clara u oscura de este tema."""
        return palette_from_hue(self.hue, dark)


#: Temas predefinidos, en el orden en que aparecen en el menú Ver → Temas.
#: Para añadir un tema basta con añadir una línea con un id único,
#: el nombre visible y el tono (0-360).
THEMES: list[Theme] = [
    Theme("lavanda", "Lavanda", 265),
    Theme("menta", "Menta", 150),
    Theme("melocoton", "Melocotón", 22),
    Theme("cielo", "Cielo", 205),
    Theme("rosa", "Rosa", 335),
    Theme("limon", "Limón", 55),
]

#: Tema usado cuando la configuración no tiene uno válido.
DEFAULT_THEME_ID = THEMES[0].id


def hsl(h: float, s: float, l: float) -> str:
    """Convierte HSL a ``#rrggbb``.

    Args:
        h: tono en grados (se normaliza a 0-360).
        s: saturación de 0 a 100.
        l: luminosidad de 0 a 100.
    """
    # colorsys usa el orden HLS y valores 0-1.
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360.0, l / 100.0, s / 100.0)
    return "#{:02x}{:02x}{:02x}".format(round(r * 255), round(g * 255), round(b * 255))


def palette_from_hue(hue: float, dark: bool) -> Palette:
    """Calcula una paleta completa a partir de un tono.

    Los números de saturación y luminosidad están ajustados a mano para que
    el texto tenga buen contraste con el fondo en ambos modos. Si quieres
    retocar el "carácter" de todos los temas a la vez, este es el sitio.
    """
    if dark:
        return Palette(
            bg=hsl(hue, 16, 13),
            surface=hsl(hue, 16, 17),
            text=hsl(hue, 25, 88),
            muted=hsl(hue, 12, 64),
            accent=hsl(hue, 35, 32),
            heading=hsl(hue, 70, 82),
            link=hsl(hue + 20, 75, 78),
            code_bg=hsl(hue, 16, 19),
            border=hsl(hue, 14, 27),
            dark=True,
        )
    return Palette(
        bg=hsl(hue, 70, 98),
        surface=hsl(hue, 50, 93),
        text=hsl(hue, 20, 18),
        muted=hsl(hue, 12, 42),
        accent=hsl(hue, 60, 84),
        heading=hsl(hue, 45, 32),
        link=hsl(hue + 20, 55, 36),
        code_bg=hsl(hue, 45, 94),
        border=hsl(hue, 30, 84),
        dark=False,
    )


def random_hue(seed: int) -> float:
    """Tono pseudoaleatorio (0-360) determinado por ``seed``.

    Misma semilla → mismo tono, así el tema aleatorio sobrevive a reinicios.
    """
    return random.Random(seed).uniform(0.0, 360.0)


def new_seed() -> int:
    """Genera una semilla nueva para el tema aleatorio."""
    return random.randrange(1, 2**31)


def get_theme(theme_id: str, seed: int = 1) -> Theme:
    """Devuelve el tema con ese id.

    Para :data:`RANDOM_THEME_ID` construye un tema al vuelo con el tono que
    corresponde a ``seed``. Si el id no existe devuelve el tema por defecto.
    """
    if theme_id == RANDOM_THEME_ID:
        return Theme(RANDOM_THEME_ID, "Pastel aleatorio", random_hue(seed))
    for theme in THEMES:
        if theme.id == theme_id:
            return theme
    return THEMES[0]


def get_palette(theme_id: str, dark: bool, seed: int = 1) -> Palette:
    """Atajo: paleta de un tema por id, en modo claro u oscuro."""
    return get_theme(theme_id, seed).palette(dark)


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------


def preview_css(p: Palette) -> str:
    """CSS del documento HTML que muestra la vista de lectura (WebKit).

    No incluye el CSS del resaltado de código; eso lo añade
    :mod:`pastelmd.renderer` con Pygments.
    """
    return f"""
:root {{ color-scheme: {"dark" if p.dark else "light"}; }}
html, body {{ background: {p.bg}; color: {p.text}; }}
body {{
  font-family: "Noto Sans", "DejaVu Sans", "Cantarell", sans-serif;
  font-size: 16px;
  line-height: 1.65;
  max-width: 820px;
  margin: 0 auto;
  padding: 32px 40px 80px;
  word-wrap: break-word;
}}
h1, h2, h3, h4, h5, h6 {{ color: {p.heading}; line-height: 1.25; margin: 1.6em 0 0.6em; }}
h1 {{ font-size: 2em; border-bottom: 2px solid {p.accent}; padding-bottom: .25em; }}
h2 {{ font-size: 1.5em; border-bottom: 1px solid {p.border}; padding-bottom: .2em; }}
h3 {{ font-size: 1.25em; }}
body > :first-child {{ margin-top: 0; }}
a {{ color: {p.link}; text-decoration: none; border-bottom: 1px dotted {p.link}; }}
a:hover {{ border-bottom-style: solid; }}
p, ul, ol, blockquote, pre, table {{ margin: 0 0 1em; }}
li + li {{ margin-top: .25em; }}
blockquote {{
  margin-left: 0; padding: .4em 1em;
  border-left: 4px solid {p.accent};
  background: {p.surface};
  color: {p.muted};
  border-radius: 0 8px 8px 0;
}}
blockquote > :last-child {{ margin-bottom: 0; }}
code, pre {{ font-family: "DejaVu Sans Mono", "Noto Sans Mono", monospace; font-size: .9em; }}
:not(pre) > code {{ background: {p.code_bg}; padding: .1em .35em; border-radius: 4px; border: 1px solid {p.border}; }}
pre, .codehilite {{ background: {p.code_bg} !important; border: 1px solid {p.border}; border-radius: 8px; }}
pre {{ padding: 12px 14px; overflow-x: auto; line-height: 1.45; }}
.codehilite pre {{ border: none; margin: 0; background: transparent !important; }}
.codehilite {{ margin: 0 0 1em; }}
table {{ border-collapse: collapse; display: block; overflow-x: auto; }}
th, td {{ border: 1px solid {p.border}; padding: 6px 12px; }}
th {{ background: {p.surface}; color: {p.heading}; }}
tr:nth-child(even) td {{ background: {p.code_bg}; }}
hr {{ border: none; border-top: 2px dashed {p.border}; margin: 2em 0; }}
img {{ max-width: 100%; border-radius: 6px; }}
::selection {{ background: {p.accent}; }}
.toc {{ background: {p.surface}; border-radius: 8px; padding: .5em 1em; display: inline-block; }}
"""


def gtk_css(p: Palette) -> str:
    """CSS de GTK para las partes de la interfaz que pinta Pastel MD.

    Solo afecta a widgets con clases propias (``pastel-*``). El menú, los
    diálogos y el marco de la ventana siguen con el tema del sistema para
    que la aplicación se vea nativa.
    """
    return f"""
.pastel-sidebar {{ background-color: {p.surface}; color: {p.text}; }}
.pastel-sidebar list, .pastel-sidebar row {{ background-color: transparent; color: {p.text}; }}
.pastel-sidebar row:hover {{ background-color: alpha({p.accent}, 0.55); }}
.pastel-sidebar row:selected, .pastel-sidebar row.current {{ background-color: {p.accent}; color: {p.text}; }}
.pastel-sidebar .sidebar-title {{ color: {p.heading}; font-weight: bold; }}
.pastel-sidebar .recent-dir {{ color: {p.muted}; font-size: smaller; }}
.pastel-sidebar row.missing label {{ color: alpha({p.muted}, 0.6); text-decoration-line: line-through; }}
.pastel-sidebar button {{ color: {p.text}; }}
.pastel-toolbar {{ background-color: {p.surface}; color: {p.text}; border-bottom: 1px solid {p.border}; }}
.pastel-toolbar .doc-title {{ color: {p.heading}; font-weight: bold; }}
.pastel-toolbar .modified-dot {{ color: {p.link}; }}
textview.pastel-editor, textview.pastel-editor text {{ background-color: {p.bg}; color: {p.text}; }}
textview.pastel-editor text selection {{ background-color: {p.accent}; color: {p.text}; }}
textview.pastel-editor border.left, textview.pastel-editor gutter {{ background-color: {p.surface}; color: {p.muted}; }}
paned.pastel-paned > separator {{ background-color: {p.border}; }}
"""
