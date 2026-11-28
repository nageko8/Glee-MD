"""Panel lateral de archivos recientes.

Solo muestra la lista; no sabe nada de abrir archivos ni de configuración.
Comunica lo que hace el usuario con señales, y la ventana decide qué hacer.

La apertura, el cierre y el arrastre del panel los gestiona
:class:`pastelmd.window.MainWindow`, porque dependen del ``Gtk.Paned`` que lo
contiene.
"""

from __future__ import annotations

import os

from .gtk_deps import GObject, Gtk, Pango


class RecentRow(Gtk.ListBoxRow):
    """Fila de la lista: nombre del archivo, carpeta y botón ✕ para quitarla."""

    def __init__(self, path: str, exists: bool, current: bool):
        super().__init__()
        self.path = path
        self.exists = exists
        self.set_tooltip_text(path if exists else f"{path}\n(ya no existe)")
        if not exists:
            self.get_style_context().add_class("missing")
        if current:
            self.get_style_context().add_class("current")

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        box.set_margin_start(10)
        box.set_margin_end(4)
        box.set_margin_top(5)
        box.set_margin_bottom(5)

        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        name = Gtk.Label(label=os.path.basename(path), xalign=0)
        name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        folder = Gtk.Label(label=self._short_dir(path), xalign=0)
        folder.set_ellipsize(Pango.EllipsizeMode.START)
        folder.get_style_context().add_class("recent-dir")
        labels.pack_start(name, False, False, 0)
        labels.pack_start(folder, False, False, 0)
        box.pack_start(labels, True, True, 0)

        self.remove_button = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        self.remove_button.set_relief(Gtk.ReliefStyle.NONE)
        self.remove_button.set_tooltip_text("Quitar de recientes")
        self.remove_button.set_valign(Gtk.Align.CENTER)
        box.pack_end(self.remove_button, False, False, 0)

        self.add(box)

    @staticmethod
    def _short_dir(path: str) -> str:
        """Carpeta del archivo, con ``~`` en lugar de la carpeta personal."""
        folder = os.path.dirname(path)
        home = os.path.expanduser("~")
        if folder == home or folder.startswith(home + os.sep):
            folder = "~" + folder[len(home) :]
        return folder


class Sidebar(Gtk.Box):
    """Panel con el título "Recientes", la lista y el botón "Limpiar lista".

    Señales:
        file-activated(path: str): el usuario hizo clic en un reciente.
        file-removed(path: str): el usuario pulsó ✕ en un reciente.
        clear-requested(): el usuario pulsó "Limpiar lista".
    """

    __gsignals__ = {
        "file-activated": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "file-removed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "clear-requested": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.get_style_context().add_class("pastel-sidebar")
        # Ancho mínimo del contenido. El Paned puede encogerlo más (hasta
        # cerrarlo) porque la ventana lo añade con shrink=True.
        self.set_size_request(160, -1)

        title = Gtk.Label(label="Recientes", xalign=0)
        title.get_style_context().add_class("sidebar-title")
        title.set_margin_start(12)
        title.set_margin_top(10)
        title.set_margin_bottom(6)
        self.pack_start(title, False, False, 0)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.set_activate_on_single_click(True)
        self.listbox.connect("row-activated", self._on_row_activated)
        placeholder = Gtk.Label(label="Aún no hay archivos recientes.\nUsa Archivo → Abrir…")
        placeholder.set_justify(Gtk.Justification.CENTER)
        placeholder.get_style_context().add_class("recent-dir")
        placeholder.set_margin_top(20)
        placeholder.show()
        self.listbox.set_placeholder(placeholder)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.listbox)
        self.pack_start(scroller, True, True, 0)

        self.clear_button = Gtk.Button(label="Limpiar lista")
        self.clear_button.set_relief(Gtk.ReliefStyle.NONE)
        self.clear_button.set_margin_start(6)
        self.clear_button.set_margin_end(6)
        self.clear_button.set_margin_top(4)
        self.clear_button.set_margin_bottom(6)
        self.clear_button.connect("clicked", lambda _b: self.emit("clear-requested"))
        self.pack_end(self.clear_button, False, False, 0)

    def refresh(self, paths: list[str], current: str | None, exists=os.path.isfile) -> None:
        """Vuelve a construir la lista.

        Args:
            paths: rutas, de la más reciente a la más antigua.
            current: ruta del documento abierto (se resalta), o ``None``.
            exists: función para comprobar si un archivo existe (inyectable
                para pruebas).
        """
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        for path in paths:
            row = RecentRow(path, exists(path), path == current)
            row.remove_button.connect("clicked", lambda _b, p=path: self.emit("file-removed", p))
            self.listbox.add(row)
        self.listbox.show_all()
        self.clear_button.set_sensitive(bool(paths))

    def _on_row_activated(self, _listbox, row: RecentRow) -> None:
        self.emit("file-activated", row.path)
