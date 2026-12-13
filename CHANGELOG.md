# Changelog

## 0.4.3 — 2026-12-13

**Fixed & Improved**
- `test.sh` now automatically installs/repairs dependencies via `./build.sh --dev` (while `--check` remains read-only); `build.sh`, `test.sh`, and `run.sh` append Homebrew and `ffmpeg-full` fallback directories to `PATH`.
- Fixed `Compresi.app` installed in `~/Applications/` not detecting `ffmpeg`/`ffprobe` by augmenting `PATH` with `~/homebrew/opt/ffmpeg-full/bin`, `~/homebrew/bin`, standard Homebrew prefixes, and login-shell `PATH`, plus Python fallbacks in `src/audioconvert/video/pipeline.py`.
- Converted videos now append their resolution suffix (`_psp`, `_480pw`, `_480p`, `_480pd`, `_720p`, `_720pw`) before `.mp4` (and `_PartN_<res>.mp4` when split).
- Restored live per-file encoding progress `%`, speed, and ETA in the macOS **Running** tab by emitting `[progress]` lines directly to `stderr` from worker processes and updating active items in-place in `CompresiApp.swift`.
- Fixed the macOS **Failures** tab layout (`NSTabViewItem.view` autoresizing) and added full failure/traceback block capture.
- Fixed the missing `Compresi.app` icon by generating a complete 10-size `AppIcon.icns` (`iconutil` + full 10-chunk ICNS fallback) and explicitly loading it on launch.
- Fixed `mypy` `ToolError` signatures in `video/pipeline.py` and `pdf/pipeline.py`, updated unit tests (`test_config.py`, `test_models.py`, `test_runsh.py`, `test_pdf.py`, `test_video.py`), and added regression tests (`tests/unit/test_packaging_and_gui.py`).

## 0.4.2 — 2026-12-09

**Added — Video Conversion (ported from `convertpsp`)**
- Added the full standalone `convertpsp` project under `video/` (`psp_converter.py`, `psp_converter_gui.py`, `build.sh`, `README.md`, `assets/icon.png`).
- Integrated video conversion natively into `compresi` (`src/audioconvert/video/pipeline.py`, `--media video`, and `--media auto`: images → PDFs → audio → video) with the exact same FFmpeg H.264 + AAC-LC MP4 engine, resolution presets (`psp`, `480pw`, `480p`, `480pd`, `720p`, `720pw`), English subtitle burn-in (external `.ass`/`.srt` and embedded text/image subs), and 120-minute auto-splitting.
- Preserves `compresi`'s non-destructive source guarantee (never modifies or deletes originals; temp files stay in `OUT/.audioconvert/tmp`, verified by SHA-256) with SQLite resume caching (`video_files`), Rich/JSON reporting, and unit tests (`tests/unit/test_video.py`).
- Updated the native macOS GUI (`Compresi.app`) with **Video** and **All (Pictures + PDF + Audio + Video)** modes plus a **Video** resolution preset dropdown, and updated `./run.sh --cli` prompts.

## 0.4.1 — 2026-12-09

- `./run.sh` now launches the native macOS GUI (`Compresi.app`) by default, automatically building or rebuilding it when sources change (`--rebuild` and `--install` supported; `--cli` or passing a path still invokes the CLI).

## 0.4.0 — 2026-12-09

**Added — PDFs**
- `--media pdf` and `--media auto` (images → PDFs → audio) now compress `.pdf` files using a native macOS `PDFKit`/`Quartz` Swift helper (`src/audioconvert/pdf/pdf_compress.swift`) compiled once into the state folder via `swiftc`.
- Effort presets (`fast`: 0.75 / 200 DPI, `normal`: 0.55 / 150 DPI, `max`: 0.35 / 110 DPI) plus `--pdf-quality` and `--pdf-dpi` CLI overrides.
- Passthrough when compressed output is not smaller, clean skipping of encrypted or invalid PDFs, SQLite resume manifest support, source SHA-256 integrity checks, JSON/Rich reporting, and unit tests (`tests/unit/test_pdf.py`).
- Default output folder suffix is now `_compressed` for `images`, `pdf`, and `auto` (and `_mp3` for `audio`).

**Added — macOS GUI & Audio**
- Native macOS app (`macos/CompresiApp.swift`) now supports **Pictures**, **PDF**, **Audio**, and **All (Pictures + PDF + Audio)**, live tabbed logging, pause/resume across restarts, and `--effort max` targets.
- Fixed positive lag indexing and quiet/speech fallback in audio alignment (`align()`).

## 0.3.0 — 2026-11-22

First release with both media pipelines wired into one CLI. Earlier plans called the image work
"v0.2" and the picker/standalone phase "v0.3"; decision D-017 fixes the shipped name at 0.3.0.

**Added — images**
- `--media images|audio|auto` selects the pipeline; `auto` processes every image before any audio and reports image rows first.
- Image optimiser: every image is encoded as close to **1,000,000 bytes** as possible without exceeding it, at the highest quality that passes mean tile SSIM ≥ 0.98, p10 ≥ 0.95 and PSNR ≥ 35 dB (D-015). Downscaling is aspect-ratio preserving with a 1024 px longest-side floor; alpha and ICC are preserved.
- `--image-format`, `--image-width`, `--image-height`, `--image-min-side`, `--effort`, `-j`, `--report`, `--dry-run`, `--force` for images.
- Image manifest with resume (`SKIPPED_UP_TO_DATE`), atomic writes, V-I1–V-I6 validation and JSON reports.
- Local full-corpus check (F21): 57 images, 241 MB → 53.7 MB, all outputs ≤ 1 MB, sources byte-identical.

**Added — audio**
- CED-mini music gate at the pinned revision (requires `uv sync --all-extras` and a one-time model download) with a torch-free `--classifier heuristic` fallback.
- LAME VBR/ABR search scored by ViSQOL v3 with HF and stereo guards (spec §8), plus CBR128 size bound, strict ffmpeg/mpg123 validation, ID3v2.3 tags with zero padding and cover-art shrinking.
- Audio files are now processed by the runner (stages B1 images → B2 audio) and included in the JSON report.

**Notes / limits**
- The picker, file-size filter and standalone apps (todo P12) are not built.
- CED weights could not be downloaded in the build sandbox (no Hugging Face access); the heuristic path was verified end to end. The loader now gives a clear install/network hint when the model is unavailable.
- Fast test suite: 356 tests pass; `ruff`, `ruff format --check` and `mypy src` clean.
- The transitive `setuptools` dependency was upgraded from 84.0.0 to 84.2.1, which patches the low-severity `namespace_packages.txt` advisory that Dependabot flagged on the default branch.
- Added `test.sh`: after a dependency bump it runs lint, format, types, fast tests, `doctor`, CLI help and (with `--smoke`) real image/audio conversions on generated fixtures, checking the 1 MB cap and source integrity.
