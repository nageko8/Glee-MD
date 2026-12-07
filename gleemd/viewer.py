"""Vista de lectura: un WebKit2.WebView que muestra el Markdown renderizado.

Responsabilidades:

* Cargar el HTML que genera :mod:`gleemd.renderer`, con la carpeta del
  archivo como ``base_uri`` para que las imágenes relativas
  (``![](img/foto.png)``) se vean.
* Recordar la posición del scroll para que re-renderizar (al escribir en
  modo edición o al cambiar de tema) no te devuelva arriba del todo. Cada
  cambio se emite con la señal ``scroll-changed``, y la ventana lo guarda por
  archivo (:mod:`gleemd.positions`) para volver ahí al reabrirlo. Con
  :meth:`Viewer.set_scroll` se fija la posición antes de cargar un documento.
* Decidir qué pasa al pulsar un enlace:

  - ``#ancla`` dentro del mismo documento → se deja navegar.
  - otro archivo ``.md`` local → se emite la señal ``open-file`` y la
    ventana lo abre (preguntando antes si hay cambios sin guardar).
  - cualquier otra cosa (http, mailto, PDF...) → se abre con la aplicación
    predeterminada del sistema. El WebView nunca sale del documento.

* Índice: el script del documento avisa por el canal ``heading`` del título
  que se está leyendo (señal ``heading-changed``) y :meth:`Viewer.scroll_to_heading`
  salta a un título por su id.
* Buscar texto (Ctrl+F en modo lectura) con el ``FindController`` de WebKit.
* Vista previa al escribir: :meth:`Viewer.update_body` cambia solo el cuerpo
  con el ``gleeSetBody()`` del documento, sin recargar la página (no parpadea
  ni se vuelve a analizar el CSS). Solo funciona cuando la página ya ha
  terminado de cargar (:attr:`Viewer.ready`).
* Todas las vistas comparten un proceso web (``related-view``): así la
  vista previa del diálogo de temas aparece antes.
"""

from __future__ import annotations

import json
import os
import weakref
from urllib.parse import unquote, urldefrag, urlparse

from . import folders
from .gtk_deps import GObject, Gtk, WebKit2

#: Extensiones que se abren en la app al pulsar un enlace local.
MARKDOWN_EXTENSIONS = folders.MARKDOWN_EXTENSIONS + (".txt",)


class Viewer(Gtk.ScrolledWindow):
    """Contenedor con el WebView de lectura.

    Señales:
        open-file(path: str, fragment: str): se ha pulsado un enlace a un
            archivo Markdown local; ``fragment`` es el ``#ancla`` (sin ``#``) o "".
        scroll-changed(y: float): el usuario ha desplazado el documento.
        heading-changed(id: str): cambia el título de la sección que se lee
            ("" si aún no se ha pasado ninguno).
    """

    __gsignals__ = {
        "open-file": (GObject.SignalFlags.RUN_FIRST, None, (str, str)),
        "scroll-changed": (GObject.SignalFlags.RUN_FIRST, None, (float,)),
        "heading-changed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    #: Primer WebView creado. Los demás comparten su proceso web.
    _shared: "weakref.ref[WebKit2.WebView] | None" = None

    def __init__(self):
        super().__init__()
        self._scroll_y = 0.0
        self._base_uri = "file:///"
        self._ready = False
        #: Título al que saltar en cuanto termine de cargar la página.
        self._pending_heading = ""

        # El UserContentManager permite que el JavaScript de la página nos
        # mande mensajes. El script del final de renderer.build_document()
        # envía window.scrollY por el canal "scroll" cada vez que cambia.
        self._content_manager = WebKit2.UserContentManager()
        self._content_manager.connect("script-message-received::scroll", self._on_scroll_message)
        self._content_manager.register_script_message_handler("scroll")
        self._content_manager.connect("script-message-received::heading", self._on_heading_message)
        self._content_manager.register_script_message_handler("heading")

        self.webview = self._new_webview()
        settings = self.webview.get_settings()
        settings.set_enable_developer_extras(False)
        settings.set_enable_write_console_messages_to_stdout(False)
        # Necesario para que el documento (cargado como file://) pueda
        # mostrar imágenes de rutas relativas en el disco.
        settings.set_allow_file_access_from_file_urls(True)

        self.webview.connect("load-changed", self._on_load_changed)
        self.webview.connect("decide-policy", self._on_decide_policy)
        self.webview.connect("context-menu", self._on_context_menu)
        self.add(self.webview)

    def _new_webview(self) -> WebKit2.WebView:
        """Crea el WebView, en el mismo proceso web que el primero si sigue vivo."""
        related = Viewer._shared() if Viewer._shared else None
        if related is not None:
            try:
                webview = WebKit2.WebView(user_content_manager=self._content_manager, related_view=related)
            except TypeError:
                webview = None  # WebKit sin related-view: un proceso propio.
            # Los mensajes de scroll e índice tienen que llegar a esta vista.
            if webview is not None and webview.get_user_content_manager() is self._content_manager:
                return webview
        webview = WebKit2.WebView.new_with_user_content_manager(self._content_manager)
        Viewer._shared = weakref.ref(webview)
        return webview

    # ------------------------------------------------------------------ carga

    def load(self, html: str, base_dir: str | None, keep_scroll: bool = True) -> None:
        """Muestra ``html``.

        Args:
            html: documento completo (ver ``renderer.render``).
            base_dir: carpeta del archivo para resolver rutas relativas, o
                ``None`` si el documento aún no se ha guardado.
            keep_scroll: si es ``False`` se vuelve arriba (al abrir otro archivo).

        Nota: la posición del scroll ya se ha incrustado en ``html`` por la
        ventana (con :attr:`scroll_y`); aquí solo se reinicia si hace falta.
        """
        if not keep_scroll:
            self._scroll_y = 0.0
        directory = base_dir or os.path.expanduser("~")
        # La barra final es importante: sin ella "img.png" se resolvería
        # respecto a la carpeta padre.
        self._base_uri = "file://" + os.path.join(directory, "")
        self._ready = False
        self._pending_heading = ""
        self.webview.load_html(html, self._base_uri)

    @property
    def ready(self) -> bool:
        """``True`` si la última página cargada ya ha terminado de cargar."""
        return self._ready

    def update_body(self, body: str) -> bool:
        """Cambia el cuerpo del documento cargado sin recargarlo.

        Devuelve ``False`` (y no hace nada) si la página aún no está lista:
        entonces hay que usar :meth:`load`.
        """
        if not self._ready:
            return False
        self._run_js("window.gleeSetBody && window.gleeSetBody(%s);" % json.dumps(body))
        return True

    def _on_load_changed(self, _webview, event) -> None:
        if event == WebKit2.LoadEvent.STARTED:
            self._ready = False
        elif event == WebKit2.LoadEvent.FINISHED:
            self._ready = True
            if self._pending_heading:
                self.scroll_to_heading(self._pending_heading)

    def _run_js(self, script: str) -> None:
        if hasattr(self.webview, "evaluate_javascript"):  # WebKit2GTK ≥ 2.40
            self.webview.evaluate_javascript(script, -1, None, None, None, None, None)
        else:
            self.webview.run_javascript(script, None, None, None)

    @property
    def scroll_y(self) -> float:
        """Última posición vertical conocida del documento (píxeles)."""
        return self._scroll_y

    def reset_scroll(self) -> None:
        """Olvida la posición del scroll (el próximo documento empieza arriba)."""
        self._scroll_y = 0.0

    def set_scroll(self, y: float) -> None:
        """Fija la posición con la que se cargará el próximo documento.

        La ventana la usa al reabrir un archivo, con la posición guardada.
        """
        self._scroll_y = max(0.0, float(y))

    def _on_scroll_message(self, _manager, message) -> None:
        # En WebKit2GTK 4.x llega un JavascriptResult; en versiones nuevas
        # llega directamente un JavaScriptCore.Value. Soportamos ambos.
        value = message.get_js_value() if hasattr(message, "get_js_value") else message
        try:
            y = float(value.to_double())
        except (TypeError, ValueError):
            return
        if y != self._scroll_y:
            self._scroll_y = y
            self.emit("scroll-changed", y)

    # ---------------------------------------------------------------- índice

    def _on_heading_message(self, _manager, message) -> None:
        value = message.get_js_value() if hasattr(message, "get_js_value") else message
        try:
            heading_id = str(value.to_string())
        except (TypeError, ValueError):
            return
        self.emit("heading-changed", heading_id)

    def scroll_to_heading(self, heading_id: str) -> None:
        """Desplaza el documento hasta el título con id ``heading_id``.

        El desplazamiento lo hace la página, así que el script de scroll
        avisa como si fuera del usuario y la posición se guarda igual. Si la
        página aún está cargando (enlace ``otro.md#id``), salta al terminar.
        """
        if not self._ready:
            self._pending_heading = heading_id
            return
        self._pending_heading = ""
        script = (
            "(function () { var el = document.getElementById(%s);"
            " if (el) el.scrollIntoView({block: 'start'}); })();" % json.dumps(heading_id)
        )
        self._run_js(script)

    # ----------------------------------------------------------- navegación

    def _on_decide_policy(self, _webview, decision, decision_type) -> bool:
        """Intercepta las navegaciones (ver docstring del módulo)."""
        if decision_type != WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            return False
        action = decision.get_navigation_action()
        if action.get_navigation_type() != WebKit2.NavigationType.LINK_CLICKED:
            # Cargas propias (load_html), recargas, etc.: se permiten.
            return False

        uri = action.get_request().get_uri()
        without_fragment, fragment = urldefrag(uri)
        if without_fragment == self._base_uri or without_fragment == self._base_uri.rstrip("/"):
            return False  # Enlace a un #ancla del propio documento.

        decision.ignore()
        parsed = urlparse(uri)
        if parsed.scheme == "file":
            path = unquote(parsed.path)
            if path.lower().endswith(MARKDOWN_EXTENSIONS) and os.path.isfile(path):
                self.emit("open-file", path, unquote(fragment))
                return True
        self._open_external(uri)
        return True

    def _open_external(self, uri: str) -> None:
        """Abre ``uri`` con la aplicación predeterminada (navegador, correo...)."""
        try:
            Gtk.show_uri_on_window(self.get_toplevel(), uri, Gtk.get_current_event_time())
        except Exception as exc:  # noqa: BLE001 - mostrar el error es suficiente
            print(f"gleemd: no se pudo abrir {uri}: {exc}")

    def _on_context_menu(self, _webview, menu, _event, _hit) -> bool:
        """Deja solo las entradas útiles del menú contextual (copiar, etc.).

        Se quitan "Recargar", "Atrás", "Adelante" e "Inspeccionar", que no
        tienen sentido en un documento local.
        """
        hide = {
            WebKit2.ContextMenuAction.RELOAD,
            WebKit2.ContextMenuAction.GO_BACK,
            WebKit2.ContextMenuAction.GO_FORWARD,
            WebKit2.ContextMenuAction.STOP,
            WebKit2.ContextMenuAction.INSPECT_ELEMENT,
            WebKit2.ContextMenuAction.OPEN_LINK_IN_NEW_WINDOW,
            WebKit2.ContextMenuAction.DOWNLOAD_LINK_TO_DISK,
            WebKit2.ContextMenuAction.OPEN_IMAGE_IN_NEW_WINDOW,
            WebKit2.ContextMenuAction.DOWNLOAD_IMAGE_TO_DISK,
        }
        for item in list(menu.get_items()):
            if item.get_stock_action() in hide:
                menu.remove(item)
        return False

    # ---------------------------------------------------------------- buscar

    def search(self, text: str, forward: bool = True) -> None:
        """Resalta ``text`` en el documento y salta a la siguiente coincidencia.

        Con ``text`` vacío se quita el resaltado.
        """
        finder = self.webview.get_find_controller()
        if not text:
            finder.search_finish()
            return
        if finder.get_search_text() == text:
            finder.search_next() if forward else finder.search_previous()
            return
        options = WebKit2.FindOptions.CASE_INSENSITIVE | WebKit2.FindOptions.WRAP_AROUND
        if not forward:
            options |= WebKit2.FindOptions.BACKWARDS
        finder.search(text, options, 1000)

    def search_finish(self) -> None:
        """Quita el resaltado de búsqueda."""
        self.webview.get_find_controller().search_finish()
