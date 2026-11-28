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


def test_hsl_basic_colors():
    assert themes.hsl(0, 100, 50) == "#ff0000"
    assert themes.hsl(120, 100, 50) == "#00ff00"
    assert themes.hsl(0, 0, 100) == "#ffffff"
    assert themes.hsl(360 + 240, 100, 50) == "#0000ff"  # el tono se normaliza


@pytest.mark.parametrize("theme", themes.THEMES, ids=lambda t: t.id)
def test_light_palettes_are_pastel_and_readable(theme):
    p = theme.palette(dark=False)
    assert not p.dark
    assert lightness(p.bg) > 0.9  # fondo pastel muy claro
    assert lightness(p.surface) > 0.85
    assert lightness(p.text) < 0.3  # texto oscuro → buen contraste


@pytest.mark.parametrize("theme", themes.THEMES, ids=lambda t: t.id)
def test_dark_palettes_have_light_text(theme):
    p = theme.palette(dark=True)
    assert p.dark
    assert lightness(p.bg) < 0.2
    assert lightness(p.text) > 0.8
    assert lightness(p.heading) > 0.7  # acentos pastel claros sobre fondo oscuro


def test_theme_ids_are_unique():
    ids = [t.id for t in themes.THEMES]
    assert len(ids) == len(set(ids))
    assert themes.RANDOM_THEME_ID not in ids


def test_random_theme_is_deterministic_per_seed():
    assert themes.random_hue(42) == themes.random_hue(42)
    assert themes.get_palette("aleatorio", False, 42) == themes.get_palette("aleatorio", False, 42)
    hues = {round(themes.random_hue(seed)) for seed in range(1, 50)}
    assert len(hues) > 20  # semillas distintas → tonos variados


@pytest.mark.parametrize("seed", range(1, 30))
def test_random_theme_stays_pastel(seed):
    p = themes.get_palette(themes.RANDOM_THEME_ID, False, seed)
    assert lightness(p.bg) > 0.9
    assert 0 <= themes.random_hue(seed) < 360


def test_unknown_theme_falls_back_to_default():
    assert themes.get_theme("no-existe").id == themes.DEFAULT_THEME_ID


def test_css_contains_palette_colors():
    p = themes.get_palette("menta", True)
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
    palette = themes.get_palette("rosa", False)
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
    s = Settings(theme="cielo", sidebar_visible=False, sidebar_width=300, random_seed=7)
    s.save(path)
    loaded = Settings.load(path)
    assert loaded == s


def test_settings_tolerates_bad_files(tmp_path):
    path = tmp_path / "config.json"
    assert Settings.load(path).theme == themes.DEFAULT_THEME_ID  # no existe

    path.write_text("{ esto no es json")
    assert Settings.load(path).sidebar_visible is True

    path.write_text(json.dumps({"sidebar_visible": "sí", "sidebar_width": True, "theme": "menta", "dark": True}))
    s = Settings.load(path)
    assert s.sidebar_visible is True  # tipo incorrecto → valor por defecto
    assert not hasattr(s, "dark")  # claves antiguas o desconocidas se ignoran
    assert s.sidebar_width == 240  # bool no cuenta como int
    assert s.theme == "menta"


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
    old_config.write_text('{"theme": "menta"}')

    assert legacy.migrate() == [tmp_path / "config" / "gleemd" / "config.json"]
    assert Settings.load().theme == "menta"

    # Nunca sobrescribe lo que ya existe en la ruta nueva.
    old_config.write_text('{"theme": "rosa"}')
    assert legacy.migrate() == []
    assert Settings.load().theme == "menta"


def test_recent_tolerates_bad_file(tmp_path):
    store = tmp_path / "recent.json"
    store.write_text('{"no": "es una lista"}')
    assert RecentFiles(store).items == []
