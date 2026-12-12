# Glee MD

Lector y editor de **Markdown** para escritorios Linux basados en Debian
(Debian, Ubuntu, Linux Mint, MX…), con **temas de colores** (normales, pastel y aleatorios), modo claro/oscuro y
un panel lateral con tus archivos recientes y tus carpetas de notas.

Está hecho con **GTK 3**, el mismo toolkit que XFCE, MATE y Cinnamon, así que
la ventana usa el **marco nativo** de tu gestor de ventanas (xfwm4 en XFCE),
igual que LibreOffice o Mousepad, y los diálogos de Abrir y Guardar son los
del sistema.

## Funciones

- **Modo lectura** por defecto, con el Markdown renderizado: tablas, código
  resaltado, notas al pie, imágenes relativas e índice con `[TOC]`.
- **Diagramas Mermaid**: un bloque ` ```mermaid ` se dibuja como diagrama
  (flujo, secuencia, clases, Gantt, tarta…) con los colores del tema, también
  en la vista previa mientras escribes. Mermaid va incluido: funciona sin
  conexión. Si el diagrama tiene un error, se ve el texto con el mensaje.
  Un ` ```mermaid ` de ejemplo dentro de otro bloque de código se queda como
  código.
- **Modo edición** (**Editar → Modo edición** o `Ctrl+E`): editor con resaltado de
  sintaxis a la izquierda y vista previa en directo a la derecha.
- **Menú superior nativo**: Archivo (nuevo, abrir, abrir carpeta, guardar, guardar como,
  cerrar), Editar (modo edición, deshacer, rehacer, buscar), Ver (panel,
  oscuro, temas…) y Ayuda.
- **Pantalla de bienvenida**: la primera vez ofrece crear un `.md`, abrir una
  carpeta o abrir un archivo. Al arrancar se reabre el último archivo que
  estabas leyendo; si lo cerraste con `Ctrl+W`, vuelves a la bienvenida con
  los botones Abrir archivo, Abrir carpeta y **Continuar con «último.md»**.
- **Carpetas** (**Archivo → Abrir carpeta…**, `Ctrl+Shift+O`, o `glee carpeta/`):
  la carpeta aparece en el panel lateral como un árbol desplegable, estilo VS
  Code, con solo sus `.md` y las subcarpetas que los contienen. Un clic pliega
  o despliega una carpeta y un clic en un archivo lo abre. Puedes tener varias;
  la última abierta va arriba. Clic derecho → **Quitar del panel**.
- **Panel lateral** con **Recientes** arriba (los 4 últimos, plegable) y las
  carpetas debajo:
  - el botón **☰** de la esquina superior izquierda lo abre y lo cierra;
  - arrastrando su borde puedes cambiarle el ancho, hasta un mínimo en el que
    todo cabe sin recortarse;
  - si sigues arrastrando más allá de ese mínimo, se cierra del todo;
  - para volver a abrirlo, pulsa ☰ (o `F9`).
- **Índice** del documento: en la pestaña **Índice** del panel lateral están los
  títulos (`#`, `##`, `###`...) en árbol. Un clic salta a esa sección y, mientras
  lees, se resalta la sección en la que estás. La pestaña **Archivos** tiene los
  recientes y las carpetas; el panel recuerda la última pestaña que usaste.
- **Temas** en una ventana emergente (**Ver → Temas…**, `Ctrl+T`). Al hacer
  clic en un tema se ve una vista previa, y se aplica al pulsar **Aplicar**:
  - **Colores**: Azul, Verde, Rojo, Naranja, Amarillo, Morado, Turquesa,
    Magenta, Grafito y Sepia.
  - **Pastel**: Lavanda, Menta, Melocotón, Cielo, Rosa y Limón.
  - **Aleatorizar**: crea una paleta en la que cada color (fondo, texto,
    títulos, enlaces, acento) sale al azar, siempre con contraste legible.
  - **Mis paletas**: con **Editar…** cambias cualquier color del tema
    seleccionado (variantes clara y oscura por separado, con vista previa y aviso
    de contraste) y con **Guardar…** lo guardas tal cual, por ejemplo una buena
    paleta salida de Aleatorizar. Cada paleta es un archivo JSON en
    `~/.config/gleemd/palettes/`: puedes **Importar…**, **Exportar…**,
    **Eliminar** o abrir esa carpeta desde el propio diálogo.
  - La app **recuerda el último tema aplicado**. La primera vez empieza con
    uno de los temas pastel al azar.
- **Claro/oscuro**: arranca en el modo de tu sistema (tema GTK oscuro o claro)
  y lo sigue si lo cambias. **Ver → Modo oscuro** (`Ctrl+Shift+D`) lo cambia
  solo para la sesión actual. Cada tema tiene sus dos variantes.
- **Sigue donde lo dejaste**: cada archivo recuerda hasta dónde lo leíste y
  dónde estaba el cursor del editor. Al reabrirlo, aunque sea días después,
  vuelves a ese punto (se recuerdan los 200 últimos archivos, en
  `~/.local/state/gleemd/positions.json`).
- Avisa antes de perder cambios sin guardar, recuerda el tamaño de la ventana
  y el panel, y los enlaces a otros `.md` se abren dentro de la app.
- **Respeta la codificación** de cada archivo: los `.md` antiguos en Latin-1 o
  Windows-1252 se leen sin estropear tildes ni eñes y se guardan en la misma
  codificación (el título la muestra entre corchetes). Si escribes algo que
  esa codificación no admite, como un emoji, pregunta antes si guardar en
  UTF-8. Los archivos UTF-8 con BOM conservan su BOM.

## Android

En [`android/`](android/README.md) está el port nativo para Android, hecho en
Kotlin con Jetpack Compose y Material 3. Tiene las mismas opciones: lectura y
edición, temas y Mis paletas (con el mismo JSON), panel lateral con recientes,
carpetas e índice de títulos, búsqueda y seguir donde lo dejaste. Las opciones del menú superior
están en un **dock** que aparece con un toque sobre el documento, y mientras
lees la pantalla no se apaga. El
APK de prueba sale del workflow **Android** de GitHub Actions.

## Capturas

**Pantalla de bienvenida** la primera vez: crear un `.md`, abrir una carpeta o abrir un archivo (tema Azul):

![Pantalla de bienvenida](docs/screenshots/bienvenida.png)

**Modo lectura** con el panel lateral: recientes arriba y, debajo, el árbol de carpetas con tus notas (tema Azul):

![Modo lectura con recientes y carpetas](docs/screenshots/lectura.png)

**Modo edición** (`Ctrl+E`): editor con resaltado a la izquierda y vista previa en directo a la derecha (tema Lavanda):

![Modo edición con vista previa](docs/screenshots/edicion.png)

**Ventana de temas** (**Ver → Temas…**, `Ctrl+T`): colores, pasteles, paleta aleatoria y **Mis paletas**, con vista previa del tema elegido:

![Diálogo de temas con Mis paletas](docs/screenshots/temas.png)

**Editar paleta** (botón **✏ Editar…** del diálogo de temas): cambia cada color de la variante clara u oscura, con aviso de contraste y vista previa:

![Editor de paletas](docs/screenshots/editor-paleta.png)

**Modo oscuro** (`Ctrl+Shift+D`) con «Otoño», una paleta propia guardada en Mis paletas:

![Modo oscuro](docs/screenshots/oscuro.png)

## Instalación

### Opción 1: paquete .deb (recomendado)

```sh
git clone https://github.com/nageko8/Glee-MD.git
cd Glee-MD
packaging/build-deb.sh
sudo apt install ./dist/gleemd_0.8.1_all.deb
```

`apt` instala también las dependencias. Después tendrás **Glee MD** en el
menú de aplicaciones (Oficina / Accesorios), y podrás usar "Abrir con" sobre
cualquier `.md` en Thunar o ejecutar en la terminal:

```sh
glee archivo.md      # abre el archivo
glee ~/notas/        # añade la carpeta al panel lateral
```

(`gleemd` sigue funcionando igual que `glee`.)

Para desinstalarlo: `sudo apt remove gleemd`.

> **¿Tenías Pastel MD 0.1.0?** Era el nombre anterior de la app. Al instalar
> Glee MD, apt quita el paquete `pastelmd` automáticamente. Las versiones
> posteriores a la 0.7.0 ya no copian su tema ni sus recientes: si vienes
> directamente de la 0.1.0, copia a mano `~/.config/pastelmd/config.json` a
> `~/.config/gleemd/`.

### Opción 2: ejecutar desde el código, sin instalar

```sh
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 \
                 gir1.2-gtksource-4 python3-markdown python3-pygments
./run.sh                      # o: ./run.sh docs/ejemplo.md
```

Para tener también el comando `glee` sin instalar el paquete:

```sh
ln -s "$PWD/run.sh" ~/.local/bin/glee
glee docs/ejemplo.md
```

> En distros antiguas sin `gir1.2-webkit2-4.1` (Debian 11, Ubuntu 20.04)
> usa `gir1.2-webkit2-4.0`; la app detecta cuál hay instalada.

## Atajos de teclado

| Acción                     | Atajo                       |
|----------------------------|-----------------------------|
| Nuevo                      | `Ctrl+N`                    |
| Abrir                      | `Ctrl+O`                    |
| Abrir carpeta              | `Ctrl+Shift+O`              |
| Guardar                    | `Ctrl+S`                    |
| Guardar como               | `Ctrl+Shift+S`              |
| Cerrar documento           | `Ctrl+W`                    |
| Modo lectura / edición     | `Ctrl+E`                    |
| Deshacer / Rehacer         | `Ctrl+Z` / `Ctrl+Shift+Z`   |
| Buscar (siguiente/anterior)| `Ctrl+F` (`Ctrl+G` / `Ctrl+Shift+G`) |
| Panel lateral              | `F9`                        |
| Modo oscuro                | `Ctrl+Shift+D`              |
| Temas                      | `Ctrl+T`                    |
| Salir                      | `Ctrl+Q`                    |

## Dónde guarda sus datos

| Qué              | Ruta                                      |
|------------------|-------------------------------------------|
| Configuración    | `~/.config/gleemd/config.json`          |
| Recientes        | `~/.local/state/gleemd/recent.json`     |
| Carpetas del panel | `~/.local/state/gleemd/folders.json`  |
| Mis paletas      | `~/.config/gleemd/palettes/*.json`     |

Son JSON legibles. Si algo se rompe, bórralos con la app cerrada y vuelve a
empezar con los valores por defecto.

## Desarrollo

- Arquitectura, flujo de datos y recetas para modificar la app:
  **[docs/ARQUITECTURA.md](docs/ARQUITECTURA.md)**.
- Pruebas de la lógica sin interfaz: `sudo apt install python3-pytest` y
  después `python3 -m pytest tests/`.
- Cada módulo de `gleemd/` empieza con un docstring que explica qué hace.

```
gleemd/
  app.py        aplicación: menú, atajos, temas, instancia única
  window.py     ventana: menú, panel, modos, abrir/guardar
  sidebar.py    panel lateral: recientes, árbol de carpetas e índice
  welcome.py    pantalla de bienvenida
  viewer.py     vista de lectura (WebKit)
  editor.py     editor (GtkSourceView)
  renderer.py   Markdown → HTML           (sin GTK)
  themes.py     paletas, packs de temas y CSS (sin GTK)
  settings.py   configuración JSON        (sin GTK)
  folders.py    árbol de .md de una carpeta (sin GTK)
  recent.py     lista de recientes        (sin GTK)
  positions.py  dónde se quedó cada archivo (sin GTK)
  themes_dialog.py  ventana emergente de temas
  palette_editor.py editor de colores de una paleta
  palettes.py   Mis paletas: un JSON por paleta (sin GTK)
  system_theme.py  detecta el modo claro/oscuro del sistema
  gtk_deps.py   versiones de GTK/WebKit/GtkSourceView
data/           lanzador .desktop e icono
packaging/      script para crear el .deb
tests/          pruebas con pytest
docs/           arquitectura y documento de ejemplo
```

## Licencia

Glee MD es software libre: puedes redistribuirlo y modificarlo bajo los
términos de la **GNU General Public License versión 3** o (a tu elección)
cualquier versión posterior, publicada por la Free Software Foundation.
Se distribuye sin ninguna garantía. Texto completo en [LICENSE](LICENSE).

Las versiones 0.1.0 a 0.5.0 se publicaron con licencia MIT.

Incluye [Mermaid](https://mermaid.js.org/) (licencia MIT,
[`gleemd/vendor/LICENSE-mermaid.txt`](gleemd/vendor/LICENSE-mermaid.txt)) para
dibujar los diagramas.
