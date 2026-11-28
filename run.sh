#!/bin/sh
# Ejecuta Pastel MD desde el código fuente, sin instalar nada.
# Uso: ./run.sh [archivo.md ...]
cd "$(dirname "$0")" || exit 1
exec python3 -m pastelmd "$@"
