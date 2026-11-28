# Arquitectura de Glee MD

Guía para entender el código y modificarlo. Cada módulo tiene además un
docstring inicial con los detalles.

## Visión general

```
                  ┌───────────────────────────── GleeApp (app.py) ─────────────────────────────┐
                  │ settings (Settings)   recent (RecentFiles)   menu_model (Gio.Menu)          │
                  │ acciones app.*: themes, dark, about, quit     theme (Theme), dark (bool)    │
                  │ CssProvider con themes.gtk_css(paleta)   system_theme (SystemTheme)        │
                  └───────────────┬──────────────────────────────────────────────────────────────┘
                                  │ crea una o varias
                  ┌───────────────▼──────────────── MainWindow (window.py) ─────────────────────┐
                  │ acciones win.*: new, open, save, save-as, close-doc, edit-mode, undo, redo,  │
                  │                 find, sidebar                                                 │
                  │ estado: path, is_welcome                                                      │
                  │                                                                               │
                  │  ☰ + MenuBar (nombre del archivo en el título del WM) │ SearchBar              │
                  │  ┌─ outer_paned ─────────────────────────────────────────────────────┐       │
                  │  │ Sidebar (sidebar.py) │ inner_paned: Editor (editor.py) │ Viewer   │       │
                  │  └───────────────────────────────────────────────────────────────────┘       │
                  └───────────────────────────────────────────────────────────────────────────────┘

   Lógica sin GTK (testeable):  themes.py · renderer.py · settings.py · recent.py
```

**Regla de dependencias:** los módulos sin GTK no importan nada de GTK, y los
widgets (`sidebar`, `editor`, `viewer`) no conocen la ventana ni la app; solo
emiten **señales**. La ventana conecta las señales con la lógica, y la app
coordina lo que es común a todas las ventanas.

## Flujos principales

### Abrir un archivo

```
Archivo → Abrir… / clic en reciente / enlace a .md / "gleemd x.md"
  └─▶ MainWindow.request_open(path)      (pregunta si hay cambios: confirm_discard)
        └─▶ MainWindow.open_file(path)
              ├─ editor.set_text(texto)   (sin historial de deshacer, "no modificado")
              ├─ set_edit_mode(False)     (siempre abre en lectura)
              ├─ render(keep_scroll=False)
              └─ _remember_recent(path) ─▶ app.recent.add ─▶ app.notify_recent_changed
                                                             └─▶ cada ventana: refresh_sidebar()
```

Desde la línea de comandos o "Abrir con", GTK llama a `GleeApp.do_open`,
que usa una ventana vacía o crea otra.

### Escribir en modo edición

```
tecla ─▶ GtkSource.Buffer "changed" ─▶ Editor._on_changed (reinicia temporizador 300 ms)
                                        └─(300 ms sin teclear)─▶ señal "content-changed"
                                              └─▶ MainWindow._on_content_changed ─▶ render()
Buffer "modified-changed" ─▶ señal "modified-changed" ─▶ _update_title() ("•" en el título)
```

`render()` genera el HTML con `renderer.render(texto, paleta, título, scroll_y)`
y lo carga en el `Viewer`. El HTML lleva incrustada la posición de scroll
anterior y un script que restaura esa posición e informa de cada cambio de
scroll a Python (canal `scroll` del `UserContentManager`). Así la vista previa
no salta al principio con cada tecla.

### Cambiar tema o modo oscuro

```
Ver → Temas… ─▶ app.themes ─▶ ThemesDialog (themes_dialog.py)
                                 ├─ clic en tarjeta ─▶ solo cambia la vista previa del diálogo
                                 ├─ Aleatorizar    ─▶ themes.random_palette() en la tarjeta "Aleatoria"
                                 └─ Aplicar ─▶ GleeApp.theme = dialog.selected ─┐
Ver → Modo oscuro ─▶ app.dark (estado "b") ─▶ GleeApp.dark ──────────────────────┼─▶ GleeApp.apply_theme()
                                                                                │     ├─ gtk-application-prefer-dark-theme
                                                                                │     ├─ css_provider ← themes.gtk_css(paleta)
                                                                                │     └─ cada ventana: apply_theme()
                                                                                │           ├─ editor.set_dark()
                                                                                │           └─ render()  (CSS de la vista)
Arranque ─▶ GleeApp.theme = themes.random_normal()  (color normal al azar) ─────┘
```

La paleta activa es siempre `GleeApp.theme.palette(GleeApp.dark)`. Ni el tema
ni el modo oscuro se guardan en `config.json`: cada arranque empieza con un
color al azar y en el modo del sistema.

**Modo oscuro al arrancar:** `GleeApp.dark` no se guarda en la configuración.
Al arrancar se toma de `SystemTheme.is_dark()` (`system_theme.py`), que mira
si el tema GTK del sistema es oscuro midiendo la luminancia de su color de
fondo, y como segunda opción el portal `org.freedesktop.appearance`. Si el
sistema cambia de modo con la app abierta, `SystemTheme` emite `changed` y la
app le sigue, salvo que el usuario haya elegido otro modo en Ver → Modo oscuro
(`GleeApp._on_system_dark_changed`).

### Panel lateral

- `win.sidebar` es una acción booleana. El botón ☰ (`Gtk.ToggleButton`), la
  casilla de Ver → Panel de recientes y `F9` la comparten, así que siempre
  están sincronizados.
- **Cerrar arrastrando:** `MainWindow._on_paned_position` vigila la posición
  del separador. Si baja de `COLLAPSE_THRESHOLD` (80 px), `_check_collapse`
  comprueba cada 120 ms si el botón del ratón sigue pulsado y, cuando se
  suelta, oculta el panel. Se comprueba el estado del ratón en lugar de
  escuchar `button-release-event` porque el `Gtk.Paned` se queda ese evento
  durante el arrastre.
- El ancho bueno más reciente se guarda en `settings.sidebar_width` y se usa
  al reabrir.

## Módulos

| Módulo        | Qué hace | Piezas clave |
|---------------|----------|--------------|
| `__init__.py` | Versión y nombres | `__version__`, `APP_ID`, `APP_SLUG` |
| `__main__.py` | Arranque y mensaje si faltan librerías | `main()` |
| `gtk_deps.py` | `gi.require_version` en un único sitio | — |
| `app.py`      | Aplicación, menú, atajos, tema global | `ACCELERATORS`, `build_menu_model()`, `GleeApp.apply_theme()` |
| `window.py`   | Ventana, documento, modos, panel | `MainWindow`, `WELCOME_MD`, `COLLAPSE_THRESHOLD` |
| `sidebar.py`  | Lista de recientes | `Sidebar` (señales `file-activated`, `file-removed`, `clear-requested`) |
| `editor.py`   | Editor GtkSourceView | `Editor` (señales `content-changed`, `modified-changed`), `DEBOUNCE_MS` |
| `viewer.py`   | WebView de lectura, enlaces, búsqueda | `Viewer` (señal `open-file`) |
| `renderer.py` | Markdown → HTML | `EXTENSIONS`, `render()` |
| `themes.py`   | Paletas, packs, aleatorios, contraste y CSS | `NORMAL_THEMES`, `PASTEL_THEMES`, `palette_normal/pastel/random()`, `random_*()`, `readable()`, `gtk_css()` |
| `themes_dialog.py` | Ventana emergente de temas | `ThemesDialog`, `ThemeCard`, `Swatch`, `SAMPLE_MD` |
| `settings.py` | `config.json` | `Settings` |
| `recent.py`   | `recent.json` | `RecentFiles` |
| `system_theme.py` | Modo claro/oscuro del sistema y sus cambios | `SystemTheme` (señal `changed`) |
| `legacy.py`   | Copia config y recientes de `pastelmd` (nombre antiguo) | `migrate()` |

## Recetas

### Añadir un tema

En `gleemd/themes.py`, añade una línea a `NORMAL_THEMES` (pack "Colores") o a
`PASTEL_THEMES` (pack "Pastel"):

```python
Theme("uva", "Uva", FAMILY_PASTEL, 285),                   # id, nombre, familia, tono 0-360
Theme("pizarra", "Pizarra", FAMILY_NORMAL, 200, saturation=0.3),  # color apagado
```

Aparece solo en el diálogo Ver → Temas…, con su muestra de colores. No hace
falta preocuparse por la legibilidad: `readable()` ajusta los colores de texto
hasta el contraste mínimo, y los tests lo comprueban en claro y en oscuro. Para ver los tonos, busca "rueda de color HSL":
0 es rojo, 60 amarillo, 120 verde, 180 cian, 240 azul y 300 magenta.

### Cambiar el aspecto de todos los temas

- Colores (luminosidad, saturación): `palette_normal()`, `palette_pastel()` y
  `palette_random()` en `themes.py`. Contraste mínimo: `MIN_CONTRAST_*`.
- Texto de la vista previa del diálogo de temas: `SAMPLE_MD` en `themes_dialog.py`.
- Tipografía, márgenes y ancho de lectura del documento: `preview_css()`.
- Colores del panel y el editor: `gtk_css()`. Usa selectores con
  clases `pastel-*`; para depurar, lanza la app con
  `GTK_DEBUG=interactive ./run.sh` y abre el inspector de GTK.
- Colores del código: `PYGMENTS_STYLES_*` en `renderer.py` (lista de estilos:
  `python3 -c "from pygments.styles import get_all_styles; print(list(get_all_styles()))"`).
- Sintaxis del editor: `SCHEMES_*` en `editor.py` (esquemas en
  `/usr/share/gtksourceview-4/styles/`).

### Añadir una entrada al menú con atajo

1. Crea la acción. Si depende del documento, va en
   `MainWindow._create_actions()` (`win.*`); si es global, en
   `GleeApp._create_actions()` (`app.*`).
   ```python
   "word-count": self._on_word_count,
   ```
2. Añade el elemento en `build_menu_model()` (`app.py`):
   ```python
   section.append("_Contar palabras", "win.word-count")
   ```
3. Opcional: un atajo en `ACCELERATORS`: `"win.word-count": ["<Control><Shift>c"]`.

Para un elemento con casilla usa `Gio.SimpleAction.new_stateful(nombre, None,
GLib.Variant("b", False))`. Para uno de radio, una acción con estado `"s"` y
elementos `"app.accion::valor"` (como los temas).

### Añadir un botón junto al ☰

En `MainWindow._build_ui()`, sección "Fila superior": crea el botón, enlázalo
a una acción con `set_action_name("win.algo")` y añádelo a `top` con
`pack_start` (antes del menú) o `pack_end` (a la derecha). Así se activa y
desactiva solo según la acción.

### Añadir una extensión de Markdown

En `renderer.py`, añádela a `EXTENSIONS` y, si tiene opciones, a
`EXTENSION_CONFIGS`. Para extensiones de terceros (por ejemplo,
`pymdownx.tasklist` para casillas `- [ ]`), instala el paquete
(`python3-pymdownx` en Debian) y añádelo también a `Depends` en
`packaging/build-deb.sh`.

### Añadir una opción de configuración

Añade un campo con valor por defecto a `Settings` (`settings.py`). Se carga y
se guarda sola. Accede a ella con `self.app.settings.campo` y llama a
`self.app.save_settings()` cuando cambie.

### Cambiar el umbral de cierre del panel o el retardo de la vista previa

- `COLLAPSE_THRESHOLD` y `DEFAULT_SIDEBAR_WIDTH` en `window.py`.
- `DEBOUNCE_MS` en `editor.py`.

## Pruebas

```sh
python3 -m pytest tests/
```

Cubren `themes`, `renderer`, `settings` y `recent`. La interfaz se prueba a
mano. Lista de comprobación rápida:

1. `./run.sh docs/ejemplo.md`: abre en lectura, con imagen, tabla y código resaltado.
2. `Ctrl+E`: aparecen el editor y la vista previa; al escribir se actualiza la vista sin saltar.
3. Arrastra el borde del panel a la izquierda hasta cerrarlo; vuelve con ☰.
4. Abre Ver → Temas…: los clics solo cambian la vista previa, Cancelar no cambia nada, Aplicar sí. Pulsa Aleatorizar varias veces. Prueba también Ver → Modo oscuro. Cambia el tema del sistema a uno oscuro (o claro) con la app abierta: debe seguirlo.
5. Modifica, cierra la ventana: debe preguntar si guardar.
6. Clic en "ver la arquitectura" en el ejemplo: abre este archivo.

## Empaquetado

`packaging/build-deb.sh` crea `dist/gleemd_<versión>_all.deb` con
`dpkg-deb`. La versión se lee de `gleemd/__init__.py`, así que para publicar
una versión nueva basta con cambiar `__version__` y volver a ejecutar el script.
