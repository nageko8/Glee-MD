"""Editor de paletas (botón «Editar…» del diálogo de temas).

Aspecto::

    ┌─ Editar paleta ───────────────────────────────────────────────────────┐
    │ Nombre  [Mi paleta              ]   │                                 │
    │ Variante  [ Claro | Oscuro ]        │   Vista previa en directo       │
    │ Fondo                [■]            │   (mismo renderer que el        │
    │ Panel y superficies  [■]            │    documento)                   │
    │ Texto                [■]   ...      │                                 │
    │ ⚠ Poco contraste: Texto sobre Fondo │                                 │
    ├─────────────────────────────────────┴─────────────────────────────────┤
    │                                              [Cancelar]  [Guardar]    │
    └───────────────────────────────────────────────────────────────────────┘

Cualquier tema se puede editar: al cambiar un color se convierte en una
paleta del usuario (:func:`gleemd.themes.to_custom`) con sus dos variantes,
clara y oscura, que se editan por separado con el selector «Variante».

El diálogo no guarda nada: quien lo abre lee :meth:`PaletteEditor.result`
si la respuesta es ``Gtk.ResponseType.ACCEPT`` y lo guarda con
:class:`gleemd.palettes.PaletteStore`.
"""

from __future__ import annotations

from . import renderer, themes
from .gtk_deps import Gdk, Gtk
from .viewer import Viewer

#: Documento de muestra de las vistas previas (también lo usa el diálogo de temas).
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

#: Contraste mínimo por debajo del cual el editor avisa (no impide guardar).
WARN_TEXT = 4.5
WARN_OTHER = 3.0


def rgba_from_hex(hex_color: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    rgba.parse(hex_color)
    return rgba


def hex_from_rgba(rgba: Gdk.RGBA) -> str:
    return "#{:02x}{:02x}{:02x}".format(
        round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255)
    )


def contrast_warnings(p: themes.Palette) -> list[str]:
    """Combinaciones con poco contraste, como texto para mostrar."""
    checks = [("text", "bg", WARN_TEXT), ("text", "surface", WARN_TEXT)]
    checks += [(role, "bg", WARN_OTHER) for role in ("muted", "heading", "link")]
    problems = []
    for fg, bg, minimum in checks:
        ratio = themes.contrast(getattr(p, fg), getattr(p, bg))
        if ratio < minimum:
            problems.append(f"{themes.COLOR_LABELS[fg]} sobre {themes.COLOR_LABELS[bg].lower()} ({ratio:.1f}:1)")
    return problems


def suggested_name(theme: themes.Theme) -> str:
    """Nombre inicial al editar o guardar un tema."""
    if theme.is_custom:
        return theme.name
    if theme.family == themes.FAMILY_RANDOM or theme.id == themes.RANDOM_NORMAL_ID:
        return "Mi paleta"
    return f"{theme.name} personalizado"


class PaletteEditor(Gtk.Dialog):
    """Editor de una paleta. Ver el docstring del módulo."""

    def __init__(self, parent: Gtk.Window | None, theme: themes.Theme, dark: bool):
        super().__init__(title="Editar paleta", transient_for=parent, modal=True, use_header_bar=False)
        self.theme = themes.to_custom(theme, suggested_name(theme))
        self.editing_dark = dark
        self._buttons: dict[str, Gtk.ColorButton] = {}

        self.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Guardar", Gtk.ResponseType.ACCEPT)
        self.set_default_response(Gtk.ResponseType.ACCEPT)
        self.set_default_size(860, 560)

        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        grid.set_border_width(14)

        self.name_entry = Gtk.Entry()
        self.name_entry.set_text(self.theme.name)
        self.name_entry.set_activates_default(True)
        self.name_entry.connect("changed", self._on_name_changed)
        grid.attach(Gtk.Label(label="Nombre", xalign=0), 0, 0, 1, 1)
        grid.attach(self.name_entry, 1, 0, 1, 1)

        variant = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        variant.get_style_context().add_class("linked")
        self.light_radio = Gtk.RadioButton.new_with_label(None, "Claro")
        self.dark_radio = Gtk.RadioButton.new_with_label_from_widget(self.light_radio, "Oscuro")
        for radio in (self.light_radio, self.dark_radio):
            radio.set_mode(False)  # Como botones unidos, no como círculos.
            variant.pack_start(radio, True, True, 0)
        (self.dark_radio if dark else self.light_radio).set_active(True)
        self.dark_radio.connect("toggled", self._on_variant_toggled)
        grid.attach(Gtk.Label(label="Variante", xalign=0), 0, 1, 1, 1)
        grid.attach(variant, 1, 1, 1, 1)

        for row, role in enumerate(themes.COLOR_ROLES, start=2):
            button = Gtk.ColorButton()
            button.set_use_alpha(False)
            button.set_title(themes.COLOR_LABELS[role])
            button.set_halign(Gtk.Align.START)
            button.connect("color-set", self._on_color_set, role)
            self._buttons[role] = button
            grid.attach(Gtk.Label(label=themes.COLOR_LABELS[role], xalign=0), 0, row, 1, 1)
            grid.attach(button, 1, row, 1, 1)

        self.warning = Gtk.Label(xalign=0)
        self.warning.set_line_wrap(True)
        self.warning.set_max_width_chars(36)
        grid.attach(self.warning, 0, len(themes.COLOR_ROLES) + 2, 2, 1)

        hint = Gtk.Label(
            label="Cada variante se edita por separado: la clara se usa en modo claro "
            "y la oscura en modo oscuro.",
            xalign=0,
        )
        hint.set_line_wrap(True)
        hint.set_max_width_chars(36)
        hint.get_style_context().add_class("dim-label")
        grid.attach(hint, 0, len(themes.COLOR_ROLES) + 3, 2, 1)

        left = Gtk.ScrolledWindow()
        left.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        left.add(grid)

        self.preview = Viewer()
        self.preview.set_size_request(380, -1)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.pack1(left, False, False)
        paned.pack2(self.preview, True, False)
        paned.set_position(400)

        content = self.get_content_area()
        content.pack_start(paned, True, True, 0)
        content.show_all()

        self._load_variant()

    # ------------------------------------------------------------ resultado

    def result(self) -> themes.Theme:
        """La paleta editada, con el nombre escrito (mantiene el id si ya tenía)."""
        name = self.name_entry.get_text().strip() or self.theme.name
        return themes.to_custom(self.theme, name)

    # ------------------------------------------------------------ callbacks

    def _palette(self) -> themes.Palette:
        return self.theme.palette(self.editing_dark)

    def _load_variant(self) -> None:
        """Pone en los botones los colores de la variante que se edita."""
        p = self._palette()
        for role, button in self._buttons.items():
            button.set_rgba(rgba_from_hex(getattr(p, role)))
        self._refresh()

    def _refresh(self) -> None:
        p = self._palette()
        problems = contrast_warnings(p)
        if problems:
            self.warning.set_text("⚠ Poco contraste: " + "; ".join(problems))
        else:
            self.warning.set_text("✓ Contraste suficiente")
        # Se incrusta el scroll actual para que la vista no salte arriba con cada color.
        html = renderer.render(SAMPLE_MD, p, "Vista previa", self.preview.scroll_y)
        self.preview.load(html, None, keep_scroll=True)

    def _on_color_set(self, button: Gtk.ColorButton, role: str) -> None:
        self.theme = themes.with_color(self.theme, self.editing_dark, role, hex_from_rgba(button.get_rgba()))
        self._refresh()

    def _on_variant_toggled(self, radio: Gtk.RadioButton) -> None:
        self.editing_dark = radio.get_active()
        self._load_variant()

    def _on_name_changed(self, entry: Gtk.Entry) -> None:
        self.set_response_sensitive(Gtk.ResponseType.ACCEPT, bool(entry.get_text().strip()))
