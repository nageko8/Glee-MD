# Glee MD para Android

Port nativo de Glee MD en **Kotlin + Jetpack Compose + Material 3**. Tiene las
mismas funciones que la versión de escritorio: lectura y edición con vista
previa, temas (Colores, Pastel, Aleatorizar y Mis paletas), modo claro/oscuro,
panel lateral con recientes, carpetas e índice, búsqueda y **seguir donde lo dejaste**.

## Cómo se usa

- **Panel lateral**: pulsa ☰ (barra superior) o «Panel» (dock), o desliza
  desde el borde izquierdo mientras el dock está a la vista (leyendo con el dock
  oculto no se abre, para no estorbar al desplazarse). En la pestaña
  **Archivos** están los recientes y debajo las carpetas (mantén pulsada una
  entrada para quitarla); en **Índice**, los títulos del documento: un toque
  salta a esa sección.
- **Lectura**: mientras lees un documento la pantalla no se apaga sola.
- **Diagramas Mermaid**: los bloques ` ```mermaid ` se dibujan con los colores
  del tema, como en escritorio, sin conexión.
- **Dock**: en lectura, **un toque sobre el documento** muestra u oculta el dock
  con las opciones del menú de escritorio. «Más» lo amplía con
  Archivo (nuevo, abrir, carpeta, guardar, guardar como, cerrar), temas,
  oscuro y Acerca de. Al desplazarte se oculta solo. En edición está siempre
  visible encima del teclado.
- **Edición**: «Editar» en el dock. En el móvil se cambia entre editor y vista
  previa con el selector de la barra superior; en tabletas y en horizontal se
  ven los dos a la vez.
- **Temas**: «Temas» en el dock abre una hoja con todos los temas. Un toque
  aplica un tema al momento. Incluye **Color del sistema (Material You)** en
  Android 12 o posterior. Las paletas usan el mismo JSON que la versión de
  escritorio, así que puedes exportarlas en una e importarlas en la otra.
- **Teclado físico**: los mismos atajos que en escritorio (`Ctrl+S`, `Ctrl+E`,
  `Ctrl+F`, `Ctrl+O`, `Ctrl+Shift+O`, `Ctrl+T`, `Ctrl+Shift+D`, `F9`…).

Los archivos y carpetas se eligen con el selector del sistema (Storage Access
Framework). Para que funcionen los enlaces entre `.md` y las imágenes relativas,
abre en el panel la carpeta que contiene el documento.

## Compilar

Hace falta el SDK de Android (lo trae Android Studio) y JDK 17.

```sh
cd android
./gradlew assembleDebug        # → app/build/outputs/apk/debug/app-debug.apk
./gradlew :core:test           # tests de la lógica (temas, Markdown, posiciones)
```

La lógica sin Android (`core/`) también se puede probar sin el SDK:
`gradle -p core test`.

Sin compilar nada: cada push que toca `android/` ejecuta el workflow
**Android** de GitHub Actions, que pasa los tests y deja el APK en la ejecución,
en **Artifacts → gleemd-debug-apk**. Descomprímelo e instálalo en el teléfono
(hay que permitir «instalar apps desconocidas»).

La versión se lee de `gleemd/__init__.py`: es la misma que la de escritorio.

## Releases y firma del APK

Al subir una etiqueta `v<versión>`, el workflow **Release** adjunta el APK a la
release de GitHub, junto al `.deb`. Si el repositorio tiene los secretos de
firma, el APK va firmado con la clave del proyecto. Así cada versión se instala
encima de la anterior sin perder datos. Si no los tiene, se adjunta un APK de
depuración.

Para activar la firma (una sola vez, en tu máquina):

```sh
keytool -genkeypair -v -keystore gleemd.jks -alias gleemd \
        -keyalg RSA -keysize 4096 -validity 10000
base64 -w0 gleemd.jks > gleemd.jks.b64
```

En GitHub, en **Settings → Secrets and variables → Actions → New repository
secret**, crea:

| Secreto | Valor |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | el contenido de `gleemd.jks.b64` |
| `ANDROID_KEYSTORE_PASSWORD` | la contraseña de la keystore |
| `ANDROID_KEY_ALIAS` | `gleemd` |
| `ANDROID_KEY_PASSWORD` | la contraseña de la clave (la misma, si no pusiste otra) |

Guarda `gleemd.jks` y sus contraseñas en un lugar seguro y **nunca** las subas
al repositorio. Si pierdes la clave, no se podrán publicar actualizaciones que
se instalen encima.

## Licencias

GPLv3 o posterior, como el resto de Glee MD. Incluye highlight.js (BSD-3,
`app/src/main/assets/LICENSE-highlightjs.txt`) y Mermaid (MIT,
`../gleemd/vendor/LICENSE-mermaid.txt`; el APK usa el mismo `mermaid.min.js`
que escritorio, que se añade a los assets desde `gleemd/vendor/`), y usa
commonmark-java (BSD-2).
