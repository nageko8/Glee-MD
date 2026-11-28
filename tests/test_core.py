"""Pruebas de la lógica sin interfaz: temas, renderizado, configuración y recientes.

Ejecutar desde la raíz del repo:  python3 -m pytest tests/
"""

import colorsys
import json

import pytest

from gleemd import renderer, themes
from gleemd.recent import RecentFiles
from gleemd.settings import Settings


def lightness(hex_color: str) -> float:
    """Luminosidad HSL (0-1) de un color ``#rrggbb``."""
    r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)[1]


# --------------------------------------------------------------------- temas

ALL_FIXED = themes.NORMAL_THEMES + themes.PASTEL_THEMES
RANDOM_MAKERS = [themes.random_normal, themes.random_pastel, themes.random_palette]


def assert_readable(p: themes.Palette) -> None:
    """Texto, títulos, enlaces y texto secundario legibles sobre bg y surface."""
    for background in (p.bg, p.surface):
        assert themes.contrast(p.text, background) >= themes.MIN_CONTRAST_TEXT
        for color in (p.heading, p.link, p.muted):
            assert themes.contrast(color, background) >= themes.MIN_CONTRAST_OTHER


def test_hsl_basic_colors():
    assert themes.hsl(0, 100, 50) == "#ff0000"
    assert themes.hsl(120, 100, 50) == "#00ff00"
    assert themes.hsl(0, 0, 100) == "#ffffff"
    assert themes.hsl(360 + 240, 100, 50) == "#0000ff"  # el tono se normaliza
    assert themes.hsl(0, 150, -5) == "#000000"  # valores fuera de rango se recortan


def test_contrast_reference_values():
    assert themes.contrast("#000000", "#ffffff") == pytest.approx(21, abs=0.01)
    assert themes.contrast("#777777", "#777777") == pytest.approx(1)


@pytest.mark.parametrize("dark", [False, True], ids=["claro", "oscuro"])
@pytest.mark.parametrize("theme", ALL_FIXED, ids=lambda t: t.id)
def test_fixed_themes_are_readable(theme, dark):
    p = theme.palette(dark)
    assert p.dark is dark
    assert_readable(p)
    if dark:
        assert lightness(p.bg) < 0.2
    else:
        assert lightness(p.bg) > 0.9


@pytest.mark.parametrize("theme", themes.PASTEL_THEMES, ids=lambda t: t.id)
def test_pastel_backgrounds_are_lighter_than_normal(theme):
    pastel = theme.palette(False)
    normal = themes.palette_normal(theme.hue, False)
    assert lightness(pastel.surface) > lightness(normal.surface)


@pytest.mark.parametrize("dark", [False, True], ids=["claro", "oscuro"])
@pytest.mark.parametrize("seed", range(1, 301))
def test_random_themes_are_always_readable(seed, dark):
    for make in RANDOM_MAKERS:
        assert_readable(make(seed).palette(dark))


def test_random_themes_are_deterministic_per_seed():
    for make in RANDOM_MAKERS:
        assert make(42) == make(42)
        assert make(42).palette(True) == make(42).palette(True)
    assert themes.random_normal(1).family == themes.FAMILY_NORMAL
    assert themes.random_pastel(1).family == themes.FAMILY_PASTEL
    assert themes.random_palette(1).family == themes.FAMILY_RANDOM


def test_random_palette_uses_several_hues():
    # En una paleta aleatoria, cada papel tiene su propio tono: los colores
    # de texto, títulos y enlaces no salen todos del mismo.
    def hue(hex_color):
        r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))
        return round(colorsys.rgb_to_hls(r, g, b)[0] * 360)

    distinct = 0
    for seed in range(1, 40):
        p = themes.random_palette(seed).palette(False)
        if len({hue(p.heading), hue(p.link), hue(p.bg)}) == 3:
            distinct += 1
    assert distinct > 30


def test_random_normal_hues_vary():
    hues = {round(themes.random_normal(seed).hue) for seed in range(1, 50)}
    assert len(hues) > 20


def test_theme_ids_are_unique():
    ids = [t.id for t in ALL_FIXED] + [themes.RANDOM_NORMAL_ID, themes.RANDOM_PASTEL_ID, themes.RANDOM_PALETTE_ID]
    assert len(ids) == len(set(ids))
    assert themes.find_theme("menta") is not None
    assert themes.find_theme("no-existe") is None


def test_css_contains_palette_colors():
    p = themes.find_theme("menta").palette(True)
    assert p.bg in themes.preview_css(p)
    assert "color-scheme: dark" in themes.preview_css(p)
    assert ".pastel-sidebar" in themes.gtk_css(p)
    assert p.surface in themes.gtk_css(p)


# ----------------------------------------------------------------- renderer


def test_markdown_basic_features():
    html = renderer.markdown_to_html(
        "# Título\n\nTexto **negrita**.\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n"
        "```python\nprint('hola')\n```\n\nNota[^1].\n\n[^1]: Al pie.\n"
    )
    assert '<h1 id="titulo">Título</h1>' in html
    assert "<strong>negrita</strong>" in html
    assert "<table>" in html
    assert 'class="codehilite"' in html
    assert "footnote" in html


def test_render_document_includes_theme_and_scroll():
    palette = themes.find_theme("rosa").palette(False)
    doc = renderer.render("hola", palette, title="<prueba>", scroll_y=123.5)
    assert doc.startswith("<!DOCTYPE html>")
    assert palette.bg in doc
    assert "&lt;prueba&gt;" in doc  # el título se escapa
    assert "var y = 123.5;" in doc
    assert "<p>hola</p>" in doc


def test_render_is_stateless_between_calls():
    # Las notas al pie no deben acumularse entre documentos.
    first = renderer.markdown_to_html("a[^1]\n\n[^1]: uno")
    second = renderer.markdown_to_html("b")
    assert "footnote" in first
    assert "footnote" not in second


# ------------------------------------------------------------- configuración


def test_settings_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    s = Settings(sidebar_visible=False, sidebar_width=300, window_maximized=True)
    s.save(path)
    loaded = Settings.load(path)
    assert loaded == s


def test_settings_tolerates_bad_files(tmp_path):
    path = tmp_path / "config.json"
    assert Settings.load(path) == Settings()  # no existe

    path.write_text("{ esto no es json")
    assert Settings.load(path).sidebar_visible is True

    path.write_text(json.dumps({"sidebar_visible": "sí", "sidebar_width": True, "theme": "menta", "dark": True}))
    s = Settings.load(path)
    assert s.sidebar_visible is True  # tipo incorrecto → valor por defecto
    assert not hasattr(s, "dark") and not hasattr(s, "theme")  # claves antiguas: se ignoran
    assert s.sidebar_width == 240  # bool no cuenta como int


# ------------------------------------------------------------------ recientes


def test_recent_files(tmp_path):
    store = tmp_path / "state" / "recent.json"
    recent = RecentFiles(store, max_items=3)
    for name in ("a.md", "b.md", "c.md", "d.md"):
        recent.add(str(tmp_path / name))
    assert [p.rsplit("/", 1)[1] for p in recent.items] == ["d.md", "c.md", "b.md"]

    recent.add(str(tmp_path / "b.md"))  # vuelve arriba sin duplicarse
    assert [p.rsplit("/", 1)[1] for p in recent.items] == ["b.md", "d.md", "c.md"]

    recent.remove(str(tmp_path / "d.md"))
    assert RecentFiles(store, max_items=3).items == recent.items  # persistido

    recent.clear()
    assert RecentFiles(store).items == []


def test_legacy_migration(tmp_path, monkeypatch):
    from gleemd import legacy

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    old_config = tmp_path / "config" / "pastelmd" / "config.json"
    old_config.parent.mkdir(parents=True)
    old_config.write_text('{"sidebar_width": 321}')

    assert legacy.migrate() == [tmp_path / "config" / "gleemd" / "config.json"]
    assert Settings.load().sidebar_width == 321

    # Nunca sobrescribe lo que ya existe en la ruta nueva.
    old_config.write_text('{"sidebar_width": 500}')
    assert legacy.migrate() == []
    assert Settings.load().sidebar_width == 321


def test_recent_tolerates_bad_file(tmp_path):
    store = tmp_path / "recent.json"
    store.write_text('{"no": "es una lista"}')
    assert RecentFiles(store).items == []


# ------------------------------------------------------------------ carpetas


def _tree_names(node):
    """Árbol como tuplas (nombre, hijos) para comparar fácilmente."""
    return [(c.name, _tree_names(c)) if c.is_dir else c.name for c in node.children]


def test_scan_markdown_tree(tmp_path):
    from gleemd.folders import scan_markdown_tree

    (tmp_path / "notas" / "vacia").mkdir(parents=True)
    (tmp_path / "notas" / "Zeta.md").write_text("z")
    (tmp_path / "notas" / "alfa.markdown").write_text("a")
    (tmp_path / "notas" / "foto.png").write_text("x")
    (tmp_path / "notas" / "vacia" / "leeme.txt").write_text("x")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "oculto.md").write_text("x")
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "README.md").write_text("x")
    (tmp_path / "README.md").write_text("r")
    (tmp_path / "b.MD").write_text("b")

    root = scan_markdown_tree(str(tmp_path))
    assert root.is_dir and root.path == str(tmp_path)
    # Carpetas primero, luego archivos; sin carpetas vacías, ocultas ni node_modules.
    assert _tree_names(root) == [("notas", ["alfa.markdown", "Zeta.md"]), "b.MD", "README.md"]


def test_scan_markdown_tree_limits(tmp_path):
    from gleemd.folders import scan_markdown_tree

    for i in range(10):
        (tmp_path / f"{i}.md").write_text("x")
    deep = tmp_path / "a" / "b" / "c"
    deep.mkdir(parents=True)
    (deep / "hondo.md").write_text("x")

    assert len(scan_markdown_tree(str(tmp_path), max_files=3).children) == 3
    assert _tree_names(scan_markdown_tree(str(tmp_path)))[0] == ("a", [("b", [("c", ["hondo.md"])])])
    shallow = scan_markdown_tree(str(tmp_path), max_depth=1)
    assert all(not c.is_dir for c in shallow.children)  # "a" queda vacía y se poda
    assert scan_markdown_tree(str(tmp_path / "no-existe")).children == []


def test_folders_list_last_opened_first(tmp_path, monkeypatch):
    from gleemd.recent import default_folders_path

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert default_folders_path() == tmp_path / "gleemd" / "folders.json"
    folders = RecentFiles(default_folders_path(), max_items=10)
    folders.add("/x/uno")
    folders.add("/x/dos")
    folders.add("/x/uno")
    assert RecentFiles(default_folders_path()).items == ["/x/uno", "/x/dos"]


def test_settings_session_fields(tmp_path):
    path = tmp_path / "config.json"
    s = Settings(last_file="/a/b.md", last_read_file="/a/b.md", collapsed_folders=["/a"])
    s.save(path)
    assert Settings.load(path) == s

    path.write_text(json.dumps({"last_file": 3, "collapsed_folders": "no"}))
    loaded = Settings.load(path)
    assert loaded.last_file == "" and loaded.collapsed_folders == []
    assert Settings().collapsed_folders is not Settings().collapsed_folders  # sin lista compartida
