# compresi

compresi compresses four kinds of files, in four independent pipelines:

- **Audio:** converts music to the smallest fully standard MP3 that sounds as good as a 128 kbps CBR encode (`--effort max` targets 64 kbps). Non-music audio (podcasts, voice memos, sound effects) is skipped by a music gate. LAME VBR/ABR candidates are scored with ViSQOL v3 plus treble and stereo guards.
- **Images (v0.3):** writes every image at the highest quality that fits a hard **1 MB (1,000,000 bytes)** budget (`--effort max` targets **300 KB**), downscaling only when needed. Alpha and ICC survive; EXIF/XMP/IPTC are dropped.
- **PDFs (v0.4):** compresses PDFs on macOS using a native `PDFKit`/`Quartz` Swift helper compiled automatically on first use (no extra Python or Homebrew PDF dependencies). Effort presets tune quality and DPI (`fast`: 0.75 / 200 DPI, `normal`: 0.55 / 150 DPI, `max`: 0.35 / 110 DPI), with passthrough when output is not smaller and clean skipping of encrypted or invalid PDFs.
- **Video (v0.4.2):** converts videos to compact H.264 + AAC-LC `.mp4` using the `convertpsp` engine (also included standalone under `video/`), with resolution presets (`psp` 480×272, `480pw`, `480p`, `480pd`, `720p`, `720pw`), automatic English subtitle burn-in (external `.ass`/`.srt` or embedded text/image tracks), and 120-minute auto-splitting.

**Source files are never modified.** Outputs go to a separate folder, are validated before being written, and are installed atomically.

> Status: **v0.4.3**. Images, PDFs, audio, video, and the native macOS GUI app are all wired. `./run.sh` launches the GUI app directly on macOS. The Python package and CLI are still named `audioconvert`.

<p align="center">
  <img src="docs/screenshot.png" alt="Compresi macOS app" width="520" />
</p>

---

## 1. Fresh-clone setup (macOS)

```bash
git clone https://github.com/ycechungAI/compresi.git
cd compresi
./build.sh
```

`build.sh` is idempotent — safe to re-run. It:

- installs missing Homebrew tools (`ffmpeg`, `lame`, `mpg123`, `mp3val`) and `uv`;
- installs Python 3.13 and pins it in `.python-version`;
- runs `uv sync --all-extras --locked` — includes the CED music gate extras;
- finishes with `audioconvert doctor` (exit 3 means a required tool/dependency is missing).

PDF compression and the native macOS app use Apple's built-in `swiftc` (Xcode Command Line Tools: `xcode-select --install`).

Other modes:

```bash
./build.sh --check    # report problems without changing anything
./build.sh --update   # upgrade tools/packages; rolls the package upgrade back if tests fail
```

If Homebrew is missing, install it from https://brew.sh first.

---

## 2. Everyday use

### macOS App (GUI) — recommended

Just run `./run.sh` — on macOS it automatically builds `dist/Compresi.app` (on first run or after updates) and opens the native GUI:

```bash
./run.sh                          # builds (if needed) and launches Compresi.app
./run.sh --rebuild                # force-rebuilds dist/Compresi.app and opens it
./run.sh --install                # installs to ~/Applications/Compresi.app (no admin required) and opens it
```

In the app: choose **Pictures**, **PDF**, **Audio**, **Video**, or **All (Pictures + PDF + Audio + Video)**, pick a **Video** resolution preset when converting video, optionally adjust **Effort** (`Fast` / `Normal` / `Max`) or check **Offline gate (heuristic)** for torch-free/offline audio runs, select 1 file, multiple files, or a folder (or drag and drop), optionally pick an output folder, and click **Run**. You can **Pause** a running task and **Resume** it later—even after closing and reopening Compresi—with live **Running**, **Normal**, and **Failures** log tabs. Click **Debug** to run `./build.sh` followed by `./test.sh` with live output.

### CLI wrapper (optional)

```bash
./run.sh --cli                    # interactive terminal prompts (images / pdf / audio / video / all)
./run.sh ~/Videos --media video   # folder (recursive) — add --media images|pdf|audio|video|auto
./run.sh song.flac -o ~/Desktop   # single file
./run.sh --help
```

### Direct CLI

**You must pass `--media`** — the default is `audio`.

```bash
# Images: folder, recursive, 4 workers
uv run audioconvert convert ~/Pictures/Photos -o ~/Pictures/out --media images -r -j 4

# PDFs: folder, recursive, default 150 DPI / 0.55 quality (or --effort max for 110 DPI / 0.35)
uv run audioconvert convert ~/Documents/Scans -o ~/Documents/out --media pdf -r -j 4

# Video: PSP 480x272 H.264/AAC MP4 with automatic English subtitle burn-in & 120m splitting
uv run audioconvert convert ~/Videos -o ~/Videos_out --media video -r -j 2

# Video at 720p widescreen without subtitle burn-in
uv run audioconvert convert movie.mkv -o ~/Desktop --media video --video-resolution 720pw --no-video-subtitles

# Audio: default CED gate (first run downloads the pinned model weights)
uv run audioconvert convert ~/Music/Album -o ~/Music_mp3 --media audio

# Audio without torch / without internet: use the heuristic gate
uv run audioconvert convert ~/Music/Album -o ~/Music_mp3 --media audio --classifier heuristic

# All: images → PDFs → audio → video
uv run audioconvert convert ~/Library -o ~/compressed --media auto -r -j 4

# Preview without writing outputs
uv run audioconvert convert ~/Pictures/Photos --media images -r --dry-run
```

Useful options (full list in `spec.md` §4.2 or `uv run audioconvert convert --help`):

| Option | Meaning |
|---|---|
| `-o, --output PATH` | Output folder (default: next to a file, `<FOLDER>_mp3` for audio or `<FOLDER>_compressed` for images/pdf/video/auto). |
| `-r, --recursive` | Descend into subfolders. |
| `--media audio\|images\|pdf\|video\|auto` | Which pipeline(s) to run. `auto` runs images → PDFs → audio → video. |
| `--effort fast\|normal\|max` | Search/compression effort for all pipelines (default `normal`). |
| `-j, --jobs N` | Parallel workers (all pipelines). |
| `--image-format jpeg\|png\|webp` | Image output format (alpha/palette sources keep PNG/WebP). |
| `--image-width`, `--image-height` | Explicit image output dimensions (aspect ratio preserved if only one is given). |
| `--image-min-side PX` | Smallest allowed longest side when downscaling images (default 1024). |
| `--pdf-quality 0.1..1.0` | Override PDF image re-compression quality (defaults: 0.75 / 0.55 / 0.35 by effort). |
| `--pdf-dpi 36..600` | Override maximum PDF raster DPI (defaults: 200 / 150 / 110 by effort). |
| `--video-resolution psp\|480pw\|480p\|480pd\|720p\|720pw` | Video output preset (default `psp` 480×272). |
| `--video-scale-mode pad\|crop\|stretch` | Video aspect ratio scaling mode (default `pad`). |
| `--video-crf 0..51`, `--video-preset STR` | Override FFmpeg x264 CRF and preset (defaults by effort: `fast`/26, `slow`/24, `slower`/26). |
| `--video-max-part-minutes MIN` | Split videos longer than this into parts (default `120`, `0` disables). |
| `--video-subtitles / --no-video-subtitles` | Auto-burn external `.ass`/`.srt` or embedded English subtitles (default on). |
| `--report PATH` | Write the JSON report there instead of the default. |
| `--overwrite`, `--force` | Replace an existing target / ignore the resume manifest. |
| `--classifier ced\|heuristic` | CED-mini (needs ML extras + one-time download) or the torch-free fallback. |

Outputs: audio becomes lowercase `.mp3`; image re-encodes use `.jpg`/`.png`/`.webp`; PDFs stay `.pdf` (writing `<name>_compressed.pdf` when outputting alongside the source without `--overwrite`); videos become `.mp4` (or `_part1.mp4`, `_part2.mp4`, … when split); passthrough files keep their suffix. The state folder `OUT/.audioconvert/` holds the SQLite manifest, compiled PDF helper binary, temporary files, and default report. Re-running the same command skips up-to-date files as `SKIPPED_UP_TO_DATE`.

### Standalone PSP Video Converter (`video/`)

The original `convertpsp` standalone CLI and GUI are also preserved in `video/` (see [video/README.md](video/README.md)) if you want to run `python3 video/psp_converter.py` or build the standalone PSP app via `video/build.sh`.

---

## 3. Verify after a dependency upgrade (Dependabot)

Always validate the new lockfile before pushing. The one-command check is:

```bash
./test.sh            # build.sh --check, ruff, format check, mypy, fast tests, CLI help
./test.sh --smoke    # all of the above + real image and audio conversions
./test.sh --all-tests
```

`--smoke` generates a temporary photo and WAV, compresses them, asserts the image was actually compressed to **≤ 1 MB**, asserts an MP3 was written, and compares source hashes before/after. It uses the heuristic audio gate, so no model download or network is needed. It is the fastest way to tell whether a dependency bump broke compresi.

### Fixing a Dependabot alert (example: transitive setuptools)

```bash
# 1. See what is vulnerable and which version fixes it
gh api repos/ycechungAI/compresi/dependabot/alerts \
  --jq '.[] | {package: .dependency.package.name,
               vulnerable: .security_advisory.vulnerabilities[0].vulnerable_version_range,
               patched: .security_advisory.vulnerabilities[0].first_patched_version.identifier}'

# 2. Upgrade just that package in the lockfile
uv lock --upgrade-package setuptools
uv sync --all-extras --locked

# 3. Verify compresi still works
./test.sh --smoke

# 4. Commit and push
git add uv.lock CHANGELOG.md && git commit -m "security: upgrade setuptools" && git push
```

For a general upgrade use `./build.sh --update` (it runs the fast tests and rolls `uv.lock` back if they fail). GitHub rescans the pushed lockfile asynchronously, so the alert may stay open for a while; if the locked version is at or above `first_patched_version`, it is fixed and can be dismissed as such.

### Manual checks (same as `test.sh` without the smoke)

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src
uv run pytest -m "not ml and not slow" -q
./build.sh --check
```

---

## 4. Troubleshooting

- **`swiftc not found (install Xcode Command Line Tools for PDFs)`** — PDF compression and `Compresi.app` need Apple's `swiftc`. Run `xcode-select --install`.
- **`audioconvert convert: torch/transformers … uv sync --all-extras`** — the default CED gate needs the ML extras. Run `./build.sh`, or pass `--classifier heuristic`.
- **CED model unavailable / Hugging Face unreachable** — the one-time pinned-weight download needs internet. Use `--classifier heuristic` offline. The loader prints this hint instead of a traceback.
- **`Required dependencies missing` from doctor** — a Homebrew tool is absent or broken; re-run `./build.sh`.
- **A file was not converted** — check the JSON report's `status`/`error`; common reasons are `skipped_not_music`, `skipped_animated_image`, `skipped_encrypted_pdf`, `skipped_not_pdf`, `skipped_up_to_date`, or a shortfall where the 1 MB cap and quality floor could not both be met.

---

## 5. Roadmap

- **v0.3.0**: image compression to a 1 MB budget, `--media audio|images|auto`, image size/format options, and the audio pipeline.
- **v0.4.0 – v0.4.2**: native macOS GUI app (`Compresi.app`) with pause/resume and live tabbed logging, `--effort max` targets, native macOS PDF compression (`--media pdf`), `./run.sh` launching the GUI by default, and full `convertpsp` video conversion integration (`--media video`, `video/` standalone folder, and GUI video preset picker).
- **Planned**: cross-platform standalone bundles (Windows and Linux) and file-size filters.

---

## 6. Documents

- [spec.md](spec.md) — what to build; the source of truth (§22 is the image pipeline).
- [todo.md](todo.md) — phased task list and gates.
- [docs/facts.md](docs/facts.md) — measured facts (F16–F21 are the image measurements).
- [docs/decisions.md](docs/decisions.md) — decision log (D-014–D-017 cover v0.3).
- [CHANGELOG.md](CHANGELOG.md) — release notes.
- [agents.md](agents.md) — how AI coding agents work on this repo.
