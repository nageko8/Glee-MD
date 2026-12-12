"""La aplicación GTK: estado global, menú, atajos y temas.

``GleeApp`` es un ``Gtk.Application``, lo que da gratis:

* **Instancia única**: si Glee MD ya está abierto y abres otro ``.md``
  (desde el gestor de archivos o con ``gleemd archivo.md``), el archivo
  llega a la instancia que ya existe (:meth:`do_open`) en vez de arrancar
  otro proceso.
* Gestión de varias ventanas y de las acciones ``app.*``.

Qué vive en la aplicación (compartido por todas las ventanas):

* ``settings``: :class:`gleemd.settings.Settings`.
* ``recent``: :class:`gleemd.recent.RecentFiles`.
* ``positions``: :class:`gleemd.positions.PositionStore` (dónde se quedó cada archivo).
* ``palettes``: :class:`gleemd.palettes.PaletteStore` («Mis paletas», un JSON por paleta).
* El tema (``self.theme``, se recuerda en ``settings.theme``) y el modo oscuro (``self.dark``): acciones
  ``app.themes`` (abre :class:`gleemd.themes_dialog.ThemesDialog`) y ``app.dark``, y
  el ``Gtk.CssProvider`` que colorea la interfaz.
* ``menu_model``: el modelo del menú Archivo/Editar/Ver/Ayuda. Cada ventana
  crea su ``Gtk.MenuBar`` a partir de él.
* :meth:`GleeApp.save_quietly`: guarda en disco lo no crítico (configuración,
  recientes, carpetas, posiciones). Si falla (disco lleno, carpeta sin
  permisos), se avisa por consola y la sesión sigue con los datos en memoria.
* Los árboles de las carpetas del panel. Se escanean en un hilo aparte
  (:meth:`GleeApp.scan_folders`), así la ventana aparece sin esperar al disco.

Arranque rápido: si hay un archivo que reabrir, la ventana se crea ya con él
(sin pasar por la bienvenida), y el diálogo de temas se importa al abrirlo.

Qué vive en cada ventana: el documento y las acciones ``win.*``
(ver :mod:`gleemd.window`).
"""

from __future__ import annotations

import os
import threading

from . import APP_ID, APP_NAME, APP_SLUG, __version__, themes
from .gtk_deps import Gdk, Gio, GLib, Gtk
from .folders import Node, scan_markdown_tree
from .palettes import PaletteStore
from .positions import PositionStore
from .recent import RecentFiles, default_folders_path
from .settings import Settings
from .system_theme import SystemTheme
from .window import MainWindow

#: Atajos de teclado de cada acción. Las acciones ``win.*`` están en window.py.
ACCELERATORS = {
    "win.new": ["<Control>n"],
    "win.open": ["<Control>o"],
    "win.open-folder": ["<Control><Shift>o"],
    "win.save": ["<Control>s"],
    "win.save-as": ["<Control><Shift>s"],
    "win.close-doc": ["<Control>w"],
    "win.edit-mode": ["<Control>e"],
    "win.undo": ["<Control>z"],
    "win.redo": ["<Control><Shift>z", "<Control>y"],
    "win.find": ["<Control>f"],
    "win.sidebar": ["F9"],
    "app.dark": ["<Control><Shift>d"],
    "app.themes": ["<Control>t"],
    "app.quit": ["<Control>q"],
}


def build_menu_model() -> Gio.Menu:
    """Construye el menú superior.

    Cada elemento apunta a una acción (``win.*`` o ``app.*``). Los elementos
    con acción booleana se dibujan como casillas y los que llevan *target*
    (``app.accion::valor``) como botones de radio. Para añadir una entrada:
    crea la acción (en window.py o aquí), añade aquí el elemento y, si
    quieres, un atajo en :data:`ACCELERATORS`.
    """
    menubar = Gio.Menu()

    file_menu = Gio.Menu()
    section = Gio.Menu()
    section.append("_Nuevo", "win.new")
    section.append("_Abrir…", "win.open")
    section.append("Abrir _carpeta…", "win.open-folder")
    file_menu.append_section(None, section)
    section = Gio.Menu()
    section.append("_Guardar", "win.save")
    section.append("Guardar _como…", "win.save-as")
    file_menu.append_section(None, section)
    section = Gio.Menu()
    section.append("C_errar documento", "win.close-doc")
    section.append("_Salir", "app.quit")
    file_menu.append_section(None, section)
    menubar.append_submenu("_Archivo", file_menu)

    edit_menu = Gio.Menu()
    section = Gio.Menu()
    section.append("_Modo edición", "win.edit-mode")
    edit_menu.append_section(None, section)
    section = Gio.Menu()
    section.append("_Deshacer", "win.undo")
    section.append("_Rehacer", "win.redo")
    edit_menu.append_section(None, section)
    section = Gio.Menu()
    section.append("_Buscar…", "win.find")
    edit_menu.append_section(None, section)
    menubar.append_submenu("_Editar", edit_menu)

    view_menu = Gio.Menu()
    section = Gio.Menu()
    section.append("_Panel lateral", "win.sidebar")
    section.append("Modo _oscuro", "app.dark")
    view_menu.append_section(None, section)
    section = Gio.Menu()
    section.append("_Temas…", "app.themes")  # Abre ThemesDialog (themes_dialog.py).
    view_menu.append_section(None, section)
    menubar.append_submenu("_Ver", view_menu)

    help_menu = Gio.Menu()
    help_menu.append("_Acerca de Glee MD", "app.about")
    menubar.append_submenu("Ay_uda", help_menu)
    return menubar


def find_icon_file() -> str | None:
    """Ruta del icono SVG cuando se ejecuta desde el código fuente (sin instalar)."""
    candidate = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", f"{APP_SLUG}.svg")
    return candidate if os.path.isfile(candidate) else None


class GleeApp(Gtk.Application):
    """Aplicación Glee MD. Ver el docstring del módulo."""

    def __init__(self):
        # Nombre del programa para el gestor de ventanas (WM_CLASS = "gleemd"),
        # que coincide con StartupWMClass del lanzador .desktop.
        GLib.set_prgname(APP_SLUG)
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.settings: Settings | None = None
        self.recent: RecentFiles | None = None
        #: Carpetas importadas en el panel lateral (la última abierta, primera).
        self.folders: RecentFiles | None = None
        #: Posición de lectura y cursor de cada archivo (positions.json).
        self.positions: PositionStore | None = None
        #: Árboles de Markdown ya escaneados, por carpeta (ver scan_folders).
        self._trees: dict[str, Node] = {}
        #: Último escaneo pedido de cada carpeta: descarta resultados viejos.
        self._scan_generation: dict[str, int] = {}
        self.menu_model: Gio.Menu | None = None
        self.css_provider: Gtk.CssProvider | None = None
        self.system_theme: SystemTheme | None = None
        #: Modo oscuro activo. No se guarda: al arrancar se toma del sistema.
        self.dark = False
        #: Lo que dice el sistema ahora mismo (se actualiza al cambiar).
        self._system_dark = False
        #: Tema activo. En do_startup se carga el último aplicado
        #: (settings.theme); la primera vez es un tema pastel al azar.
        self.theme: themes.Theme = themes.pick_pastel()
        #: Paletas del usuario (Ver → Temas… → Mis paletas).
        self.palettes: PaletteStore | None = None

    # ------------------------------------------------------------ ciclo de vida

    def do_startup(self) -> None:
        """Se ejecuta una vez, en la instancia principal, antes de abrir ventanas."""
        Gtk.Application.do_startup(self)
        GLib.set_application_name(APP_NAME)
        self.settings = Settings.load()
        self.palettes = PaletteStore()
        saved_theme = themes.theme_from_dict(self.settings.theme)
        if saved_theme is not None:
            self.theme = saved_theme
        self.recent = RecentFiles()
        self.folders = RecentFiles(default_folders_path(), max_items=10)
        self.positions = PositionStore()
        self.scan_folders()
        self.menu_model = build_menu_model()

        # Icono: el instalado (tema de iconos) o el del repo si se ejecuta sin instalar.
        icon_file = find_icon_file()
        if Gtk.IconTheme.get_default().has_icon(APP_SLUG):
            Gtk.Window.set_default_icon_name(APP_SLUG)
        elif icon_file:
            try:
                Gtk.Window.set_default_icon_from_file(icon_file)
            except GLib.Error:
                pass  # Sin cargador SVG de gdk-pixbuf (librsvg2-common): se va sin icono.

        # CSS del tema para toda la pantalla. Prioridad APPLICATION: por encima
        # del tema GTK del sistema, pero solo afecta a nuestras clases pastel-*.
        self.css_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self.css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        # Modo claro/oscuro: se arranca en el del sistema y se le sigue mientras
        # el usuario no elija otro en Ver → Modo oscuro (ver _on_dark_changed).
        self.system_theme = SystemTheme()
        self._system_dark = self.dark = self.system_theme.dark
        self.system_theme.connect("changed", self._on_system_dark_changed)

        self._create_actions()
        for action, accels in ACCELERATORS.items():
            self.set_accels_for_action(action, accels)
        self.apply_theme()

    def do_activate(self) -> None:
        """Arranque sin archivos (o clic en el lanzador con la app ya abierta)."""
        window = self.get_active_window()
        if window is None:
            # Reabrir el último archivo, salvo que la sesión acabara en la
            # bienvenida (Ctrl+W) o el archivo ya no exista.
            last = self.settings.last_file
            window = self.new_window(last if last and os.path.isfile(last) else None)
        window.present()

    def do_open(self, files, _n_files, _hint) -> None:
        """Arranque con archivos o carpetas: ``glee a.md docs/`` o "Abrir con".

        * Una carpeta se añade al panel lateral (arriba del todo).
        * Cada archivo se abre en una ventana vacía (bienvenida) si hay una;
          si no, en una ventana nueva.
        """
        for gfile in files:
            path = gfile.get_path()
            if not path:
                continue
            if os.path.isdir(path):
                self.add_folder(path)
                window = self.get_active_window() or self.new_window()
                window.show_sidebar()
                window.present()
                continue
            window = next(
                (w for w in self.get_windows() if isinstance(w, MainWindow) and w.is_welcome),
                None,
            )
            if window is None:
                window = self.new_window(path)
            else:
                window.open_file(path)
            window.present()

    def do_shutdown(self) -> None:
        for window in self.get_windows():
            if isinstance(window, MainWindow):
                window.save_position()
        self.save_settings()
        Gtk.Application.do_shutdown(self)

    def new_window(self, path: str | None = None) -> MainWindow:
        """Crea una ventana nueva con el tema actual, con ``path`` abierto o en la bienvenida."""
        return MainWindow(self, path)

    # ---------------------------------------------------------------- acciones

    def _create_actions(self) -> None:
        """Registra las acciones globales ``app.*``."""
        for name, callback in {
            "quit": self._on_quit,
            "about": self._on_about,
            "themes": self._on_themes,
        }.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)

        self.dark_action = Gio.SimpleAction.new_stateful("dark", None, GLib.Variant("b", self.dark))
        self.dark_action.connect("change-state", self._on_dark_changed)
        self.add_action(self.dark_action)

    def _on_themes(self, *_args) -> None:
        """Ver → Temas…: abre el diálogo y aplica el tema solo si se pulsa Aplicar."""
        from .themes_dialog import ThemesDialog  # Solo hace falta aquí: no retrasa el arranque.

        dialog = ThemesDialog(self.get_active_window(), self.theme, self.dark, self.palettes)
        response = dialog.run()
        chosen = dialog.selected
        dialog.destroy()
        if response == Gtk.ResponseType.APPLY and chosen is not None:
            self.theme = chosen
            # Se recuerda entero (también los colores de una paleta propia),
            # así sigue igual al reabrir aunque se borre su archivo.
            self.settings.theme = themes.theme_to_dict(chosen)
            self.save_settings()
            self.apply_theme()

    def _on_dark_changed(self, action, value) -> None:
        """El usuario cambió el modo en Ver → Modo oscuro (solo para esta sesión)."""
        action.set_state(value)
        self.dark = value.get_boolean()
        self.apply_theme()

    def _on_system_dark_changed(self, _monitor, dark: bool) -> None:
        """El sistema cambió de modo.

        Se sigue al sistema solo si el usuario no había elegido un modo
        distinto: si la app estaba igual que el sistema, cambia con él.
        """
        following = self.dark == self._system_dark
        self._system_dark = dark
        if following and self.dark != dark:
            self.dark_action.change_state(GLib.Variant("b", dark))

    def _on_quit(self, *_args) -> None:
        """Cierra todas las ventanas, preguntando por los cambios sin guardar."""
        for window in list(self.get_windows()):
            if isinstance(window, MainWindow):
                if not window.confirm_discard():
                    return
                # Ahora: al destruirla, do_shutdown ya no la encuentra.
                window.save_position()
                window.save_window_state()
                window.destroy()
        self.quit()

    def _on_about(self, *_args) -> None:
        dialog = Gtk.AboutDialog(transient_for=self.get_active_window(), modal=True)
        dialog.set_program_name(APP_NAME)
        dialog.set_version(__version__)
        dialog.set_comments("Lector y editor de Markdown con temas de colores.")
        dialog.set_logo_icon_name(APP_SLUG)
        dialog.set_license_type(Gtk.License.GPL_3_0)
        dialog.run()
        dialog.destroy()

    # ------------------------------------------------------------------- tema

    def current_palette(self) -> themes.Palette:
        """Paleta del tema activo en el modo (claro/oscuro) activo."""
        return self.theme.palette(self.dark)

    def apply_theme(self) -> None:
        """Aplica tema y modo claro/oscuro a toda la app.

        1. Pide al tema GTK del sistema su variante oscura o clara (afecta al
           menú, los diálogos, etc., si el tema del sistema tiene variante).
        2. Carga el CSS de las partes pastel (panel, editor).
        3. Cada ventana actualiza el editor y vuelve a pintar el documento.
        """
        palette = self.current_palette()
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None:
            gtk_settings.set_property("gtk-application-prefer-dark-theme", self.dark)
        self.css_provider.load_from_data(themes.gtk_css(palette).encode("utf-8"))
        for window in self.get_windows():
            if isinstance(window, MainWindow):
                window.apply_theme()

    # --------------------------------------------------------------- carpetas

    def add_folder(self, path: str) -> None:
        """Añade ``path`` al panel lateral (o lo sube arriba si ya estaba) y lo despliega."""
        path = os.path.abspath(path)
        self.save_quietly("las carpetas del panel", self.folders.add, path)
        self.settings.collapsed_folders = [p for p in self.settings.collapsed_folders if p != path]
        self.save_settings()
        self.scan_folders([path])
        self.notify_folders_changed()

    def remove_folder(self, path: str) -> None:
        """Quita ``path`` del panel lateral (no borra nada del disco)."""
        self.save_quietly("las carpetas del panel", self.folders.remove, path)
        self._trees.pop(path, None)
        self._scan_generation.pop(path, None)
        self.settings.collapsed_folders = [p for p in self.settings.collapsed_folders if p != path]
        self.save_settings()
        self.notify_folders_changed()

    def rescan_folders(self) -> None:
        """Vuelve a leer todas las carpetas del disco (botón ↻ del panel)."""
        self.scan_folders()

    def folder_trees(self) -> list[Node]:
        """Árboles de las carpetas del panel, en su orden.

        Una carpeta que aún se está escaneando por primera vez sale vacía (solo
        su nombre); las que ya no existen no salen.
        """
        trees = []
        for path in self.folders.items:
            if path in self._trees:
                trees.append(self._trees[path])
            elif path in self._scan_generation:
                trees.append(Node(os.path.basename(path) or path, path, True))
        return trees

    def scan_folders(self, paths: list[str] | None = None) -> None:
        """Escanea ``paths`` (por defecto, todas las carpetas) en un hilo aparte.

        ``folders.scan_markdown_tree`` no usa GTK, así que puede ir fuera del
        hilo principal. El resultado vuelve con ``GLib.idle_add`` y solo se
        usa si es el del último escaneo pedido de esa carpeta.
        """
        jobs = []
        for path in self.folders.items if paths is None else paths:
            generation = self._scan_generation.get(path, 0) + 1
            self._scan_generation[path] = generation
            jobs.append((path, generation))
        if not jobs:
            return

        def work() -> None:
            results = [(p, g, scan_markdown_tree(p) if os.path.isdir(p) else None) for p, g in jobs]
            GLib.idle_add(self._on_folders_scanned, results)

        threading.Thread(target=work, name="gleemd-scan", daemon=True).start()

    def _on_folders_scanned(self, results) -> bool:
        changed = False
        for path, generation, tree in results:
            if self._scan_generation.get(path) != generation or path not in self.folders.items:
                continue  # Hay un escaneo más nuevo, o se quitó del panel.
            if tree is None:
                self._trees.pop(path, None)
                self._scan_generation.pop(path, None)  # Ya no existe: no se muestra.
            else:
                self._trees[path] = tree
            changed = True
        if changed:
            self.notify_folders_changed()
        return GLib.SOURCE_REMOVE

    def notify_recent_changed(self) -> None:
        """La lista de recientes cambió: actualizar los recientes de todas las ventanas."""
        for window in self.get_windows():
            if isinstance(window, MainWindow):
                window.refresh_recents()

    def notify_folders_changed(self) -> None:
        """Las carpetas del panel cambiaron: reconstruir su árbol en todas las ventanas."""
        for window in self.get_windows():
            if isinstance(window, MainWindow):
                window.refresh_folders()

    def save_settings(self) -> None:
        """Guarda la configuración, avisando por consola si falla (no es crítico)."""
        if self.settings is None:
            return
        self.save_quietly("la configuración", self.settings.save)

    def save_quietly(self, what: str, func, *args) -> bool:
        """Llama a ``func(*args)``, que guarda algo en disco, sin dejar que un fallo rompa la interfaz.

        Sirve para lo que no es crítico (configuración, recientes, carpetas,
        posiciones): si el disco está lleno o la carpeta no se puede escribir,
        el cambio se queda en memoria durante la sesión y solo se avisa por
        consola. Devuelve si se guardó. ``what`` dice qué era («los recientes»).
        """
        try:
            func(*args)
        except OSError as exc:
            print(f"{APP_SLUG}: no se pudo guardar {what}: {exc}")
            return False
        return True
