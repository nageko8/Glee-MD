"""Ventana emergente para elegir el tema (Ver → Temas…, ``Ctrl+T``).

Aspecto::

    ┌─ Temas ──────────────────────────────────────────────────────────────┐
    │ Colores                                   │                          │
    │ [Azul] [Verde] [Rojo] [Naranja] ...       │   Vista previa del tema  │
    │ Pastel                                    │   seleccionado (WebKit,  │
    │ [Lavanda] [Menta] [Melocotón] ...         │   mismo renderer que el  │
    │ Aleatoria                                 │   documento)             │
    │ [Paleta aleatoria]  [🎲 Aleatorizar]      │                          │
    │ Mis paletas                               │                          │
    │ [Mi paleta] [Otra] ...                    │                          │
    │ [✏ Editar…] [💾 Guardar…] │ [Importar…] [Exportar…] [Eliminar] [📁] │
    ├───────────────────────────────────────────┴──────────────────────────┤
    │                                              [Cancelar]  [Aplicar]   │
    └──────────────────────────────────────────────────────────────────────┘

* Cada tema es una **tarjeta** (:class:`ThemeCard`) con una muestra de sus
  colores (:class:`Swatch`, dibujada con cairo) y su nombre.
* Al hacer clic en una tarjeta solo cambia la **vista previa**. El tema no
  se aplica a la app hasta pulsar **Aplicar**; con **Cancelar** (o Esc)
  todo queda como estaba (las paletas guardadas, en cambio, ya quedan en
  disco).
* **Aleatorizar** crea una paleta con colores al azar
  (:func:`gleemd.themes.random_palette`) y la selecciona.
* **Mis paletas** son los archivos JSON de :class:`gleemd.palettes.PaletteStore`:

  - **Editar…** abre :class:`gleemd.palette_editor.PaletteEditor` con el
    tema seleccionado; al guardar, una paleta propia se sobrescribe y
    cualquier otro tema se guarda como paleta nueva.
  - **Guardar…** guarda el tema seleccionado tal cual (pide un nombre).
  - **Importar…** / **Exportar…** copian archivos ``.json`` de paleta.
  - **Eliminar** borra la paleta propia seleccionada; 📁 abre su carpeta.

Es un ``Gtk.Dialog`` clásico (sin HeaderBar), así que los botones y el marco
siguen el estilo del sistema, igual que la ventana principal.

Uso (lo hace ``app.py``)::

    dialog = ThemesDialog(ventana, tema_actual, oscuro, almacen_de_paletas)
    if dialog.run() == Gtk.ResponseType.APPLY:
        tema = dialog.selected
    dialog.destroy()
"""

from __future__ import annotations

import math

from . import renderer, themes
from .gtk_deps import Gio, Gtk
from .palette_editor import SAMPLE_MD, PaletteEditor, suggested_name
from .palettes import PaletteStore, slugify
from .viewer import Viewer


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




def _json_filter() -> Gtk.FileFilter:
    json_filter = Gtk.FileFilter()
    json_filter.set_name("Paletas de Glee MD (*.json)")
    json_filter.add_pattern("*.json")
    json_filter.add_mime_type("application/json")
    return json_filter


class ThemesDialog(Gtk.Dialog):
    """Diálogo de temas. Ver el docstring del módulo.

    Atributos:
        selected: tema elegido en el diálogo (el actual hasta que se cambie).
    """

    def __init__(self, parent: Gtk.Window | None, current: themes.Theme, dark: bool, store: PaletteStore):
        super().__init__(title="Temas", transient_for=parent, modal=True, use_header_bar=False)
        self.dark = dark
        self.selected = current
        self.store = store
        #: Tema aplicado al abrir el diálogo (None si se borró su paleta).
        self._current: themes.Theme | None = current
        self._flowboxes: list[Gtk.FlowBox] = []

        self.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Aplicar", Gtk.ResponseType.APPLY)
        self.set_default_response(Gtk.ResponseType.APPLY)
        self.set_default_size(1000, 660)

        # --- Columna izquierda: packs de temas ----------------------------
        packs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        packs.set_border_width(12)

        self._add_section(packs, "Colores", themes.NORMAL_THEMES)
        self._add_section(packs, "Pastel", themes.PASTEL_THEMES)

        # Sección "Aleatoria": una tarjeta que cambia con cada "Aleatorizar".
        # Si el tema actual es aleatorio (como el de la primera vez), empieza con él.
        current_is_random = current.id in (themes.RANDOM_NORMAL_ID, themes.RANDOM_PALETTE_ID)
        self.random_card = ThemeCard(current if current_is_random else themes.random_palette(), dark)
        random_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        random_box = self._add_section(packs, "Aleatoria", [], container=random_row)
        random_box.set_max_children_per_line(1)
        random_box.add(self.random_card)
        self.random_card.set_visible(current_is_random)
        self.random_card.set_no_show_all(not current_is_random)
        randomize = Gtk.Button(label="🎲 Aleatorizar")
        randomize.set_tooltip_text("Genera una paleta con colores al azar")
        randomize.set_valign(Gtk.Align.CENTER)
        randomize.connect("clicked", self._on_randomize)
        random_row.pack_start(randomize, False, False, 0)

        # Sección "Mis paletas": las del usuario (archivos JSON).
        self.mine_box = self._add_section(packs, "Mis paletas", [])
        self.mine_empty = Gtk.Label(
            label="Aún no tienes paletas. Elige o aleatoriza un tema y pulsa Guardar… o Editar…",
            xalign=0,
        )
        self.mine_empty.get_style_context().add_class("dim-label")
        self.mine_empty.set_line_wrap(True)
        packs.pack_start(self.mine_empty, False, False, 0)

        packs_scroller = Gtk.ScrolledWindow()
        packs_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        packs_scroller.add(packs)

        # --- Barra de acciones de paletas (siempre visible) ---------------
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        actions.set_border_width(10)
        self.edit_button = self._action_button(actions, "✏ Editar…", "Cambiar los colores del tema seleccionado", self._on_edit)
        self.save_button = self._action_button(actions, "💾 Guardar…", "Guardar el tema seleccionado en Mis paletas", self._on_save)
        actions.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 4)
        self._action_button(actions, "Importar…", "Añadir paletas desde archivos .json", self._on_import)
        self.export_button = self._action_button(actions, "Exportar…", "Guardar el tema seleccionado como archivo .json", self._on_export)
        self.delete_button = self._action_button(actions, "Eliminar", "Borrar la paleta seleccionada de Mis paletas", self._on_delete)
        folder = Gtk.Button.new_from_icon_name("folder-open-symbolic", Gtk.IconSize.BUTTON)
        folder.set_tooltip_text(f"Abrir la carpeta de paletas ({self.store.directory})")
        folder.connect("clicked", self._on_open_folder)
        actions.pack_end(folder, False, False, 0)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        left.pack_start(packs_scroller, True, True, 0)
        left.pack_start(Gtk.Separator(), False, False, 0)
        left.pack_start(actions, False, False, 0)

        # --- Columna derecha: vista previa --------------------------------
        self.preview = Viewer()
        self.preview.set_size_request(340, -1)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.pack1(left, True, False)
        paned.pack2(self.preview, False, False)
        paned.set_position(630)

        content = self.get_content_area()
        content.pack_start(paned, True, True, 0)
        content.show_all()

        self._reload_mine()
        self._select_theme(current)
        self._update_preview()
        self._update_buttons()

    # ------------------------------------------------------------ construcción

    def _add_section(self, parent: Gtk.Box, title: str, theme_list: list[themes.Theme],
                     container: Gtk.Box | None = None) -> Gtk.FlowBox:
        """Añade un título y una rejilla de tarjetas. Devuelve la rejilla.

        Con ``container``, la rejilla va dentro de esa caja (para poner
        botones a su lado) y la caja se añade a ``parent``.
        """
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
        flowbox.set_valign(Gtk.Align.START)
        flowbox.connect("child-activated", self._on_card_activated)
        for theme in theme_list:
            flowbox.add(ThemeCard(theme, self.dark))
        if container is not None:
            container.pack_start(flowbox, False, False, 0)
            parent.pack_start(container, False, False, 0)
        else:
            parent.pack_start(flowbox, False, False, 0)
        self._flowboxes.append(flowbox)
        return flowbox

    @staticmethod
    def _action_button(box: Gtk.Box, label: str, tooltip: str, callback) -> Gtk.Button:
        button = Gtk.Button(label=label)
        button.set_tooltip_text(tooltip)
        button.connect("clicked", lambda _b: callback())
        box.pack_start(button, False, False, 0)
        return button

    def _reload_mine(self) -> None:
        """Vuelve a leer «Mis paletas» del disco y rehace sus tarjetas."""
        for child in self.mine_box.get_children():
            self.mine_box.remove(child)
        saved = self.store.load_all()
        # El tema aplicado puede ser una paleta propia cuyo archivo ya no
        # existe (se borró a mano): se muestra igualmente para poder guardarla.
        current = self._current
        if current is not None and current.is_custom and not any(t.id == current.id for t in saved):
            saved.insert(0, current)
        for theme in saved:
            self.mine_box.add(ThemeCard(theme, self.dark))
        self.mine_box.show_all()
        self.mine_empty.set_visible(not saved)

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
        self._update_buttons()

    def _choose(self, theme: themes.Theme) -> None:
        """Selecciona ``theme`` (aunque no tenga tarjeta) y actualiza la vista."""
        self.selected = theme
        self._select_theme(theme)
        self._update_preview()
        self._update_buttons()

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

    def _is_saved(self, theme: themes.Theme) -> bool:
        path = self.store.path_for(theme)
        return path is not None and path.exists()

    def _update_buttons(self) -> None:
        saved = self._is_saved(self.selected)
        self.save_button.set_sensitive(not saved)
        self.delete_button.set_sensitive(saved)

    # ------------------------------------------------------- acciones paletas

    def _store_and_select(self, theme: themes.Theme) -> None:
        """Guarda ``theme`` en Mis paletas, recarga la sección y lo selecciona."""
        try:
            saved = self.store.save(theme)
        except (OSError, ValueError) as exc:
            self._message(Gtk.MessageType.ERROR, "No se pudo guardar la paleta", str(exc))
            return
        self._reload_mine()
        self._choose(saved)

    def _on_edit(self) -> None:
        editor = PaletteEditor(self, self.selected, self.dark)
        response = editor.run()
        edited = editor.result()
        editor.destroy()
        if response == Gtk.ResponseType.ACCEPT:
            self._store_and_select(edited)

    def _on_save(self) -> None:
        name = self._ask_name(suggested_name(self.selected))
        if name:
            self._store_and_select(themes.to_custom(self.selected, name))

    def _on_import(self) -> None:
        dialog = Gtk.FileChooserDialog(title="Importar paletas", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Importar", Gtk.ResponseType.ACCEPT)
        dialog.set_select_multiple(True)
        dialog.add_filter(_json_filter())
        response = dialog.run()
        paths = dialog.get_filenames()
        dialog.destroy()
        if response != Gtk.ResponseType.ACCEPT:
            return
        imported, errors = [], []
        for path in paths:
            try:
                imported.append(self.store.import_file(path))
            except (OSError, ValueError) as exc:
                errors.append(str(exc))
        self._reload_mine()
        if imported:
            self._choose(imported[-1])
        if errors:
            self._message(Gtk.MessageType.WARNING, "Algunas paletas no se pudieron importar", "\n\n".join(errors))

    def _export_name(self) -> str:
        """Nombre con el que se exporta: el del tema, o «Mi paleta» si es aleatorio."""
        theme = self.selected
        if theme.family in (themes.FAMILY_NORMAL, themes.FAMILY_PASTEL) and theme.id != themes.RANDOM_NORMAL_ID:
            return theme.name
        return suggested_name(theme)

    def _on_export(self) -> None:
        dialog = Gtk.FileChooserDialog(title="Exportar paleta", transient_for=self, action=Gtk.FileChooserAction.SAVE)
        dialog.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Exportar", Gtk.ResponseType.ACCEPT)
        dialog.set_do_overwrite_confirmation(True)
        dialog.add_filter(_json_filter())
        dialog.set_current_name(f"{slugify(self._export_name())}.json")
        response = dialog.run()
        path = dialog.get_filename()
        dialog.destroy()
        if response != Gtk.ResponseType.ACCEPT or not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            self.store.export(themes.to_custom(self.selected, self._export_name()), path)
        except OSError as exc:
            self._message(Gtk.MessageType.ERROR, "No se pudo exportar la paleta", f"{path}\n\n{exc.strerror or exc}")

    def _on_delete(self) -> None:
        theme = self.selected
        if not self._is_saved(theme):
            return
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE, text=f"¿Eliminar la paleta «{theme.name}»?",
        )
        dialog.format_secondary_text(f"Se borrará el archivo {self.store.path_for(theme)}.")
        dialog.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Eliminar", Gtk.ResponseType.ACCEPT)
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.ACCEPT:
            return
        try:
            self.store.delete(theme)
        except OSError as exc:
            self._message(Gtk.MessageType.ERROR, "No se pudo eliminar la paleta", str(exc))
            return
        if self._current is not None and self._current.id == theme.id:
            self._current = None  # Borrada a propósito: no volver a mostrarla.
        self._reload_mine()
        self._choose(themes.NORMAL_THEMES[0])

    def _on_open_folder(self, _button) -> None:
        try:
            self.store.directory.mkdir(parents=True, exist_ok=True)
            Gtk.show_uri_on_window(self, Gio.File.new_for_path(str(self.store.directory)).get_uri(), Gtk.get_current_event_time())
        except Exception as exc:  # noqa: BLE001 - mostrar el error es suficiente
            self._message(Gtk.MessageType.ERROR, "No se pudo abrir la carpeta", str(exc))

    # ------------------------------------------------------------ utilidades

    def _ask_name(self, initial: str) -> str | None:
        """Pide el nombre de la paleta. ``None`` si se cancela."""
        dialog = Gtk.Dialog(title="Guardar paleta", transient_for=self, modal=True, use_header_bar=False)
        dialog.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Guardar", Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        box = dialog.get_content_area()
        box.set_spacing(6)
        box.set_border_width(12)
        box.pack_start(Gtk.Label(label="Nombre de la paleta:", xalign=0), False, False, 0)
        entry = Gtk.Entry()
        entry.set_text(initial)
        entry.set_activates_default(True)
        entry.connect("changed", lambda e: dialog.set_response_sensitive(Gtk.ResponseType.ACCEPT, bool(e.get_text().strip())))
        box.pack_start(entry, False, False, 0)
        box.show_all()
        response = dialog.run()
        name = entry.get_text().strip()
        dialog.destroy()
        return name if response == Gtk.ResponseType.ACCEPT and name else None

    def _message(self, kind: Gtk.MessageType, title: str, detail: str) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=kind, buttons=Gtk.ButtonsType.CLOSE, text=title
        )
        dialog.format_secondary_text(detail)
        dialog.run()
        dialog.destroy()
