#!/usr/bin/env bash
# Launch the native macOS Compresi GUI app (builds it automatically if needed).
#
#   ./run.sh                                     launch the macOS GUI app (builds on first run / source change)
#   ./run.sh --rebuild                           force-rebuild dist/Compresi.app and open it
#   ./run.sh --install                           build, install to ~/Applications/Compresi.app, and open it
#   ./run.sh FILE_OR_FOLDER [convert options]    run the CLI directly on a file or folder
#   ./run.sh --cli [FILE_OR_FOLDER] [options]    run the interactive or direct CLI instead of the GUI
#
# Sources are never modified. The first run sets up the environment with ./build.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$PATH:$HOME/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/opt/ffmpeg-full/bin:/usr/local/opt/ffmpeg-full/bin:$HOME/homebrew/bin:$HOME/homebrew/sbin:/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:$HOME/.local/bin:$HOME/.cargo/bin"

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; }

ensure_env() {
  if ! command -v uv >/dev/null 2>&1 || [ ! -x "$ROOT/.venv/bin/python" ]; then
    echo "First run: building the environment with ./build.sh"
    "$ROOT/build.sh"
  fi
}

launch_gui() {
  local force_rebuild="${1:-0}"
  local install_flag="${2:-0}"
  local app_bin="$ROOT/dist/Compresi.app/Contents/MacOS/Compresi"

  ensure_env

  local needs_build="$force_rebuild"
  if [ ! -x "$app_bin" ] \
    || [ "$ROOT/macos/CompresiApp.swift" -nt "$app_bin" ] \
    || [ "$ROOT/macos/build_app.sh" -nt "$app_bin" ] \
    || [ "$ROOT/pyproject.toml" -nt "$app_bin" ]; then
    needs_build=1
  fi

  if [ "$install_flag" -eq 1 ]; then
    exec "$ROOT/macos/build_app.sh" --install --open
  elif [ "$needs_build" -eq 1 ]; then
    exec "$ROOT/macos/build_app.sh" --open
  else
    exec open "$ROOT/dist/Compresi.app"
  fi
}

# Undo what a Terminal drag-and-drop or a copied path adds: surrounding spaces and quotes,
# backslash escapes ("My\ Music"), and a leading "~".
clean_path() {
  local p="$1"
  p="${p#"${p%%[![:space:]]*}"}"
  p="${p%"${p##*[![:space:]]}"}"
  if [ "${#p}" -ge 2 ]; then
    case "$p" in
      \'*\' | \"*\") p="${p:1:${#p}-2}" ;;
      *) p="$(printf '%s' "$p" | sed 's/\\\(.\)/\1/g')" ;;
    esac
  fi
  case "$p" in
    "~") p="$HOME" ;;
    "~/"*) p="$HOME/${p:2}" ;;
  esac
  printf '%s' "$p"
}

default_output() {  # $1 = input path, $2 = file|folder, $3 = media
  local in="${1%/}"
  local media="${3:-audio}"
  if [ "$2" = folder ]; then
    if [ "$media" = audio ]; then
      printf '%s_mp3' "$in"
    else
      printf '%s_compressed' "$in"
    fi
  else
    printf '%s' "$(dirname "$in")"
  fi
}

# Default on macOS with no arguments: launch the GUI app.
if [ "$#" -eq 0 ]; then
  if [ "$(uname -s)" = Darwin ]; then
    launch_gui 0 0
  fi
fi

# Handle top-level flags
if [ "$#" -gt 0 ]; then
  case "$1" in
    -h | --help)
      usage
      echo
      exec uv run --project "$ROOT" audioconvert convert --help
      ;;
    --gui)
      launch_gui 0 0
      ;;
    --rebuild)
      launch_gui 1 0
      ;;
    --install)
      launch_gui 1 1
      ;;
    --cli)
      shift
      ;;
    -*)
      echo "run.sh: unknown option '$1' (try --help)" >&2
      exit 2
      ;;
  esac
fi

INPUT=""
KIND=""
MEDIA=""
EXTRA=()

if [ "$#" -gt 0 ]; then
  INPUT="$(clean_path "$1")"
  shift
  if [ -d "$INPUT" ]; then KIND=folder; elif [ -f "$INPUT" ]; then KIND=file; else
    echo "run.sh: no file or folder at: $INPUT" >&2
    exit 2
  fi
else
  # Interactive CLI fallback (used on non-macOS or via `./run.sh --cli`).
  while :; do
    read -r -p "Convert a file or a folder? [f/d]: " answer || exit 130
    case "$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')" in
      f | file) KIND=file; break ;;
      d | folder | dir | directory) KIND=folder; break ;;
    esac
    echo "Please type f for a file or d for a folder."
  done
  while :; do
    read -r -e -p "Location of the $KIND (type the path, or drag it into this window): " answer || exit 130
    INPUT="$(clean_path "$answer")"
    if [ "$KIND" = file ] && [ -f "$INPUT" ]; then break; fi
    if [ "$KIND" = folder ] && [ -d "$INPUT" ]; then break; fi
    echo "No $KIND at: ${INPUT:-<empty>}"
  done
  while :; do
    read -r -p "Compress images, pdf, audio, video, or all (auto-detect)? [i/p/a/v/all]: " answer || exit 130
    case "$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')" in
      i | image | images) MEDIA=images; break ;;
      p | pdf) MEDIA=pdf; break ;;
      a | audio) MEDIA=audio; break ;;
      v | video | videos) MEDIA=video; break ;;
      all | b | both | auto) MEDIA=auto; break ;;
    esac
    echo "Please type i for images, p for pdf, a for audio, v for video, or all."
  done
  EXTRA+=(--media "$MEDIA")
  out="$(default_output "$INPUT" "$KIND" "$MEDIA")"
  read -r -e -p "Save the output to [$out] (Enter keeps it): " answer || exit 130
  answer="$(clean_path "$answer")"
  if [ -n "$answer" ]; then EXTRA+=(-o "$answer"); fi
fi

if [ "$KIND" = folder ]; then
  EXTRA+=(-r)
fi

ensure_env

exec uv run --project "$ROOT" audioconvert convert "$INPUT" ${EXTRA[@]+"${EXTRA[@]}"} ${1+"$@"}
