#!/bin/sh
# Construye un paquete .deb de Pastel MD con dpkg-deb (no hace falta debhelper).
#
# Uso:    packaging/build-deb.sh
# Salida: dist/pastelmd_<versión>_all.deb
# Instalar: sudo apt install ./dist/pastelmd_<versión>_all.deb
#   (apt instala también las dependencias; "dpkg -i" no lo hace).
#
# Qué instala:
#   /usr/lib/pastelmd/pastelmd/*.py                  código Python
#   /usr/bin/pastelmd                                lanzador
#   /usr/share/applications/pastelmd.desktop         entrada del menú (asociada a .md)
#   /usr/share/icons/hicolor/scalable/apps/pastelmd.svg
#   /usr/share/doc/pastelmd/                          README y arquitectura
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/pastelmd/__init__.py")"
PKG="pastelmd_${VERSION}_all"
BUILD="$ROOT/build/$PKG"
DIST="$ROOT/dist"

rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN" \
         "$BUILD/usr/lib/pastelmd/pastelmd" \
         "$BUILD/usr/bin" \
         "$BUILD/usr/share/applications" \
         "$BUILD/usr/share/icons/hicolor/scalable/apps" \
         "$BUILD/usr/share/doc/pastelmd" \
         "$DIST"

install -m 644 "$ROOT"/pastelmd/*.py "$BUILD/usr/lib/pastelmd/pastelmd/"
install -m 644 "$ROOT/data/pastelmd.desktop" "$BUILD/usr/share/applications/"
install -m 644 "$ROOT/data/pastelmd.svg" "$BUILD/usr/share/icons/hicolor/scalable/apps/"
install -m 644 "$ROOT/README.md" "$ROOT/docs/ARQUITECTURA.md" "$BUILD/usr/share/doc/pastelmd/"

cat > "$BUILD/usr/bin/pastelmd" <<'EOF'
#!/bin/sh
PYTHONPATH=/usr/lib/pastelmd${PYTHONPATH:+:$PYTHONPATH} exec python3 -m pastelmd "$@"
EOF
chmod 755 "$BUILD/usr/bin/pastelmd"

SIZE="$(du -sk "$BUILD/usr" | cut -f1)"
cat > "$BUILD/DEBIAN/control" <<EOF
Package: pastelmd
Version: $VERSION
Section: editors
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1 | gir1.2-webkit2-4.0, gir1.2-gtksource-4, python3-markdown, python3-pygments
Installed-Size: $SIZE
Maintainer: Pastel MD <pastelmd@localhost>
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
