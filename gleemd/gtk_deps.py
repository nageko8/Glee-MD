"""Fija las versiones de las librerías GObject antes de importarlas.

PyGObject exige llamar a ``gi.require_version`` antes del primer
``from gi.repository import ...``. Centralizarlo aquí evita avisos y
asegura que todos los módulos usan la misma versión. Los módulos de interfaz
hacen ``from .gtk_deps import Gtk, WebKit2, GtkSource, ...``.

Versiones:

* **GTK 3**: el toolkit de XFCE, MATE y Cinnamon. Con GTK 3 y sin HeaderBar,
  el gestor de ventanas dibuja el marco nativo (xfwm4 en XFCE).
* **WebKit2GTK 4.1** (o 4.0 en distros más antiguas): motor HTML de la vista
  de lectura.
* **GtkSourceView 4**: editor de texto con resaltado de sintaxis.

Paquetes Debian/Ubuntu: ``python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1
gir1.2-gtksource-4``.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("GtkSource", "4")
try:
    gi.require_version("WebKit2", "4.1")
except ValueError:  # Distros antiguas (p. ej. Debian 11) solo traen la 4.0.
    gi.require_version("WebKit2", "4.0")

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, GtkSource, Pango, WebKit2  # noqa: E402

__all__ = ["Gdk", "GdkPixbuf", "Gio", "GLib", "GObject", "Gtk", "GtkSource", "Pango", "WebKit2"]
