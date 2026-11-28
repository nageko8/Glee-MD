"""Paletas del usuario («Mis paletas»): un archivo JSON por paleta.

Ubicación: ``$XDG_CONFIG_HOME/gleemd/palettes/``, normalmente
``~/.config/gleemd/palettes/``. Cada paleta es un archivo ``<nombre>.json``
que se puede copiar, compartir, editar a mano o borrar con la app cerrada::

    {
      "format": "gleemd-palette",
      "version": 1,
      "name": "Mi paleta",
      "light": {"bg": "#fdf8ff", "surface": "#efe4f7", "text": "#2a2230", ...},
      "dark":  {"bg": "#1d1a22", "surface": "#26222c", "text": "#e9e2ee", ...}
    }

Colores de cada variante: ``bg``, ``surface``, ``text``, ``muted``,
``accent``, ``heading``, ``link``, ``code_bg`` y ``border``, en ``#rrggbb``
(ver :data:`gleemd.themes.COLOR_ROLES`). Si un archivo trae solo ``light`` o
solo ``dark``, esa variante se usa para los dos modos.

El id de cada paleta es ``custom:<nombre del archivo sin .json>``, así que
renombrar la paleta en la app no cambia su archivo.

Este módulo no depende de GTK.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path

from . import themes
from .settings import config_dir

#: Valor de la clave ``format`` de los archivos de paleta.
FORMAT = "gleemd-palette"
FORMAT_VERSION = 1


def default_palettes_dir() -> Path:
    """Carpeta de las paletas, respetando ``XDG_CONFIG_HOME``."""
    return config_dir() / "palettes"


def slugify(name: str) -> str:
    """Nombre de archivo seguro a partir del nombre de la paleta.

    ``"Melocotón Ácido"`` → ``"melocoton-acido"``.
    """
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug[:60] or "paleta"


def palette_file_data(theme: themes.Theme) -> dict:
    """Contenido JSON del archivo de una paleta del usuario."""
    custom = themes.to_custom(theme)
    return {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "name": custom.name,
        "light": themes.palette_to_dict(custom.custom_light),
        "dark": themes.palette_to_dict(custom.custom_dark),
    }


def read_palette_file(path: str | Path) -> themes.Theme:
    """Lee un archivo de paleta. Lanza ``ValueError`` si no es válido.

    El nombre por defecto (si el JSON no trae ``name``) es el del archivo.
    """
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"No se pudo leer {path.name}: {exc.strerror or exc}") from exc
    except ValueError as exc:
        raise ValueError(f"{path.name} no es un JSON válido") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} no es una paleta de Glee MD")
    data = dict(data, family=themes.FAMILY_CUSTOM, id=themes.CUSTOM_PREFIX + path.stem)
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        data["name"] = path.stem
    theme = themes.theme_from_dict(data)
    if theme is None:
        raise ValueError(
            f"{path.name} no es una paleta de Glee MD: necesita «light» y/o «dark» con los "
            "colores " + ", ".join(themes.COLOR_ROLES) + " en formato #rrggbb"
        )
    return theme


def write_palette_file(theme: themes.Theme, path: str | Path) -> None:
    """Escribe la paleta en ``path`` (escritura atómica)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(palette_file_data(theme), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class PaletteStore:
    """Las paletas de la carpeta del usuario: listar, guardar, borrar, importar, exportar."""

    def __init__(self, directory: str | Path | None = None):
        self.directory = Path(directory or default_palettes_dir())

    def path_for(self, theme: themes.Theme) -> Path | None:
        """Archivo de una paleta ya guardada, o ``None`` si no es de esta carpeta."""
        if not theme.id.startswith(themes.CUSTOM_PREFIX) or theme.id == themes.CUSTOM_PREFIX:
            return None
        return self.directory / (theme.id[len(themes.CUSTOM_PREFIX) :] + ".json")

    def load_all(self) -> list[themes.Theme]:
        """Paletas guardadas, ordenadas por nombre. Los archivos inválidos se saltan."""
        result = []
        try:
            files = sorted(self.directory.glob("*.json"))
        except OSError:
            return []
        for path in files:
            try:
                result.append(read_palette_file(path))
            except ValueError as exc:
                print(f"gleemd: se ignora la paleta {path}: {exc}")
        return sorted(result, key=lambda t: t.name.lower())

    def save(self, theme: themes.Theme) -> themes.Theme:
        """Guarda ``theme`` y devuelve la paleta guardada (con su id definitivo).

        Si ya era una paleta de esta carpeta, se sobrescribe su archivo; si
        no (un tema de los packs, una aleatoria...), se crea uno nuevo con un
        nombre que no pise ninguno existente.
        """
        path = self.path_for(theme)
        if path is None or not path.exists():
            path = self._unique_path(theme.name)
        write_palette_file(theme, path)
        return read_palette_file(path)

    def delete(self, theme: themes.Theme) -> None:
        """Borra el archivo de la paleta (si existe)."""
        path = self.path_for(theme)
        if path is not None:
            try:
                path.unlink()
            except FileNotFoundError:
                pass

    def import_file(self, source: str | Path) -> themes.Theme:
        """Copia un archivo de paleta a la carpeta. Lanza ``ValueError`` si no vale."""
        theme = read_palette_file(source)
        path = self._unique_path(theme.name)
        write_palette_file(theme, path)
        return read_palette_file(path)

    def export(self, theme: themes.Theme, destination: str | Path) -> None:
        """Guarda una copia de la paleta (de cualquier tema) en ``destination``."""
        write_palette_file(theme, destination)

    def _unique_path(self, name: str) -> Path:
        base = slugify(name)
        path = self.directory / f"{base}.json"
        n = 2
        while path.exists():
            path = self.directory / f"{base}-{n}.json"
            n += 1
        return path
