"""Glee MD: lector y editor de Markdown nativo para escritorios GTK (XFCE, MATE, Cinnamon...).

Este paquete está dividido en dos grupos de módulos:

* **Lógica pura** (sin GTK, testeable con pytest): ``themes``, ``palettes``,
  ``renderer``, ``settings``, ``recent`` y ``folders``.
* **Interfaz GTK 3**: ``app``, ``window``, ``sidebar``, ``welcome``, ``viewer``,
  ``editor``, ``themes_dialog`` y ``palette_editor``.
  Todos importan primero ``gtk_deps``, que fija las versiones de las librerías.

Consulta ``docs/ARQUITECTURA.md`` para ver cómo encajan las piezas.

Copyright (C) 2026 Glee MD contributors

This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version. This program is distributed in the hope that it will be useful, but
WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
FITNESS FOR A PARTICULAR PURPOSE. See the LICENSE file for details.
"""

#: Versión de la aplicación. ``packaging/build-deb.sh`` la lee de aquí.
__version__ = "0.6.0"

#: Nombre visible de la aplicación (título de ventana, diálogo "Acerca de").
APP_NAME = "Glee MD"

#: Identificador único de la aplicación para GTK/D-Bus (instancia única).
APP_ID = "org.gleemd.GleeMD"

#: Nombre corto usado en rutas de configuración, ejecutable, icono, etc.
APP_SLUG = "gleemd"
