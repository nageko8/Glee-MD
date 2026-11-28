"""Pantalla de bienvenida: lo que se ve cuando no hay ningún documento abierto.

Tiene dos modos (:meth:`WelcomePage.set_mode`):

* **Primera vez** (no hay recientes ni carpetas): «Crear un .md»,
  «Abrir carpeta…» y «Abrir archivo…».
* **De vuelta** (por ejemplo, tras cerrar el documento con Ctrl+W):
  «Abrir archivo…», «Abrir carpeta…» y «Continuar con «último.md»».

Los botones de crear y abrir usan directamente las acciones ``win.*`` de la
ventana. «Continuar» emite la señal ``continue-requested`` con la ruta.
Los colores salen de :func:`gleemd.themes.gtk_css` (clases ``pastel-welcome``
y ``welcome-card``).
"""

from __future__ import annotations

import os

from . import APP_NAME, APP_SLUG
from .gtk_deps import GdkPixbuf, GLib, GObject, Gtk, Pango
from .sidebar import short_dir


def _logo(size: int) -> Gtk.Image:
    """Icono de la app: el instalado o, sin instalar, el SVG de ``data/``."""
    if Gtk.IconTheme.get_default().has_icon(APP_SLUG):
        image = Gtk.Image.new_from_icon_name(APP_SLUG, Gtk.IconSize.DIALOG)
        image.set_pixel_size(size)
        return image
    svg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", f"{APP_SLUG}.svg")
    try:
        return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(svg, size, size))
    except GLib.Error:
        return Gtk.Image.new_from_icon_name("text-x-generic", Gtk.IconSize.DIALOG)


def _card(icon: str, title: str, subtitle: str) -> tuple[Gtk.Button, Gtk.Label]:
    """Botón grande tipo tarjeta: icono, título y una línea de detalle."""
    button = Gtk.Button()
    button.set_relief(Gtk.ReliefStyle.NONE)
    button.get_style_context().add_class("welcome-card")
    button.set_size_request(180, 120)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.set_margin_top(14)
    box.set_margin_bottom(14)
    box.set_margin_start(12)
    box.set_margin_end(12)
    image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DND)
    image.set_pixel_size(32)
    box.pack_start(image, False, False, 0)
    label = Gtk.Label(label=title)
    label.get_style_context().add_class("welcome-card-title")
    label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    label.set_max_width_chars(22)
    box.pack_start(label, False, False, 0)
    detail = Gtk.Label(label=subtitle)
    detail.get_style_context().add_class("welcome-muted")
    detail.set_ellipsize(Pango.EllipsizeMode.START)
    detail.set_max_width_chars(24)
    box.pack_start(detail, False, False, 0)
    button.add(box)
    return button, detail


class WelcomePage(Gtk.EventBox):
    """Página de bienvenida. Ver el docstring del módulo.

    Señales:
        continue-requested(path: str): pulsado «Continuar con…».
    """

    __gsignals__ = {
        "continue-requested": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self):
        super().__init__()
        self.get_style_context().add_class("pastel-welcome")
        self._last_file: str | None = None

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_halign(Gtk.Align.CENTER)
        outer.set_valign(Gtk.Align.CENTER)
        outer.set_margin_start(24)
        outer.set_margin_end(24)
        self.add(outer)

        outer.pack_start(_logo(96), False, False, 0)

        self.title = Gtk.Label()
        self.title.get_style_context().add_class("welcome-title")
        outer.pack_start(self.title, False, False, 0)

        self.subtitle = Gtk.Label()
        self.subtitle.get_style_context().add_class("welcome-muted")
        self.subtitle.set_line_wrap(True)
        self.subtitle.set_justify(Gtk.Justification.CENTER)
        self.subtitle.set_max_width_chars(60)
        outer.pack_start(self.subtitle, False, False, 4)

        self.cards = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        self.cards.set_halign(Gtk.Align.CENTER)
        self.cards.set_margin_top(14)
        outer.pack_start(self.cards, False, False, 0)

        self.new_card, _ = _card("document-new-symbolic", "Crear un .md", "Ctrl+N")
        self.new_card.set_action_name("win.new")
        self.folder_card, _ = _card("folder-open-symbolic", "Abrir carpeta…", "Ctrl+Shift+O")
        self.folder_card.set_action_name("win.open-folder")
        self.file_card, _ = _card("document-open-symbolic", "Abrir archivo…", "Ctrl+O")
        self.file_card.set_action_name("win.open")
        self.continue_card, self.continue_detail = _card("media-playback-start-symbolic", "Continuar", "")
        self.continue_card.connect("clicked", self._on_continue)
        self._continue_title = self.continue_card.get_child().get_children()[1]

        hint = Gtk.Label(
            label="Las carpetas abiertas aparecen en el panel lateral (☰ o F9). "
            "Ctrl+E alterna entre lectura y edición."
        )
        hint.get_style_context().add_class("welcome-muted")
        hint.get_style_context().add_class("welcome-hint")
        hint.set_line_wrap(True)
        hint.set_justify(Gtk.Justification.CENTER)
        hint.set_max_width_chars(70)
        hint.set_margin_top(18)
        outer.pack_start(hint, False, False, 0)

        self.show_all()

    def set_mode(self, first_run: bool, last_file: str | None) -> None:
        """Elige los botones según sea la primera vez o una vuelta.

        Args:
            first_run: no hay recientes ni carpetas todavía.
            last_file: último archivo leído; si existe se ofrece «Continuar».
        """
        for child in self.cards.get_children():
            self.cards.remove(child)

        if first_run:
            self.title.set_text(f"Bienvenido a {APP_NAME}")
            self.subtitle.set_text(
                "Un lector y editor de Markdown sencillo y con colores suaves.\n"
                "Empieza creando un documento o abriendo la carpeta donde guardas tus notas."
            )
            order = [self.new_card, self.folder_card, self.file_card]
        else:
            self.title.set_text("Hola de nuevo")
            self.subtitle.set_text("¿Qué quieres leer hoy?")
            order = [self.file_card, self.folder_card]
            if last_file and os.path.isfile(last_file):
                self._last_file = last_file
                self._continue_title.set_text(f"Continuar con «{os.path.basename(last_file)}»")
                self.continue_detail.set_text(short_dir(last_file))
                self.continue_card.set_tooltip_text(last_file)
                order.append(self.continue_card)
            else:
                self._last_file = None
                order.insert(0, self.new_card)

        for card in order:
            self.cards.pack_start(card, False, False, 0)
        self.cards.show_all()

    def _on_continue(self, _button) -> None:
        if self._last_file:
            self.emit("continue-requested", self._last_file)
