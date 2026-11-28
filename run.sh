#!/bin/sh
# Ejecuta Glee MD desde el código fuente, sin instalar nada.
# Uso: ./run.sh [archivo.md | carpeta ...]
# Funciona también a través de un enlace simbólico (p. ej. ~/.local/bin/glee),
# y las rutas relativas se resuelven desde la carpeta en la que estés.
ROOT="$(dirname "$(readlink -f "$0")")"
PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m gleemd "$@"
