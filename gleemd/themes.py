"""Temas de color: paletas, packs de temas, temas aleatorios y generación de CSS.

Familias de temas
-----------------
Un :class:`Theme` pertenece a una de tres familias (``Theme.family``):

* ``"normal"``: **colores comunes**, con saturación media-alta (azul, verde,
  rojo...). Están en :data:`NORMAL_THEMES`. La app arranca cada vez con un
  color normal **aleatorio** (:func:`random_normal`).
* ``"pastel"``: colores suaves, muy claros en modo claro. Están en
  :data:`PASTEL_THEMES`, más el "Pastel aleatorio" (:func:`random_pastel`).
* ``"random"``: **paleta aleatoria**, en la que *cada* color (fondo, texto,
  títulos, enlaces, acento) tiene su propio tono al azar. Es lo que genera
  el botón "Aleatorizar" del diálogo de temas (:func:`random_palette`).

Cómo se calculan los colores
----------------------------
Los temas normales y pastel se definen con **un único tono** (``hue``, de 0 a
360 grados en el círculo cromático). :func:`palette_pastel` y
:func:`palette_normal` calculan a partir de él todos los colores con el modelo
HSL (tono, saturación, luminosidad):

* **Pastel**: luminosidad muy alta y saturación moderada en modo claro;
  acentos pastel claros sobre fondo casi neutro en modo oscuro.
* **Normal**: el mismo esquema, pero con títulos, enlaces y acentos mucho más
  saturados y fondos menos lavados. ``Theme.saturation`` permite apagar un
  tema normal (por ejemplo Grafito o Sepia).

Para que todo sea legible, la luminosidad del texto y la del fondo están
siempre en extremos opuestos. Los tests comprueban el contraste (WCAG) de
todos los temas, incluidas cientos de paletas aleatorias.

Semillas
--------
Los temas aleatorios guardan una *semilla* (``Theme.seed``): con la misma
semilla salen los mismos colores. Así, al cambiar entre claro y oscuro, una
paleta aleatoria conserva sus tonos y solo ajusta las luminosidades.

Este módulo no depende de GTK, así que se puede probar con pytest.
"""

from __future__ import annotations

import colorsys
import random
from dataclasses import dataclass

#: Familias de temas (ver docstring del módulo).
FAMILY_NORMAL = "normal"
FAMILY_PASTEL = "pastel"
FAMILY_RANDOM = "random"

#: Ids de los temas aleatorios.
RANDOM_NORMAL_ID = "color-aleatorio"
RANDOM_PASTEL_ID = "pastel-aleatorio"
RANDOM_PALETTE_ID = "paleta-aleatoria"


@dataclass(frozen=True)
class Palette:
    """Conjunto de colores concretos (en formato ``#rrggbb``) de una variante.

    Atributos:
        bg: fondo principal del documento y del editor.
        surface: fondo de superficies secundarias (panel lateral, tablas, citas).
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
    """Tema con nombre, del que salen una variante clara y otra oscura.

    Atributos:
        id: identificador único (sin espacios).
        name: nombre visible en el diálogo de temas.
        family: ``"normal"``, ``"pastel"`` o ``"random"``.
        hue: tono base 0-360 (familias normal y pastel).
        saturation: multiplicador de saturación (solo normal; 1 = normal,
            valores bajos dan temas casi grises).
        seed: semilla de los colores (solo familia random).
    """

    id: str
    name: str
    family: str
    hue: float = 0.0
    saturation: float = 1.0
    seed: int = 0

    def palette(self, dark: bool) -> Palette:
        """Devuelve la paleta clara u oscura de este tema."""
        if self.family == FAMILY_PASTEL:
            return palette_pastel(self.hue, dark)
        if self.family == FAMILY_RANDOM:
            return palette_random(self.seed, dark)
        return palette_normal(self.hue, dark, self.saturation)

#: Pack de **colores comunes**, en el orden del diálogo de temas.
#: Para añadir uno: id único, nombre, familia "normal", tono y, si quieres un
#: color apagado, una saturación menor que 1.
NORMAL_THEMES: list[Theme] = [
    Theme("azul", "Azul", FAMILY_NORMAL, 215),
    Theme("verde", "Verde", FAMILY_NORMAL, 140),
    Theme("rojo", "Rojo", FAMILY_NORMAL, 355),
    Theme("naranja", "Naranja", FAMILY_NORMAL, 26),
    Theme("amarillo", "Amarillo", FAMILY_NORMAL, 46),
    Theme("morado", "Morado", FAMILY_NORMAL, 275),
    Theme("turquesa", "Turquesa", FAMILY_NORMAL, 178),
    Theme("magenta", "Magenta", FAMILY_NORMAL, 320),
    Theme("grafito", "Grafito", FAMILY_NORMAL, 215, saturation=0.15),
    Theme("sepia", "Sepia", FAMILY_NORMAL, 32, saturation=0.5),
]

#: Pack **pastel**, en el orden del diálogo de temas.
PASTEL_THEMES: list[Theme] = [
    Theme("lavanda", "Lavanda", FAMILY_PASTEL, 265),
    Theme("menta", "Menta", FAMILY_PASTEL, 150),
    Theme("melocoton", "Melocotón", FAMILY_PASTEL, 22),
    Theme("cielo", "Cielo", FAMILY_PASTEL, 205),
    Theme("rosa", "Rosa", FAMILY_PASTEL, 335),
    Theme("limon", "Limón", FAMILY_PASTEL, 55),
]

#: Todos los temas con nombre fijo.
THEMES: list[Theme] = NORMAL_THEMES + PASTEL_THEMES


def hsl(h: float, s: float, l: float) -> str:
    """Convierte HSL a ``#rrggbb``.

    Args:
        h: tono en grados (se normaliza a 0-360).
        s: saturación de 0 a 100 (se recorta a ese rango).
        l: luminosidad de 0 a 100 (se recorta a ese rango).
    """
    s = min(max(s, 0.0), 100.0)
    l = min(max(l, 0.0), 100.0)
    # colorsys usa el orden HLS y valores 0-1.
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360.0, l / 100.0, s / 100.0)
    return "#{:02x}{:02x}{:02x}".format(round(r * 255), round(g * 255), round(b * 255))

#: Contraste mínimo (WCAG) de cada color de texto sobre ``surface``, el fondo
#: más exigente (en claro es más oscuro que ``bg``; en oscuro, más claro).
MIN_CONTRAST_TEXT = 7.0
MIN_CONTRAST_OTHER = 4.5


def readable(h: float, s: float, l: float, ref: str, target: float) -> str:
    """Color HSL ajustado para que contraste al menos ``target`` con ``ref``.

    La luminosidad HSL no es perceptual: un amarillo o un verde al 33 % se ve
    mucho más claro que un azul al 33 %. Por eso, en vez de fiarse de los
    números fijos, se parte de ``l`` y se va oscureciendo (si ``ref`` es
    claro) o aclarando (si es oscuro) de 2 en 2 hasta llegar al contraste
    pedido. Para los tonos "fáciles" no cambia nada.
    """
    step = -2.0 if relative_luminance(ref) > 0.18 else 2.0
    color = hsl(h, s, l)
    while contrast(color, ref) < target and 0.0 < l < 100.0:
        l += step
        color = hsl(h, s, l)
    return color


def _build(bg, surface, accent, code_bg, border, text, muted, heading, link, dark) -> Palette:
    """Monta una Palette ajustando el contraste de los colores de texto.

    ``text``, ``muted``, ``heading`` y ``link`` se pasan como tuplas HSL
    ``(h, s, l)`` de partida; el resto, como ``#rrggbb`` ya calculados.
    """
    return Palette(
        bg=bg,
        surface=surface,
        text=readable(*text, surface, MIN_CONTRAST_TEXT),
        muted=readable(*muted, surface, MIN_CONTRAST_OTHER),
        accent=accent,
        heading=readable(*heading, surface, MIN_CONTRAST_OTHER),
        link=readable(*link, surface, MIN_CONTRAST_OTHER),
        code_bg=code_bg,
        border=border,
        dark=dark,
    )


def palette_pastel(hue: float, dark: bool) -> Palette:
    """Paleta pastel a partir de un tono.

    Los números son el punto de partida "de diseño"; :func:`readable` solo
    los corrige si algún tono quedaría con poco contraste. Para retocar el
    carácter de todos los pasteles a la vez, este es el sitio.
    """
    if dark:
        return _build(
            bg=hsl(hue, 16, 13),
            surface=hsl(hue, 16, 17),
            accent=hsl(hue, 35, 32),
            code_bg=hsl(hue, 16, 19),
            border=hsl(hue, 14, 27),
            text=(hue, 25, 88),
            muted=(hue, 12, 64),
            heading=(hue, 70, 82),
            link=(hue + 20, 75, 78),
            dark=True,
        )
    return _build(
        bg=hsl(hue, 70, 98),
        surface=hsl(hue, 50, 93),
        accent=hsl(hue, 60, 84),
        code_bg=hsl(hue, 45, 94),
        border=hsl(hue, 30, 84),
        text=(hue, 20, 18),
        muted=(hue, 12, 42),
        heading=(hue, 45, 32),
        link=(hue + 20, 55, 36),
        dark=False,
    )


def palette_normal(hue: float, dark: bool, saturation: float = 1.0) -> Palette:
    """Paleta de color "normal" (no pastel) a partir de un tono.

    Comparada con :func:`palette_pastel`: títulos, enlaces y acentos más
    saturados, y un panel lateral con más color. ``saturation`` multiplica
    todas las saturaciones (1 = color pleno; 0,15 = casi gris).
    """
    s = saturation
    if dark:
        return _build(
            bg=hsl(hue, 22 * s, 11),
            surface=hsl(hue, 32 * s, 17),
            accent=hsl(hue, 65 * s, 36),
            code_bg=hsl(hue, 22 * s, 16),
            border=hsl(hue, 22 * s, 27),
            text=(hue, 12 * s, 90),
            muted=(hue, 10 * s, 64),
            heading=(hue, 85 * s, 68),
            link=(hue + 25, 90 * s, 70),
            dark=True,
        )
    return _build(
        bg=hsl(hue, 30 * s, 98),
        surface=hsl(hue, 55 * s, 88),
        accent=hsl(hue, 80 * s, 72),
        code_bg=hsl(hue, 35 * s, 93),
        border=hsl(hue, 40 * s, 78),
        text=(hue, 30 * s, 12),
        muted=(hue, 15 * s, 36),
        heading=(hue, 85 * s, 30),
        link=(hue + 25, 85 * s, 32),
        dark=False,
    )


def palette_random(seed: int, dark: bool) -> Palette:
    """Paleta con colores al azar: cada papel tiene su propio tono.

    El fondo, el texto, los títulos, los enlaces y el acento eligen tono y
    saturación al azar. Las luminosidades salen de rangos seguros (texto muy
    oscuro sobre fondo muy claro, o al revés) y :func:`readable` remata el
    contraste, así que el resultado es raro a propósito pero siempre legible.

    La misma ``seed`` da los mismos tonos en claro y en oscuro.
    """
    rnd = random.Random(seed)
    bg_h, text_h, head_h, link_h, acc_h = (rnd.uniform(0, 360) for _ in range(5))
    bg_s = rnd.uniform(25, 75)
    text_s = rnd.uniform(10, 45)
    head_s = rnd.uniform(55, 90)
    link_s = rnd.uniform(60, 95)
    acc_s = rnd.uniform(45, 85)
    if dark:
        bg_l = rnd.uniform(9, 14)
        return _build(
            bg=hsl(bg_h, bg_s * 0.5, bg_l),
            surface=hsl(bg_h, bg_s * 0.6, bg_l + 5),
            accent=hsl(acc_h, acc_s * 0.7, 34),
            code_bg=hsl(bg_h, bg_s * 0.5, bg_l + 4),
            border=hsl(bg_h, bg_s * 0.4, bg_l + 15),
            text=(text_h, text_s, 89),
            muted=(text_h, text_s * 0.5, 66),
            heading=(head_h, head_s, 72),
            link=(link_h, link_s, 72),
            dark=True,
        )
    bg_l = rnd.uniform(94, 98)
    return _build(
        bg=hsl(bg_h, bg_s, bg_l),
        surface=hsl(bg_h, bg_s, bg_l - 7),
        accent=hsl(acc_h, acc_s, 76),
        code_bg=hsl(bg_h, bg_s * 0.8, bg_l - 3),
        border=hsl(bg_h, bg_s * 0.6, 80),
        text=(text_h, text_s, 13),
        muted=(text_h, text_s * 0.6, 36),
        heading=(head_h, head_s, 30),
        link=(link_h, link_s, 30),
        dark=False,
    )


# ---------------------------------------------------------------------------
# Temas aleatorios
# ---------------------------------------------------------------------------


def new_seed() -> int:
    """Genera una semilla nueva para un tema aleatorio."""
    return random.randrange(1, 2**31)


def random_hue(seed: int) -> float:
    """Tono pseudoaleatorio (0-360) determinado por ``seed``."""
    return random.Random(seed).uniform(0.0, 360.0)


def random_normal(seed: int | None = None) -> Theme:
    """Tema de color normal con tono al azar. Es el tema con el que arranca la app."""
    seed = new_seed() if seed is None else seed
    return Theme(RANDOM_NORMAL_ID, "Color aleatorio", FAMILY_NORMAL, random_hue(seed), seed=seed)


def random_pastel(seed: int | None = None) -> Theme:
    """Tema pastel con tono al azar."""
    seed = new_seed() if seed is None else seed
    return Theme(RANDOM_PASTEL_ID, "Pastel aleatorio", FAMILY_PASTEL, random_hue(seed), seed=seed)


def random_palette(seed: int | None = None) -> Theme:
    """Paleta aleatoria con colores al azar (botón "Aleatorizar")."""
    seed = new_seed() if seed is None else seed
    return Theme(RANDOM_PALETTE_ID, "Paleta aleatoria", FAMILY_RANDOM, seed=seed)


def find_theme(theme_id: str) -> Theme | None:
    """Tema de los packs con ese id, o ``None`` si no existe."""
    return next((t for t in THEMES if t.id == theme_id), None)


# ---------------------------------------------------------------------------
# Contraste (para los tests y para quien quiera comprobar un tema nuevo)
# ---------------------------------------------------------------------------


def relative_luminance(hex_color: str) -> float:
    """Luminancia relativa WCAG de un color ``#rrggbb`` (0 = negro, 1 = blanco)."""

    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(hex_color[i : i + 2], 16) / 255) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """Contraste WCAG entre dos colores: 1 (nada) a 21 (blanco sobre negro).

    Se recomienda al menos 4,5 para texto normal y 3 para texto grande.
    """
    la, lb = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------


def preview_css(p: Palette) -> str:
    """CSS del documento HTML que muestra la vista de lectura (WebKit).

    No incluye el CSS del resaltado de código; eso lo añade
    :mod:`gleemd.renderer` con Pygments.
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
    """CSS de GTK para las partes de la interfaz que pinta Glee MD.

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
.pastel-sidebar .sidebar-section {{ padding: 2px 6px; }}
.pastel-sidebar .sidebar-arrow {{ color: {p.muted}; }}
.pastel-sidebar treeview.view {{ background-color: transparent; color: {p.text}; }}
.pastel-sidebar treeview.view:hover {{ background-color: alpha({p.accent}, 0.55); }}
.pastel-sidebar treeview.view:selected {{ background-color: {p.accent}; color: {p.text}; }}
.pastel-sidebar treeview.view.expander {{ color: {p.muted}; }}
.pastel-welcome {{ background-color: {p.bg}; color: {p.text}; }}
.pastel-welcome .welcome-title {{ color: {p.heading}; font-size: 24pt; font-weight: bold; }}
.pastel-welcome .welcome-muted {{ color: {p.muted}; }}
.pastel-welcome .welcome-hint {{ font-size: smaller; }}
.pastel-welcome button.welcome-card {{
    background-image: none; background-color: {p.surface}; color: {p.text};
    border: 1px solid {p.border}; border-radius: 12px; box-shadow: none;
}}
.pastel-welcome button.welcome-card:hover {{ background-color: alpha({p.accent}, 0.7); border-color: {p.accent}; }}
.pastel-welcome button.welcome-card .welcome-card-title {{ font-weight: bold; }}
textview.pastel-editor, textview.pastel-editor text {{ background-color: {p.bg}; color: {p.text}; }}
textview.pastel-editor text selection {{ background-color: {p.accent}; color: {p.text}; }}
textview.pastel-editor border.left, textview.pastel-editor gutter {{ background-color: {p.surface}; color: {p.muted}; }}
paned.pastel-paned > separator {{ background-color: {p.border}; }}
"""
