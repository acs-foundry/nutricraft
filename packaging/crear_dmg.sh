#!/usr/bin/env bash
set -euo pipefail

# Empaqueta dist/NutriCraft en NutriCraft.app y un .dmg con enlace a /Applications (macOS).
VERSION="${1:-1.1.0}"
ARCH="${2:-$(uname -m)}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC_DIR="$ROOT/dist/NutriCraft"
APP_DIR="$ROOT/dist/NutriCraft.app"
DMG_STAGE="$ROOT/dist/dmg_stage"
OUT_DMG="$ROOT/dist/NutriCraft-${VERSION}-macos-${ARCH}.dmg"

if [ ! -d "$SRC_DIR" ]; then
  echo "ERROR: no existe $SRC_DIR (ejecuta pyinstaller packaging/nutricraft.spec primero)" >&2
  exit 1
fi

rm -rf "$APP_DIR" "$DMG_STAGE" "$OUT_DMG"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources"
cp -R "$SRC_DIR/." "$APP_DIR/Contents/MacOS/"
chmod +x "$APP_DIR/Contents/MacOS/NutriCraft" "$APP_DIR/Contents/MacOS/nutricraft-cli"

cat > "$APP_DIR/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>NutriCraft</string>
  <key>CFBundleDisplayName</key><string>NutriCraft</string>
  <key>CFBundleIdentifier</key><string>io.github.acs-foundry.nutricraft</string>
  <key>CFBundleVersion</key><string>${VERSION}</string>
  <key>CFBundleShortVersionString</key><string>${VERSION}</string>
  <key>CFBundleExecutable</key><string>NutriCraft</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
EOF

mkdir -p "$DMG_STAGE"
cp -R "$APP_DIR" "$DMG_STAGE/"
ln -s /Applications "$DMG_STAGE/Applications"

hdiutil create -volname "NutriCraft" -srcfolder "$DMG_STAGE" -ov -format UDZO "$OUT_DMG"
rm -rf "$DMG_STAGE"
echo "DMG generado: $OUT_DMG"
