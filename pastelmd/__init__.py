"""Pastel MD: lector y editor de Markdown nativo para escritorios GTK (XFCE, MATE, Cinnamon...).

Este paquete está dividido en dos grupos de módulos:

* **Lógica pura** (sin GTK, testeable con pytest): ``themes``, ``renderer``,
  ``settings`` y ``recent``.
* **Interfaz GTK 3**: ``app``, ``window``, ``sidebar``, ``viewer`` y ``editor``.
  Todos importan primero ``gtk_deps``, que fija las versiones de las librerías.

Consulta ``docs/ARQUITECTURA.md`` para ver cómo encajan las piezas.
"""

#: Versión de la aplicación. ``packaging/build-deb.sh`` la lee de aquí.
__version__ = "0.1.0"

#: Nombre visible de la aplicación (título de ventana, diálogo "Acerca de").
APP_NAME = "Pastel MD"

#: Identificador único de la aplicación para GTK/D-Bus (instancia única).
APP_ID = "org.pastelmd.PastelMD"

#: Nombre corto usado en rutas de configuración, ejecutable, icono, etc.
APP_SLUG = "pastelmd"
