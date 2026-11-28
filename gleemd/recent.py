"""Lista de archivos recientes propia de Glee MD.

Se guarda en ``$XDG_STATE_HOME/gleemd/recent.json``, normalmente
``~/.local/state/gleemd/recent.json``: una lista JSON de rutas absolutas,
de la más reciente a la más antigua.

Por qué una lista propia y no solo ``Gtk.RecentManager``: el gestor del
sistema mezcla archivos de todas las aplicaciones y puede vaciarse desde
fuera. Aun así, la ventana también registra cada archivo abierto en
``Gtk.RecentManager`` para que aparezca en "Recientes" del gestor de
archivos y de los diálogos de GTK.

Este módulo no depende de GTK.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import APP_SLUG

#: Número máximo de entradas que se recuerdan.
MAX_ITEMS = 20


def default_recent_path() -> Path:
    """Ruta de ``recent.json``, respetando ``XDG_STATE_HOME``."""
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(Path.home(), ".local", "state")
    return Path(base) / APP_SLUG / "recent.json"


def default_folders_path() -> Path:
    """Ruta de ``folders.json`` (carpetas importadas en el panel lateral).

    Mismo formato que ``recent.json``: la carpeta abierta más recientemente
    va la primera.
    """
    return default_recent_path().with_name("folders.json")


class RecentFiles:
    """Lista ordenada de rutas recientes, con persistencia en disco.

    Cada método que modifica la lista la guarda inmediatamente, así varias
    ventanas abiertas a la vez ven siempre lo mismo.
    """

    def __init__(self, path: Path | None = None, max_items: int = MAX_ITEMS):
        self.path = Path(path or default_recent_path())
        self.max_items = max_items
        self.items: list[str] = []
        self.load()

    def load(self) -> None:
        """Carga la lista desde disco (vacía si no existe o está mal)."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = []
        if not isinstance(data, list):
            data = []
        self.items = [p for p in data if isinstance(p, str)][: self.max_items]

    def save(self) -> None:
        """Guarda la lista (escritura atómica)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.items, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(self, path: str) -> None:
        """Pone ``path`` el primero de la lista (quitando duplicados) y recorta."""
        path = os.path.abspath(path)
        self.items = [path] + [p for p in self.items if p != path]
        del self.items[self.max_items :]
        self.save()

    def remove(self, path: str) -> None:
        """Quita ``path`` de la lista si está."""
        self.items = [p for p in self.items if p != path]
        self.save()

    def clear(self) -> None:
        """Vacía la lista."""
        self.items = []
        self.save()

    @staticmethod
    def exists(path: str) -> bool:
        """``True`` si el archivo sigue existiendo en disco."""
        return os.path.isfile(path)
