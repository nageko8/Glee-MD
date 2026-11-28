"""Punto de entrada: ``python3 -m gleemd [archivo.md ...]``.

El ejecutable instalado (``/usr/bin/gleemd``) llama a esto mismo.
"""

import sys


def main() -> int:
    """Arranca la aplicación y devuelve el código de salida."""
    # Importar aquí (y no arriba) permite mostrar un mensaje claro si faltan
    # las librerías GTK en vez de un error de importación largo.
    try:
        from .app import GleeApp
    except (ImportError, ValueError) as exc:
        print(
            "gleemd: faltan dependencias de GTK.\n"
            "Instálalas con:\n"
            "  sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 "
            "gir1.2-gtksource-4 python3-markdown python3-pygments\n"
            f"Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    return GleeApp().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
