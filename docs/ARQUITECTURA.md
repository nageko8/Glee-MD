# Arquitectura de Glee MD

Guía para entender el código y modificarlo. Cada módulo tiene además un
docstring inicial con los detalles.

## Visión general

```
                  ┌───────────────────────────── GleeApp (app.py) ─────────────────────────────┐
                  │ settings (Settings)   recent (RecentFiles)   menu_model (Gio.Menu)          │
                  │ positions (PositionStore → positions.json: scroll + cursor por archivo)     │
                  │ folders (RecentFiles → folders.json)   _trees (folders.Node por carpeta)    │
                  │ acciones app.*: themes, dark, about, quit     theme (Theme), dark (bool)    │
                  │ CssProvider con themes.gtk_css(paleta)   system_theme (SystemTheme)        │
                  └───────────────┬──────────────────────────────────────────────────────────────┘
                                  │ crea una o varias
                  ┌───────────────▼──────────────── MainWindow (window.py) ─────────────────────┐
                  │ acciones win.*: new, open, open-folder, save, save-as, close-doc, edit-mode, │
                  │                 undo, redo, find, sidebar                                     │
                  │ estado: path, is_welcome                                                      │
                  │                                                                               │
                  │  ☰ + MenuBar (nombre del archivo en el título del WM) │ SearchBar              │
                  │  ┌─ outer_paned ─────────────────────────────────────────────────────┐       │
                  │  │ Sidebar (sidebar.py) │ content_stack: WelcomePage (welcome.py)  o │       │
                  │  │ recientes + árbol    │   inner_paned: Editor (editor.py) │ Viewer │       │
                  │  └───────────────────────────────────────────────────────────────────┘       │
                  └───────────────────────────────────────────────────────────────────────────────┘

   Lógica sin GTK (testeable):  themes.py · renderer.py · settings.py · recent.py · folders.py · positions.py · textfile.py
```

**Regla de dependencias:** los módulos sin GTK no importan nada de GTK, y los
widgets (`sidebar`, `welcome`, `editor`, `viewer`) no conocen la ventana ni la app; solo
emiten **señales**. La ventana conecta las señales con la lógica, y la app
coordina lo que es común a todas las ventanas.

## Flujos principales

### Abrir un archivo

```
Archivo → Abrir… / clic en reciente / enlace a .md / "gleemd x.md"
  └─▶ MainWindow.request_open(path)      (pregunta si hay cambios: confirm_discard)
        └─▶ MainWindow.open_file(path)
              ├─ textfile.read_file()     (texto + codificación: UTF-8, Windows-1252 o Latin-1)
              ├─ save_position()          (guarda dónde se quedó el archivo anterior)
              ├─ editor.set_text(texto)   (sin historial de deshacer, "no modificado")
              ├─ app.positions.get(path) ─▶ viewer.set_scroll(y) + editor.set_cursor_offset(n)
              ├─ set_edit_mode(False)     (siempre abre en lectura)
              ├─ render(keep_scroll=True) (el HTML lleva el scroll guardado)
              ├─ sidebar.set_current(path) (solo cambia la fila resaltada)
              └─ _remember_recent(path) ─▶ app.recent.add ─▶ app.notify_recent_changed
                                                             └─▶ cada ventana: refresh_recents()
```

**Codificación:** `textfile.decode` prueba UTF-8 estricto (con o sin BOM) y,
si no lo es, Windows-1252 y después Latin-1, que acepta cualquier byte: nunca
se cambia nada por `�`. La ventana guarda la codificación en `self.encoding`
y `_write` la usa con `textfile.encode`. Si el texto ya no cabe en ella (un
emoji en un archivo Latin-1), `encode` lanza `UnencodableError` y la ventana
pregunta si guardar en UTF-8 (`_confirm_utf8`). Si no es UTF-8, el título la
muestra: «notas.md [Windows-1252] — Glee MD».

Un enlace `otro.md#seccion` llega con su ancla (señal `open-file(ruta, ancla)`):
tras abrir el archivo, `Viewer.scroll_to_heading` salta en cuanto termina de
cargar la página.

Desde la línea de comandos (`glee x.md`) o "Abrir con", GTK llama a
`GleeApp.do_open`, que usa una ventana vacía o crea otra. Si la ruta es una
carpeta (`glee notas/`), se añade al panel con `GleeApp.add_folder`.

### Seguir donde lo dejé

```
scroll en la vista ─▶ Viewer "scroll-changed" ─▶ MainWindow._on_viewer_scrolled
                                                  └─(1 s quieto)─▶ save_position()
open_file (otro archivo) / new_document / save_as / Ctrl+W / cerrar ventana / do_shutdown
  └─▶ save_position() ─▶ app.positions.set(ruta, viewer.scroll_y, editor.get_cursor_offset())
```

`PositionStore` (`positions.py`) guarda `{ruta: {scroll, cursor, t}}` en
`$XDG_STATE_HOME/gleemd/positions.json` y se queda con los `MAX_ITEMS` (200)
más recientes. Al entrar en edición, el editor se desplaza hasta el cursor
(`Editor.scroll_to_cursor`). Los documentos sin guardar no tienen ruta y no
se recuerdan.

### Arranque y bienvenida

```
GleeApp.do_startup ─▶ scan_folders()   (hilo aparte; ver «Carpetas en el panel»)
GleeApp.do_activate (sin archivos)
  └─ settings.last_file existe?
       ├─ sí ─▶ MainWindow(app, last_file) ─▶ open_file(last_file)  (directo, sin bienvenida)
       └─ no ─▶ MainWindow(app)            ─▶ _show_welcome()

open_file / save_as ─▶ settings.last_file = settings.last_read_file = ruta
Ctrl+W (close-doc)  ─▶ settings.last_file = ""  ─▶ _show_welcome()
```

Para arrancar antes: el panel se construye una sola vez, la ventana no pasa
por la bienvenida si hay archivo que reabrir, el modo oscuro del sistema se
mide una vez (`SystemTheme.dark`) y `ThemesDialog` se importa al abrirlo.

`WelcomePage.set_mode(first_run, last_file)` elige los botones: la primera vez
(no hay recientes ni carpetas) «Crear un .md / Abrir carpeta / Abrir archivo»;
si no, «Abrir archivo / Abrir carpeta / Continuar con «last_read_file»». Los
botones de crear y abrir usan directamente las acciones `win.*`.

### Carpetas en el panel

```
Archivo → Abrir carpeta… / botón + del panel / "glee carpeta/"
  └─▶ GleeApp.add_folder(ruta)
        ├─ folders.add(ruta)              (folders.json, la última arriba)
        ├─ scan_folders([ruta]) ─▶ hilo: folders.scan_markdown_tree(ruta)
        │                            └─(GLib.idle_add)─▶ _trees[ruta] ─▶ notify_folders_changed
        └─ notify_folders_changed ─▶ cada ventana: refresh_folders()
                                      └─ Sidebar.set_trees(app.folder_trees(), plegadas)
```

- El escaneo va en un hilo (`scan_markdown_tree` no usa GTK) y el resultado
  vuelve al hilo principal con `GLib.idle_add`. Cada carpeta lleva un número
  de escaneo: si llega un resultado viejo (hay uno más nuevo pedido), se
  descarta. Mientras se escanea por primera vez, la carpeta sale vacía.
- El panel se actualiza por partes: `set_recents` (recientes),
  `set_trees` (solo cuando cambian las carpetas) y `set_current` (la fila
  del documento abierto). Abrir un archivo no reconstruye el árbol.

- `scan_markdown_tree` solo guarda los `.md` y las subcarpetas que los
  contienen; ignora ocultas y `node_modules`, con límite de archivos y
  profundidad. Se vuelve a escanear al arrancar y con el botón ↻
  (`rescan_folders`).
- En el `Gtk.TreeView`, un clic en una carpeta la pliega o despliega
  (`row-activated` con `activate_on_single_click`). Las raíces plegadas se
  guardan en `settings.collapsed_folders` (señal `folder-toggled`); las
  subcarpetas abiertas se recuerdan solo durante la sesión.
- Recientes muestra solo los `MAX_SIDEBAR_RECENTS` (4) primeros, aunque
  `recent.json` guarda 20.

### Escribir en modo edición

```
tecla ─▶ GtkSource.Buffer "changed" ─▶ Editor._on_changed (reinicia temporizador 300 ms)
                                        └─(300 ms sin teclear)─▶ señal "content-changed"
                                              └─▶ MainWindow._on_content_changed ─▶ render(live=True)
                                                    ├─ mismo documento, tema y carpeta ─▶ Viewer.update_body(cuerpo)
                                                    └─ si no (o la página aún carga)  ─▶ Viewer.load(html completo)
Buffer "modified-changed" ─▶ señal "modified-changed" ─▶ _update_title() ("•" en el título)
```

`render()` convierte el texto con `renderer.convert` (cuerpo y títulos). Al
escribir, si la página cargada es del mismo documento, tema y carpeta, solo
manda el cuerpo nuevo a `gleeSetBody()` (`Viewer.update_body`): no se recarga
la página, no parpadea y no salta. En los demás casos (abrir, cambiar de tema,
Guardar como en otra carpeta) genera la página entera con
`renderer.build_document(cuerpo, paleta, título, scroll_y)`, que lleva
incrustada la posición de scroll y un script que la restaura e informa de cada
cambio de scroll a Python (canal `scroll` del `UserContentManager`).

**Seguridad del documento:** el HTML dentro del Markdown se respeta, pero la
página lleva una Content-Security-Policy (`renderer.CSP`) con un nonce nuevo
en cada documento: solo se ejecuta el script de la app, y nada puede hacer
fetch/XHR ni enviar formularios. Así un `.md` con `<script>` u `onerror=` no
ejecuta nada ni puede leer otros archivos del disco (la vista usa `file://`
para las imágenes relativas). Es la misma idea que en Android.

### Diagramas Mermaid

~~~
```mermaid … ``` ─▶ MermaidExtension (preprocesador, antes que fenced_code,
                    con su misma expresión regular: FENCED_BLOCK_RE)
                 ─▶ <pre class="mermaid">texto escapado</pre>
página ─▶ renderMermaid() ─▶ ¿hay pre.mermaid nuevos?
            ├─ texto ya dibujado (caché) ─▶ SVG al momento (sin parpadeo al escribir)
            └─ si no ─▶ carga vendor/mermaid.min.js (una vez, <script> con el nonce)
                      ─▶ mermaid.render() uno a uno ─▶ SVG (.glee-ok) o error (.glee-error)
~~~

`mermaid.min.js` (5,7 MB, MIT) va en `gleemd/vendor/` y solo se carga si el
documento tiene algún diagrama. Los colores salen de la paleta
(`renderer.mermaid_config`, tema `base` de Mermaid) y `securityLevel: strict`
impide HTML y enlaces `javascript:` dentro de los diagramas. El script vuelve a
restaurar el scroll cuando terminan los diagramas, porque cambian la altura.
`gleeSetBody()` llama a `renderMermaid()` tras cambiar el cuerpo. El
JavaScript (`MERMAID_JS_CODE`) y el CSS (`MERMAID_CSS`) son los mismos en
`core/Markdown.kt`: si cambias uno, cambia el otro. Para actualizar Mermaid,
cambia `gleemd/vendor/mermaid.min.js` por el `dist/mermaid.min.js` del paquete
npm `mermaid` (y su `LICENSE`).

### Cambiar tema o modo oscuro

```
Ver → Temas… ─▶ app.themes ─▶ ThemesDialog (themes_dialog.py)
                                 ├─ clic en tarjeta ─▶ solo cambia la vista previa del diálogo
                                 ├─ Aleatorizar    ─▶ themes.random_palette() en la tarjeta "Aleatoria"
                                 ├─ Editar… / Guardar… ─▶ PaletteEditor ─▶ PaletteStore.save() (Mis paletas)
                                 └─ Aplicar ─▶ GleeApp.theme = dialog.selected ─┐
                                       settings.theme = theme_to_dict(tema)     │
Ver → Modo oscuro ─▶ app.dark (estado "b") ─▶ GleeApp.dark ──────────────────────┼─▶ GleeApp.apply_theme()
                                                                                │     ├─ gtk-application-prefer-dark-theme
                                                                                │     ├─ css_provider ← themes.gtk_css(paleta)
                                                                                │     └─ cada ventana: apply_theme()
                                                                                │           ├─ editor.set_dark()
                                                                                │           └─ render()  (CSS de la vista)
Arranque ─▶ GleeApp.theme = theme_from_dict(settings.theme) o pick_pastel() ────┘
```

La paleta activa es siempre `GleeApp.theme.palette(GleeApp.dark)`. El último
tema aplicado se guarda en `config.json` (clave `theme`, con `themes.theme_to_dict`;
en una paleta propia van también sus colores, así sobrevive aunque se borre su
archivo). La primera vez se usa un tema pastel al azar (`pick_pastel`). El modo oscuro no se
guarda: se toma del sistema.

### Paletas del usuario («Mis paletas»)

- Un tema de familia `custom` lleva sus colores concretos en `Theme.custom_light`
  y `Theme.custom_dark`. `themes.to_custom(tema)` convierte cualquier tema en uno
  así, y `themes.with_color(tema, oscuro, rol, color)` cambia un color.
- `palettes.PaletteStore` guarda **un archivo JSON por paleta** en
  `~/.config/gleemd/palettes/` (formato en el docstring de `palettes.py`). El id
  es `custom:<nombre del archivo>`: guardar una paleta ya guardada sobrescribe su
  archivo; cualquier otro tema crea uno nuevo (`mi-paleta.json`, `mi-paleta-2.json`...).
- Importar copia un `.json` a esa carpeta (valida colores `#rrggbb`; si trae una
  sola variante, sirve para las dos). Exportar escribe cualquier tema como paleta.
- `PaletteEditor` (`palette_editor.py`) edita las dos variantes por separado,
  con vista previa en directo y aviso si algún texto queda con poco contraste
  (avisa, no impide guardar).

**Modo oscuro al arrancar:** `GleeApp.dark` no se guarda en la configuración.
Al arrancar se toma de `SystemTheme.is_dark()` (`system_theme.py`), que mira
si el tema GTK del sistema es oscuro midiendo la luminancia de su color de
fondo, y como segunda opción el portal `org.freedesktop.appearance`. Si el
sistema cambia de modo con la app abierta, `SystemTheme` emite `changed` y la
app le sigue, salvo que el usuario haya elegido otro modo en Ver → Modo oscuro
(`GleeApp._on_system_dark_changed`).

### Índice del documento

```
render() ─▶ renderer.convert(texto) ─▶ (html, [Heading(level, title, id)])
              └─▶ Sidebar.set_headings(títulos)   (no reconstruye si no cambian)
clic en un título ─▶ Sidebar "heading-activated"(id) ─▶ Viewer.scroll_to_heading(id)
                                                         └─ JS: getElementById(id).scrollIntoView()
scroll en la vista ─▶ script (canal "heading") ─▶ Viewer "heading-changed"(id)
                                                   └─▶ Sidebar.set_current_heading(id)
```

- Los ids salen de la extensión `toc` de Python-Markdown (`md.toc_tokens`), la
  misma que los pone en el HTML, así que siempre coinciden.
- La sección actual es el último título cuya parte de arriba ha pasado (con
  80 px de margen) por arriba de la ventana; el script solo avisa cuando cambia.
- El índice anida cada título bajo el anterior de nivel menor (un `###` tras un
  `#` cuelga de él). Las pestañas «Archivos» / «Índice» son un
  `Gtk.StackSwitcher`; la elegida se guarda en `settings.sidebar_page`.
- Solo mueve la vista; en modo edición desplaza la vista previa, no el cursor.

### Panel lateral

- `win.sidebar` es una acción booleana. El botón ☰ (`Gtk.ToggleButton`), la
  casilla de Ver → Panel lateral y `F9` la comparten, así que siempre
  están sincronizados.
- **Ancho mínimo y cerrar arrastrando:** `MainWindow._on_paned_position`
  vigila la posición del separador. El ancho mínimo es el que pide el propio
  panel para que quepa todo (`_sidebar_min_width`, depende del tema y la
  fuente). Si el separador baja de ese mínimo, vuelve a él: el panel se para
  ahí. Si se sigue arrastrando por debajo de `COLLAPSE_FRACTION` (la mitad)
  del mínimo con el ratón pulsado, el panel se oculta en ese momento. Así nunca
  queda recortado, ni mientras se arrastra ni al soltar.
- Mientras se arrastra, `_save_width_on_release` comprueba cada 120 ms si el
  botón del ratón sigue pulsado y, al soltar, guarda el ancho. Se comprueba el
  estado del ratón en lugar de escuchar `button-release-event` porque el
  `Gtk.Paned` se queda ese evento durante el arrastre.
- `_on_sidebar_allocate` ensancha el panel si queda por debajo del mínimo sin
  arrastrar: al arrancar (el mínimo se mide antes de aplicar el tema), con un
  ancho guardado por una versión anterior o al cambiar de tema o de fuente.
- El ancho bueno más reciente (nunca menor que el mínimo) se guarda en
  `settings.sidebar_width` y se usa al reabrir.

## Módulos

| Módulo        | Qué hace | Piezas clave |
|---------------|----------|--------------|
| `__init__.py` | Versión y nombres | `__version__`, `APP_ID`, `APP_SLUG` |
| `__main__.py` | Arranque y mensaje si faltan librerías | `main()` |
| `gtk_deps.py` | `gi.require_version` en un único sitio | — |
| `app.py`      | Aplicación, menú, atajos, tema global | `ACCELERATORS`, `build_menu_model()`, `GleeApp.apply_theme()` |
| `app.py` (carpetas) | Escaneo en segundo plano | `GleeApp.scan_folders()`, `notify_recent_changed()`, `notify_folders_changed()` |
| `app.py` (disco) | Guardar lo no crítico sin romper la interfaz | `GleeApp.save_quietly(qué, función, *args)`, `save_settings()` |
| `window.py`   | Ventana, documento, modos, panel | `MainWindow(app, path)`, `render(live=)`, `content_stack`, `COLLAPSE_FRACTION` |
| `sidebar.py`  | Pestañas Archivos (recientes y carpetas) e Índice | `Sidebar` (señales `file-activated`, `folder-removed`, `folder-toggled`, `open-folder-requested`, `heading-activated`, `page-changed`…; `set_recents`, `set_trees`, `set_current`, `set_headings`, `set_current_heading`), `MAX_SIDEBAR_RECENTS` |
| `welcome.py`  | Pantalla de bienvenida | `WelcomePage.set_mode()`, señal `continue-requested` |
| `positions.py` | Scroll y cursor de cada archivo | `PositionStore` (`get`, `set`, `forget`), `MAX_ITEMS` |
| `folders.py`  | Árbol de `.md` de una carpeta | `scan_markdown_tree()`, `Node`, `MARKDOWN_EXTENSIONS` |
| `editor.py`   | Editor GtkSourceView | `Editor` (señales `content-changed`, `modified-changed`; `get/set_cursor_offset`), `DEBOUNCE_MS` |
| `viewer.py`   | WebView de lectura, enlaces, búsqueda, saltos a títulos | `Viewer` (señales `open-file(ruta, ancla)`, `scroll-changed`, `heading-changed`; `load`, `update_body`, `ready`, `set_scroll`, `scroll_to_heading`) |
| `renderer.py` | Markdown → HTML y títulos, CSP, diagramas Mermaid | `EXTENSIONS`, `convert()`, `Heading`, `build_document()`, `CSP`, `BODY_ID`, `render()`, `MermaidExtension`, `mermaid_config()`, `MERMAID_JS` |
| `vendor/` | Mermaid incluido (no es código Python) | `mermaid.min.js`, `LICENSE-mermaid.txt` |
| `themes.py`   | Paletas, packs, aleatorios, paletas propias, JSON, contraste y CSS | `NORMAL_THEMES`, `PASTEL_THEMES`, `palette_normal/pastel/random()`, `random_*()`, `to_custom()`, `theme_to/from_dict()`, `readable()`, `gtk_css()` |
| `palettes.py` | Mis paletas: un JSON por paleta | `PaletteStore` (`load_all`, `save`, `delete`, `import_file`, `export`) |
| `palette_editor.py` | Editor de colores de una paleta | `PaletteEditor`, `SAMPLE_MD`, `contrast_warnings()` |
| `themes_dialog.py` | Ventana emergente de temas | `ThemesDialog`, `ThemeCard`, `Swatch` |
| `settings.py` | `config.json` | `Settings` |
| `recent.py`   | `recent.json` y `folders.json` | `RecentFiles`, `default_folders_path()` |
| `textfile.py` | Leer y guardar documentos sin estropear su codificación | `read_file()`, `decode()`, `encode()`, `UnencodableError`, `display_name()` |
| `system_theme.py` | Modo claro/oscuro del sistema y sus cambios | `SystemTheme` (`dark`, señal `changed`) |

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
- Texto de la vista previa del diálogo de temas: `SAMPLE_MD` en `palette_editor.py`.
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

- `COLLAPSE_FRACTION` y `DEFAULT_SIDEBAR_WIDTH` en `window.py`. El ancho
  mínimo del panel no es una constante: lo da su contenido.
- `DEBOUNCE_MS` en `editor.py`.

## Pruebas

```sh
python3 -m pytest tests/
```

Cubren `themes`, `renderer`, `settings`, `recent`, `folders`, `positions`, `palettes` y `textfile`. La interfaz se prueba a
mano. Lista de comprobación rápida:

1. `./run.sh docs/ejemplo.md`: abre en lectura, con imagen, tabla y código resaltado.
2. `Ctrl+E`: aparecen el editor y la vista previa; al escribir se actualiza la vista sin saltar.
3. Arrastra el borde del panel a la izquierda: se para cuando las pestañas
   Archivos / Índice caben justas, sin recortar nada. Sigue arrastrando y se
   oculta; vuelve con ☰ y se abre entero.
4. Abre Ver → Temas…: los clics solo cambian la vista previa, Cancelar no cambia nada, Aplicar sí. Pulsa Aleatorizar varias veces. Prueba también Ver → Modo oscuro. Cambia el tema del sistema a uno oscuro (o claro) con la app abierta: debe seguirlo.
5. Modifica, cierra la ventana: debe preguntar si guardar.
6. Con `XDG_CONFIG_HOME` y `XDG_STATE_HOME` apuntando a una carpeta vacía, `./run.sh`: bienvenida de primera vez.
8. Abrir carpeta… (`Ctrl+Shift+O`): aparece en el panel bajo Recientes; un clic pliega/despliega carpetas y abre archivos. Abre otra: queda arriba. Clic derecho → Quitar del panel.
9. Cierra la app con un archivo abierto y reábrela: vuelve ese archivo. `Ctrl+W`, cierra y reabre: bienvenida con «Continuar con…».
10. `./run.sh docs/` con la app ya abierta: la carpeta llega a la misma ventana.
11. Temas: Aleatorizar → Guardar… → cierra y reabre la app: sigue el mismo tema y aparece en Mis paletas. Editar… cambia colores (prueba Claro y Oscuro). Exportar, Eliminar e Importar el `.json` exportado.
12. Seguir donde lo dejé: en `docs/ejemplo.md` baja hasta la mitad, abre otro archivo y vuelve: debe estar en el mismo punto. Cierra la app y reábrela: igual. En `Ctrl+E` pon el cursor en una línea, cambia de archivo y vuelve: el cursor sigue ahí.
13. Índice: en `docs/ejemplo.md`, pestaña Índice del panel: títulos anidados. Un clic salta a la sección; al desplazarse, el resaltado sigue a la sección. Con `Ctrl+E`, escribe un `## Nuevo`: aparece en el índice. Cambia de archivo y `Ctrl+W`: el índice cambia y se vacía. Cierra con la pestaña Índice elegida y reabre: sigue en Índice.
14. Primera vez (`XDG_CONFIG_HOME` en una carpeta vacía): arranca con un tema del pack Pastel; en Ver → Temas… está marcado.
15. Seguridad: un `.md` con `<script>document.title='X'</script>` y `<img src=x onerror=...>`: no se ejecuta nada; una imagen local relativa se sigue viendo.
16. Con un archivo abierto y a media lectura, `Ctrl+Q` y reabrir: vuelve al mismo punto.
17. Guardar un `.md` que es un enlace simbólico: sigue siendo un enlace, el archivo real cambia y conserva sus permisos.
18. Un enlace `[x](otro.md#seccion)`: abre `otro.md` y salta a esa sección.
19. Arranque con una carpeta grande en el panel: la ventana aparece enseguida y el árbol se llena después. Abrir archivos del árbol no pliega las subcarpetas abiertas.
20. Mermaid: un `.md` con un bloque ` ```mermaid ` (`graph TD; A-->B`) y otro de secuencia: se dibujan con los colores del tema, en claro y en oscuro. Con `Ctrl+E`, edita un diagrama: la vista previa lo redibuja; los demás no parpadean. Escribe algo inválido: se ve el texto con el mensaje de error. A media lectura de un documento con diagramas, ciérralo y reábrelo: vuelve al mismo punto. Sin red funciona igual. Un bloque ```` ````markdown ```` con un ` ```mermaid ` dentro se ve como código, no como diagrama.
21. Codificación: un `.md` en Latin-1 (`printf '# Canci\xf3n\n' > viejo.md`): se ven bien las tildes y el título dice «[Windows-1252]». Edita y guarda: `file viejo.md` sigue diciendo ISO-8859. Escribe un emoji y guarda: pregunta si guardar en UTF-8; Cancelar no guarda, y aceptar lo guarda en UTF-8 y quita los corchetes del título.
22. Disco sin permisos: con `XDG_STATE_HOME` en una carpeta de solo lectura (`chmod a-w`), abre archivos, desplázate y cierra la app: todo funciona, solo salen avisos «no se pudo guardar…» en la consola.

## App Android (`android/`)

Proyecto Gradle con dos módulos:

- **`core/`** (Kotlin/JVM, sin Android, probado con JUnit): el equivalente de
  los módulos sin GTK.
- **`app/`** (Jetpack Compose + Material 3): la interfaz.

| Escritorio (Python) | Android (Kotlin) | Notas |
|---|---|---|
| `themes.py` | `core/…/Themes.kt` | Port directo: mismos temas, números y JSON. `previewCss()` adaptado al móvil. Los aleatorios usan otro generador (misma semilla ≠ mismos colores). |
| `renderer.py` | `core/…/Markdown.kt` | commonmark-java (tablas, tachado, autoenlaces, casillas, notas al pie, anclas, `[TOC]`) + highlight.js en el WebView. Bloques ```` ```mermaid ```` → `<pre class="mermaid">` (`replaceMermaid`) y `mermaid.min.js` de los assets, que salen de `gleemd/vendor/` (`sourceSets` en `app/build.gradle.kts`); colores con `mermaidConfig()`. `Markdown.convert()` devuelve también los títulos (`HeadingInfo`) para el índice; el script avisa por `GleeBridge.onHeading` y define `gleeGoTo(id)`. El script guarda y restaura la posición como **fracción 0-1**. |
| `positions.py` | `core/…/Positions.kt` | `PositionBook`, con URIs `content://` como clave. |
| `editor.py` (deshacer) | `core/…/EditHistory.kt` | Agrupa los cambios por palabras o pausas. |
| `settings.py`, `recent.py`, `palettes.py` | `app/…/data/Store.kt` | JSON en `filesDir`: `settings.json`, `positions.json`, `palettes/*.json` y `draft.json` (cambios sin guardar, escrito en onPause por si Android cierra la app; se recupera al volver). |
| `folders.py` | `app/…/data/Documents.kt` | SAF: leer y escribir, escanear carpetas y resolver rutas relativas. |
| `app.py` + `window.py` | `GleeViewModel.kt` + `MainActivity.kt` | Estado y lógica en el ViewModel. La Activity tiene los selectores del sistema, los intents y los atajos. |
| `sidebar.py` | `ui/Sidebar.kt` | `ModalNavigationDrawer` con pestañas Archivos / Índice (`settings.sidebarTab`). Un toque en un título cierra el panel y llama a `ReaderController.goTo(id)` (`evaluateJavascript`). |
| `welcome.py` | `ui/Welcome.kt` | |
| `viewer.py` | `ui/ReaderView.kt` | WebView con base `https://gleemd.local/doc/…`. `shouldInterceptRequest` sirve los assets y las imágenes de la carpeta. Puente JS `GleeBridge`: toque, scroll y enlaces. |
| `editor.py` | `ui/EditorPane.kt` | `BasicTextField` con resaltado por `VisualTransformation`. |
| menú superior | `ui/Dock.kt` | Dock opaco que aparece con un toque. |
| `themes_dialog.py`, `palette_editor.py` | `ui/ThemesSheet.kt` | `ModalBottomSheet`, editor de colores y avisos de contraste. |
| `themes.gtk_css()` | `ui/GleeTheme.kt` | `ColorScheme` de M3 desde la paleta, o paleta desde Material You. |

**Sin recargas:** la página entera (`buildDocument`) solo se genera al abrir
otro documento o cambiar de tema (`ReaderPage.key` = versión del documento y
paleta), con la posición actual. Al escribir, `GleeApp` solo vuelve a
convertir el cuerpo y `ReaderView` lo manda con `gleeSetBody` por
`evaluateJavascript`. Un WebView nuevo (entrar en edición, cambiar de vista
en el móvil) carga la página y vuelve a la posición actual con `gleeRestore`.
Los assets (`highlight.min.js`) se leen una vez y se sirven desde memoria.

**Flujo «abrir»:** `GleeViewModel.openUri` lee en IO → guarda la posición del
documento anterior → `positions[uri]` → cursor en el `TextFieldValue` y
`scrollFraction` → `docVersion++` → `GleeApp` vuelve a generar el HTML con esa
fracción → el script la restaura (también tras cargar las imágenes) y avisa por
`GleeBridge.onScroll` → `onScroll` guarda la posición un segundo después.

**Seguridad del documento:** el HTML del Markdown se respeta, pero una
Content-Security-Policy con un nonce por documento solo deja ejecutar los
scripts de la app y prohíbe fetch/XHR. Así un `.md` no puede leer otros
archivos de la carpeta ni enviarlos fuera.

**Guardar sin permiso:** un archivo abierto desde otra app suele dar solo
permiso de lectura. Si «Guardar» falla por eso, se ofrece «Guardar como».
Se escribe siempre en modo `"wt"` (truncar); no se recurre a `"w"`, que en
algunos proveedores deja restos del texto anterior.

**Permisos persistentes:** Android limita cuántos se conservan (128, o 512
desde Android 11). Al salir un documento de recientes se libera su permiso
(`updateSettings`), salvo que sea el abierto o una carpeta del panel.

**Carpetas:** `Documents.scan` hace una sola consulta al proveedor por
carpeta (`buildChildDocumentsUriUsingTree`). Un escaneo nuevo cancela el
anterior (`scanJob`).

**Release:** R8 activado (`isMinifyEnabled`, `isShrinkResources`) con
`app/proguard-rules.pro`, que conserva el puente `@JavascriptInterface`. El
CI compila también la release para comprobarlo.

**Añadir un tema:** añádelo en `gleemd/themes.py` **y** en `Themes.kt`, con el
mismo id y tono. Los tests de los dos lados comprueban el contraste.

**Compilar y probar:** ver `android/README.md`. CI: `.github/workflows/android.yml`.

Lista de comprobación en Android (con el APK del CI):

1. Primera vez: bienvenida con Crear / Abrir carpeta / Abrir archivo.
2. Abrir carpeta: aparece en el panel; un toque pliega/despliega y abre archivos. Mantener pulsada la raíz → Quitar del panel.
3. Un toque en el documento muestra u oculta el dock; desplazarse lo oculta. «Más» amplía el dock. Con el dock oculto, desplazarse (también en diagonal) no abre el panel ni se corta; con el dock a la vista, deslizar desde el borde izquierdo sí lo abre.
4. Editar: el resaltado, deshacer/rehacer, vista previa (selector en móvil; lado a lado en horizontal o tableta), Guardar y Guardar como.
5. Temas: tocar tarjetas, Aleatorizar, Guardar…, Editar… (Claro/Oscuro, aviso de contraste), Importar y Exportar (mantener pulsada). Color del sistema en Android 12+. Modo oscuro.
6. Seguir donde lo dejé: bajar en un documento, abrir otro y volver; cerrar la app del todo y reabrirla. También el cursor en edición.
7. Enlaces a otro `.md` e imágenes relativas dentro de una carpeta abierta; enlaces web en el navegador.
8. Atrás: cierra el panel, después la búsqueda (sin dejar resaltados), después vuelve de edición a lectura y, por último, sale; si hay cambios, pregunta. Abrir un `.md` desde el gestor de archivos, editarlo y Guardar: si no hay permiso, ofrece Guardar como.
9. Cambios sin guardar con «No conservar actividades» activado en Opciones de desarrollador: al volver a la app, los cambios siguen ahí.
10. Un `.md` con `<script>` o `onerror=`: no se ejecuta nada.
11. Índice: pestaña Índice del panel con los títulos; un toque cierra el panel y salta a la sección; al desplazarse, se resalta la sección actual. Sin documento o sin títulos, aviso. Se recuerda la pestaña.
12. Leyendo un documento, deja el móvil quieto más tiempo que el apagado de pantalla: no se apaga. En edición, en la bienvenida o con la app en segundo plano sí se apaga. El dock, la barra superior y la búsqueda son opacos; la bienvenida tiene el fondo de un solo color.
13. Primera vez (borra los datos de la app): arranca con un tema pastel al azar.
14. Editar con vista previa (lado a lado o con el selector): al escribir, la vista no parpadea ni salta; un bloque de código nuevo sale resaltado. Desplázate en lectura, entra en edición y cambia a la vista previa: sigue en el mismo punto (no en el de al abrir).
15. Arranque con el último documento: no parpadea la bienvenida. Con una carpeta grande en el panel, el árbol aparece antes que en la versión anterior.
16. APK de release (R8): enlaces, índice, búsqueda, toques en el documento y temas funcionan igual que en el de depuración.
17. Mermaid: un bloque ` ```mermaid ` se dibuja con los colores del tema (claro y oscuro, sin red); al editarlo, la vista previa lo redibuja y un error muestra el mensaje. Un toque sobre un diagrama muestra u oculta el dock.

## Empaquetado

`packaging/build-deb.sh` crea `dist/gleemd_<versión>_all.deb` con
`dpkg-deb`. Instala `/usr/bin/gleemd` y el alias `/usr/bin/glee`, y
`gleemd/vendor/mermaid.min.js` junto al código (su licencia va en `copyright`). La versión se lee de `gleemd/__init__.py`, así que para publicar
una versión nueva basta con cambiar `__version__` y volver a ejecutar el script.

**Releases:** al subir una etiqueta `v<versión>`, o al lanzarlo a mano sobre
`main` (entonces crea la etiqueta), `.github/workflows/release.yml`
comprueba que coincide con `__version__`, pasa los tests y construye el `.deb`
y el APK. El APK va firmado si existen los secretos `ANDROID_*` (ver
`android/README.md`) y, si no, es de depuración. Después publica la release con
las notas de `packaging/notas/<versión>.md` y el SHA-256 de cada archivo. Para
preparar una versión: subir `__version__`, cambiar el nombre del `.deb` en el
README, escribir las notas y, tras mergear, lanzar el workflow.
