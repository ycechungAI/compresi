#!/usr/bin/env bash
# Verify compresi after a dependency upgrade (e.g. a Dependabot bump).
#
#   ./test.sh              lint, format, types, fast tests, doctor, CLI help
#   ./test.sh --smoke      ... plus generated image + audio conversions and source-hash checks
#   ./test.sh --all-tests  ... plus the full pytest suite (ml/slow markers need extras + network)
#   ./test.sh --check      only report the environment (delegates to build.sh --check)
#
# Each step is independent of the dependency tree beyond the pinned uv.lock. Nothing is written
# outside the output temp folder; source files are never modified.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

export PATH="$PATH:$HOME/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/opt/ffmpeg-full/bin:/usr/local/opt/ffmpeg-full/bin:$HOME/homebrew/bin:$HOME/homebrew/sbin:/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:$HOME/.local/bin:$HOME/.cargo/bin"

MODE=quick
case "${1:-}" in
  "") ;;
  --smoke) MODE=smoke ;;
  --all-tests) MODE=all ;;
  --check) MODE=check ;;
  -h | --help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) echo "test.sh: unknown option '$1' (try --help)" >&2; exit 2 ;;
esac

if [ -t 1 ]; then B=$'\033[1m' G=$'\033[32m' N=$'\033[0m'; else B='' G='' N=''; fi
step() { printf '\n%s==>%s %s\n' "$B" "$N" "$*"; }
pass() { printf '%sPASS%s %s\n' "$G" "$N" "$*"; }

if [ "$MODE" = check ]; then
  step "Environment (build.sh --check)"
  ./build.sh --check
  pass "environment"
  pass "check complete"
  exit 0
fi

step "Environment and dependencies (build.sh --dev)"
./build.sh --dev
pass "environment"

step "Lint and format"
uv run --isolated --group dev ruff check .
uv run --isolated --group dev ruff format --check .
pass "ruff"

step "Types"
uv run --isolated --group dev mypy src
pass "mypy"

step "Fast tests"
uv run --isolated --group dev pytest -m "not ml and not slow" -q
pass "pytest (fast)"

step "CLI help"
uv run --no-sync audioconvert --help >/dev/null
uv run --no-sync audioconvert convert --help >/dev/null
pass "CLI"

if [ "$MODE" = all ]; then
  step "Full pytest suite"
  uv run --isolated --group dev pytest
  pass "pytest (all)"
fi

if [ "$MODE" = smoke ]; then
  TMP="$(mktemp -d "${TMPDIR:-/tmp}/compresi-test.XXXXXX")"
  trap 'rm -rf "$TMP"' EXIT
  mkdir -p "$TMP/in_img" "$TMP/in_audio"

  step "Generating fixtures"
  uv run --no-sync python - "$TMP" <<'PY'
import sys, wave, numpy as np
from pathlib import Path
from PIL import Image
tmp = Path(sys.argv[1])
rng = np.random.default_rng(7)
y, x = np.mgrid[0:1200, 0:1600]
base = np.sin(x / 55) * 60 + np.cos(y / 43) * 60 + rng.normal(0, 8, (1200, 1600))
arr = np.stack([np.clip(base + 128, 0, 255), np.clip(base * 0.8 + 120, 0, 255),
                np.clip(base * 0.6 + 110, 0, 255)], axis=-1).astype(np.uint8)
Image.fromarray(arr, "RGB").save(tmp / "in_img" / "photo.jpg", quality=95)
sr, dur = 44100, 16
t = np.arange(sr * dur) / sr
x = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.2 * np.sin(2 * np.pi * 330 * t)
pcm = np.stack([x, np.roll(x, 17)], axis=1)
pcm = np.clip(pcm * 32767, -32768, 32767).astype("<i2")
with wave.open(str(tmp / "in_audio" / "tone.wav"), "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())
PY
  pass "fixtures"

  shasum -a 256 "$TMP/in_img/photo.jpg" "$TMP/in_audio/tone.wav" > "$TMP/before.sha"

  step "Image conversion"
  uv run --no-sync audioconvert convert "$TMP/in_img" -o "$TMP/out_img" --media images -j 1 \
    --report "$TMP/img_report.json"
  grep -q '"status": "image_compressed"' "$TMP/img_report.json" || {
    echo "test.sh: image was not actually compressed" >&2; exit 1;
  }
  image_out="$(find "$TMP/out_img" -type f \( -name '*.jpg' -o -name '*.png' -o -name '*.webp' \) | head -1)"
  [ -n "$image_out" ] || { echo "test.sh: no image output" >&2; exit 1; }
  image_bytes="$(wc -c < "$image_out" | tr -d ' ')"
  [ "$image_bytes" -le 1000000 ] || { echo "test.sh: image output exceeds 1 MB" >&2; exit 1; }
  pass "image: $image_bytes bytes <= 1 MB"

  step "Audio conversion (heuristic gate, no model download)"
  uv run --no-sync audioconvert convert "$TMP/in_audio" -o "$TMP/out_audio" --media audio \
    --classifier heuristic --effort fast -j 1
  audio_out="$(find "$TMP/out_audio" -type f -name '*.mp3' | head -1)"
  [ -n "$audio_out" ] || { echo "test.sh: no MP3 output" >&2; exit 1; }
  pass "audio: $(wc -c < "$audio_out" | tr -d ' ') byte MP3"

  step "Source integrity"
  shasum -a 256 "$TMP/in_img/photo.jpg" "$TMP/in_audio/tone.wav" > "$TMP/after.sha"
  diff -q "$TMP/before.sha" "$TMP/after.sha"
  pass "sources unchanged"
fi

printf '\n%sAll checks passed (%s).%s\n' "$G" "$MODE" "$N"
