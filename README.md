# compresi

compresi converts music to the smallest fully standard MP3 that sounds as good as a 128 kbps CBR encode.
- It skips anything that isn't music, using a neural classifier (CED-mini).
- For each track it tries LAME VBR settings and one ABR 128 setting, scores every candidate with ViSQOL v3 plus two guard metrics, and keeps the smallest one that passes.
- Source files are never modified.

**Status: in development (v0.1).** Setup and the environment check work. The `convert` command is not wired up yet (todo.md T6.4), so `run.sh` stops with "not implemented yet" for now. The Python package and CLI are still named `audioconvert`.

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

## Use

```bash
./run.sh ~/Music/Album            # a folder: every audio file in it and in its subfolders
./run.sh song.flac -o ~/Desktop   # a single file, output to another folder
./run.sh                          # asks: file or folder, where it is, and where the MP3s go
```

By default, output goes next to a file, or into `<FOLDER>_mp3` for a folder. Any `audioconvert convert` option can follow the path; `./run.sh --help` lists them.

## Roadmap

v0.2 adds:
- a native file/folder picker;
- a file-size filter (all files, larger than, smaller than);
- standalone apps for macOS, Windows and Linux (arm64 and x86_64) with everything built in, meant to keep working with minimal updates.

The plan is in [todo.md](todo.md), phase P11.

## Documents

- [spec.md](spec.md): what to build; the source of truth.
- [todo.md](todo.md): phased task list.
- [docs/facts.md](docs/facts.md): measured facts.
- [docs/decisions.md](docs/decisions.md): decision log.
- [agents.md](agents.md): how AI coding agents work on this repo.
