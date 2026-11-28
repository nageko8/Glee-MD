"""Ventana emergente para elegir el tema (Ver → Temas…, ``Ctrl+T``).

Aspecto::

    ┌─ Temas ──────────────────────────────────────────────────────────────┐
    │ Colores                                   │                          │
    │ [Azul] [Verde] [Rojo] [Naranja] ...       │   Vista previa del tema  │
    │ Pastel                                    │   seleccionado (WebKit,  │
    │ [Lavanda] [Menta] ... [Pastel aleatorio]  │   mismo renderer que el  │
    │ Aleatoria                                 │   documento)             │
    │ [Paleta aleatoria]  [🎲 Aleatorizar]      │                          │
    ├───────────────────────────────────────────┴──────────────────────────┤
    │                                              [Cancelar]  [Aplicar]   │
    └──────────────────────────────────────────────────────────────────────┘

* Cada tema es una **tarjeta** (:class:`ThemeCard`) con una muestra de sus
  colores (:class:`Swatch`, dibujada con cairo) y su nombre.
* Al hacer clic en una tarjeta solo cambia la **vista previa**. El tema no
  se aplica a la app hasta pulsar **Aplicar**; con **Cancelar** (o Esc)
  todo queda como estaba.
* **Aleatorizar** crea una paleta con colores al azar
  (:func:`gleemd.themes.random_palette`) y la selecciona. Se puede pulsar
  tantas veces como se quiera antes de aplicar.

Es un ``Gtk.Dialog`` clásico (sin HeaderBar), así que los botones y el marco
siguen el estilo del sistema, igual que la ventana principal.

Uso (lo hace ``app.py``)::

    dialog = ThemesDialog(ventana, tema_actual, oscuro, semilla_pastel)
    if dialog.run() == Gtk.ResponseType.APPLY:
        tema = dialog.selected
    dialog.destroy()
"""

from __future__ import annotations

import math

from . import renderer, themes
from .gtk_deps import Gtk
from .viewer import Viewer

#: Documento que se muestra en la vista previa del diálogo.
SAMPLE_MD = """\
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
"""


def _rgb(hex_color: str) -> tuple[float, float, float]:
    """``#rrggbb`` → (r, g, b) con valores 0-1, como los quiere cairo."""
    return tuple(int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))


def _rounded_rect(cr, x: float, y: float, w: float, h: float, r: float) -> None:
    """Añade al trazado de cairo un rectángulo con esquinas redondeadas."""
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class Swatch(Gtk.DrawingArea):
    """Miniatura de un tema: imita una ventana con panel lateral y texto.

    De izquierda a derecha: franja del panel (``surface``), barra del título
    (``heading``), dos líneas de texto (``text`` y ``muted``), una de enlace
    (``link``) y un punto con el color de acento (``accent``).
    """

    WIDTH = 132
    HEIGHT = 74

    def __init__(self, theme: themes.Theme, dark: bool):
        super().__init__()
        self.theme = theme
        self.dark = dark
        self.set_size_request(self.WIDTH, self.HEIGHT)
        self.connect("draw", self._on_draw)

    def set_theme(self, theme: themes.Theme) -> None:
        """Cambia el tema que se dibuja y repinta."""
        self.theme = theme
        self.queue_draw()

    def _on_draw(self, _widget, cr) -> bool:
        p = self.theme.palette(self.dark)
        w, h = self.get_allocated_width(), self.get_allocated_height()

        # Fondo con borde.
        _rounded_rect(cr, 1, 1, w - 2, h - 2, 8)
        cr.set_source_rgb(*_rgb(p.bg))
        cr.fill_preserve()
        cr.set_source_rgb(*_rgb(p.border))
        cr.set_line_width(1.5)
        cr.stroke()

        # Panel lateral.
        cr.save()
        _rounded_rect(cr, 1, 1, w - 2, h - 2, 8)
        cr.clip()
        cr.set_source_rgb(*_rgb(p.surface))
        cr.rectangle(1, 1, 30, h - 2)
        cr.fill()
        cr.restore()

        # "Texto": barras de colores.
        x = 40
        for color, y, width, height in (
            (p.heading, 12, 62, 7),
            (p.text, 27, 80, 4),
            (p.muted, 36, 70, 4),
            (p.link, 47, 44, 4),
        ):
            _rounded_rect(cr, x, y, min(width, w - x - 8), height, height / 2)
            cr.set_source_rgb(*_rgb(color))
            cr.fill()

        # Punto de acento.
        cr.arc(w - 16, h - 15, 7, 0, 2 * math.pi)
        cr.set_source_rgb(*_rgb(p.accent))
        cr.fill()
        return False


class ThemeCard(Gtk.FlowBoxChild):
    """Tarjeta seleccionable: muestra de colores + nombre del tema."""

    def __init__(self, theme: themes.Theme, dark: bool):
        super().__init__()
        self.theme = theme
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_border_width(4)
        self.swatch = Swatch(theme, dark)
        self.label = Gtk.Label(label=theme.name)
        box.pack_start(self.swatch, False, False, 0)
        box.pack_start(self.label, False, False, 0)
        self.add(box)
        self.set_tooltip_text(theme.name)

    def set_theme(self, theme: themes.Theme) -> None:
        """Cambia el tema de la tarjeta (la usa la tarjeta "Aleatoria")."""
        self.theme = theme
        self.swatch.set_theme(theme)
        self.label.set_text(theme.name)
        self.set_tooltip_text(theme.name)


class ThemesDialog(Gtk.Dialog):
    """Diálogo de temas. Ver el docstring del módulo.

    Atributos:
        selected: tema elegido en el diálogo (el actual hasta que se cambie).
    """

    def __init__(self, parent: Gtk.Window | None, current: themes.Theme, dark: bool, pastel_seed: int):
        super().__init__(title="Temas", transient_for=parent, modal=True, use_header_bar=False)
        self.dark = dark
        self.selected = current
        self._flowboxes: list[Gtk.FlowBox] = []

        self.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Aplicar", Gtk.ResponseType.APPLY)
        self.set_default_response(Gtk.ResponseType.APPLY)
        self.set_default_size(980, 620)

        # --- Columna izquierda: packs de temas ----------------------------
        packs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        packs.set_border_width(12)

        self._add_section(packs, "Colores", themes.NORMAL_THEMES)
        self._add_section(packs, "Pastel", themes.PASTEL_THEMES + [themes.random_pastel(pastel_seed)])

        # Sección "Aleatoria": una tarjeta que cambia con cada "Aleatorizar".
        # Si el tema actual es aleatorio (como el de arranque), empieza con él.
        current_is_random = current.id in (themes.RANDOM_NORMAL_ID, themes.RANDOM_PALETTE_ID)
        self.random_card = ThemeCard(current if current_is_random else themes.random_palette(), dark)
        random_box = self._add_section(packs, "Aleatoria", [])
        random_box.add(self.random_card)
        self.random_card.set_visible(current_is_random)
        self.random_card.set_no_show_all(not current_is_random)

        randomize = Gtk.Button(label="🎲 Aleatorizar")
        randomize.set_tooltip_text("Genera una paleta con colores al azar")
        randomize.set_halign(Gtk.Align.START)
        randomize.connect("clicked", self._on_randomize)
        packs.pack_start(randomize, False, False, 4)

        packs_scroller = Gtk.ScrolledWindow()
        packs_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        packs_scroller.add(packs)

        # --- Columna derecha: vista previa --------------------------------
        self.preview = Viewer()
        self.preview.set_size_request(340, -1)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.pack1(packs_scroller, True, False)
        paned.pack2(self.preview, False, False)
        paned.set_position(600)

        content = self.get_content_area()
        content.pack_start(paned, True, True, 0)
        content.show_all()

        self._select_theme(current)
        self._update_preview()

    # ------------------------------------------------------------ construcción

    def _add_section(self, parent: Gtk.Box, title: str, theme_list: list[themes.Theme]) -> Gtk.FlowBox:
        """Añade un título y una rejilla de tarjetas. Devuelve la rejilla."""
        label = Gtk.Label(xalign=0)
        label.set_markup(f"<b>{title}</b>")
        label.set_margin_top(8)
        parent.pack_start(label, False, False, 0)

        flowbox = Gtk.FlowBox()
        flowbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        flowbox.set_activate_on_single_click(True)
        flowbox.set_homogeneous(True)
        flowbox.set_max_children_per_line(6)
        flowbox.set_row_spacing(4)
        flowbox.set_column_spacing(4)
        flowbox.connect("child-activated", self._on_card_activated)
        for theme in theme_list:
            flowbox.add(ThemeCard(theme, self.dark))
        parent.pack_start(flowbox, False, False, 0)
        self._flowboxes.append(flowbox)
        return flowbox

    # -------------------------------------------------------------- selección

    def _select_theme(self, theme: themes.Theme) -> None:
        """Marca la tarjeta del tema dado (por id), si está en el diálogo."""
        for flowbox in self._flowboxes:
            for card in flowbox.get_children():
                if card.theme.id == theme.id and card.get_visible():
                    self._select_card(flowbox, card)
                    return

    def _select_card(self, flowbox: Gtk.FlowBox, card: ThemeCard) -> None:
        # Cada sección es una FlowBox distinta: al elegir en una hay que
        # quitar la selección de las demás para que solo haya una marcada.
        for other in self._flowboxes:
            if other is not flowbox:
                other.unselect_all()
        flowbox.select_child(card)
        self.selected = card.theme

    def _on_card_activated(self, flowbox: Gtk.FlowBox, card: ThemeCard) -> None:
        self._select_card(flowbox, card)
        self._update_preview()

    def _on_randomize(self, _button) -> None:
        """Nueva paleta aleatoria en la tarjeta "Aleatoria", seleccionada."""
        self.random_card.set_theme(themes.random_palette())
        self.random_card.set_no_show_all(False)
        self.random_card.show_all()
        self._select_card(self.random_card.get_parent(), self.random_card)
        self._update_preview()

    def _update_preview(self) -> None:
        html = renderer.render(SAMPLE_MD, self.selected.palette(self.dark), "Vista previa")
        self.preview.load(html, None, keep_scroll=False)
