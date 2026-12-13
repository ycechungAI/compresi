"""Regression tests for build/test scripts, macOS app PATH/icon, and Failures tab."""

import plistlib
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]


def test_build_and_test_scripts_augment_homebrew_and_ffmpeg_full_path() -> None:
    required_fragments = (
        "$HOME/homebrew/opt/ffmpeg-full/bin",
        "/opt/homebrew/opt/ffmpeg-full/bin",
        "$HOME/homebrew/bin",
        "/opt/homebrew/bin",
        "/usr/local/bin",
    )
    for script_name in ("build.sh", "test.sh", "run.sh"):
        text = (ROOT / script_name).read_text(encoding="utf-8")
        for frag in required_fragments:
            assert frag in text, f"{script_name} is missing PATH entry {frag}"


def test_test_sh_auto_installs_dependencies_via_build_sh_dev() -> None:
    text = (ROOT / "test.sh").read_text(encoding="utf-8")
    assert "./build.sh --dev" in text
    assert "./build.sh --check" in text


def test_macos_app_augments_path_for_homebrew_and_login_shell() -> None:
    swift = (ROOT / "macos" / "CompresiApp.swift").read_text(encoding="utf-8")
    for frag in (
        r"\(home)/homebrew/opt/ffmpeg-full/bin",
        "/opt/homebrew/opt/ffmpeg-full/bin",
        r"\(home)/homebrew/bin",
        "/opt/homebrew/bin",
        "/usr/local/bin",
        "loginShellPaths",
    ):
        assert frag in swift, f"CompresiApp.swift is missing PATH detection fragment: {frag}"


def test_macos_app_failures_tab_layout_and_block_capture() -> None:
    swift = (ROOT / "macos" / "CompresiApp.swift").read_text(encoding="utf-8")
    # NSTabViewItem.view needs frame-based autoresizing, not Auto Layout.
    assert "scroll.translatesAutoresizingMaskIntoConstraints = true" in swift
    assert "scroll.autoresizingMask = [.width, .height]" in swift
    # Pytest failure blocks and tracebacks must be captured into the Failures tab.
    assert "capturingFailureBlock" in swift
    assert "=== FAILURES ===" in swift
    assert "appendFailureDetail" in swift
    # Live video encoding progress % updates must refresh activeItems in the Running tab.
    assert 'trimmed.hasPrefix("[progress] ")' in swift


def test_build_app_script_generates_complete_icns_via_iconutil() -> None:
    script = (ROOT / "macos" / "build_app.sh").read_text(encoding="utf-8")
    assert "iconutil -c icns" in script
    for size_name in (
        "icon_16x16.png",
        "icon_16x16@2x.png",
        "icon_32x32.png",
        "icon_32x32@2x.png",
        "icon_128x128.png",
        "icon_128x128@2x.png",
        "icon_256x256.png",
        "icon_256x256@2x.png",
        "icon_512x512.png",
        "icon_512x512@2x.png",
    ):
        assert size_name in script, f"macos/build_app.sh is missing {size_name}"


def test_built_app_bundle_has_valid_icon_when_present() -> None:
    app_dir = ROOT / "dist" / "Compresi.app"
    if not app_dir.exists():
        pytest.skip("dist/Compresi.app not built yet")
    plist_path = app_dir / "Contents" / "Info.plist"
    assert plist_path.is_file()
    info = plistlib.loads(plist_path.read_bytes())
    icon_file = info.get("CFBundleIconFile", "")
    assert icon_file.startswith("AppIcon")
    icns_name = icon_file if icon_file.endswith(".icns") else f"{icon_file}.icns"
    icns_path = app_dir / "Contents" / "Resources" / icns_name
    assert icns_path.is_file(), f"Missing bundle icon: {icns_path}"
    header = icns_path.read_bytes()[:4]
    assert header == b"icns", f"Invalid .icns header in {icns_path}: {header!r}"
