"""Pruebas de la lógica sin interfaz: temas, paletas, renderizado, configuración, recientes, posiciones, carpetas y codificación de archivos.

Ejecutar desde la raíz del repo:  python3 -m pytest tests/
"""

import colorsys
import json

import pytest

from gleemd import renderer, textfile, themes
from gleemd.positions import PositionStore
from gleemd.recent import RecentFiles
from gleemd.settings import Settings


def lightness(hex_color: str) -> float:
    """Luminosidad HSL (0-1) de un color ``#rrggbb``."""
    r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)[1]


# --------------------------------------------------------------------- temas

ALL_FIXED = themes.NORMAL_THEMES + themes.PASTEL_THEMES
RANDOM_MAKERS = [themes.random_normal, themes.random_palette]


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
    ids = [t.id for t in ALL_FIXED] + [themes.RANDOM_NORMAL_ID, themes.RANDOM_PALETTE_ID]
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


def test_mermaid_blocks_are_not_highlighted():
    html = renderer.markdown_to_html(
        "```mermaid\ngraph TD\n  A-->B & <x>\n```\n\n~~~ mermaid\npie\n~~~\n\n```python\nx = 1\n```\n"
    )
    assert '<pre class="mermaid">graph TD\n  A--&gt;B &amp; &lt;x&gt;\n</pre>' in html
    assert '<pre class="mermaid">pie\n</pre>' in html
    assert html.count('class="codehilite"') == 1  # solo el de Python


def test_mermaid_example_inside_another_code_block_stays_code():
    # Un ```mermaid de ejemplo dentro de un bloque de 4 comillas es código, no diagrama.
    html = renderer.markdown_to_html(
        "````markdown\nEjemplo:\n```mermaid\ngraph TD; A-->B\n```\n````\n\n```mermaid\npie\n```\n"
    )
    assert html.count('<pre class="mermaid">') == 1
    assert '<pre class="mermaid">pie\n</pre>' in html
    assert "```mermaid" in html.replace('<span class="sb">', "").replace("</span>", "")


def test_mermaid_after_other_code_blocks():
    html = renderer.markdown_to_html("```python\n```\n\nTexto\n\n~~~mermaid\nA-->B\n~~~\n\n```\nsin cerrar\n")
    assert '<pre class="mermaid">A--&gt;B\n</pre>' in html
    assert "sin cerrar" in html


def test_render_document_loads_mermaid_with_theme_colors():
    palette = themes.find_theme("rosa").palette(True)
    doc = renderer.render("hola", palette)
    assert renderer.MERMAID_JS.is_file()
    assert renderer.MERMAID_JS.as_uri() in doc
    config = renderer.mermaid_config(palette)
    assert config["securityLevel"] == "strict"
    assert config["themeVariables"]["primaryColor"] == palette.accent
    assert config["themeVariables"]["darkMode"] is True


def test_render_is_stateless_between_calls():
    # Las notas al pie no deben acumularse entre documentos.
    first = renderer.markdown_to_html("a[^1]\n\n[^1]: uno")
    second = renderer.markdown_to_html("b")
    assert "footnote" in first
    assert "footnote" not in second


def test_convert_returns_headings_matching_html_ids():
    body, headings = renderer.convert(
        "# Uno\n\nTexto.\n\n### Tres & *más* `código`\n\n## Uno\n\n```\n# no es título\n```\n"
    )
    assert [h.level for h in headings] == [1, 3, 2]
    assert headings[0].title == "Uno"
    assert headings[1].title == "Tres & más código"
    # Los títulos repetidos tienen ids distintos, los mismos que el HTML.
    assert headings[0].id != headings[2].id
    for heading in headings:
        assert f'id="{heading.id}"' in body


def test_convert_without_headings():
    body, headings = renderer.convert("Solo un párrafo.")
    assert headings == []
    assert body == renderer.markdown_to_html("Solo un párrafo.")


def test_render_document_reports_current_heading():
    palette = themes.find_theme("rosa").palette(False)
    doc = renderer.render("# Hola", palette)
    assert "handlers.heading" in doc


def test_render_is_stateless_for_abbreviations():
    # Con un Markdown reutilizado, las abreviaturas pasarían al documento siguiente.
    renderer.markdown_to_html("*[HTML]: Hyper Text\n\nHTML aquí")
    assert "<abbr" not in renderer.markdown_to_html("HTML allí")


def test_render_document_has_csp_with_nonce():
    import re

    palette = themes.find_theme("rosa").palette(False)
    doc = renderer.render("<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>", palette)
    match = re.search(r"script-src 'nonce-([^']+)'", doc)
    assert match, "falta la Content-Security-Policy"
    nonce = match.group(1)
    assert "connect-src 'none'" in doc
    # Solo el script de la app lleva el nonce; el del Markdown no.
    assert doc.count(f'<script nonce="{nonce}">') == 1
    assert "<script>alert(1)</script>" in doc
    # Cada documento tiene un nonce distinto.
    assert nonce not in renderer.render("hola", palette)


def test_render_document_wraps_body_for_live_updates():
    palette = themes.find_theme("rosa").palette(False)
    doc = renderer.render("hola", palette)
    assert f'<main id="{renderer.BODY_ID}">' in doc
    assert "window.gleeSetBody" in doc


def test_css_is_cached():
    palette = themes.find_theme("rosa").palette(True)
    assert themes.preview_css(palette) is themes.preview_css(palette)
    assert renderer.pygments_css(True) is renderer.pygments_css(True)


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
    assert not hasattr(s, "dark") and s.theme == {}  # claves antiguas (theme era texto): se ignoran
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


def test_recent_tolerates_bad_file(tmp_path):
    store = tmp_path / "recent.json"
    store.write_text('{"no": "es una lista"}')
    assert RecentFiles(store).items == []


def test_recent_keeps_changes_in_memory_if_disk_fails(tmp_path):
    # La app (save_quietly) sigue con la lista en memoria si no se puede guardar.
    blocker = tmp_path / "no-es-carpeta"
    blocker.write_text("")
    recent = RecentFiles(blocker / "recent.json")
    with pytest.raises(OSError):
        recent.add(str(tmp_path / "a.md"))
    assert recent.items == [str(tmp_path / "a.md")]
    positions = PositionStore(blocker / "positions.json")
    with pytest.raises(OSError):
        positions.set(str(tmp_path / "a.md"), scroll=10.0, cursor=3)
    assert positions.get(str(tmp_path / "a.md")).cursor == 3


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


# ------------------------------------------------------- paletas del usuario


def test_no_random_pastel_theme():
    assert not hasattr(themes, "random_pastel")
    assert all(t.family == themes.FAMILY_PASTEL for t in themes.PASTEL_THEMES)


@pytest.mark.parametrize(
    "theme",
    [themes.find_theme("menta"), themes.random_normal(7), themes.random_palette(9)],
    ids=["pack", "color-aleatorio", "paleta-aleatoria"],
)
def test_theme_dict_roundtrip(theme):
    data = json.loads(json.dumps(themes.theme_to_dict(theme)))
    restored = themes.theme_from_dict(data)
    assert restored is not None
    for dark in (False, True):
        assert restored.palette(dark) == theme.palette(dark)


def test_custom_theme_roundtrip_and_edit():
    random_theme = themes.random_palette(3)
    custom = themes.to_custom(random_theme, "Mi paleta")
    assert custom.is_custom and custom.name == "Mi paleta"
    assert custom.palette(False) == random_theme.palette(False)  # mismos colores
    assert custom.palette(True).dark and not custom.palette(False).dark

    edited = themes.with_color(custom, True, "bg", "#123ABC")
    assert edited.palette(True).bg == "#123abc"
    assert edited.palette(False) == custom.palette(False)  # la otra variante no cambia

    restored = themes.theme_from_dict(json.loads(json.dumps(themes.theme_to_dict(edited))))
    assert restored == edited


def test_theme_from_dict_rejects_bad_data():
    assert themes.theme_from_dict(None) is None
    assert themes.theme_from_dict({}) is None
    assert themes.theme_from_dict({"name": "x", "family": "otra"}) is None
    colors = themes.palette_to_dict(themes.find_theme("azul").palette(False))
    assert themes.theme_from_dict({"name": "x", "light": dict(colors, bg="rojo")}) is None
    only_light = themes.theme_from_dict({"name": "x", "light": colors})
    assert only_light.palette(True).bg == colors["bg"] and only_light.palette(True).dark


def test_palette_store(tmp_path):
    from gleemd.palettes import PaletteStore, read_palette_file, slugify

    assert slugify("Melocotón Ácido!") == "melocoton-acido"
    assert slugify("???") == "paleta"

    store = PaletteStore(tmp_path / "palettes")
    assert store.load_all() == []

    first = store.save(themes.to_custom(themes.random_palette(1), "Mi paleta"))
    second = store.save(themes.to_custom(themes.random_palette(2), "Mi paleta"))  # mismo nombre
    assert first.id == "custom:mi-paleta" and second.id == "custom:mi-paleta-2"
    assert {t.id: t.palette(False) for t in store.load_all()} == {
        first.id: first.palette(False),
        second.id: second.palette(False),
    }

    # Guardar una paleta ya guardada la sobrescribe (aunque cambie el nombre).
    renamed = store.save(themes.with_color(themes.to_custom(first, "Otra"), False, "text", "#000000"))
    assert renamed.id == first.id and renamed.name == "Otra"
    assert len(store.load_all()) == 2

    exported = tmp_path / "fuera.json"
    store.export(renamed, exported)
    assert json.loads(exported.read_text())["format"] == "gleemd-palette"
    imported = store.import_file(exported)
    assert imported.id == "custom:otra" and read_palette_file(exported).palette(True) == renamed.palette(True)

    store.delete(second)
    assert {t.id for t in store.load_all()} == {"custom:mi-paleta", "custom:otra"}


def test_palette_store_tolerates_bad_files(tmp_path):
    from gleemd.palettes import PaletteStore

    folder = tmp_path / "palettes"
    folder.mkdir()
    (folder / "rota.json").write_text("{ no es json")
    (folder / "lista.json").write_text("[1, 2]")
    colors = themes.palette_to_dict(themes.find_theme("menta").palette(True))
    (folder / "solo-oscura.json").write_text(json.dumps({"dark": colors}))  # sin nombre ni "light"
    store = PaletteStore(folder)
    loaded = store.load_all()
    assert [t.name for t in loaded] == ["solo-oscura"]

    with pytest.raises(ValueError):
        store.import_file(folder / "rota.json")


def test_settings_remembers_theme(tmp_path):
    path = tmp_path / "config.json"
    custom = themes.to_custom(themes.random_palette(5), "Guardada")
    Settings(theme=themes.theme_to_dict(custom)).save(path)
    restored = themes.theme_from_dict(Settings.load(path).theme)
    assert restored.palette(False) == custom.palette(False)


# ----------------------------------------------------------------- posiciones


def test_positions_roundtrip(tmp_path):
    path = tmp_path / "positions.json"
    store = PositionStore(path)
    assert store.get("/tmp/a.md") is None
    store.set("/tmp/a.md", scroll=420.5, cursor=33)
    store.set("/tmp/a.md", cursor=40)  # El scroll se conserva.
    again = PositionStore(path).get("/tmp/a.md")
    assert again is not None
    assert (again.scroll, again.cursor) == (420.5, 40)
    store.forget("/tmp/a.md")
    assert PositionStore(path).get("/tmp/a.md") is None


def test_positions_keeps_most_recent(tmp_path, monkeypatch):
    import gleemd.positions as positions

    clock = iter(range(1000))
    monkeypatch.setattr(positions.time, "time", lambda: float(next(clock)))
    store = PositionStore(tmp_path / "p.json", max_items=3)
    for name in "abcde":
        store.set(f"/tmp/{name}.md", scroll=1.0)
    kept = sorted(PositionStore(tmp_path / "p.json").items)
    assert kept == ["/tmp/c.md", "/tmp/d.md", "/tmp/e.md"]


def test_positions_tolerates_bad_files(tmp_path):
    path = tmp_path / "positions.json"
    path.write_text("{roto", encoding="utf-8")
    assert PositionStore(path).items == {}
    path.write_text(json.dumps([1, 2]), encoding="utf-8")
    assert PositionStore(path).items == {}
    path.write_text(json.dumps({
        "/ok.md": {"scroll": 10, "cursor": 2, "t": 1},
        "/raro.md": {"scroll": "mucho"},
        "/bool.md": {"scroll": True},
        "/no-dict.md": 5,
    }), encoding="utf-8")
    store = PositionStore(path)
    assert list(store.items) == ["/ok.md"]
    assert store.get("/ok.md").scroll == 10.0


def test_first_run_theme_is_a_pastel_from_the_pack():
    for seed in range(1, 30):
        assert themes.pick_pastel(seed) in themes.PASTEL_THEMES
    assert themes.pick_pastel(3) == themes.pick_pastel(3)
    assert len({themes.pick_pastel(seed).id for seed in range(1, 60)}) > 1


# ------------------------------------------------------------- codificación


@pytest.mark.parametrize(
    "data, encoding, text",
    [
        ("café ñ €\n".encode("utf-8"), "utf-8", "café ñ €\n"),
        (b"\xef\xbb\xbf# T\xc3\xadtulo\n", "utf-8-sig", "# Título\n"),
        ("café ñ “€”\n".encode("cp1252"), "cp1252", "café ñ “€”\n"),
        (b"caf\xe9 \x81\n", "latin-1", "café \x81\n"),  # 0x81 no existe en cp1252
    ],
)
def test_decode_detects_encoding(data, encoding, text):
    assert textfile.decode(data) == (text, encoding)


def test_decode_and_encode_round_trip_without_losses():
    for original in (
        "Ñandú, pingüino y acción\n".encode("latin-1"),
        "Comillas “así” y 3 €\n".encode("cp1252"),
        b"\xef\xbb\xbfcon BOM \xc3\xb1\n",
        bytes(range(256)).replace(b"\r", b""),
    ):
        text, encoding = textfile.decode(original)
        assert "\ufffd" not in text
        assert textfile.encode(text, encoding) == original


def test_decode_normalizes_newlines():
    assert textfile.decode(b"a\r\nb\rc\n") == ("a\nb\nc\n", "utf-8")


def test_encode_refuses_characters_the_encoding_cannot_hold():
    with pytest.raises(textfile.UnencodableError) as info:
        textfile.encode("hola 🙂 adiós", "latin-1")
    assert info.value.char == "🙂"
    assert info.value.encoding == "latin-1"
    assert textfile.encode("hola 🙂", "utf-8") == "hola 🙂".encode("utf-8")


def test_read_file(tmp_path):
    path = tmp_path / "viejo.md"
    path.write_bytes("# Canción\r\n".encode("cp1252"))
    assert textfile.read_file(str(path)) == ("# Canción\n", "cp1252")
    assert textfile.display_name("cp1252") == "Windows-1252"
    assert textfile.is_utf8("utf-8-sig") and not textfile.is_utf8("cp1252")
