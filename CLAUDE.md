# Glee MD — instrucciones para Claude

Lector y editor de Markdown en GTK 3 + Python para escritorios Debian/Ubuntu.
Antes de cambiar código, lee `docs/ARQUITECTURA.md`: explica los módulos, los
flujos y las recetas habituales.

## Convenciones

- Todo en **español**: código comentado, docstrings, README, mensajes de la
  interfaz, commits, PRs y notas de release.
- Cada módulo empieza con un docstring que explica qué hace; mantenlo al día.
- Los módulos de lógica (`themes`, `palettes`, `renderer`, `settings`,
  `recent`, `folders`, `positions`, `textfile`) **no importan GTK**: así se prueban con pytest.
- App Android en `android/` (Kotlin + Compose + Material 3). La lógica sin
  Android va en `android/core` (se prueba con `gradle -p android/core test`).
  Un tema nuevo se añade en `themes.py` **y** en `Themes.kt`.
- Los widgets no conocen la ventana ni la app: emiten señales.
- Al añadir una función, actualiza también `README.md` y `docs/ARQUITECTURA.md`
  (tabla de módulos, flujos y lista de comprobación manual).
- Licencia: GPLv3 o posterior.

## Flujo de trabajo

- Una rama y un PR por feature; nunca commits de features directamente en `main`.
- Features grandes: modo plan y preguntas antes de programar.
- Pruebas: `python3 -m pytest tests/`. Para la interfaz, la lista de
  comprobación de `docs/ARQUITECTURA.md`.
- El usuario prueba en su máquina principal (XFCE) antes de mergear. Si el
  entorno actual no puede ejecutar la app, dilo claramente en el PR.
- Nunca mergees un PR: lo hace el usuario.
- Releases (en un PR): sube `__version__` en `gleemd/__init__.py` y el nombre
  del `.deb` en el README, y escribe `packaging/notas/<versión>.md` (Novedades e
  Instalación; la verificación la añade el workflow). Tras el merge, lanza el
  workflow `release.yml` sobre `main` (a mano o con la etiqueta `v<versión>`):
  pasa los tests y publica la release con el `.deb` y el APK.

## Entorno

- Dependencias: `python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1
  gir1.2-gtksource-4 python3-markdown python3-pygments` (+ `python3-pytest`).
- Ejecutar desde el código: `./run.sh [archivo.md | carpeta]`. Si Glee MD ya
  está abierto, los archivos van a esa instancia (es de instancia única).
- Paquete: `packaging/build-deb.sh` → `dist/gleemd_<versión>_all.deb`.
- Android: este entorno no tiene el SDK. El workflow `.github/workflows/android.yml`
  compila, pasa los tests y deja el APK como artefacto.
