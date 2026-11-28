---
name: release
description: Publica una release de Glee MD en GitHub (versión, .deb, SHA-256 y notas). Úsala cuando el usuario pida desplegar, publicar o sacar una release o versión nueva, normalmente después de mergear un PR.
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

5. **Publicar**
   - `gh release create v<versión> dist/gleemd_<versión>_all.deb --target main --title "Glee MD <versión>" --notes-file -`
   - Notas en español con este formato (mira las anteriores con
     `gh release view`):
     - `## Novedades`: lista de cambios para el usuario, no para programadores.
     - `## Instalación`: `wget` del `.deb` + `sudo apt install ./gleemd_<versión>_all.deb`.
     - `## Verificación`: el SHA-256.

6. **Comprobar y avisar**
   - `gh release list -L 2`: la nueva sale como `Latest` y lleva el `.deb`.
   - Da al usuario el enlace de la release y el comando de instalación.
