# compresi

compresi compresses two kinds of files, in two independent pipelines:

- **Audio:** converts music to the smallest fully standard MP3 that sounds as good as a 128 kbps CBR encode. Non-music audio (podcasts, voice memos, sound effects) is skipped by a music gate. LAME VBR/ABR candidates are scored with ViSQOL v3 plus treble and stereo guards.
- **Images (v0.3):** writes every image at the highest quality that fits a hard **1 MB (1,000,000 bytes)** budget, downscaling only when needed. Alpha and ICC survive; EXIF/XMP/IPTC are dropped.

**Source files are never modified.** Outputs go to a separate folder, are validated before being written, and are installed atomically.

> Status: **v0.3.0**. Both pipelines are wired. The Python package and CLI are still named `audioconvert`.

---

## 1. Fresh-clone setup (macOS)

```bash
git clone https://github.com/ycechungAI/compresi.git
cd compresi
./build.sh
```

`build.sh` is idempotent — safe to re-run. It:

- installs missing Homebrew tools (`ffmpeg`, `lame`, `mpg123`, `mp3val`) and `uv`;
- installs Python 3.13 (the system Python 3.15 has no torch wheels) and pins it in `.python-version`;
- runs `uv sync --all-extras --locked` — includes the CED music gate extras;
- finishes with `audioconvert doctor` (exit 3 means a required tool/dependency is missing).

Other modes:

```bash
./build.sh --check    # report problems without changing anything
./build.sh --update   # upgrade tools/packages; rolls the package upgrade back if tests fail
```

If Homebrew is missing, install it from https://brew.sh first.

---

## 2. Everyday use

### macOS App (GUI)

Build and launch the compact native macOS app (no extra GUI dependencies; uses macOS's built-in `swiftc`):

```bash
./macos/build_app.sh --open      # builds dist/Compresi.app (~416 KB) and opens it
./macos/build_app.sh --install   # also installs to ~/Applications/Compresi.app (no admin required)
```

In the app: choose **Pictures**, **Audio**, or **Both**, optionally adjust **Effort** (`Fast` / `Normal` / `Max`) or check **Offline audio gate (heuristic)** for torch-free/offline audio runs, select 1 file, multiple files, or a folder (or drag and drop), optionally pick an output folder, and click **Run**. You can **Pause** a running task and **Resume** it later—even after closing and reopening Compresi—with live **Running**, **Normal**, and **Failures** log tabs. Click **Debug** to run `./build.sh` followed by `./test.sh` with live output.

### Interactive wrapper

```bash
./run.sh                          # asks: file or folder → location → audio / images / both → output folder
./run.sh ~/Music/Album            # folder (recursive) — add --media images or --media audio
./run.sh song.flac -o ~/Desktop   # single file
./run.sh --help
```

### Direct CLI

**You must pass `--media`** — the default is `audio`.

```bash
# Images: folder, recursive, 4 workers
uv run audioconvert convert ~/Pictures/Photos -o ~/Pictures/out --media images -r -j 4

# Audio: default CED gate (first run downloads the pinned model weights)
uv run audioconvert convert ~/Music/Album -o ~/Music_mp3 --media audio

# Audio without torch / without internet: use the heuristic gate
uv run audioconvert convert ~/Music/Album -o ~/Music_mp3 --media audio --classifier heuristic

# Both: images are processed first, then audio
uv run audioconvert convert ~/Library -o ~/compressed --media auto -r -j 4

# Preview without writing outputs
uv run audioconvert convert ~/Pictures/Photos --media images -r --dry-run
```

Useful options (full list in `spec.md` §4.2 or `uv run audioconvert convert --help`):

| Option | Meaning |
|---|---|
| `-o, --output PATH` | Output folder (default: next to a file, `<FOLDER>_mp3` for a folder). |
| `-r, --recursive` | Descend into subfolders. |
| `--media audio\|images\|auto` | Which pipeline(s) to run. `auto` does images first. |
| `--effort fast\|normal\|max` | Search effort for both pipelines (default `normal`). |
| `-j, --jobs N` | Parallel workers (both pipelines). |
| `--image-format jpeg\|png\|webp` | Image output format (alpha/palette sources keep PNG/WebP). |
| `--image-width`, `--image-height` | Explicit output dimensions (aspect ratio preserved if only one is given). |
| `--image-min-side PX` | Smallest allowed longest side when downscaling (default 1024). |
| `--report PATH` | Write the JSON report there instead of the default. |
| `--overwrite`, `--force` | Replace an existing target / ignore the resume manifest. |
| `--classifier ced\|heuristic` | CED-mini (needs ML extras + one-time download) or the torch-free fallback. |

Outputs: audio becomes lowercase `.mp3`; image re-encodes use `.jpg`/`.png`/`.webp`; passthrough files keep their suffix. The state folder `OUT/.audioconvert/` holds the SQLite manifest, temporary files and the default report. Re-running the same command skips up-to-date files as `SKIPPED_UP_TO_DATE`.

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

- **`audioconvert convert: torch/transformers … uv sync --all-extras`** — the default CED gate needs the ML extras. Run `./build.sh`, or pass `--classifier heuristic`.
- **CED model unavailable / Hugging Face unreachable** — the one-time pinned-weight download needs internet. Use `--classifier heuristic` offline. The loader prints this hint instead of a traceback.
- **`Required dependencies missing` from doctor** — a Homebrew tool is absent or broken; re-run `./build.sh`.
- **A file was not converted** — check the JSON report's `status`/`error`; common reasons are `skipped_not_music`, `skipped_animated_image`, `skipped_up_to_date` or a shortfall where the 1 MB cap and quality floor could not both be met.

---

## 5. Roadmap

Shipped in v0.3.0 (todo.md P11): image compression to a 1 MB budget, `--media audio|images|auto`, image size/format options, and the audio pipeline.

Still planned (todo.md P12, originally labelled v0.3): native file/folder picker, file-size filter, and standalone apps for macOS, Windows and Linux (arm64 and x86_64) with everything bundled.

---

## 6. Documents

- [spec.md](spec.md) — what to build; the source of truth (§22 is the image pipeline).
- [todo.md](todo.md) — phased task list and gates.
- [docs/facts.md](docs/facts.md) — measured facts (F16–F21 are the image measurements).
- [docs/decisions.md](docs/decisions.md) — decision log (D-014–D-017 cover v0.3).
- [CHANGELOG.md](CHANGELOG.md) — release notes.
- [agents.md](agents.md) — how AI coding agents work on this repo.
