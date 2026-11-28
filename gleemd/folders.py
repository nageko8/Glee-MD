"""Árbol de archivos Markdown de una carpeta, para el panel lateral.

:func:`scan_markdown_tree` recorre una carpeta y devuelve un árbol de
:class:`Node` con solo los archivos Markdown y las subcarpetas que los
contienen (las carpetas vacías de Markdown se podan). Ignora carpetas ocultas
(``.git``, ``.cache``...) y las de dependencias (``node_modules``...).

La lista de carpetas importadas se guarda con :class:`gleemd.recent.RecentFiles`
en ``folders.json`` (ver :func:`gleemd.recent.default_folders_path`).

Este módulo no depende de GTK.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

#: Extensiones que se consideran Markdown (árbol del panel y enlaces locales).
MARKDOWN_EXTENSIONS = (".md", ".markdown", ".mdown", ".mkd")

#: Carpetas que nunca se muestran, además de las ocultas (que empiezan por ".").
IGNORED_DIRS = {"node_modules", "__pycache__", "venv", "site-packages"}

#: Límites de seguridad para no colgar la app con carpetas enormes.
MAX_FILES = 5000
MAX_DEPTH = 12


@dataclass
class Node:
    """Elemento del árbol: una carpeta (con hijos) o un archivo."""

    name: str
    path: str
    is_dir: bool
    children: list["Node"] = field(default_factory=list)


def is_markdown(name: str) -> bool:
    """``True`` si el nombre tiene una extensión Markdown."""
    return name.lower().endswith(MARKDOWN_EXTENSIONS)


def scan_markdown_tree(root: str, max_files: int = MAX_FILES, max_depth: int = MAX_DEPTH) -> Node:
    """Recorre ``root`` y devuelve su árbol de Markdown.

    Dentro de cada carpeta van primero las subcarpetas y luego los archivos,
    en orden alfabético sin distinguir mayúsculas. Los errores de permisos y
    los enlaces rotos se ignoran. Nunca lanza excepciones por el contenido.
    """
    root = os.path.abspath(root)
    budget = [max_files]  # Lista para poder modificarlo desde la recursión.
    node = Node(os.path.basename(root) or root, root, True)
    node.children = _scan(root, 0, max_depth, budget)
    return node


def _scan(directory: str, depth: int, max_depth: int, budget: list[int]) -> list[Node]:
    try:
        with os.scandir(directory) as it:
            entries = list(it)
    except OSError:
        return []

    dirs: list[Node] = []
    files: list[Node] = []
    for entry in sorted(entries, key=lambda e: e.name.lower()):
        if entry.name.startswith("."):
            continue
        try:
            is_dir = entry.is_dir()
            is_file = not is_dir and entry.is_file()
        except OSError:
            continue
        if is_dir:
            if entry.name in IGNORED_DIRS or depth >= max_depth or budget[0] <= 0:
                continue
            children = _scan(entry.path, depth + 1, max_depth, budget)
            if children:  # Podar carpetas sin Markdown.
                dirs.append(Node(entry.name, entry.path, True, children))
        elif is_file and is_markdown(entry.name) and budget[0] > 0:
            budget[0] -= 1
            files.append(Node(entry.name, entry.path, False))
    return dirs + files
