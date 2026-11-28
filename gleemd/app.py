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
* El tema: acciones ``app.theme``, ``app.dark`` y ``app.random-again``, y
  el ``Gtk.CssProvider`` que colorea la interfaz.
* ``menu_model``: el modelo del menú Archivo/Editar/Ver/Ayuda. Cada ventana
  crea su ``Gtk.MenuBar`` a partir de él.

Qué vive en cada ventana: el documento y las acciones ``win.*``
(ver :mod:`gleemd.window`).
"""

from __future__ import annotations

import os

from . import APP_ID, APP_NAME, APP_SLUG, __version__, legacy, themes
from .gtk_deps import Gdk, Gio, GLib, Gtk
from .recent import RecentFiles
from .settings import Settings
from .system_theme import SystemTheme
from .window import MainWindow

#: Atajos de teclado de cada acción. Las acciones ``win.*`` están en window.py.
ACCELERATORS = {
    "win.new": ["<Control>n"],
    "win.open": ["<Control>o"],
    "win.save": ["<Control>s"],
    "win.save-as": ["<Control><Shift>s"],
    "win.close-doc": ["<Control>w"],
    "win.edit-mode": ["<Control>e"],
    "win.undo": ["<Control>z"],
    "win.redo": ["<Control><Shift>z", "<Control>y"],
    "win.find": ["<Control>f"],
    "win.sidebar": ["F9"],
    "app.dark": ["<Control><Shift>d"],
    "app.quit": ["<Control>q"],
}


def build_menu_model() -> Gio.Menu:
    """Construye el menú superior.

    Cada elemento apunta a una acción (``win.*`` o ``app.*``). Los elementos
    con acción booleana se dibujan como casillas y los que llevan *target*
    (``app.theme::menta``) como botones de radio. Para añadir una entrada:
    crea la acción (en window.py o aquí), añade aquí el elemento y, si
    quieres, un atajo en :data:`ACCELERATORS`.
    """
    menubar = Gio.Menu()

    file_menu = Gio.Menu()
    section = Gio.Menu()
    section.append("_Nuevo", "win.new")
    section.append("_Abrir…", "win.open")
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
    section.append("_Panel de recientes", "win.sidebar")
    section.append("Modo _oscuro", "app.dark")
    view_menu.append_section(None, section)
    themes_menu = Gio.Menu()
    for theme in themes.THEMES:
        themes_menu.append(theme.name, f"app.theme::{theme.id}")
    random_section = Gio.Menu()
    random_section.append("Pastel _aleatorio", f"app.theme::{themes.RANDOM_THEME_ID}")
    random_section.append("_Generar otro pastel aleatorio", "app.random-again")
    themes_menu.append_section(None, random_section)
    view_menu.append_submenu("_Temas", themes_menu)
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
        self.menu_model: Gio.Menu | None = None
        self.css_provider: Gtk.CssProvider | None = None
        self.system_theme: SystemTheme | None = None
        #: Modo oscuro activo. No se guarda: al arrancar se toma del sistema.
        self.dark = False
        #: Lo que dice el sistema ahora mismo (se actualiza al cambiar).
        self._system_dark = False

    # ------------------------------------------------------------ ciclo de vida

    def do_startup(self) -> None:
        """Se ejecuta una vez, en la instancia principal, antes de abrir ventanas."""
        Gtk.Application.do_startup(self)
        GLib.set_application_name(APP_NAME)
        legacy.migrate()  # Trae tema y recientes de "Pastel MD" (0.1.0) si hace falta.
        self.settings = Settings.load()
        self.recent = RecentFiles()
        self.menu_model = build_menu_model()

        # Icono: el instalado (tema de iconos) o el del repo si se ejecuta sin instalar.
        icon_file = find_icon_file()
        if Gtk.IconTheme.get_default().has_icon(APP_SLUG):
            Gtk.Window.set_default_icon_name(APP_SLUG)
        elif icon_file:
            Gtk.Window.set_default_icon_from_file(icon_file)

        # CSS del tema para toda la pantalla. Prioridad APPLICATION: por encima
        # del tema GTK del sistema, pero solo afecta a nuestras clases pastel-*.
        self.css_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self.css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        # Modo claro/oscuro: se arranca en el del sistema y se le sigue mientras
        # el usuario no elija otro en Ver → Modo oscuro (ver _on_dark_changed).
        self.system_theme = SystemTheme()
        self._system_dark = self.dark = self.system_theme.is_dark()
        self.system_theme.connect("changed", self._on_system_dark_changed)

        self._create_actions()
        for action, accels in ACCELERATORS.items():
            self.set_accels_for_action(action, accels)
        self.apply_theme()

    def do_activate(self) -> None:
        """Arranque sin archivos (o clic en el lanzador con la app ya abierta)."""
        window = self.get_active_window() or self.new_window()
        window.present()

    def do_open(self, files, _n_files, _hint) -> None:
        """Arranque con archivos: ``gleemd a.md b.md`` o "Abrir con" del sistema.

        Cada archivo se abre en una ventana vacía (página de bienvenida) si
        hay una; si no, en una ventana nueva.
        """
        for gfile in files:
            path = gfile.get_path()
            if not path:
                continue
            window = next(
                (w for w in self.get_windows() if isinstance(w, MainWindow) and w.is_welcome),
                None,
            ) or self.new_window()
            window.open_file(path)
            window.present()

    def do_shutdown(self) -> None:
        self.save_settings()
        Gtk.Application.do_shutdown(self)

    def new_window(self) -> MainWindow:
        """Crea una ventana nueva con el tema actual aplicado."""
        window = MainWindow(self)
        window.apply_theme()
        return window

    # ---------------------------------------------------------------- acciones

    def _create_actions(self) -> None:
        """Registra las acciones globales ``app.*``."""
        for name, callback in {
            "quit": self._on_quit,
            "about": self._on_about,
            "random-again": self._on_random_again,
        }.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)

        # Tema: acción con estado de tipo cadena → botones de radio en el menú.
        self.theme_action = Gio.SimpleAction.new_stateful(
            "theme", GLib.VariantType.new("s"), GLib.Variant("s", self._valid_theme_id())
        )
        self.theme_action.connect("change-state", self._on_theme_changed)
        self.add_action(self.theme_action)

        self.dark_action = Gio.SimpleAction.new_stateful("dark", None, GLib.Variant("b", self.dark))
        self.dark_action.connect("change-state", self._on_dark_changed)
        self.add_action(self.dark_action)

    def _valid_theme_id(self) -> str:
        """El tema guardado, o el de por defecto si el guardado ya no existe."""
        ids = {t.id for t in themes.THEMES} | {themes.RANDOM_THEME_ID}
        if self.settings.theme not in ids:
            self.settings.theme = themes.DEFAULT_THEME_ID
        return self.settings.theme

    def _on_theme_changed(self, action, value) -> None:
        action.set_state(value)
        self.settings.theme = value.get_string()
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

    def _on_random_again(self, *_args) -> None:
        """Nueva semilla → nuevo tono pastel, y activa el tema aleatorio."""
        self.settings.random_seed = themes.new_seed()
        self.settings.theme = themes.RANDOM_THEME_ID
        self.theme_action.set_state(GLib.Variant("s", themes.RANDOM_THEME_ID))
        self.apply_theme()

    def _on_quit(self, *_args) -> None:
        """Cierra todas las ventanas, preguntando por los cambios sin guardar."""
        for window in list(self.get_windows()):
            if isinstance(window, MainWindow):
                if not window.confirm_discard():
                    return
                window.save_window_state()
                window.destroy()
        self.quit()

    def _on_about(self, *_args) -> None:
        dialog = Gtk.AboutDialog(transient_for=self.get_active_window(), modal=True)
        dialog.set_program_name(APP_NAME)
        dialog.set_version(__version__)
        dialog.set_comments("Lector y editor de Markdown con temas pastel.")
        dialog.set_logo_icon_name(APP_SLUG)
        dialog.set_license_type(Gtk.License.MIT_X11)
        dialog.run()
        dialog.destroy()

    # ------------------------------------------------------------------- tema

    def current_palette(self) -> themes.Palette:
        """Paleta del tema activo, según la configuración."""
        s = self.settings
        return themes.get_palette(s.theme, self.dark, s.random_seed)

    def apply_theme(self) -> None:
        """Aplica tema y modo claro/oscuro a toda la app y guarda el tema.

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
        self.save_settings()

    # ------------------------------------------------------------ utilidades

    def notify_recent_changed(self) -> None:
        """La lista de recientes cambió: actualizar el panel de todas las ventanas."""
        for window in self.get_windows():
            if isinstance(window, MainWindow):
                window.refresh_sidebar()

    def save_settings(self) -> None:
        """Guarda la configuración, avisando por consola si falla (no es crítico)."""
        if self.settings is None:
            return
        try:
            self.settings.save()
        except OSError as exc:
            print(f"{APP_SLUG}: no se pudo guardar la configuración: {exc}")
