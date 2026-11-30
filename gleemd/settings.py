"""Configuración persistente del usuario (JSON).

Ubicación: ``$XDG_CONFIG_HOME/gleemd/config.json``, que normalmente es
``~/.config/gleemd/config.json``.

El archivo es JSON plano y se puede editar a mano con la aplicación cerrada.
Si está corrupto o le faltan claves, se usan los valores por defecto de
:class:`Settings` sin dar error, y al salir se reescribe completo.

Para añadir una opción nueva:

1. Añade un campo con valor por defecto a :class:`Settings`.
2. Úsalo donde haga falta (``app.settings.<campo>``).
3. Listo: :meth:`Settings.load` y :meth:`Settings.save` lo gestionan solos.

Este módulo no depende de GTK.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_SLUG


def config_dir() -> Path:
    """Carpeta de configuración, respetando ``XDG_CONFIG_HOME``."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(Path.home(), ".config")
    return Path(base) / APP_SLUG


def default_config_path() -> Path:
    """Ruta del archivo ``config.json``."""
    return config_dir() / "config.json"


@dataclass
class Settings:
    """Preferencias de la aplicación. Cada campo se guarda tal cual en el JSON."""

    #: Último tema aplicado, como lo guarda themes.theme_to_dict(). Vacío la
    #: primera vez: entonces se usa un color normal al azar. (En la 0.3.0
    #: "theme" era un texto; al no ser un diccionario se ignora.)
    theme: dict = field(default_factory=dict)
    # El modo oscuro no se guarda a propósito: se toma del sistema al
    # arrancar (system_theme.py).
    #: Panel lateral de recientes visible.
    sidebar_visible: bool = True
    #: Último ancho válido del panel lateral, en píxeles.
    sidebar_width: int = 240
    #: Tamaño de la ventana al cerrarla.
    window_width: int = 1100
    window_height: int = 750
    window_maximized: bool = False
    #: Archivo abierto al terminar la sesión; se reabre al arrancar. Vacío si
    #: la sesión terminó en la pantalla de bienvenida (por ejemplo, tras Ctrl+W).
    last_file: str = ""
    #: Último archivo leído, aunque luego se cerrara (botón "Continuar con…").
    last_read_file: str = ""
    #: Carpetas raíz del panel que el usuario ha plegado.
    collapsed_folders: list = field(default_factory=list)
    #: Sección "Recientes" del panel desplegada.
    sidebar_recents_expanded: bool = True
    #: Pestaña visible del panel: "files" (recientes y carpetas) o "toc" (índice).
    sidebar_page: str = "files"

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        """Lee la configuración. Nunca lanza excepciones por un archivo malo.

        Las claves desconocidas se ignoran y los valores con un tipo distinto
        al esperado se sustituyen por el valor por defecto.
        """
        path = path or default_config_path()
        settings = cls()
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return settings
        if not isinstance(data, dict):
            return settings
        for f in fields(cls):
            if f.name not in data:
                continue
            value = data[f.name]
            default = getattr(settings, f.name)
            # bool es subclase de int: compararlos por tipo exacto evita que
            # "true" acabe en un campo numérico o al revés.
            if type(value) is type(default):
                setattr(settings, f.name, value)
        return settings

    def save(self, path: Path | None = None) -> None:
        """Escribe la configuración de forma atómica (archivo temporal + rename).

        Así un corte a mitad de escritura no deja un JSON a medias.
        """
        path = Path(path or default_config_path())
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
