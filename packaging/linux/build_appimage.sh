#!/bin/sh
# Build PortGuard-x86_64.AppImage from the PyInstaller output in dist/portguard.
# Usage (repo root): VERSION=0.1.0 sh packaging/linux/build_appimage.sh
# Needs appimagetool on PATH (CI downloads it).
set -eu
VERSION="${VERSION:?set VERSION}"
APPDIR=build/AppDir
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a dist/portguard "$APPDIR/usr/lib/portguard"
cp packaging/linux/org.portguard.PortGuard.desktop "$APPDIR/org.portguard.PortGuard.desktop"
cp packaging/linux/org.portguard.PortGuard.desktop "$APPDIR/usr/share/applications/"
cp packaging/icons/portguard-256.png "$APPDIR/portguard.png"
cp packaging/icons/portguard-256.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/portguard.png"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
# `--helper ...` runs the privileged helper (started by pkexec with
# --appimage-extract-and-run, because root cannot enter the FUSE mount).
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/portguard/portguard" "$@"
EOF
chmod +x "$APPDIR/AppRun"
ARCH=x86_64 appimagetool --no-appstream "$APPDIR" "dist/PortGuard-${VERSION}-x86_64.AppImage"
