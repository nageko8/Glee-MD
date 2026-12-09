#!/bin/sh
# Construye un paquete .deb de Glee MD con dpkg-deb (no hace falta debhelper).
#
# Uso:    packaging/build-deb.sh
# Salida: dist/gleemd_<versión>_all.deb
# Instalar: sudo apt install ./dist/gleemd_<versión>_all.deb
#   (apt instala también las dependencias; "dpkg -i" no lo hace).
#
# Qué instala:
#   /usr/lib/gleemd/gleemd/*.py                  código Python
#   /usr/lib/gleemd/gleemd/vendor/mermaid.min.js   Mermaid (diagramas, MIT)
#   /usr/bin/gleemd, /usr/bin/glee                 lanzador (glee es un alias)
#   /usr/share/applications/gleemd.desktop         entrada del menú (asociada a .md)
#   /usr/share/icons/hicolor/scalable/apps/gleemd.svg
#   /usr/share/doc/gleemd/                          README, arquitectura y copyright (GPL-3+)
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/gleemd/__init__.py")"
PKG="gleemd_${VERSION}_all"
BUILD="$ROOT/build/$PKG"
DIST="$ROOT/dist"

rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN" \
         "$BUILD/usr/lib/gleemd/gleemd/vendor" \
         "$BUILD/usr/bin" \
         "$BUILD/usr/share/applications" \
         "$BUILD/usr/share/icons/hicolor/scalable/apps" \
         "$BUILD/usr/share/doc/gleemd" \
         "$DIST"

install -m 644 "$ROOT"/gleemd/*.py "$BUILD/usr/lib/gleemd/gleemd/"
install -m 644 "$ROOT/gleemd/vendor/mermaid.min.js" "$BUILD/usr/lib/gleemd/gleemd/vendor/"
install -m 644 "$ROOT/data/gleemd.desktop" "$BUILD/usr/share/applications/"
install -m 644 "$ROOT/data/gleemd.svg" "$BUILD/usr/share/icons/hicolor/scalable/apps/"
install -m 644 "$ROOT/README.md" "$ROOT/docs/ARQUITECTURA.md" "$BUILD/usr/share/doc/gleemd/"

# Licencia (formato de copyright de Debian; el texto de la GPL ya está en el sistema).
cat > "$BUILD/usr/share/doc/gleemd/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Glee MD
Source: https://github.com/nageko8/Glee-MD

Files: *
Copyright: 2026 Glee MD contributors
License: GPL-3+
 This program is free software: you can redistribute it and/or modify
 it under the terms of the GNU General Public License as published by
 the Free Software Foundation, either version 3 of the License, or
 (at your option) any later version.
 .
 On Debian systems, the complete text of the GNU General Public License
 version 3 can be found in "/usr/share/common-licenses/GPL-3".

Files: usr/lib/gleemd/gleemd/vendor/mermaid.min.js
Copyright: 2014-2022 Knut Sveidqvist
License: Expat
EOF
sed 's/^$/./; s/^/ /' "$ROOT/gleemd/vendor/LICENSE-mermaid.txt" >> "$BUILD/usr/share/doc/gleemd/copyright"
chmod 644 "$BUILD/usr/share/doc/gleemd/copyright"

cat > "$BUILD/usr/bin/gleemd" <<'EOF'
#!/bin/sh
PYTHONPATH=/usr/lib/gleemd${PYTHONPATH:+:$PYTHONPATH} exec python3 -m gleemd "$@"
EOF
chmod 755 "$BUILD/usr/bin/gleemd"
# Alias corto: "glee archivo.md" o "glee carpeta/".
ln -s gleemd "$BUILD/usr/bin/glee"

SIZE="$(du -sk "$BUILD/usr" | cut -f1)"
cat > "$BUILD/DEBIAN/control" <<EOF
Package: gleemd
Version: $VERSION
Section: editors
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-webkit2-4.1 | gir1.2-webkit2-4.0, gir1.2-gtksource-4, python3-markdown, python3-pygments
Conflicts: pastelmd
Replaces: pastelmd
Installed-Size: $SIZE
Maintainer: Glee MD <gleemd@localhost>
Description: Lector y editor de Markdown con temas pastel
 Aplicación GTK 3 nativa para leer y escribir archivos Markdown, con
 modo lectura y modo edición con vista previa, panel de recientes,
 temas pastel (incluido uno aleatorio) y modo claro/oscuro.
EOF

# Actualiza la caché de iconos y de aplicaciones tras instalar/desinstalar.
for script in postinst postrm; do
  cat > "$BUILD/DEBIAN/$script" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
EOF
  chmod 755 "$BUILD/DEBIAN/$script"
done

# Permisos estándar de Debian para las carpetas, sea cual sea el umask local.
find "$BUILD" -type d -exec chmod 755 {} +

dpkg-deb --root-owner-group --build "$BUILD" "$DIST/$PKG.deb"
echo "Paquete creado: $DIST/$PKG.deb"
