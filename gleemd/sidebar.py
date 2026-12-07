"""Panel lateral con dos pestañas: «Archivos» (recientes y carpetas) e «Índice».

::

    Sidebar (Gtk.Box vertical, .pastel-sidebar)
    ├── Gtk.StackSwitcher  [Archivos] [Índice]
    └── Gtk.Stack (pages)
        ├── "files": Gtk.Box
        │   ├── cabecera «▾ Recientes»  [limpiar]     ← un clic pliega/despliega
        │   ├── Gtk.Revealer
        │   │   └── Gtk.ListBox con los MAX_SIDEBAR_RECENTS más recientes (RecentRow)
        │   ├── cabecera «Carpetas»     [+] [↻]
        │   └── Gtk.Stack
        │       ├── "tree":  Gtk.ScrolledWindow → Gtk.TreeView (una raíz por carpeta)
        │       └── "empty": texto + botón «Abrir carpeta…»
        └── "toc": Gtk.Stack
            ├── "tree":  Gtk.ScrolledWindow → Gtk.TreeView con los títulos
            │            del documento, anidados por nivel (#, ##, ###...)
            └── "empty": «Este documento no tiene títulos»

Solo muestra datos; no sabe nada de abrir archivos ni de configuración.
Comunica lo que hace el usuario con señales y la ventana decide qué hacer.
Recientes, carpetas y documento actual se actualizan por separado
(:meth:`Sidebar.set_recents`, :meth:`Sidebar.set_trees`,
:meth:`Sidebar.set_current`), así abrir un archivo no reconstruye el árbol.
Los árboles de carpetas llegan ya escaneados (:class:`gleemd.folders.Node`) y
los títulos ya extraídos (:class:`gleemd.renderer.Heading`, con
:meth:`Sidebar.set_headings`). Un clic en un título emite
``heading-activated``; la sección que se está leyendo se resalta con
:meth:`Sidebar.set_current_heading`.

La apertura, el cierre y el arrastre del panel los gestiona
:class:`gleemd.window.MainWindow`, porque dependen del ``Gtk.Paned`` que lo
contiene.
"""

from __future__ import annotations

import os

from .gtk_deps import Gdk, GObject, Gtk, Pango

#: Número de recientes que se muestran en el panel (se guardan más).
MAX_SIDEBAR_RECENTS = 4

# Columnas del Gtk.TreeStore del árbol de carpetas.
COL_NAME, COL_PATH, COL_IS_DIR, COL_IS_ROOT, COL_ICON, COL_WEIGHT = range(6)

ICON_FOLDER = "folder-symbolic"
ICON_FOLDER_OPEN = "folder-open-symbolic"
ICON_FILE = "text-x-generic-symbolic"


def short_dir(path: str) -> str:
    """Carpeta de ``path``, con ``~`` en lugar de la carpeta personal."""
    folder = os.path.dirname(path)
    home = os.path.expanduser("~")
    if folder == home or folder.startswith(home + os.sep):
        folder = "~" + folder[len(home) :]
    return folder


class RecentRow(Gtk.ListBoxRow):
    """Fila de recientes: nombre del archivo, carpeta y botón ✕ para quitarla."""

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
        box.set_margin_start(14)
        box.set_margin_end(4)
        box.set_margin_top(4)
        box.set_margin_bottom(4)

        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        name = Gtk.Label(label=os.path.basename(path), xalign=0)
        name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        folder = Gtk.Label(label=short_dir(path), xalign=0)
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


def _small_button(icon: str, tooltip: str) -> Gtk.Button:
    """Botón plano con icono pequeño para las cabeceras de sección."""
    button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
    button.set_relief(Gtk.ReliefStyle.NONE)
    button.set_tooltip_text(tooltip)
    button.set_focus_on_click(False)
    button.set_valign(Gtk.Align.CENTER)
    return button


class Sidebar(Gtk.Box):
    """Panel lateral. Ver el docstring del módulo.

    Señales:
        file-activated(path: str): clic en un reciente o en un archivo del árbol.
        file-removed(path: str): ✕ en un reciente.
        clear-requested(): botón «limpiar» de recientes.
        recents-toggled(expanded: bool): se plegó o desplegó «Recientes».
        open-folder-requested(): botón «+» o «Abrir carpeta…».
        refresh-requested(): botón ↻ o «Actualizar» del menú contextual.
        folder-removed(path: str): «Quitar del panel» en una carpeta raíz.
        folder-toggled(path: str, expanded: bool): se plegó o desplegó una raíz.
        heading-activated(id: str): clic en un título del índice.
        page-changed(name: str): el usuario cambió de pestaña ("files" o "toc").
    """

    __gsignals__ = {
        "file-activated": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "file-removed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "clear-requested": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "recents-toggled": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
        "open-folder-requested": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "refresh-requested": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "folder-removed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "folder-toggled": (GObject.SignalFlags.RUN_FIRST, None, (str, bool)),
        "heading-activated": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "page-changed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.get_style_context().add_class("pastel-sidebar")
        # Ancho mínimo del contenido. El Paned puede encogerlo más (hasta
        # cerrarlo) porque la ventana lo añade con shrink=True.
        self.set_size_request(160, -1)

        #: Subcarpetas desplegadas (rutas), recordadas entre refrescos.
        self._expanded: set[str] = set()
        #: Mientras se reconstruye el árbol no se emiten señales de plegado.
        self._refreshing = False
        self._current: str | None = None
        #: Títulos mostrados en el índice (para no reconstruirlo si no cambian).
        self._headings: list = []
        #: Fila del índice de cada id de título.
        self._heading_paths: dict[str, Gtk.TreePath] = {}
        #: Mientras se cambia la pestaña por código no se emite page-changed.
        self._setting_page = False
        #: Fila del árbol de cada archivo (ruta → Gtk.TreeRowReference).
        self._file_rows: dict[str, Gtk.TreeRowReference] = {}

        self.pages = Gtk.Stack()
        self.pages.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.pages.set_transition_duration(120)
        switcher = Gtk.StackSwitcher(stack=self.pages)
        switcher.set_halign(Gtk.Align.CENTER)
        switcher.set_margin_top(6)
        switcher.set_margin_bottom(2)
        self.pack_start(switcher, False, False, 0)
        self.pack_start(self.pages, True, True, 0)

        self._files = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pages.add_titled(self._files, "files", "Archivos")
        self._build_recents()
        self._build_folders()
        self._build_toc()
        self.pages.connect("notify::visible-child-name", self._on_page_changed)

    # ------------------------------------------------------------- recientes

    def _build_recents(self) -> None:
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        header.get_style_context().add_class("sidebar-header")
        header.set_margin_top(6)

        self.recents_toggle = Gtk.Button()
        self.recents_toggle.set_relief(Gtk.ReliefStyle.NONE)
        self.recents_toggle.set_focus_on_click(False)
        self.recents_toggle.get_style_context().add_class("sidebar-section")
        inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.recents_arrow = Gtk.Label(label="▾")
        self.recents_arrow.get_style_context().add_class("sidebar-arrow")
        title = Gtk.Label(label="Recientes", xalign=0)
        title.get_style_context().add_class("sidebar-title")
        inner.pack_start(self.recents_arrow, False, False, 0)
        inner.pack_start(title, True, True, 0)
        self.recents_toggle.add(inner)
        self.recents_toggle.connect("clicked", self._on_recents_toggle)
        header.pack_start(self.recents_toggle, True, True, 0)

        self.clear_button = _small_button("edit-clear-all-symbolic", "Limpiar recientes")
        self.clear_button.connect("clicked", lambda _b: self.emit("clear-requested"))
        header.pack_end(self.clear_button, False, False, 4)
        self._files.pack_start(header, False, False, 0)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.set_activate_on_single_click(True)
        self.listbox.connect("row-activated", lambda _l, row: self.emit("file-activated", row.path))
        placeholder = Gtk.Label(label="Aún no hay archivos recientes.")
        placeholder.get_style_context().add_class("recent-dir")
        placeholder.set_margin_top(6)
        placeholder.set_margin_bottom(6)
        placeholder.show()
        self.listbox.set_placeholder(placeholder)

        self.recents_revealer = Gtk.Revealer()
        self.recents_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.recents_revealer.set_transition_duration(150)
        self.recents_revealer.set_reveal_child(True)
        self.recents_revealer.add(self.listbox)
        self._files.pack_start(self.recents_revealer, False, False, 0)

    def set_recents_expanded(self, expanded: bool) -> None:
        """Pliega o despliega la sección «Recientes» (sin emitir señal)."""
        self.recents_revealer.set_reveal_child(expanded)
        self.recents_arrow.set_text("▾" if expanded else "▸")

    def _on_recents_toggle(self, _button) -> None:
        expanded = not self.recents_revealer.get_reveal_child()
        self.set_recents_expanded(expanded)
        self.emit("recents-toggled", expanded)

    # -------------------------------------------------------------- carpetas

    def _build_folders(self) -> None:
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        header.get_style_context().add_class("sidebar-header")
        header.set_margin_top(8)
        title = Gtk.Label(label="Carpetas", xalign=0)
        title.get_style_context().add_class("sidebar-title")
        title.set_margin_start(12)
        header.pack_start(title, True, True, 0)
        refresh = _small_button("view-refresh-symbolic", "Actualizar carpetas")
        refresh.connect("clicked", lambda _b: self.emit("refresh-requested"))
        header.pack_end(refresh, False, False, 4)
        add = _small_button("list-add-symbolic", "Abrir carpeta… (Ctrl+Shift+O)")
        add.connect("clicked", lambda _b: self.emit("open-folder-requested"))
        header.pack_end(add, False, False, 0)
        self._files.pack_start(header, False, False, 0)

        # name, path, is_dir, is_root, icon, weight
        self.store = Gtk.TreeStore(str, str, bool, bool, str, int)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.get_style_context().add_class("pastel-tree")
        self.tree.set_headers_visible(False)
        self.tree.set_activate_on_single_click(True)
        self.tree.set_enable_search(False)
        self.tree.set_tooltip_column(COL_PATH)
        self.tree.set_level_indentation(4)

        column = Gtk.TreeViewColumn()
        icon = Gtk.CellRendererPixbuf()
        column.pack_start(icon, False)
        column.add_attribute(icon, "icon-name", COL_ICON)
        text = Gtk.CellRendererText()
        text.set_property("ellipsize", Pango.EllipsizeMode.END)
        text.set_padding(4, 3)
        column.pack_start(text, True)
        column.add_attribute(text, "text", COL_NAME)
        column.add_attribute(text, "weight", COL_WEIGHT)
        self.tree.append_column(column)

        self.tree.connect("row-activated", self._on_row_activated)
        self.tree.connect("row-expanded", self._on_row_expanded)
        self.tree.connect("row-collapsed", self._on_row_collapsed)
        self.tree.connect("button-press-event", self._on_button_press)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.tree)

        empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        empty.set_margin_top(16)
        empty.set_margin_start(12)
        empty.set_margin_end(12)
        hint = Gtk.Label(label="Abre una carpeta para ver\naquí todos sus .md")
        hint.set_justify(Gtk.Justification.CENTER)
        hint.get_style_context().add_class("recent-dir")
        empty.pack_start(hint, False, False, 0)
        open_button = Gtk.Button(label="Abrir carpeta…")
        open_button.set_halign(Gtk.Align.CENTER)
        open_button.connect("clicked", lambda _b: self.emit("open-folder-requested"))
        empty.pack_start(open_button, False, False, 0)

        self.folders_stack = Gtk.Stack()
        self.folders_stack.add_named(scroller, "tree")
        self.folders_stack.add_named(empty, "empty")
        self._files.pack_start(self.folders_stack, True, True, 0)

    # ---------------------------------------------------------------- índice

    def _build_toc(self) -> None:
        # title, id
        self.toc_store = Gtk.TreeStore(str, str)
        self.toc_tree = Gtk.TreeView(model=self.toc_store)
        self.toc_tree.get_style_context().add_class("pastel-tree")
        self.toc_tree.set_headers_visible(False)
        self.toc_tree.set_activate_on_single_click(True)
        self.toc_tree.set_enable_search(False)
        self.toc_tree.set_tooltip_column(0)
        self.toc_tree.set_level_indentation(4)
        text = Gtk.CellRendererText()
        text.set_property("ellipsize", Pango.EllipsizeMode.END)
        text.set_padding(4, 3)
        column = Gtk.TreeViewColumn("", text, text=0)
        self.toc_tree.append_column(column)
        self.toc_tree.connect(
            "row-activated",
            lambda _t, path, _c: self.emit("heading-activated", self.toc_store[path][1]),
        )

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.toc_tree)

        self.toc_empty = Gtk.Label(label="Abre un documento\npara ver su índice")
        self.toc_empty.set_justify(Gtk.Justification.CENTER)
        self.toc_empty.set_valign(Gtk.Align.START)
        self.toc_empty.set_margin_top(16)
        self.toc_empty.get_style_context().add_class("recent-dir")

        self.toc_stack = Gtk.Stack()
        self.toc_stack.add_named(scroller, "tree")
        self.toc_stack.add_named(self.toc_empty, "empty")
        self.toc_stack.set_visible_child_name("empty")
        self.pages.add_titled(self.toc_stack, "toc", "Índice")

    def set_headings(self, headings: list, has_document: bool = True) -> None:
        """Muestra los títulos del documento (:class:`gleemd.renderer.Heading`).

        Cada título cuelga del anterior de nivel menor, así un salto de
        ``#`` a ``###`` no rompe el árbol. Si la lista no ha cambiado no se
        reconstruye (la ventana la manda con cada tecla en modo edición).

        Args:
            headings: títulos en orden de aparición.
            has_document: ``False`` en la bienvenida (cambia el texto de vacío).
        """
        self.toc_empty.set_text(
            "Este documento\nno tiene títulos" if has_document else "Abre un documento\npara ver su índice"
        )
        if headings == self._headings:
            return
        self._headings = list(headings)
        selected = self._selected_heading()
        self.toc_store.clear()
        self._heading_paths = {}
        stack: list[tuple[int, Gtk.TreeIter]] = []  # (nivel, iter) de los padres abiertos
        for heading in headings:
            while stack and stack[-1][0] >= heading.level:
                stack.pop()
            parent = stack[-1][1] if stack else None
            it = self.toc_store.append(parent, [heading.title, heading.id])
            self._heading_paths.setdefault(heading.id, self.toc_store.get_path(it))
            stack.append((heading.level, it))
        self.toc_tree.expand_all()
        self.toc_stack.set_visible_child_name("tree" if headings else "empty")
        if selected:
            self.set_current_heading(selected)

    def _selected_heading(self) -> str:
        model, it = self.toc_tree.get_selection().get_selected()
        return model[it][1] if it is not None else ""

    def set_current_heading(self, heading_id: str) -> None:
        """Resalta el título ``heading_id`` (la sección que se lee); "" = ninguno."""
        selection = self.toc_tree.get_selection()
        path = self._heading_paths.get(heading_id)
        if path is None:
            selection.unselect_all()
            return
        selection.select_path(path)
        visible = self.toc_tree.get_visible_range()
        if visible is None or path.compare(visible[0]) < 0 or path.compare(visible[1]) > 0:
            self.toc_tree.scroll_to_cell(path, None, True, 0.3, 0.0)

    def set_page(self, name: str) -> None:
        """Muestra la pestaña ``"files"`` o ``"toc"`` (sin emitir señal)."""
        if name not in ("files", "toc"):
            name = "files"
        self._setting_page = True
        try:
            self.pages.set_visible_child_name(name)
        finally:
            self._setting_page = False

    def _on_page_changed(self, stack, _pspec) -> None:
        # Sin mapear, el cambio no es del usuario: al hacer show_all, el Stack
        # elige la primera pestaña, y guardarlo pisaría la que se recordaba.
        if not self._setting_page and self.get_mapped():
            self.emit("page-changed", stack.get_visible_child_name() or "files")

    # --------------------------------------------------------------- refresco
    #
    # Tres partes que se actualizan por separado, porque reconstruir el árbol
    # de carpetas (hasta miles de filas) cada vez que se abre un archivo es
    # lento: set_recents (cuatro filas, barato), set_trees (solo cuando cambian
    # las carpetas) y set_current (solo cambia la fila resaltada).

    def refresh(self, paths: list[str], trees: list, current: str | None,
                collapsed: list[str] | None = None, exists=os.path.isfile) -> None:
        """Vuelve a construir todo el panel (recientes, carpetas y actual)."""
        self._current = current
        self.set_recents(paths, exists)
        self.set_trees(trees, collapsed)

    def set_recents(self, paths: list[str], exists=os.path.isfile) -> None:
        """Muestra los recientes.

        Args:
            paths: del más nuevo al más antiguo (se muestran los
                :data:`MAX_SIDEBAR_RECENTS` primeros).
            exists: función para comprobar si un archivo existe (inyectable
                para pruebas).
        """
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        for path in paths[:MAX_SIDEBAR_RECENTS]:
            row = RecentRow(path, exists(path), path == self._current)
            row.remove_button.connect("clicked", lambda _b, p=path: self.emit("file-removed", p))
            self.listbox.add(row)
        self.listbox.show_all()
        self.clear_button.set_sensitive(bool(paths))

    def set_trees(self, trees: list, collapsed: list[str] | None = None) -> None:
        """Reconstruye el árbol de carpetas.

        Args:
            trees: árboles de las carpetas importadas (:class:`gleemd.folders.Node`),
                en el orden en que se muestran.
            collapsed: carpetas raíz que el usuario dejó plegadas.
        """
        collapsed_set = set(collapsed or [])
        self._refreshing = True
        try:
            self.store.clear()
            self._file_rows = {}
            for root in trees:
                root_iter = self.store.append(
                    None, [root.name, root.path, True, True, ICON_FOLDER, int(Pango.Weight.BOLD)]
                )
                self._append_children(root_iter, root.children)
                if root.path not in collapsed_set:
                    self.tree.expand_row(self.store.get_path(root_iter), False)
                    self._expand_remembered(root_iter)
        finally:
            self._refreshing = False
        self.folders_stack.set_visible_child_name("tree" if trees else "empty")
        self._select_current(reveal=True)

    def set_current(self, current: str | None) -> None:
        """Resalta ``current`` (el documento abierto) en recientes y en el árbol."""
        if current == self._current:
            return
        self._current = current
        for row in self.listbox.get_children():
            context = row.get_style_context()
            if row.path == current:
                context.add_class("current")
            else:
                context.remove_class("current")
        self._select_current(reveal=True)

    def _append_children(self, parent, children) -> None:
        """Añade ``children`` bajo ``parent`` y apunta la fila de cada archivo."""
        for node in children:
            if node.is_dir:
                it = self.store.append(parent, [node.name, node.path, True, False, ICON_FOLDER, int(Pango.Weight.NORMAL)])
                self._append_children(it, node.children)
            else:
                it = self.store.append(parent, [node.name, node.path, False, False, ICON_FILE, int(Pango.Weight.NORMAL)])
                self._file_rows.setdefault(node.path, Gtk.TreeRowReference.new(self.store, self.store.get_path(it)))

    def _expand_remembered(self, parent) -> None:
        """Despliega las subcarpetas que el usuario tenía abiertas."""
        it = self.store.iter_children(parent)
        while it is not None:
            if self.store[it][COL_IS_DIR] and self.store[it][COL_PATH] in self._expanded:
                self.tree.expand_row(self.store.get_path(it), False)
                self._expand_remembered(it)
            it = self.store.iter_next(it)

    def _select_current(self, reveal: bool = False) -> None:
        """Deja seleccionada solo la fila del documento abierto.

        Con ``reveal``, despliega las carpetas que la contienen.
        """
        selection = self.tree.get_selection()
        selection.unselect_all()
        ref = self._file_rows.get(self._current) if self._current else None
        path = ref.get_path() if ref is not None and ref.valid() else None
        if path is None:
            return
        if reveal:
            self._refreshing = True  # Desplegar por código no es un clic del usuario.
            try:
                self.tree.expand_to_path(path)
            finally:
                self._refreshing = False
        selection.select_path(path)

    # ------------------------------------------------------------ callbacks

    def _on_row_activated(self, tree, path, _column) -> None:
        row = self.store[self.store.get_iter(path)]
        if row[COL_IS_DIR]:
            # Un clic en una carpeta la pliega o la despliega.
            if tree.row_expanded(path):
                tree.collapse_row(path)
            else:
                tree.expand_row(path, False)
            self._select_current()
        else:
            self.emit("file-activated", row[COL_PATH])

    def _on_row_expanded(self, _tree, it, _path) -> None:
        self.store[it][COL_ICON] = ICON_FOLDER_OPEN
        if self._refreshing:
            return
        folder = self.store[it][COL_PATH]
        if self.store[it][COL_IS_ROOT]:
            self.emit("folder-toggled", folder, True)
        else:
            self._expanded.add(folder)
            self._expand_remembered(it)

    def _on_row_collapsed(self, _tree, it, _path) -> None:
        self.store[it][COL_ICON] = ICON_FOLDER
        if self._refreshing:
            return
        folder = self.store[it][COL_PATH]
        if self.store[it][COL_IS_ROOT]:
            self.emit("folder-toggled", folder, False)
        else:
            self._expanded.discard(folder)

    def _on_button_press(self, tree, event) -> bool:
        """Clic derecho en una carpeta raíz: menú Actualizar / Quitar del panel."""
        if event.type != Gdk.EventType.BUTTON_PRESS or event.button != Gdk.BUTTON_SECONDARY:
            return False
        hit = tree.get_path_at_pos(int(event.x), int(event.y))
        if hit is None:
            return False
        row = self.store[self.store.get_iter(hit[0])]
        if not row[COL_IS_ROOT]:
            return False
        folder = row[COL_PATH]
        menu = Gtk.Menu()
        refresh = Gtk.MenuItem(label="Actualizar")
        refresh.connect("activate", lambda _i: self.emit("refresh-requested"))
        remove = Gtk.MenuItem(label="Quitar del panel")
        remove.connect("activate", lambda _i: self.emit("folder-removed", folder))
        menu.append(refresh)
        menu.append(remove)
        menu.show_all()
        menu.attach_to_widget(tree, None)
        menu.popup_at_pointer(event)
        return True
