"""Migración desde el nombre antiguo de la aplicación ("Pastel MD", ``pastelmd``).

Hasta la versión 0.1.0 la app se llamaba Pastel MD y guardaba sus datos en
``~/.config/pastelmd/`` y ``~/.local/state/pastelmd/``. Desde la 0.2.0 se
llama Glee MD y usa carpetas ``gleemd``.

:func:`migrate` se ejecuta al arrancar: si el archivo nuevo no existe y el
antiguo sí, copia el antiguo. Nunca sobrescribe ni borra nada, así que es
seguro ejecutarla siempre. Cuando ya no quede nadie con la 0.1.0 instalada,
se puede borrar este módulo y su llamada en ``app.py``.

Este módulo no depende de GTK.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from .recent import default_recent_path
from .settings import default_config_path

#: Nombre corto que usaba la aplicación antes de llamarse Glee MD.
LEGACY_SLUG = "pastelmd"


def _legacy(path: Path) -> Path:
    """La misma ruta, pero con la carpeta de la app con el nombre antiguo."""
    return path.parent.parent / LEGACY_SLUG / path.name


def migrate() -> list[Path]:
    """Copia la configuración y los recientes antiguos. Devuelve lo copiado."""
    copied = []
    for new in (default_config_path(), default_recent_path()):
        old = _legacy(new)
        if new.exists() or not old.is_file():
            continue
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, new)
            copied.append(new)
        except OSError as exc:
            print(f"gleemd: no se pudo migrar {old}: {exc}")
    return copied
