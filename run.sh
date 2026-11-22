#!/usr/bin/env bash
# Convert music to the smallest standard MP3 that sounds as good as a 128 kbps CBR encode.
#
#   ./run.sh FILE_OR_FOLDER [convert options]   e.g. ./run.sh ~/Music/Album  or  ./run.sh song.flac -o ~/Desktop
#   ./run.sh                                     asks file or folder, its location, and audio/images/both
#
# A folder is converted recursively (every audio file in every subfolder). Sources are never modified.
# Outputs go next to a file, or into <FOLDER>_mp3 for a folder, unless you choose another place (spec §4.3).
# Any `audioconvert convert` option can follow the path (spec §4.2); `./run.sh --help` lists them.
# The first run builds the environment with ./build.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; }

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

# Default output location (spec §4.2, §4.3); only shown to the user, the CLI decides.
default_output() {  # $1 = input path, $2 = file|folder
  local in="${1%/}"
  if [ "$2" = folder ]; then
    printf '%s_mp3' "$in"
  else
    local dir stem ext
    dir="$(dirname "$in")"
    stem="$(basename "$in")"
    ext="$(printf '%s' "${stem##*.}" | tr '[:upper:]' '[:lower:]')"
    stem="${stem%.*}"
    if [ "$ext" = mp3 ]; then printf '%s/%s.min.mp3' "$dir" "$stem"; else printf '%s/%s.mp3' "$dir" "$stem"; fi
  fi
}

INPUT=""
KIND=""
EXTRA=()

if [ "$#" -gt 0 ]; then
  case "$1" in
    -h | --help)
      usage
      echo
      exec uv run --project "$ROOT" audioconvert convert --help
      ;;
    -*) echo "run.sh: the first argument must be a file or folder (try --help)" >&2; exit 2 ;;
  esac
  INPUT="$(clean_path "$1")"
  shift
  if [ -d "$INPUT" ]; then KIND=folder; elif [ -f "$INPUT" ]; then KIND=file; else
    echo "run.sh: no file or folder at: $INPUT" >&2
    exit 2
  fi
else
  # Interactive mode. v0.2 adds the media question; v0.3 replaces these prompts with native dialogs and adds a size filter (todo.md P12).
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
    read -r -p "Compress audio, images, or both (auto-detect)? [a/i/b]: " answer || exit 130
    case "$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')" in
      a | audio) MEDIA=audio; break ;;
      i | image | images) MEDIA=images; break ;;
      b | both | auto) MEDIA=auto; break ;;
    esac
    echo "Please type a for audio, i for images, or b for both."
  done
  EXTRA+=(--media "$MEDIA")
  out="$(default_output "$INPUT" "$KIND")"
  read -r -e -p "Save the output to [$out] (Enter keeps it): " answer || exit 130
  answer="$(clean_path "$answer")"
  if [ -n "$answer" ]; then EXTRA+=(-o "$answer"); fi
fi

if [ "$KIND" = folder ]; then
  # Folders are always converted recursively; -r twice is harmless if the user passed it too.
  EXTRA+=(-r)
fi

has_output=no
for a in ${EXTRA[@]+"${EXTRA[@]}"} ${1+"$@"}; do
  case "$a" in -o | --output | --output=*) has_output=yes ;; esac
done
if [ "$has_output" = no ]; then
  echo "Output: $(default_output "$INPUT" "$KIND")"
fi

if ! command -v uv >/dev/null 2>&1 || [ ! -x "$ROOT/.venv/bin/python" ]; then
  echo "First run: building the environment with ./build.sh"
  "$ROOT/build.sh"
fi

exec uv run --project "$ROOT" audioconvert convert "$INPUT" ${EXTRA[@]+"${EXTRA[@]}"} ${1+"$@"}
