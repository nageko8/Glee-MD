"""Posición de lectura y del cursor de cada archivo («seguir donde lo dejé»).

Al reabrir un archivo, la vista vuelve al mismo scroll y el editor deja el
cursor donde estaba, también entre sesiones.

Se guarda en ``$XDG_STATE_HOME/gleemd/positions.json`` (normalmente
``~/.local/state/gleemd/positions.json``), junto a ``recent.json``::

    {
      "/home/ana/notas/diario.md": {"scroll": 1234.0, "cursor": 5678, "t": 1764400000.0},
      ...
    }

* ``scroll``: posición vertical de la vista de lectura, en píxeles.
* ``cursor``: posición del cursor del editor, en caracteres desde el principio.
* ``t``: cuándo se guardó por última vez (segundos desde 1970). Sirve para
  quedarse solo con los :data:`MAX_ITEMS` archivos más recientes.

Si el archivo falta o está corrupto, se empieza sin posiciones y sin dar
error. Las entradas con datos raros se ignoran.

Este módulo no depende de GTK.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from .recent import default_recent_path

#: Número máximo de archivos de los que se recuerda la posición.
MAX_ITEMS = 200


def default_positions_path() -> Path:
    """Ruta de ``positions.json``, en la misma carpeta que ``recent.json``."""
    return default_recent_path().with_name("positions.json")


@dataclass
class Position:
    """Dónde se quedó el usuario en un archivo."""

    scroll: float = 0.0
    cursor: int = 0
    t: float = 0.0


class PositionStore:
    """Posiciones por archivo (ruta absoluta), con persistencia en disco."""

    def __init__(self, path: Path | None = None, max_items: int = MAX_ITEMS):
        self.path = Path(path or default_positions_path())
        self.max_items = max_items
        self.items: dict[str, Position] = {}
        self.load()

    def load(self) -> None:
        """Carga las posiciones desde disco (ninguna si no existe o está mal)."""
        self.items = {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for key, value in data.items():
            if not isinstance(key, str) or not isinstance(value, dict):
                continue
            scroll, cursor, stamp = value.get("scroll", 0.0), value.get("cursor", 0), value.get("t", 0.0)
            # bool es subclase de int: se descarta a propósito.
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (scroll, cursor, stamp)):
                continue
            self.items[key] = Position(max(0.0, float(scroll)), max(0, int(cursor)), float(stamp))

    def save(self) -> None:
        """Guarda las posiciones (escritura atómica), recortando las más antiguas."""
        self._trim()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {k: {"scroll": p.scroll, "cursor": p.cursor, "t": p.t} for k, p in self.items.items()}
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, path: str) -> Position | None:
        """Posición guardada de ``path``, o ``None`` si no hay ninguna."""
        return self.items.get(os.path.abspath(path))

    def set(self, path: str, scroll: float | None = None, cursor: int | None = None,
            save: bool = True) -> None:
        """Recuerda la posición de ``path``. Lo que sea ``None`` se deja como estaba.

        Con ``save=False`` solo se cambia en memoria (útil si se va a guardar
        enseguida otra vez).
        """
        key = os.path.abspath(path)
        current = self.items.get(key) or Position()
        if scroll is not None:
            current.scroll = max(0.0, float(scroll))
        if cursor is not None:
            current.cursor = max(0, int(cursor))
        current.t = time.time()
        self.items[key] = current
        if save:
            self.save()

    def forget(self, path: str) -> None:
        """Olvida la posición de ``path``."""
        if self.items.pop(os.path.abspath(path), None) is not None:
            self.save()

    def _trim(self) -> None:
        """Deja solo las :attr:`max_items` posiciones guardadas más recientemente."""
        if len(self.items) <= self.max_items:
            return
        newest = sorted(self.items.items(), key=lambda kv: kv[1].t, reverse=True)
        self.items = dict(newest[: self.max_items])
