"""Editor de texto Markdown basado en GtkSourceView 4.

Ofrece resaltado de sintaxis, números de línea, resaltado de la línea
actual, deshacer/rehacer, búsqueda y leer o fijar la posición del cursor
(:meth:`Editor.get_cursor_offset`, :meth:`Editor.set_cursor_offset`), que la
ventana guarda por archivo con :mod:`gleemd.positions`. La ventana lo muestra a la izquierda de
la vista previa en modo edición.

Señal ``content-changed``
-------------------------
Re-renderizar Markdown en cada pulsación de tecla sería un desperdicio y
haría parpadear la vista previa. Por eso el editor espera a que pasen
:data:`DEBOUNCE_MS` milisegundos **sin cambios** antes de emitir
``content-changed`` (técnica conocida como *debounce*): cada cambio cancela
el temporizador anterior y crea uno nuevo.
"""

from __future__ import annotations

from .gtk_deps import GLib, GObject, Gtk, GtkSource

#: Milisegundos sin escribir antes de actualizar la vista previa.
DEBOUNCE_MS = 300

#: Esquemas de color de GtkSourceView (resaltado de sintaxis) por modo.
#: El fondo y el texto base los pone el CSS del tema (themes.gtk_css), así
#: que aquí solo importan los colores de la sintaxis. Se usa el primero que
#: esté instalado.
SCHEMES_LIGHT = ["kate", "classic", "tango"]
SCHEMES_DARK = ["oblivion", "cobalt", "solarized-dark", "classic"]


class Editor(Gtk.ScrolledWindow):
    """Editor Markdown con scroll.

    Señales:
        content-changed(): el texto cambió y lleva :data:`DEBOUNCE_MS` ms quieto.
        modified-changed(modified: bool): el texto pasó de guardado a
            modificado o al revés.
    """

    __gsignals__ = {
        "content-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "modified-changed": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
    }

    def __init__(self):
        super().__init__()
        self._debounce_id = 0

        self.buffer = GtkSource.Buffer()
        language = GtkSource.LanguageManager.get_default().get_language("markdown")
        if language is not None:
            self.buffer.set_language(language)
        self.buffer.set_highlight_syntax(True)
        self.buffer.connect("changed", self._on_changed)
        self.buffer.connect("modified-changed", self._on_modified_changed)

        self.view = GtkSource.View.new_with_buffer(self.buffer)
        self.view.get_style_context().add_class("pastel-editor")
        self.view.set_show_line_numbers(True)
        self.view.set_highlight_current_line(True)
        self.view.set_auto_indent(True)
        self.view.set_tab_width(4)
        self.view.set_insert_spaces_instead_of_tabs(True)
        self.view.set_smart_home_end(GtkSource.SmartHomeEndType.BEFORE)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.view.set_monospace(True)
        self.view.set_left_margin(8)
        self.view.set_right_margin(8)
        self.view.set_top_margin(8)
        self.view.set_bottom_margin(40)
        self.add(self.view)

        # Búsqueda: un SearchContext resalta todas las coincidencias.
        self._search_settings = GtkSource.SearchSettings()
        self._search_settings.set_case_sensitive(False)
        self._search_settings.set_wrap_around(True)
        self._search = GtkSource.SearchContext.new(self.buffer, self._search_settings)

        self.set_dark(False)

    # ------------------------------------------------------------- contenido

    def get_text(self) -> str:
        """Texto completo del editor."""
        start, end = self.buffer.get_bounds()
        return self.buffer.get_text(start, end, True)

    def set_text(self, text: str) -> None:
        """Reemplaza todo el texto sin dejarlo en el historial de deshacer.

        Después el documento se marca como "no modificado" (recién abierto).
        No emite ``content-changed``: quien cambia el texto así ya renderiza.
        """
        self.buffer.begin_not_undoable_action()
        self.buffer.set_text(text)
        self.buffer.end_not_undoable_action()
        if self._debounce_id:
            GLib.source_remove(self._debounce_id)
            self._debounce_id = 0
        self.buffer.place_cursor(self.buffer.get_start_iter())
        self.buffer.set_modified(False)

    def is_modified(self) -> bool:
        """``True`` si hay cambios sin guardar."""
        return self.buffer.get_modified()

    def set_modified(self, modified: bool) -> None:
        """Marca el texto como guardado (``False``) o modificado (``True``)."""
        self.buffer.set_modified(modified)

    def undo(self) -> None:
        """Deshace el último cambio, si se puede."""
        if self.buffer.can_undo():
            self.buffer.undo()

    def redo(self) -> None:
        """Rehace el último cambio deshecho, si se puede."""
        if self.buffer.can_redo():
            self.buffer.redo()

    def focus(self) -> None:
        """Pone el foco del teclado en el editor."""
        self.view.grab_focus()

    # -------------------------------------------------------------- cursor

    def get_cursor_offset(self) -> int:
        """Posición del cursor, en caracteres desde el principio del texto."""
        return self.buffer.get_iter_at_mark(self.buffer.get_insert()).get_offset()

    def set_cursor_offset(self, offset: int) -> None:
        """Pone el cursor en ``offset`` (se recorta al largo del texto) y lo deja a la vista.

        Lo usa la ventana al reabrir un archivo para volver a donde se dejó.
        """
        offset = max(0, min(int(offset), self.buffer.get_char_count()))
        self.buffer.place_cursor(self.buffer.get_iter_at_offset(offset))
        self.scroll_to_cursor()

    def scroll_to_cursor(self) -> None:
        """Desplaza el editor hasta el cursor.

        Se hace en ``idle``: si el editor acaba de mostrarse aún no tiene
        tamaño y ``scroll_to_mark`` no haría nada.
        """
        def scroll() -> bool:
            self.view.scroll_to_mark(self.buffer.get_insert(), 0.2, False, 0, 0)
            return GLib.SOURCE_REMOVE

        GLib.idle_add(scroll)

    # ---------------------------------------------------------------- tema

    def set_dark(self, dark: bool) -> None:
        """Elige un esquema de sintaxis legible sobre fondo claro u oscuro."""
        manager = GtkSource.StyleSchemeManager.get_default()
        for scheme_id in SCHEMES_DARK if dark else SCHEMES_LIGHT:
            scheme = manager.get_scheme(scheme_id)
            if scheme is not None:
                self.buffer.set_style_scheme(scheme)
                return

    # -------------------------------------------------------------- buscar

    def search(self, text: str, forward: bool = True) -> None:
        """Resalta ``text`` y selecciona la siguiente (o anterior) coincidencia."""
        self._search_settings.set_search_text(text or None)
        if not text:
            return
        insert = self.buffer.get_iter_at_mark(self.buffer.get_insert())
        bound = self.buffer.get_iter_at_mark(self.buffer.get_selection_bound())
        if forward:
            # Empezar después de la selección actual para avanzar de verdad.
            start = insert if insert.compare(bound) > 0 else bound
            found, match_start, match_end, _wrapped = self._search.forward(start)
        else:
            start = insert if insert.compare(bound) < 0 else bound
            found, match_start, match_end, _wrapped = self._search.backward(start)
        if found:
            self.buffer.select_range(match_start, match_end)
            self.view.scroll_to_iter(match_start, 0.2, False, 0, 0)

    def search_finish(self) -> None:
        """Quita el resaltado de búsqueda."""
        self._search_settings.set_search_text(None)

    # ------------------------------------------------------------- señales

    def _on_changed(self, _buffer) -> None:
        if self._debounce_id:
            GLib.source_remove(self._debounce_id)
        self._debounce_id = GLib.timeout_add(DEBOUNCE_MS, self._emit_content_changed)

    def _emit_content_changed(self) -> bool:
        self._debounce_id = 0
        self.emit("content-changed")
        return GLib.SOURCE_REMOVE

    def _on_modified_changed(self, _buffer) -> None:
        self.emit("modified-changed", self.buffer.get_modified())
