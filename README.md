# compresi

compresi converts music to the smallest fully standard MP3 that sounds as good as a 128 kbps CBR encode.
- It skips anything that isn't music, using a neural classifier (CED-mini).
- For each track it tries LAME VBR settings and one ABR 128 setting, scores every candidate with ViSQOL v3 plus two guard metrics, and keeps the smallest one that passes.
- Source files are never modified.

From v0.3 it also compresses images, in a separate Python-only pipeline (Pillow + numpy): every image is written at the highest quality that fits within **1 MB (1,000,000 bytes)**, downscaling only when needed, without dropping transparency or visible quality. You choose audio, images, or both (`--media auto`, which does images first). The plan is in spec.md §22 and todo.md P11.

**Status: v0.3.0 — image and audio compression.** Both pipelines are wired: `audioconvert convert PATH --media images`, `--media audio` or `--media auto` (images first, then audio). Audio conversion with the default CED music gate needs the ML extra (`uv sync --all-extras`); `--classifier heuristic` works without torch. The Python package and CLI are still named `audioconvert`.

## Setup (macOS)

```bash
./build.sh
```

`build.sh` does the following:
- installs whatever is missing: Homebrew `ffmpeg`, `lame`, `mpg123`, `mp3val` and `uv`; Python 3.13; the locked Python packages;
- repairs a broken environment;
- finishes with `audioconvert doctor`.

Options:
- `./build.sh --check` only reports problems.
- `./build.sh --update` upgrades the tools and packages, and rolls the package upgrade back if the fast tests fail.

After a dependency upgrade (for example a Dependabot bump), verify everything with:

```bash
./test.sh            # lint, format, types, fast tests, doctor, CLI help
./test.sh --smoke    # ... plus real image + audio conversions on generated fixtures
./test.sh --all-tests
```

`--smoke` generates a temporary photo and WAV, compresses them, checks the image output is ≤ 1 MB and actually compressed, checks an MP3 was written, and confirms the sources were not modified. It uses the heuristic audio gate, so no model download is needed.

## Use

```bash
./run.sh ~/Music/Album            # a folder: every audio file in it and in its subfolders
./run.sh song.flac -o ~/Desktop   # a single file, output to another folder
./run.sh                          # asks: file/folder, location, then audio/images/both
```

Direct CLI (all options from `spec.md` §4.2):

```bash
uv run audioconvert convert ~/Pictures/Photos -o ~/Pictures/out --media images -r
uv run audioconvert convert ~/Music/Album -o ~/Music_mp3 --media audio
uv run audioconvert convert ~/Library -o ~/compressed --media auto -j 4   # images first, then audio
```

By default, output goes next to a file, or into `<FOLDER>_mp3` for a folder. Any `audioconvert convert` option can follow the path; `./run.sh --help` lists them.

The default audio gate is CED-mini; the pinned weights download once on first use, so the first CED run needs internet access. On an offline machine use `--classifier heuristic` (no download, no torch).

## Roadmap

Image compression (shipped as **v0.3.0**, originally planned as v0.2; todo.md P11):
- image compression to a hard 1 MB budget at the highest quality that fits, with downscaling as needed;
- `--media audio|images|auto`: ask for audio, images or both; `auto` processes images before audio;
- `--image-format`, `--image-width`, `--image-height` and the same run options as audio.

Still planned — picker, size filter and standalone apps (todo.md P12, originally labelled v0.3):
- a native file/folder picker;
- a file-size filter (all files, larger than, smaller than);
- standalone apps for macOS, Windows and Linux (arm64 and x86_64) with everything built in, meant to keep working with minimal updates.

The plan is in [todo.md](todo.md), phases P11 and P12.

## Documents

- [spec.md](spec.md): what to build; the source of truth.
- [todo.md](todo.md): phased task list.
- [docs/facts.md](docs/facts.md): measured facts.
- [docs/decisions.md](docs/decisions.md): decision log.
- [agents.md](agents.md): how AI coding agents work on this repo.
