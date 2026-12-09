# PSP Video Converter

A zero-dependency Python CLI tool that converts common video formats into Sony PSP-compatible `.mp4` files at `480x272` resolution and appends `_psp` to each output filename.

## Supported Input Formats

`.mp4`, `.mkv`, `.avi`, `.mov`, `.m4v`, `.webm`, `.flv`, `.wmv`, `.mpeg`, `.mpg`, `.ts`, `.m2ts`, `.3gp`, `.ogv`, `.vob`

## Default Workflow

- **Input folder (`convert/`):** Automatically scans `convert/` and all of its subfolders **smallest file first**, mirroring subfolder structure into `done/`.
- **CPU allocation:** Auto-selects `2`, `4`, or `8` CPUs based on your computer (override with `--cpus 2|4|8`).
- **Queue + live progress:** Converts up to **3 videos at a time** and logs percentage, speed, elapsed time, and ETA for each job.
- **Automatic English subtitle burn-in:** Detects embedded English subtitles (`.ass`/`.ssa`, `.srt`/`subrip`, PGS/VobSub) or matching external `.ass`/`.srt` files and burns them into the video frames so they display on Sony PSP hardware (use `--no-subtitles` to disable).
- **Auto-splitting for long videos:** Videos longer than **120 minutes** are automatically split into equal-length parts (`_Part1_psp.mp4`, `_Part2_psp.mp4`, ...) so each file's MP4 `moov` header stays within the Sony PSP's RAM limit and avoids "Unsupported Data" errors.
- **On completion:** Moves each finished `*_psp.mp4` file into `done/` and deletes the original source file only after all parts succeed and move (use `--keep-original` to retain source files).

## Requirements

- Python 3.9+
- FFmpeg with `libass` subtitle support (`brew install ffmpeg-full` on macOS — automatically detected by `psp_converter.py`)

## Encoding Settings (PSP MP4 Compatible)

- **Container:** MP4 (`.mp4`) with `faststart` metadata and `30000` video track timescale
- **Video:** H.264 / MPEG-4 AVC (`libx264`), Main Profile (or Baseline via `--profile baseline`), Level 3.0, `yuv420p`, BT.709 TV range, constant **29.97 fps (`30000/1001`)**, `ref=3`, `bframes=1`, no B-pyramid, no weighted P-frames, default **CRF 24** and **`slow` preset** ([PlayStation PSP Manual](https://manuals.playstation.net/document/en/psp/current/video/filetypes.html), [r/PSP Technical Limitations](https://www.reddit.com/r/PSP/comments/ba3lag/video_on_psp_best_players_and_technical/))
- **Resolution:** `480x272` (preserves aspect ratio with black padding by default; `crop` and `stretch` modes also available)
- **Audio:** AAC-LC, 48 kHz, stereo, 128 kbps default (automatically adds a silent AAC track if the source video has no audio, since PSP rejects audio-less AVC MP4 files)

## Building & Running the Desktop Apps (macOS & Linux)

Run `./build.sh` on macOS to generate the `P` app icon (`assets/icon.png`) and build ready-to-run desktop apps into `dist/`:

```bash
cd /Users/ycechung/dev/convertpsp
./build.sh
```

Outputs in `dist/`:
- **macOS:** `dist/PSP Video Converter.app` — double-click in Finder or drag to your Dock / Applications folder.
- **Linux (x86_64):** `dist/linux-x86_64/psp-video-converter/` and `dist/psp-video-converter-linux-x86_64.tar.gz` — extract and run `./install.sh` (adds the `P` icon and Applications menu entry) or run `./psp-video-converter` directly.
- **Linux (ARM64 / aarch64):** `dist/linux-arm64/psp-video-converter/` and `dist/psp-video-converter-linux-arm64.tar.gz` — same one-click `./install.sh` or `./psp-video-converter` launcher for ARM Linux devices (Raspberry Pi, ARM laptops, etc.).

Or run the GUI directly from the command line (Windows, macOS, Linux):

```bash
python3 psp_converter_gui.py
```

(On Windows, you can also run `python psp_converter_gui.py` or `py psp_converter_gui.py`.)

The GUI includes folder/file pickers, **Speed Preset** (`slow` by default), **Quality (CRF 24)**, **CPUs (2/4/8)**, **Parallel Videos (3)**, **Audio Bitrate**, **Auto-Split (120 min)**, **Keep original files (do not delete)**, **Burn English subtitles**, **Include subfolders**, **Include `*_psp.mp4`**, live progress/ETA logs, and a **Stop** button.

## Common CLI Commands

Convert everything in `convert/` (and its subfolders):

```bash
cd /Users/ycechung/dev/convertpsp
python3 psp_converter.py
```

Re-compress previously converted `*_psp.mp4` files from another folder (such as `done2/`) with the smaller `crf 24` / `slow` defaults into `done/`:

```bash
cd /Users/ycechung/dev/convertpsp && python3 psp_converter.py done2 --include-psp
```

Re-compress `done2/` with even smaller audio (`96k`):

```bash
cd /Users/ycechung/dev/convertpsp && python3 psp_converter.py done2 --include-psp --audio-bitrate 96k
```

Convert `done2/` first, then automatically continue into `convert/`:

```bash
cd /Users/ycechung/dev/convertpsp && python3 psp_converter.py done2 --include-psp && python3 psp_converter.py
```

Convert specific files or limit CPU usage:

```bash
python3 psp_converter.py --cpus 4
python3 psp_converter.py clip.mov movie.mkv --keep-original
python3 psp_converter.py --preset medium
```

## All CLI Options

| Option | Default | Description |
| --- | --- | --- |
| `inputs` | `convert/` | Optional input video file(s) or folder(s). |
| `-o, --output-dir DIR` | `done/` | Destination folder for finished `*_psp.mp4` files. |
| `--cpus {2,4,8}` | Auto (`2`/`4`/`8`) | Total CPUs to allocate based on your computer. |
| `-j, --workers N` | `3` | Number of videos to convert concurrently (capped to stay within `--cpus`). |
| `--max-part-minutes N` | `120` | Auto-split videos longer than `N` minutes into equal parts (`0` disables splitting). |
| `--no-subtitles` | Off | Disable automatic English subtitle burn-in. |
| `--include-psp` | Off | Include files whose names already end with `_psp` when scanning folders (useful for re-compressing `done2/`). |
| `--no-recursive` | Off | Scan only top-level input folder(s) without descending into subfolders. |
| `--keep-original` | Off | Keep original input files instead of deleting them after conversion. |
| `--crf N` | `24` | x264 quality factor (lower = higher quality / larger file; higher = smaller file). |
| `--preset PRESET` | `slow` | x264 speed/compression preset (`ultrafast` through `veryslow`). |
| `--video-bitrate RATE` | None | Target video bitrate (e.g., `768k`); overrides `--crf` if set. |
| `--audio-bitrate RATE` | `128k` | AAC stereo audio bitrate (e.g., `96k` for smaller files). |
| `--scale-mode MODE` | `pad` | Fit video to `480x272`: `pad` (letterbox), `crop`, or `stretch`. |
| `--profile PROFILE` | `main` | H.264 profile: `main` or `baseline` (for very old PSP firmware). |
| `--progress-interval SEC` | `5` | Seconds between progress/ETA log updates per worker. |
| `-y, --overwrite` | Off | Overwrite existing `*_psp.mp4` files in the output folder. |

## Copying to Your PSP

Copy the finished `*_psp.mp4` files from `done/` into the `VIDEO/` folder on your PSP Memory Stick.
