#!/usr/bin/env bash
# Build the compact native macOS Compresi.app bundle (no external GUI dependencies).
#
#   ./macos/build_app.sh             build dist/Compresi.app
#   ./macos/build_app.sh --install   build and install to ~/Applications/Compresi.app
#   ./macos/build_app.sh --open      build and launch dist/Compresi.app
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_NAME="Compresi"
APP_DIR="$ROOT/dist/${APP_NAME}.app"
MACOS_DIR="$APP_DIR/Contents/MacOS"
RES_DIR="$APP_DIR/Contents/Resources"
SRC="$ROOT/macos/CompresiApp.swift"

INSTALL=0
OPEN_AFTER=0
for arg in "$@"; do
  case "$arg" in
    --install) INSTALL=1 ;;
    --open) OPEN_AFTER=1 ;;
    -h | --help) sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "build_app.sh: unknown option '$arg' (try --help)" >&2; exit 2 ;;
  esac
done

[ "$(uname -s)" = Darwin ] || { echo "build_app.sh: macOS only" >&2; exit 1; }
command -v swiftc >/dev/null 2>&1 || {
  echo "build_app.sh: swiftc not found. Install Xcode Command Line Tools: xcode-select --install" >&2
  exit 1
}

VERSION="$(sed -n 's/^version = "\([^"]*\)"/\1/p' "$ROOT/pyproject.toml" | head -1)"
VERSION="${VERSION:-0.3.0}"

rm -rf "$APP_DIR"
mkdir -p "$MACOS_DIR" "$RES_DIR"

echo "==> Compiling $APP_NAME.app (v$VERSION)"
swiftc \
  -O \
  -framework AppKit \
  -o "$MACOS_DIR/$APP_NAME" \
  "$SRC"

# Generate a crisp native macOS AppIcon.icns directly via CoreGraphics (zero external deps).
TMP_ICON="$(mktemp -d "${TMPDIR:-/tmp}/compresi-icon.XXXXXX")"
trap 'rm -rf "$TMP_ICON"' EXIT

cat > "$TMP_ICON/make_icon.swift" <<'SWIFT'
import AppKit
import Foundation

func renderIconPNG(pixels: Int) -> Data {
    let size = CGFloat(pixels)
    let scale = size / 1024.0
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: pixels,
        pixelsHigh: pixels,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    )!

    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)

    let rect = NSRect(x: 48 * scale, y: 48 * scale, width: (1024 - 96) * scale, height: (1024 - 96) * scale)
    let bg = NSBezierPath(roundedRect: rect, xRadius: 210 * scale, yRadius: 210 * scale)
    let grad = NSGradient(
        starting: NSColor(calibratedRed: 0.14, green: 0.45, blue: 0.92, alpha: 1.0),
        ending: NSColor(calibratedRed: 0.08, green: 0.24, blue: 0.62, alpha: 1.0)
    )!
    grad.draw(in: bg, angle: -90)

    NSColor.white.withAlphaComponent(0.95).setStroke()
    let ring = NSBezierPath()
    ring.appendArc(
        withCenter: NSPoint(x: size / 2, y: size / 2),
        radius: 230 * scale,
        startAngle: 42,
        endAngle: 318,
        clockwise: false
    )
    ring.lineWidth = max(2.0, 84 * scale)
    ring.lineCapStyle = .round
    ring.stroke()

    let chevron = NSBezierPath()
    chevron.move(to: NSPoint(x: size / 2 + 240 * scale, y: size / 2 + 100 * scale))
    chevron.line(to: NSPoint(x: size / 2 + 125 * scale, y: size / 2))
    chevron.line(to: NSPoint(x: size / 2 + 240 * scale, y: size / 2 - 100 * scale))
    chevron.lineWidth = max(1.5, 64 * scale)
    chevron.lineCapStyle = .round
    chevron.lineJoinStyle = .round
    chevron.stroke()

    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}

let outPng = URL(fileURLWithPath: CommandLine.arguments[1])
try renderIconPNG(pixels: 1024).write(to: outPng)
SWIFT

BASE_PNG="$TMP_ICON/icon_1024.png"
ICONSET_DIR="$TMP_ICON/AppIcon.iconset"
mkdir -p "$ICONSET_DIR"
swift "$TMP_ICON/make_icon.swift" "$BASE_PNG"

/usr/bin/sips -s format png -z 16 16     "$BASE_PNG" --out "$ICONSET_DIR/icon_16x16.png" >/dev/null
/usr/bin/sips -s format png -z 32 32     "$BASE_PNG" --out "$ICONSET_DIR/icon_16x16@2x.png" >/dev/null
/usr/bin/sips -s format png -z 32 32     "$BASE_PNG" --out "$ICONSET_DIR/icon_32x32.png" >/dev/null
/usr/bin/sips -s format png -z 64 64     "$BASE_PNG" --out "$ICONSET_DIR/icon_32x32@2x.png" >/dev/null
/usr/bin/sips -s format png -z 128 128   "$BASE_PNG" --out "$ICONSET_DIR/icon_128x128.png" >/dev/null
/usr/bin/sips -s format png -z 256 256   "$BASE_PNG" --out "$ICONSET_DIR/icon_128x128@2x.png" >/dev/null
/usr/bin/sips -s format png -z 256 256   "$BASE_PNG" --out "$ICONSET_DIR/icon_256x256.png" >/dev/null
/usr/bin/sips -s format png -z 512 512   "$BASE_PNG" --out "$ICONSET_DIR/icon_256x256@2x.png" >/dev/null
/usr/bin/sips -s format png -z 512 512   "$BASE_PNG" --out "$ICONSET_DIR/icon_512x512.png" >/dev/null
cp "$BASE_PNG" "$ICONSET_DIR/icon_512x512@2x.png"

iconutil -c icns "$ICONSET_DIR" -o "$RES_DIR/AppIcon.icns" 2>/dev/null || \
/usr/bin/python3 - "$ICONSET_DIR" "$RES_DIR/AppIcon.icns" <<'PY'
import struct, sys
from pathlib import Path

iconset = Path(sys.argv[1])
out_icns = Path(sys.argv[2])
mapping = [
    (b"icp4", iconset / "icon_16x16.png"),
    (b"ic11", iconset / "icon_16x16@2x.png"),
    (b"icp5", iconset / "icon_32x32.png"),
    (b"ic12", iconset / "icon_32x32@2x.png"),
    (b"ic07", iconset / "icon_128x128.png"),
    (b"ic13", iconset / "icon_128x128@2x.png"),
    (b"ic08", iconset / "icon_256x256.png"),
    (b"ic14", iconset / "icon_256x256@2x.png"),
    (b"ic09", iconset / "icon_512x512.png"),
    (b"ic10", iconset / "icon_512x512@2x.png"),
]
chunks = []
for tag, path in mapping:
    data = path.read_bytes()
    chunks.append(struct.pack(">4sI", tag, len(data) + 8) + data)
body = b"".join(chunks)
out_icns.write_bytes(struct.pack(">4sI", b"icns", len(body) + 8) + body)
PY

cat > "$APP_DIR/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>${APP_NAME}</string>
    <key>CFBundleDisplayName</key>
    <string>${APP_NAME}</string>
    <key>CFBundleIdentifier</key>
    <string>com.ycechung.compresi</string>
    <key>CFBundleVersion</key>
    <string>${VERSION}</string>
    <key>CFBundleShortVersionString</key>
    <string>${VERSION}</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleExecutable</key>
    <string>${APP_NAME}</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon.icns</string>
    <key>LSMinimumSystemVersion</key>
    <string>13.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>CompresiRepoPath</key>
    <string>${ROOT}</string>
</dict>
</plist>
PLIST

codesign --force --deep --sign - "$APP_DIR" >/dev/null 2>&1 || true
touch "$APP_DIR"

APP_SIZE="$(du -sh "$APP_DIR" | awk '{print $1}')"
echo "==> Built: $APP_DIR ($APP_SIZE)"

if [ "$INSTALL" -eq 1 ]; then
  INSTALL_DIR="${INSTALL_DIR:-$HOME/Applications}"
  mkdir -p "$INSTALL_DIR"
  rm -rf "$INSTALL_DIR/${APP_NAME}.app"
  cp -R "$APP_DIR" "$INSTALL_DIR/${APP_NAME}.app"
  touch "$INSTALL_DIR/${APP_NAME}.app"
  echo "==> Installed: $INSTALL_DIR/${APP_NAME}.app"
fi

if [ "$OPEN_AFTER" -eq 1 ]; then
  open "$APP_DIR"
fi
