"""Detecta si el escritorio usa modo oscuro y avisa cuando cambia.

Glee MD arranca siempre en el modo (claro u oscuro) del sistema. El usuario
puede cambiarlo en Ver → Modo oscuro, pero eso solo dura la sesión.

Cómo se decide
--------------
1. **Tema GTK del sistema** (la fuente principal, y la única en XFCE, MATE o
   Cinnamon, donde "modo oscuro" significa elegir un tema oscuro como
   Greybird-dark o Adwaita-dark). Se crea una ventana invisible, se mira el
   color de fondo que le da el tema (``theme_bg_color``) y se calcula su
   luminancia: si es menor de 0,5, el sistema es oscuro.
2. **Portal de escritorio** (``org.freedesktop.appearance color-scheme``),
   que usan GNOME, KDE y otros. Solo se consulta si el portal ya está en
   marcha: no se arranca, para no retrasar el inicio. Si el tema GTK es
   claro pero el portal dice "prefiero oscuro", gana el portal.

Detalle importante: la app activa ``gtk-application-prefer-dark-theme`` para
que el menú y los diálogos sigan el modo elegido. Eso cambia el color del
tema, así que, antes de medir, :meth:`SystemTheme.is_dark` vuelve a poner
temporalmente el valor que tenía el sistema. Si no, la app se "mediría a sí
misma".

Cambios en vivo
---------------
Se escuchan ``notify::gtk-theme-name`` (cambiar el tema en la configuración
de XFCE) y la señal ``SettingChanged`` del portal. En ambos casos se emite
``changed(dark: bool)``.
"""

from __future__ import annotations

from .gtk_deps import Gio, GLib, GObject, Gtk

PORTAL_NAME = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
PORTAL_IFACE = "org.freedesktop.portal.Settings"

#: Milisegundos máximos de espera por el portal al consultarlo.
PORTAL_TIMEOUT_MS = 500


def _luminance(rgba) -> float:
    """Luminancia relativa (0 = negro, 1 = blanco) de un ``Gdk.RGBA``."""
    return 0.2126 * rgba.red + 0.7152 * rgba.green + 0.0722 * rgba.blue


class SystemTheme(GObject.Object):
    """Observa el modo claro/oscuro del sistema.

    Señales:
        changed(dark: bool): el sistema pasó a modo oscuro (``True``) o claro.
    """

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
    }

    def __init__(self):
        super().__init__()
        self._gtk_settings = Gtk.Settings.get_default()
        # Valor de prefer-dark que puso el sistema (settings.ini / XSettings),
        # antes de que la app lo toque.
        self._system_prefer_dark = bool(self._gtk_settings.get_property("gtk-application-prefer-dark-theme"))
        self._gtk_settings.connect("notify::gtk-theme-name", self._on_system_changed)

        self._portal = None
        try:
            self._portal = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION,
                Gio.DBusProxyFlags.DO_NOT_AUTO_START | Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES,
                None,
                PORTAL_NAME,
                PORTAL_PATH,
                PORTAL_IFACE,
                None,
            )
            self._portal.connect("g-signal", self._on_portal_signal)
        except GLib.Error:
            self._portal = None  # Sin bus de sesión: solo se usa el tema GTK.

        self._last = self.is_dark()

    # ---------------------------------------------------------------- consulta

    @property
    def dark(self) -> bool:
        """Último modo medido (al crear el objeto o con el último cambio).

        No vuelve a medir: medir crea una ventana de prueba y pregunta al
        portal por DBus, y al arrancar ya se ha hecho una vez.
        """
        return self._last

    def is_dark(self) -> bool:
        """``True`` si el sistema está en modo oscuro (ver docstring del módulo)."""
        return self._gtk_theme_is_dark() or self._portal_color_scheme() == 1

    def _gtk_theme_is_dark(self) -> bool:
        settings = self._gtk_settings
        name = (settings.get_property("gtk-theme-name") or "").lower()
        if "dark" in name or "oscuro" in name:
            return True

        # Medir con el prefer-dark del sistema, no con el que puso la app.
        ours = bool(settings.get_property("gtk-application-prefer-dark-theme"))
        if ours != self._system_prefer_dark:
            settings.set_property("gtk-application-prefer-dark-theme", self._system_prefer_dark)
        try:
            probe = Gtk.Window()
            context = probe.get_style_context()
            found, background = context.lookup_color("theme_bg_color")
            if found:
                dark = _luminance(background) < 0.5
            else:
                # Tema sin colores con nombre: si el texto es claro, el fondo es oscuro.
                dark = _luminance(context.get_color(Gtk.StateFlags.NORMAL)) > 0.5
            probe.destroy()
        finally:
            if ours != self._system_prefer_dark:
                settings.set_property("gtk-application-prefer-dark-theme", ours)
        return dark

    def _portal_color_scheme(self) -> int:
        """0 = sin preferencia, 1 = oscuro, 2 = claro (o 0 si no hay portal)."""
        if self._portal is None or self._portal.get_name_owner() is None:
            return 0
        for method in ("ReadOne", "Read"):  # "Read" es la versión antigua del portal.
            try:
                result = self._portal.call_sync(
                    method,
                    GLib.Variant("(ss)", ("org.freedesktop.appearance", "color-scheme")),
                    Gio.DBusCallFlags.NONE,
                    PORTAL_TIMEOUT_MS,
                    None,
                )
            except GLib.Error:
                continue
            value = result.unpack()[0]
            # "Read" envuelve el valor en una variante más.
            while isinstance(value, GLib.Variant):
                value = value.unpack()
            return int(value) if isinstance(value, int) else 0
        return 0

    # ----------------------------------------------------------------- cambios

    def _on_system_changed(self, *_args) -> None:
        # Esperar a que GTK termine de cargar el tema nuevo antes de medir.
        GLib.idle_add(self._recheck)

    def _on_portal_signal(self, _proxy, _sender, signal, params) -> None:
        if signal == "SettingChanged":
            namespace, key, _value = params.unpack()
            if namespace == "org.freedesktop.appearance" and key == "color-scheme":
                GLib.idle_add(self._recheck)

    def _recheck(self) -> bool:
        dark = self.is_dark()
        if dark != self._last:
            self._last = dark
            self.emit("changed", dark)
        return GLib.SOURCE_REMOVE
