"""Ventana principal de Glee MD.

Estructura de widgets::

    MainWindow (Gtk.ApplicationWindow, sin HeaderBar → marco nativo del WM)
    └── Gtk.Box vertical
        ├── fila superior (Gtk.Box horizontal)
        │   ├── botón ☰ (Gtk.ToggleButton, acción win.sidebar)
        │   └── Gtk.MenuBar  (Archivo · Editar · Ver · Ayuda, modelo de app.py)
        ├── Gtk.SearchBar (Ctrl+F)
        └── outer_paned (Gtk.Paned horizontal, .pastel-paned)
            ├── Sidebar (recientes + carpetas)  ← se cierra arrastrando o con ☰
            └── content_stack (Gtk.Stack)
                ├── "welcome": WelcomePage      ← sin documento abierto
                └── "document": inner_paned (Gtk.Paned horizontal)
                    ├── Editor                  ← solo visible en modo edición
                    └── Viewer (vista de lectura / vista previa)

Seguir donde lo dejé
--------------------
Cada archivo recuerda su scroll de lectura y el cursor del editor
(``app.positions``, :mod:`gleemd.positions`). :meth:`save_position` los
guarda al cambiar de archivo, cerrar el documento o la ventana, y también un
segundo después de cada desplazamiento (:data:`POSITION_SAVE_DELAY_MS`), por si
la app se cierra de golpe. :meth:`open_file` los restaura.

Estado del documento
--------------------
* ``self.path``: ruta del archivo abierto, o ``None`` si no se ha guardado.
* ``self.encoding``: codificación con la que se leyó el archivo y con la que
  se guarda (:mod:`gleemd.textfile`). UTF-8 en los documentos nuevos. Si no
  es UTF-8, el título la muestra entre corchetes; si el texto ya no cabe en
  ella, al guardar se pregunta si pasarlo a UTF-8.
* ``self.is_welcome``: se muestra la pantalla de bienvenida (no hay documento).
* El texto vive siempre en el buffer del :class:`Editor`, también en modo
  lectura; la vista renderiza ese texto.

Panel lateral: ancho mínimo y cierre arrastrando
------------------------------------------------
GtkPaned no tiene la opción de "colapsar" un lado, y con ``shrink=True`` (que
hace falta para poder cerrarlo arrastrando) deja el panel más estrecho que su
contenido, recortado. Por eso :meth:`_on_paned_position` vigila el separador:

* El **ancho mínimo** es el que pide el propio panel para que quepa todo (las
  pestañas Archivos / Índice), medido con :meth:`_sidebar_min_width`. Depende
  del tema y de la fuente, por eso no es una constante.
* Al arrastrar hacia la izquierda, el panel **se para en ese mínimo**. Si se
  sigue arrastrando más allá de la mitad del mínimo
  (:data:`COLLAPSE_FRACTION`), **se oculta** en ese momento. No hay anchos
  intermedios recortados, ni mientras se arrastra ni al soltar.
* El ancho que se guarda nunca es menor que el mínimo, así que el panel nunca
  se reabre recortado. Para volver a abrirlo hay que usar el botón ☰ (o F9 /
  Ver → Panel lateral); se reabre con el último ancho válido.
"""

from __future__ import annotations

import os
import shutil

from . import APP_NAME, renderer, textfile
from .editor import Editor
from .gtk_deps import Gdk, Gio, GLib, Gtk
from .sidebar import Sidebar
from .viewer import Viewer
from .welcome import WelcomePage

#: Al arrastrar el separador por debajo de esta fracción del ancho mínimo del
#: panel lateral, el panel se oculta. Entre esto y el mínimo, se queda en el mínimo.
COLLAPSE_FRACTION = 0.5

#: Ancho con el que se abre el panel si no hay uno guardado válido.
DEFAULT_SIDEBAR_WIDTH = 240

#: Milisegundos sin desplazarse antes de guardar la posición de lectura.
POSITION_SAVE_DELAY_MS = 1000


class MainWindow(Gtk.ApplicationWindow):
    """Ventana con un documento. Ver el docstring del módulo."""

    def __init__(self, app, path: str | None = None):
        """Crea la ventana con ``path`` abierto o, si es ``None``, en la bienvenida."""
        super().__init__(application=app, title=APP_NAME)
        self.app = app
        self.path: str | None = None
        self.encoding = textfile.DEFAULT_ENCODING
        self.is_welcome = True
        self._edit_split_done = False
        self._width_save_id = 0
        self._fix_width_id = 0
        self._position_save_id = 0
        #: (ruta, paleta, carpeta base) del documento cargado en la vista. Si
        #: no cambia, al escribir solo se manda el cuerpo nuevo (ver render).
        self._loaded_key = None

        settings = app.settings
        self.set_default_size(settings.window_width, settings.window_height)
        if settings.window_maximized:
            self.maximize()
        # El menú lo ponemos nosotros (junto al botón ☰), no GTK.
        self.set_show_menubar(False)

        self._create_actions()
        self._build_ui()

        self.connect("delete-event", self._on_delete_event)
        self.connect("key-press-event", self._on_key_press)

        # Arranque: el panel una sola vez y el documento directamente, sin
        # pasar antes por la bienvenida.
        self.editor.set_dark(app.dark)
        self.refresh_folders()
        self.refresh_recents()
        if path is None or not self.open_file(path):
            self._show_welcome()

    # ================================================================ interfaz

    def _build_ui(self) -> None:
        """Crea todos los widgets (ver el árbol en el docstring del módulo)."""
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(root)

        # --- Fila superior: botón ☰ + menú nativo -------------------------
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.sidebar_button = Gtk.ToggleButton(label="☰")
        self.sidebar_button.set_action_name("win.sidebar")
        self.sidebar_button.set_relief(Gtk.ReliefStyle.NONE)
        self.sidebar_button.set_tooltip_text("Mostrar u ocultar el panel lateral (F9)")
        self.sidebar_button.set_focus_on_click(False)
        top.pack_start(self.sidebar_button, False, False, 0)
        menubar = Gtk.MenuBar.new_from_model(self.app.menu_model)
        top.pack_start(menubar, True, True, 0)
        root.pack_start(top, False, False, 0)
        # No hay barra de herramientas: el modo edición y el oscuro están en el
        # menú (Editar → Modo edición, Ver → Modo oscuro), y el nombre del
        # archivo ya sale en el título de la ventana.

        # --- Barra de búsqueda --------------------------------------------
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_width_chars(30)
        self.search_entry.connect("search-changed", lambda e: self._search(e.get_text(), True))
        self.search_entry.connect("activate", lambda e: self._search(e.get_text(), True))
        self.search_entry.connect("next-match", lambda e: self._search(e.get_text(), True))
        self.search_entry.connect("previous-match", lambda e: self._search(e.get_text(), False))
        self.search_entry.connect("stop-search", lambda _e: self._close_search())
        self.search_bar = Gtk.SearchBar()
        self.search_bar.add(self.search_entry)
        self.search_bar.connect_entry(self.search_entry)
        self.search_bar.set_show_close_button(True)
        root.pack_start(self.search_bar, False, False, 0)

        # --- Zona principal: panel | (editor | vista) ----------------------
        self.sidebar = Sidebar()
        self.sidebar.connect("file-activated", lambda _s, p: self.request_open(p))
        self.sidebar.connect("file-removed", lambda _s, p: self._remove_recent(p))
        self.sidebar.connect("clear-requested", lambda _s: self._clear_recents())
        self.sidebar.connect("recents-toggled", self._on_recents_toggled)
        self.sidebar.connect("open-folder-requested", lambda _s: self._on_open_folder())
        self.sidebar.connect("refresh-requested", lambda _s: self.app.rescan_folders())
        self.sidebar.connect("folder-removed", lambda _s, p: self.app.remove_folder(p))
        self.sidebar.connect("folder-toggled", self._on_folder_toggled)
        self.sidebar.connect("heading-activated", lambda _s, h: self.viewer.scroll_to_heading(h))
        self.sidebar.connect("page-changed", self._on_sidebar_page_changed)
        self.sidebar.set_recents_expanded(self.app.settings.sidebar_recents_expanded)

        self.welcome = WelcomePage()
        self.welcome.connect("continue-requested", lambda _w, p: self.request_open(p))

        self.editor = Editor()
        self.editor.connect("content-changed", self._on_content_changed)
        self.editor.connect("modified-changed", lambda _e, _m: self._update_title())

        self.viewer = Viewer()
        self.viewer.connect("open-file", lambda _v, p, fragment: self.request_open(p, fragment))
        self.viewer.connect("scroll-changed", self._on_viewer_scrolled)
        self.viewer.connect("heading-changed", lambda _v, h: self.sidebar.set_current_heading(h))

        self.inner_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.inner_paned.get_style_context().add_class("pastel-paned")
        self.inner_paned.pack1(self.editor, True, False)
        self.inner_paned.pack2(self.viewer, True, False)

        self.content_stack = Gtk.Stack()
        self.content_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.content_stack.set_transition_duration(120)
        self.content_stack.add_named(self.welcome, "welcome")
        self.content_stack.add_named(self.inner_paned, "document")

        self.outer_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.outer_paned.get_style_context().add_class("pastel-paned")
        # resize=False: al agrandar la ventana crece el contenido, no el panel.
        # shrink=True: permite arrastrar el panel por debajo de su tamaño
        # mínimo, que es lo que hace posible "cerrarlo arrastrando".
        self.outer_paned.pack1(self.sidebar, False, True)
        self.outer_paned.pack2(self.content_stack, True, False)
        self.outer_paned.set_position(self._sidebar_open_width())
        self.outer_paned.connect("notify::position", self._on_paned_position)
        # El mínimo real solo se conoce con el tema aplicado (y cambia con él).
        self.sidebar.connect("size-allocate", self._on_sidebar_allocate)
        root.pack_start(self.outer_paned, True, True, 0)

        root.show_all()
        # Estado inicial de las partes que pueden estar ocultas.
        self.sidebar.set_visible(self.app.settings.sidebar_visible)
        # Tras show_all: un Gtk.Stack solo muestra páginas ya visibles.
        self.sidebar.set_page(self.app.settings.sidebar_page)
        self.editor.set_visible(False)

    # ================================================================ acciones

    def _create_actions(self) -> None:
        """Registra las acciones ``win.*`` que usan el menú, los botones y los atajos.

        Los atajos de teclado se asignan en ``app.py`` con ``set_accels_for_action``.
        """
        simple = {
            "new": self._on_new,
            "open": self._on_open,
            "open-folder": lambda *_: self._on_open_folder(),
            "save": lambda *_: self.save(),
            "save-as": lambda *_: self.save_as(),
            "close-doc": self._on_close_doc,
            "undo": lambda *_: self.editor.undo(),
            "redo": lambda *_: self.editor.redo(),
            "find": lambda *_: self._toggle_search(),
        }
        for name, callback in simple.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)

        # Acciones con estado booleano: un ToggleButton o un elemento de menú
        # con casilla enlazado a ellas muestra el estado automáticamente.
        self.edit_action = Gio.SimpleAction.new_stateful("edit-mode", None, GLib.Variant("b", False))
        self.edit_action.connect("change-state", lambda a, v: self.set_edit_mode(v.get_boolean()))
        self.add_action(self.edit_action)

        visible = self.app.settings.sidebar_visible
        self.sidebar_action = Gio.SimpleAction.new_stateful("sidebar", None, GLib.Variant("b", visible))
        self.sidebar_action.connect("change-state", lambda a, v: self.set_sidebar_visible(v.get_boolean()))
        self.add_action(self.sidebar_action)

    def _action(self, name: str) -> Gio.SimpleAction:
        return self.lookup_action(name)

    def _update_action_sensitivity(self) -> None:
        """Activa o desactiva acciones según el estado (bienvenida, modo)."""
        editing = self.edit_action.get_state().get_boolean()
        for name in ("save", "save-as", "close-doc", "find"):
            self._action(name).set_enabled(not self.is_welcome)
        for name in ("undo", "redo"):
            self._action(name).set_enabled(editing)

    # ============================================================ documento

    def _show_welcome(self) -> None:
        """Muestra la pantalla de bienvenida (estado "sin documento")."""
        self.path = None
        self.encoding = textfile.DEFAULT_ENCODING
        self.is_welcome = True
        self.editor.set_text("")
        self.viewer.reset_scroll()
        self.set_edit_mode(False)
        self.refresh_welcome()
        self.content_stack.set_visible_child_name("welcome")
        self.sidebar.set_headings([], has_document=False)
        self.sidebar.set_current(None)
        self._update_title()

    def refresh_welcome(self) -> None:
        """Elige los botones de la bienvenida: primera vez o de vuelta."""
        app = self.app
        first_run = not app.recent.items and not app.folders.items
        last = app.settings.last_read_file or (app.recent.items[0] if app.recent.items else "")
        self.welcome.set_mode(first_run, last or None)

    def _show_document(self) -> None:
        self.content_stack.set_visible_child_name("document")

    def request_open(self, path: str, fragment: str = "") -> None:
        """Abre ``path`` preguntando antes si hay cambios sin guardar.

        Es lo que llaman el panel de recientes y los enlaces entre archivos.
        ``fragment`` es el id de un título al que saltar (enlace ``otro.md#id``).
        """
        if os.path.abspath(path) == self.path:
            if fragment:
                self.viewer.scroll_to_heading(fragment)
            return
        if not os.path.isfile(path):
            self._ask_remove_missing(path)
            return
        if self.confirm_discard() and self.open_file(path) and fragment:
            self.viewer.scroll_to_heading(fragment)

    def open_file(self, path: str) -> bool:
        """Carga ``path`` en esta ventana, en modo lectura. Devuelve si lo logró.

        No pregunta por cambios sin guardar: eso lo hace quien lo llama.
        """
        path = os.path.abspath(path)
        try:
            text, encoding = textfile.read_file(path)
        except OSError as exc:
            self._error_dialog("No se pudo abrir el archivo", f"{path}\n\n{exc.strerror or exc}")
            return False

        self.save_position()  # La del archivo que se deja.
        self.path = path
        self.encoding = encoding
        self.is_welcome = False
        self._show_document()
        self.editor.set_text(text)
        # Volver a donde se dejó (scroll de lectura y cursor del editor).
        position = self.app.positions.get(path)
        self.viewer.set_scroll(position.scroll if position else 0.0)
        if position:
            self.editor.set_cursor_offset(position.cursor)
        self.set_edit_mode(False)
        self.render(keep_scroll=True)
        self._update_title()
        self.sidebar.set_current(path)
        settings = self.app.settings
        settings.last_file = settings.last_read_file = path
        self.app.save_settings()
        self._remember_recent(path)
        return True

    def new_document(self) -> None:
        """Empieza un documento vacío, directamente en modo edición."""
        self.save_position()
        self.path = None
        self.encoding = textfile.DEFAULT_ENCODING
        self.is_welcome = False
        self._show_document()
        self.editor.set_text("")
        self.viewer.reset_scroll()
        self.set_edit_mode(True)
        self.render(keep_scroll=False)
        self._update_title()
        self.sidebar.set_current(None)

    def save(self) -> bool:
        """Guarda en ``self.path`` (o pregunta dónde). Devuelve si se guardó."""
        if self.is_welcome:
            return False
        if self.path is None:
            return self.save_as()
        return self._write(self.path)

    def save_as(self) -> bool:
        """Pregunta una ruta con el diálogo nativo y guarda ahí."""
        if self.is_welcome:
            return False
        dialog = Gtk.FileChooserDialog(
            title="Guardar como", transient_for=self, action=Gtk.FileChooserAction.SAVE
        )
        dialog.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Guardar", Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        dialog.set_do_overwrite_confirmation(True)
        self._add_markdown_filters(dialog)
        if self.path:
            dialog.set_filename(self.path)
        else:
            dialog.set_current_folder(self._default_folder())
            dialog.set_current_name("sin-titulo.md")
        response = dialog.run()
        path = dialog.get_filename()
        dialog.destroy()
        if response != Gtk.ResponseType.ACCEPT or not path:
            return False
        if not os.path.splitext(path)[1]:
            path += ".md"
        if not self._write(path):
            return False
        self.save_position()  # La posición sigue valiendo para el archivo viejo.
        self.path = os.path.abspath(path)
        self.save_position()
        self._update_title()
        self.sidebar.set_current(self.path)
        settings = self.app.settings
        settings.last_file = settings.last_read_file = self.path
        self.app.save_settings()
        self._remember_recent(self.path)
        self.render()  # La carpeta base de las imágenes puede haber cambiado.
        return True

    def _write(self, path: str) -> bool:
        """Escribe el texto del editor en ``path`` de forma atómica.

        Si ``path`` es un enlace simbólico se escribe en el archivo al que
        apunta (el enlace sigue siendo un enlace), y el archivo conserva sus
        permisos.

        Se guarda en :attr:`encoding`. Si el texto tiene caracteres que esa
        codificación no admite, pregunta si guardar en UTF-8 (y devuelve
        ``False`` si el usuario cancela).
        """
        text = self.editor.get_text()
        try:
            data = textfile.encode(text, self.encoding)
        except textfile.UnencodableError as exc:
            if not self._confirm_utf8(exc):
                return False
            self.encoding = textfile.DEFAULT_ENCODING
            data = textfile.encode(text, self.encoding)
            self._update_title()
        target = os.path.realpath(path)
        tmp = f"{target}.gleemd-tmp"
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
            if os.path.exists(target):
                shutil.copymode(target, tmp)
            os.replace(tmp, target)
        except OSError as exc:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            self._error_dialog("No se pudo guardar el archivo", f"{path}\n\n{exc.strerror or exc}")
            return False
        self.editor.set_modified(False)
        return True

    def _confirm_utf8(self, exc: textfile.UnencodableError) -> bool:
        """El texto no cabe en la codificación del archivo: ¿guardar en UTF-8?"""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text="¿Guardar en UTF-8?",
        )
        dialog.format_secondary_text(
            f"El archivo está en {textfile.display_name(exc.encoding)}, y «{exc.char}» "
            "(y quizá otros caracteres) no se pueden guardar en esa codificación.\n\n"
            "Si lo guardas en UTF-8 no se pierde nada, pero los programas antiguos "
            "que esperen la codificación anterior podrían mostrar mal las tildes."
        )
        dialog.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "Guardar en _UTF-8", Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.ACCEPT

    def confirm_discard(self) -> bool:
        """Si hay cambios sin guardar, pregunta qué hacer.

        Devuelve ``True`` si se puede seguir (se guardó o se descartó) y
        ``False`` si el usuario canceló.
        """
        if self.is_welcome or not self.editor.is_modified():
            return True
        name = os.path.basename(self.path) if self.path else "Sin título"
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text=f"¿Guardar los cambios de «{name}»?",
        )
        dialog.format_secondary_text("Si no los guardas, se perderán.")
        dialog.add_buttons(
            "_Descartar", Gtk.ResponseType.REJECT,
            "_Cancelar", Gtk.ResponseType.CANCEL,
            "_Guardar", Gtk.ResponseType.ACCEPT,
        )
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.ACCEPT:
            return self.save()
        return response == Gtk.ResponseType.REJECT

    # ============================================================== render

    def render(self, keep_scroll: bool = True, live: bool = False) -> None:
        """Renderiza el texto actual en la vista (nada en la bienvenida).

        Args:
            keep_scroll: mantener la posición de lectura. ``False`` al abrir
                un documento distinto.
            live: se está escribiendo. Si el documento, el tema y la carpeta
                son los mismos que los de la página cargada, solo se cambia el
                cuerpo (:meth:`Viewer.update_body`): sin recargar ni parpadear.
        """
        if self.is_welcome:
            return  # La bienvenida es un widget GTK (welcome.py), no HTML.
        body, headings = renderer.convert(self.editor.get_text())
        self.sidebar.set_headings(headings)
        palette = self.app.current_palette()
        base_dir = os.path.dirname(self.path) if self.path else None
        key = (self.path, palette, base_dir)
        if live and key == self._loaded_key and self.viewer.update_body(body):
            return
        title = os.path.basename(self.path) if self.path else "Sin título"
        scroll = self.viewer.scroll_y if keep_scroll else 0.0
        html = renderer.build_document(body, palette, title, scroll)
        self.viewer.load(html, base_dir, keep_scroll)
        self._loaded_key = key

    def apply_theme(self) -> None:
        """Aplica el tema activo a esta ventana (lo llama la app al cambiarlo).

        El CSS de GTK ya lo ha cargado la app para toda la pantalla; aquí
        falta el esquema del editor y volver a pintar la vista.
        """
        self.editor.set_dark(self.app.dark)
        self.render(keep_scroll=True)

    def _on_content_changed(self, _editor) -> None:
        # Solo hace falta actualizar la vista previa si se está editando.
        if self.edit_action.get_state().get_boolean():
            self.render(keep_scroll=True, live=True)

    # ================================================================ modos

    def set_edit_mode(self, editing: bool) -> None:
        """Cambia entre modo lectura (``False``) y edición (``True``).

        En la página de bienvenida, entrar en edición crea un documento nuevo.
        """
        if editing and self.is_welcome:
            self.new_document()
            return
        self.edit_action.set_state(GLib.Variant("b", editing))
        self.editor.set_visible(editing)
        if editing:
            if not self._edit_split_done:
                # La primera vez, repartir el espacio a medias.
                width = self.inner_paned.get_allocated_width()
                if width > 1:
                    self.inner_paned.set_position(width // 2)
                    self._edit_split_done = True
            self.editor.focus()
            self.editor.scroll_to_cursor()
        self._update_action_sensitivity()

    # ========================================================= panel lateral

    def set_sidebar_visible(self, visible: bool) -> None:
        """Muestra u oculta el panel de recientes y guarda la preferencia."""
        settings = self.app.settings
        self.sidebar_action.set_state(GLib.Variant("b", visible))
        if visible:
            self.sidebar.set_visible(True)
            self.outer_paned.set_position(self._sidebar_open_width())
        else:
            self.sidebar.set_visible(False)
        settings.sidebar_visible = visible
        self.app.save_settings()

    def _sidebar_min_width(self) -> int:
        """Ancho mínimo con el que cabe todo el contenido del panel lateral."""
        minimum, _natural = self.sidebar.get_preferred_width()
        return max(minimum, 1)

    def _sidebar_open_width(self) -> int:
        """Ancho con el que abrir el panel: el guardado, pero nunca menos del mínimo."""
        width = self.app.settings.sidebar_width
        if width <= 0:
            width = DEFAULT_SIDEBAR_WIDTH
        return max(width, self._sidebar_min_width())

    def _on_paned_position(self, paned, _pspec) -> None:
        """Vigila el separador del panel (ver docstring del módulo)."""
        if not self.sidebar.get_visible():
            return
        position = paned.get_position()
        minimum = self._sidebar_min_width()
        if position >= minimum:
            if not self._mouse_button_down():
                self.app.settings.sidebar_width = position
            elif not self._width_save_id:
                # Arrastrando: el ancho se guarda al soltar.
                self._width_save_id = GLib.timeout_add(120, self._save_width_on_release)
            return
        if self._mouse_button_down() and position < minimum * COLLAPSE_FRACTION:
            # Se ha seguido arrastrando más allá del mínimo: se oculta.
            self.set_sidebar_visible(False)  # Se reabrirá con el último ancho bueno.
        else:
            # Más estrecho que su contenido: se queda en el mínimo.
            paned.set_position(minimum)

    def _on_sidebar_allocate(self, sidebar, _allocation) -> None:
        """Si el panel ha quedado más estrecho que su contenido, lo ensancha.

        Pasa al arrancar (el mínimo se mide antes de aplicar el tema) o al
        cambiar de tema o de fuente. Mientras se arrastra no se toca: lo
        decide :meth:`_on_paned_position`.
        """
        if self._fix_width_id or self._mouse_button_down():
            return
        if sidebar.get_visible() and self.outer_paned.get_position() < self._sidebar_min_width():
            # En un idle: cambiar la posición dentro de size-allocate no vale.
            self._fix_width_id = GLib.idle_add(self._fix_sidebar_width)

    def _fix_sidebar_width(self) -> bool:
        """Abre el separador a un ancho en el que cabe el contenido (ver arriba)."""
        self._fix_width_id = 0
        if self.sidebar.get_visible():
            self.outer_paned.set_position(self._sidebar_open_width())
        return GLib.SOURCE_REMOVE

    def _save_width_on_release(self) -> bool:
        """Espera a que se suelte el ratón y guarda el ancho final del panel."""
        if self._mouse_button_down():
            return GLib.SOURCE_CONTINUE  # Sigue arrastrando: volver a mirar luego.
        self._width_save_id = 0
        if self.sidebar.get_visible():
            self.app.settings.sidebar_width = max(
                self.outer_paned.get_position(), self._sidebar_min_width()
            )
        return GLib.SOURCE_REMOVE

    def _mouse_button_down(self) -> bool:
        """``True`` si el botón principal del ratón está pulsado ahora mismo."""
        gdk_window = self.get_window()
        if gdk_window is None:
            return False
        seat = self.get_display().get_default_seat()
        pointer = seat.get_pointer() if seat else None
        if pointer is None:
            return False
        _win, _x, _y, mask = gdk_window.get_device_position(pointer)
        return bool(mask & Gdk.ModifierType.BUTTON1_MASK)

    def refresh_recents(self) -> None:
        """Vuelve a pintar los recientes (la app lo llama en todas las ventanas)."""
        self.sidebar.set_recents(self.app.recent.items)
        if self.is_welcome:
            self.refresh_welcome()

    def refresh_folders(self) -> None:
        """Reconstruye el árbol de carpetas (la app lo llama cuando cambian)."""
        collapsed = [p for p in self.app.settings.collapsed_folders if isinstance(p, str)]
        self.sidebar.set_trees(self.app.folder_trees(), collapsed)
        if self.is_welcome:
            self.refresh_welcome()

    def _on_sidebar_page_changed(self, _sidebar, page: str) -> None:
        self.app.settings.sidebar_page = page
        self.app.save_settings()

    def _on_recents_toggled(self, _sidebar, expanded: bool) -> None:
        self.app.settings.sidebar_recents_expanded = expanded
        self.app.save_settings()

    def _on_folder_toggled(self, _sidebar, folder: str, expanded: bool) -> None:
        """Recuerda qué carpetas raíz dejó plegadas el usuario."""
        settings = self.app.settings
        collapsed = [p for p in settings.collapsed_folders if isinstance(p, str) and p != folder]
        if not expanded:
            collapsed.append(folder)
        settings.collapsed_folders = collapsed
        self.app.save_settings()

    def _on_open_folder(self) -> None:
        """Archivo → Abrir carpeta…: la añade al panel lateral (arriba del todo)."""
        dialog = Gtk.FileChooserDialog(
            title="Abrir carpeta", transient_for=self, action=Gtk.FileChooserAction.SELECT_FOLDER
        )
        dialog.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Abrir", Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        dialog.set_current_folder(self._default_folder())
        response = dialog.run()
        path = dialog.get_filename()
        dialog.destroy()
        if response == Gtk.ResponseType.ACCEPT and path:
            self.app.add_folder(path)
            self.show_sidebar()

    def show_sidebar(self) -> None:
        """Abre el panel lateral si estaba cerrado."""
        if not self.sidebar.get_visible():
            self.set_sidebar_visible(True)

    def _remember_recent(self, path: str) -> None:
        """Añade ``path`` a recientes (los de la app y los del sistema)."""
        self.app.save_quietly("los recientes", self.app.recent.add, path)
        try:
            Gtk.RecentManager.get_default().add_item(Gio.File.new_for_path(path).get_uri())
        except Exception:  # noqa: BLE001 - los recientes del sistema son opcionales
            pass
        self.app.notify_recent_changed()

    def _remove_recent(self, path: str) -> None:
        self.app.save_quietly("los recientes", self.app.recent.remove, path)
        self.app.notify_recent_changed()

    def _clear_recents(self) -> None:
        self.app.save_quietly("los recientes", self.app.recent.clear)
        self.app.notify_recent_changed()

    def _ask_remove_missing(self, path: str) -> None:
        """Un reciente ya no existe: ofrecer quitarlo de la lista."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text="El archivo ya no existe",
        )
        dialog.format_secondary_text(f"{path}\n\n¿Quitarlo de la lista de recientes?")
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.YES:
            self._remove_recent(path)

    # =============================================================== buscar

    def _toggle_search(self) -> None:
        if self.search_bar.get_search_mode():
            self._close_search()
        else:
            self.search_bar.set_search_mode(True)
            self.search_entry.grab_focus()

    def _close_search(self) -> None:
        self.search_bar.set_search_mode(False)
        self.editor.search_finish()
        self.viewer.search_finish()

    def _search(self, text: str, forward: bool) -> None:
        """Busca en el editor si se está editando y, si no, en la vista."""
        if self.edit_action.get_state().get_boolean():
            self.editor.search(text, forward)
        else:
            self.viewer.search(text, forward)

    # ================================================== callbacks de acciones

    def _on_new(self, *_args) -> None:
        if self.confirm_discard():
            self.new_document()

    def _on_open(self, *_args) -> None:
        if not self.confirm_discard():
            return
        dialog = Gtk.FileChooserDialog(title="Abrir", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons("_Cancelar", Gtk.ResponseType.CANCEL, "_Abrir", Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        self._add_markdown_filters(dialog)
        dialog.set_current_folder(self._default_folder())
        response = dialog.run()
        path = dialog.get_filename()
        dialog.destroy()
        if response == Gtk.ResponseType.ACCEPT and path:
            self.open_file(path)

    def _on_close_doc(self, *_args) -> None:
        """Ctrl+W: vuelve a la bienvenida. Al reabrir la app se empezará ahí."""
        if self.confirm_discard():
            self.save_position()
            self.app.settings.last_file = ""
            self.app.save_settings()
            self._show_welcome()

    def _on_delete_event(self, *_args) -> bool:
        """Al cerrar la ventana: confirmar cambios y guardar tamaño. ``True`` = no cerrar."""
        if not self.confirm_discard():
            return True
        self.save_position()
        self.save_window_state()
        return False

    def save_window_state(self) -> None:
        """Guarda el tamaño y si está maximizada, para la próxima vez."""
        settings = self.app.settings
        settings.window_maximized = self.is_maximized()
        if not settings.window_maximized:
            settings.window_width, settings.window_height = self.get_size()
        self.app.save_settings()

    def _on_key_press(self, _widget, event) -> bool:
        # Escape cierra la búsqueda aunque el foco no esté en la caja de texto.
        if event.keyval == Gdk.KEY_Escape and self.search_bar.get_search_mode():
            self._close_search()
            return True
        return False

    # ================================================ seguir donde lo dejé

    def save_position(self) -> None:
        """Guarda el scroll y el cursor del archivo abierto (nada si no tiene ruta)."""
        if self._position_save_id:
            GLib.source_remove(self._position_save_id)
            self._position_save_id = 0
        if self.is_welcome or not self.path:
            return
        self.app.save_quietly(
            "la posición de lectura",
            self.app.positions.set, self.path, self.viewer.scroll_y, self.editor.get_cursor_offset(),
        )

    def _on_viewer_scrolled(self, _viewer, _y: float) -> None:
        """Guarda la posición un rato después de dejar de desplazarse."""
        if self._position_save_id:
            GLib.source_remove(self._position_save_id)
        self._position_save_id = GLib.timeout_add(POSITION_SAVE_DELAY_MS, self._on_position_timeout)

    def _on_position_timeout(self) -> bool:
        self._position_save_id = 0
        self.save_position()
        return GLib.SOURCE_REMOVE

    # ============================================================ utilidades

    def _update_title(self) -> None:
        """Actualiza el título de la ventana: «• nombre — Glee MD» (• = sin guardar).

        Si el archivo no está en UTF-8, añade la codificación: «nombre [Windows-1252]».
        """
        if self.is_welcome:
            name = "Bienvenida"
        else:
            name = os.path.basename(self.path) if self.path else "Sin título"
            if not textfile.is_utf8(self.encoding):
                name += f" [{textfile.display_name(self.encoding)}]"
        modified = (not self.is_welcome) and self.editor.is_modified()
        self.set_title(f"{'• ' if modified else ''}{name} — {APP_NAME}")

    def _default_folder(self) -> str:
        """Carpeta inicial de los diálogos: la del documento o la personal."""
        if self.path:
            return os.path.dirname(self.path)
        return os.path.expanduser("~")

    @staticmethod
    def _add_markdown_filters(dialog: Gtk.FileChooserDialog) -> None:
        md = Gtk.FileFilter()
        md.set_name("Markdown (*.md, *.markdown)")
        for pattern in ("*.md", "*.markdown", "*.mdown", "*.mkd", "*.MD"):
            md.add_pattern(pattern)
        md.add_mime_type("text/markdown")
        dialog.add_filter(md)
        text = Gtk.FileFilter()
        text.set_name("Texto (*.txt)")
        text.add_pattern("*.txt")
        dialog.add_filter(text)
        everything = Gtk.FileFilter()
        everything.set_name("Todos los archivos")
        everything.add_pattern("*")
        dialog.add_filter(everything)

    def _error_dialog(self, title: str, detail: str) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE,
            text=title,
        )
        dialog.format_secondary_text(detail)
        dialog.run()
        dialog.destroy()
