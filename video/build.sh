#!/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
DIST_DIR="$ROOT_DIR/dist"
APP_NAME="PSP Video Converter"
APP_DIR="$DIST_DIR/$APP_NAME.app"
CONTENTS_DIR="$APP_DIR/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"
ASSETS_DIR="$ROOT_DIR/assets"
ICON_PNG="$ASSETS_DIR/icon.png"

mkdir -p "$DIST_DIR" "$ASSETS_DIR"

# 1. Generate a crisp 1024x1024 macOS/Linux 'P' app icon if assets/icon.png does not exist
if [ ! -f "$ICON_PNG" ]; then
    echo "Generating 1024x1024 'P' app icon at $ICON_PNG..."
    /usr/bin/swift - "$ICON_PNG" <<'SWIFT'
import AppKit
import CoreGraphics
import Foundation

let outPath = CommandLine.arguments[1]
let size: CGFloat = 1024
let rect = CGRect(x: 0, y: 0, width: size, height: size)

guard let rep = NSBitmapImageRep(
    bitmapDataPlanes: nil,
    pixelsWide: Int(size),
    pixelsHigh: Int(size),
    bitsPerSample: 8,
    samplesPerPixel: 4,
    hasAlpha: true,
    isPlanar: false,
    colorSpaceName: .deviceRGB,
    bytesPerRow: 0,
    bitsPerPixel: 0
) else {
    fputs("Failed to create bitmap\n", stderr)
    exit(1)
}

NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
let ctx = NSGraphicsContext.current!.cgContext

ctx.clear(rect)

let inset: CGFloat = 64
let cardRect = rect.insetBy(dx: inset, dy: inset)
let cornerRadius: CGFloat = 210
let cardPath = NSBezierPath(roundedRect: cardRect, xRadius: cornerRadius, yRadius: cornerRadius)

ctx.saveGState()
cardPath.addClip()

let colors = [
    NSColor(calibratedRed: 0.06, green: 0.11, blue: 0.24, alpha: 1.0).cgColor,
    NSColor(calibratedRed: 0.10, green: 0.28, blue: 0.62, alpha: 1.0).cgColor,
    NSColor(calibratedRed: 0.18, green: 0.52, blue: 0.96, alpha: 1.0).cgColor,
] as CFArray
let locations: [CGFloat] = [0.0, 0.55, 1.0]
let colorSpace = CGColorSpaceCreateDeviceRGB()
if let grad = CGGradient(colorsSpace: colorSpace, colors: colors, locations: locations) {
    ctx.drawLinearGradient(
        grad,
        start: CGPoint(x: cardRect.minX, y: cardRect.minY),
        end: CGPoint(x: cardRect.maxX, y: cardRect.maxY),
        options: []
    )
}

// Smooth top-left sheen (startRadius = 0 so no center dot artifact)
let glossColors = [
    NSColor(calibratedWhite: 1.0, alpha: 0.20).cgColor,
    NSColor(calibratedWhite: 1.0, alpha: 0.0).cgColor,
] as CFArray
if let gloss = CGGradient(colorsSpace: colorSpace, colors: glossColors, locations: [0.0, 1.0]) {
    ctx.drawRadialGradient(
        gloss,
        startCenter: CGPoint(x: size * 0.30, y: size * 0.78),
        startRadius: 0,
        endCenter: CGPoint(x: size * 0.35, y: size * 0.74),
        endRadius: size * 0.58,
        options: []
    )
}
ctx.restoreGState()

NSColor(calibratedWhite: 1.0, alpha: 0.18).setStroke()
cardPath.lineWidth = 8
cardPath.stroke()

let shadow = NSShadow()
shadow.shadowColor = NSColor(calibratedWhite: 0.0, alpha: 0.38)
shadow.shadowOffset = NSSize(width: 0, height: -14)
shadow.shadowBlurRadius = 26

let font = NSFont.systemFont(ofSize: 640, weight: .heavy)
let attrs: [NSAttributedString.Key: Any] = [
    .font: font,
    .foregroundColor: NSColor.white,
    .shadow: shadow,
]
let letter = NSAttributedString(string: "P", attributes: attrs)
let textSize = letter.size()
let textOrigin = CGPoint(
    x: (size - textSize.width) / 2.0 + 10.0,
    y: (size - textSize.height) / 2.0 - 16.0
)
letter.draw(at: textOrigin)

NSGraphicsContext.restoreGraphicsState()

guard let pngData = rep.representation(using: .png, properties: [:]) else {
    fputs("Failed to encode PNG\n", stderr)
    exit(1)
}
try pngData.write(to: URL(fileURLWithPath: outPath))
SWIFT
fi

TMP_WORK="$(mktemp -d)"
trap 'rm -rf "$TMP_WORK"' EXIT

# 2. Build macOS AppIcon.icns and dist/PSP Video Converter.app
rm -rf "$APP_DIR"
mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

for px in 32 64 128 256 512 1024; do
    /usr/bin/sips -s format png -z "$px" "$px" "$ICON_PNG" --out "$TMP_WORK/icon_${px}.png" >/dev/null
done

/usr/bin/python3 - "$TMP_WORK" "$RESOURCES_DIR/AppIcon.icns" <<'PY'
import struct, sys
from pathlib import Path

tmp = Path(sys.argv[1])
out_icns = Path(sys.argv[2])

# Standard Apple PNG-embedded ICNS chunks
mapping = [
    (b"ic11", tmp / "icon_32.png"),   # 16x16@2x
    (b"ic12", tmp / "icon_64.png"),   # 32x32@2x
    (b"ic07", tmp / "icon_128.png"),  # 128x128
    (b"ic08", tmp / "icon_256.png"),  # 256x256
    (b"ic13", tmp / "icon_256.png"),  # 128x128@2x
    (b"ic09", tmp / "icon_512.png"),  # 512x512
    (b"ic14", tmp / "icon_512.png"),  # 256x256@2x
    (b"ic10", tmp / "icon_1024.png"), # 512x512@2x
]

chunks = []
for tag, path in mapping:
    data = path.read_bytes()
    chunks.append(struct.pack(">4sI", tag, len(data) + 8) + data)

body = b"".join(chunks)
out_icns.write_bytes(struct.pack(">4sI", b"icns", len(body) + 8) + body)
PY

cat > "$CONTENTS_DIR/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>PSP Video Converter</string>
    <key>CFBundleDisplayName</key>
    <string>PSP Video Converter</string>
    <key>CFBundleIdentifier</key>
    <string>com.local.psp-video-converter</string>
    <key>CFBundleVersion</key>
    <string>1.0.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0.0</string>
    <key>CFBundleExecutable</key>
    <string>PSP Video Converter</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>LSMinimumSystemVersion</key>
    <string>11.0</string>
</dict>
</plist>
PLIST

cat > "$MACOS_DIR/$APP_NAME" <<'LAUNCHER'
#!/bin/bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
PARENT_DIR="$(cd "$APP_DIR/.." && pwd)"
GRANDPARENT_DIR="$(cd "$PARENT_DIR/.." && pwd)"
RESOURCES_DIR="$APP_DIR/Contents/Resources"

export PATH="$HOME/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/opt/ffmpeg-full/bin:/usr/local/opt/ffmpeg-full/bin:$HOME/homebrew/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

if [ -f "$PARENT_DIR/psp_converter_gui.py" ]; then
    SCRIPT_DIR="$PARENT_DIR"
elif [ -f "$GRANDPARENT_DIR/psp_converter_gui.py" ]; then
    SCRIPT_DIR="$GRANDPARENT_DIR"
else
    SCRIPT_DIR="$RESOURCES_DIR"
fi

PYTHON_BIN=""
for candidate in \
    "$HOME/homebrew/bin/python3" \
    "/opt/homebrew/bin/python3" \
    "/usr/local/bin/python3" \
    "/usr/bin/python3" \
    "$(command -v python3 2>/dev/null || true)"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
        if "$candidate" -c "import tkinter" >/dev/null 2>&1; then
            PYTHON_BIN="$candidate"
            break
        fi
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    PYTHON_BIN="$(command -v python3 || echo /usr/bin/python3)"
fi

cd "$SCRIPT_DIR"
exec "$PYTHON_BIN" "$SCRIPT_DIR/psp_converter_gui.py" >> /tmp/psp_converter_app.log 2>&1
LAUNCHER

chmod +x "$MACOS_DIR/$APP_NAME"
cp "$ROOT_DIR/psp_converter.py" "$ROOT_DIR/psp_converter_gui.py" "$RESOURCES_DIR/"
/usr/bin/plutil -lint "$CONTENTS_DIR/Info.plist" >/dev/null
touch "$APP_DIR"
echo "Built macOS app: $APP_DIR"

# 3. Build equivalent Linux desktop app bundles for both x86_64 and arm64 (aarch64)
build_linux_bundle() {
    local ARCH="$1"
    local STAGE_DIR="$DIST_DIR/linux-$ARCH/psp-video-converter"
    local TARBALL="$DIST_DIR/psp-video-converter-linux-$ARCH.tar.gz"

    rm -rf "$DIST_DIR/linux-$ARCH" "$TARBALL"
    mkdir -p "$STAGE_DIR/convert" "$STAGE_DIR/done"

    cp "$ROOT_DIR/psp_converter.py" "$ROOT_DIR/psp_converter_gui.py" "$STAGE_DIR/"
    cp "$TMP_WORK/icon_256.png" "$STAGE_DIR/icon.png"

    cat > "$STAGE_DIR/psp-video-converter" <<'LINUX_LAUNCHER'
#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"

# Check Python 3 + tkinter + ffmpeg and install missing system packages if needed
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "import tkinter" >/dev/null 2>&1 || ! command -v ffmpeg >/dev/null 2>&1; then
    echo "Checking required dependencies (python3, tkinter, ffmpeg)..."
    if command -v apt-get >/dev/null 2>&1; then
        sudo apt-get update && sudo apt-get install -y python3 python3-tk ffmpeg
    elif command -v dnf >/dev/null 2>&1; then
        sudo dnf install -y python3 python3-tkinter ffmpeg
    elif command -v pacman >/dev/null 2>&1; then
        sudo pacman -S --noconfirm python tk ffmpeg
    fi
fi

cd "$APP_DIR"
exec python3 "$APP_DIR/psp_converter_gui.py" "$@"
LINUX_LAUNCHER
    chmod +x "$STAGE_DIR/psp-video-converter"

    cat > "$STAGE_DIR/psp-video-converter.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=PSP Video Converter
Comment=Convert videos to Sony PSP 480x272 MP4 format
Exec=psp-video-converter
Icon=psp-video-converter
Terminal=false
Categories=AudioVideo;Video;AudioVideoEditing;
DESKTOP

    cat > "$STAGE_DIR/install.sh" <<'INSTALLER'
#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICONS_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"

mkdir -p "$BIN_DIR" "$APPS_DIR" "$ICONS_DIR"
ln -sf "$APP_DIR/psp-video-converter" "$BIN_DIR/psp-video-converter"
cp "$APP_DIR/icon.png" "$ICONS_DIR/psp-video-converter.png"

sed "s|^Exec=.*|Exec=$APP_DIR/psp-video-converter|" "$APP_DIR/psp-video-converter.desktop" \
    > "$APPS_DIR/psp-video-converter.desktop"
chmod +x "$APPS_DIR/psp-video-converter.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

echo "Installed PSP Video Converter desktop app!"
echo "Launch it from your Applications menu or run: $APP_DIR/psp-video-converter"
INSTALLER
    chmod +x "$STAGE_DIR/install.sh"

    echo "linux-$ARCH" > "$STAGE_DIR/ARCH"

    tar -czf "$TARBALL" -C "$DIST_DIR/linux-$ARCH" "psp-video-converter"
    echo "Built Linux ($ARCH) bundle: $TARBALL"
}

build_linux_bundle "x86_64"
build_linux_bundle "arm64"
