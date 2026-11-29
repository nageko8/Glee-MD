---
name: release
description: Publica una release de Glee MD en GitHub (versión, .deb, APK, SHA-256 y notas). Úsala cuando el usuario pida desplegar, publicar o sacar una release o versión nueva, normalmente después de mergear un PR.
---

# Publicar una release de Glee MD

Sigue estos pasos en orden y para si alguno falla.

1. **Partir de `main` al día**
   - `git checkout main && git pull --ff-only`.
   - Comprueba que no quedan cambios sin commitear ni PRs abiertos que el
     usuario esperara incluir (`gh pr list`).

2. **Decidir la versión**
   - Lee `__version__` en `gleemd/__init__.py` y la última release
     (`gh release list -L 3`).
   - Si la versión del código ya está publicada, súbela: `x.y.Z+1` para
     arreglos, `x.Y+1.0` para funciones nuevas. Si dudas, pregunta.
   - Cambia `__version__` y el nombre del `.deb` en el README
     (`gleemd_<versión>_all.deb`). Commit `Versión <x.y.z>` en `main` y push.

3. **Probar**
   - `python3 -m pytest tests/`. Si este entorno no tiene Python, dilo al
     usuario antes de publicar.

4. **Construir y revisar el paquete**
   - `packaging/build-deb.sh`.
   - `dpkg-deb -f dist/gleemd_<versión>_all.deb Version Depends`: versión
     correcta y dependencias completas.
   - `dpkg-deb -c …`: están los módulos nuevos y los archivos tienen permisos
     644 (directorios 755).
   - `sha256sum dist/gleemd_<versión>_all.deb`.

5. **Publicar** (lo hace el workflow `.github/workflows/release.yml`)
   - Escribe las notas en `packaging/notas/<versión>.md`, en español (mira las
     anteriores en esa carpeta o en las releases de GitHub):
     - `## Novedades`: lista de cambios para el usuario, no para programadores.
     - `## Instalación`: `wget` del `.deb` + `sudo apt install ./gleemd_<versión>_all.deb`,
       y cómo instalar el APK de Android.
     - **No** escribas `## Verificación`: el workflow la añade con el SHA-256
       del `.deb` y del APK.
   - Las notas entran en `main` junto con el commit `Versión <x.y.z>` (paso 2).
   - Lanza el workflow **Release**, de una de estas dos formas:
     - a mano sobre `main`: la herramienta de GitHub para ejecutar workflows
       (`actions_run_trigger` con `release.yml` y ref `main`) o
       Actions → Release → «Run workflow». El workflow crea la etiqueta. Es lo
       que hay que usar en sesiones que no pueden subir etiquetas;
     - subiendo la etiqueta: `git tag v<versión> && git push origin v<versión>`.
   - El workflow comprueba que la etiqueta coincide con `__version__`, pasa los
     tests, construye el `.deb` y el APK (firmado si están los secretos
     `ANDROID_*`; si no, de depuración) y crea la release con los dos archivos.
   - El paso 4 sigue sirviendo para revisar el `.deb` en local antes de etiquetar.

6. **Comprobar y avisar**
   - Sigue el workflow «Release» hasta verde. Si falla, corrige y vuelve a
     lanzarlo. Si la etiqueta llegó a crearse, bórrala antes
     (`git push --delete origin v<versión>` o desde la web).
   - La release nueva sale como `Latest` y lleva el `.deb` y el `.apk`.
   - Da al usuario el enlace de la release y los comandos de instalación.
