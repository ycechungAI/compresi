#!/usr/bin/env bash
# Build or repair the compresi environment (the `audioconvert` CLI) on macOS.
#
#   ./build.sh            install core + ml extras (no dev/predictor/accel), then run `audioconvert doctor`
#   ./build.sh --minimal  install core runtime only (no torch/transformers; use --classifier heuristic)
#   ./build.sh --dev      also include the dev dependency group (pytest, ruff, mypy)
#   ./build.sh --check    report what is missing or broken; change nothing
#   ./build.sh --update   also upgrade the Homebrew tools and the locked Python packages;
#                         the package upgrade is rolled back if the fast tests fail
#
# The steps are the one-time setup of agents.md §4.1. Re-running is safe: each step is a no-op when done.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

export PATH="$PATH:$HOME/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/opt/ffmpeg-full/bin:/usr/local/opt/ffmpeg-full/bin:$HOME/homebrew/bin:$HOME/homebrew/sbin:/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:$HOME/.local/bin:$HOME/.cargo/bin"

PYTHON_VERSION=3.13                      # agents.md §4.1, facts F8
BREW_TOOLS=(ffmpeg lame mpg123 mp3val)   # agents.md §4.1
FAST_TESTS=(pytest -m "not ml and not slow" -q)

MODE=build
SYNC_ARGS=(--extra ml)
while [ "$#" -gt 0 ]; do
  case "$1" in
    --check) MODE=check ;;
    --update) MODE=update ;;
    --minimal) SYNC_ARGS=() ;;
    --dev) SYNC_ARGS+=(--group dev) ;;
    -h | --help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "build.sh: unknown option '$1' (try --help)" >&2; exit 2 ;;
  esac
  shift
done

if [ -t 1 ]; then B=$'\033[1m' Y=$'\033[33m' R=$'\033[31m' G=$'\033[32m' N=$'\033[0m'; else B='' Y='' R='' G='' N=''; fi
say() { printf '%s==>%s %s\n' "$B" "$N" "$*"; }
warn() { printf '%swarning:%s %s\n' "$Y" "$N" "$*" >&2; }
die() { printf '%serror:%s %s\n' "$R" "$N" "$*" >&2; exit 1; }
PROBLEMS=0
problem() { PROBLEMS=$((PROBLEMS + 1)); warn "$*"; }  # --check counts problems instead of fixing them

# --- 1. Platform -------------------------------------------------------------------------------
[ "$(uname -s)" = Darwin ] || die "build.sh supports macOS only (agents.md §4.1)."
command -v brew >/dev/null 2>&1 || die "Homebrew is missing. Install it from https://brew.sh, then re-run ./build.sh."

# --- 2. External tools ---------------------------------------------------------------------------
tool_works() {
  case "$1" in
    mp3val) command -v mp3val >/dev/null 2>&1 ;;  # has no version flag; its banner exits non-zero
    ffmpeg) ffmpeg -nostdin -version >/dev/null 2>&1 ;;
    *) "$1" --version >/dev/null 2>&1 ;;
  esac
}

brew_installed() { brew list --versions "$1" >/dev/null 2>&1; }

heal_tool() {  # $1 = command name = Homebrew formula
  local t="$1"
  if tool_works "$t"; then return 0; fi
  if [ "$MODE" = check ]; then problem "$t is missing or does not run"; return 0; fi
  if brew_installed "$t"; then
    say "$t is installed but does not run; reinstalling"
    brew reinstall "$t"
  else
    say "Installing $t"
    brew install "$t"
  fi
  tool_works "$t" || die "$t still does not run after the (re)install; try 'brew doctor'."
}

if [ "$MODE" = update ]; then
  upgradable=()
  for t in "${BREW_TOOLS[@]}" uv; do brew_installed "$t" && upgradable+=("$t"); done
  if [ "${#upgradable[@]}" -gt 0 ]; then
    say "Upgrading Homebrew tools: ${upgradable[*]}"
    brew upgrade "${upgradable[@]}" || warn "brew upgrade reported a problem; the checks below repair what they can"
  fi
fi

say "Checking external tools: ${BREW_TOOLS[*]} uv"
for t in "${BREW_TOOLS[@]}" uv; do heal_tool "$t"; done

# Ensure FFmpeg with libass ('subtitles' filter) is available for burning English subtitles into video.
ffmpeg_has_libass() {
  local ff
  for ff in \
    "$HOME/homebrew/opt/ffmpeg-full/bin/ffmpeg" \
    "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg" \
    "/usr/local/opt/ffmpeg-full/bin/ffmpeg" \
    "$(command -v ffmpeg 2>/dev/null || true)"; do
    if [ -n "$ff" ] && [ -x "$ff" ] && "$ff" -hide_banner -filters 2>/dev/null | grep -q " subtitles "; then
      return 0
    fi
  done
  return 1
}

if ! ffmpeg_has_libass; then
  if [ "$MODE" = check ]; then
    problem "ffmpeg-full (libass subtitles filter) is missing; install with 'brew install ffmpeg-full'"
  else
    say "Installing ffmpeg-full (required for burning English subtitles into videos)"
    brew install ffmpeg-full || warn "brew install ffmpeg-full failed; video subtitle burn-in requires libass"
    # Installing ffmpeg-full can upgrade shared libs (e.g. x265) and break keg-linked ffmpeg.
    heal_tool ffmpeg
  fi
fi

if ! command -v uv >/dev/null 2>&1; then
  # Only reachable in --check mode: nothing below can run without uv.
  printf '%s%d problem(s) found.%s Run ./build.sh to fix them.\n' "$Y" "$PROBLEMS" "$N"
  exit 1
fi

# --- 3. Python 3.13 ------------------------------------------------------------------------------
# The machine's default python3 is newer and has no torch wheels (F8), so the project pins 3.13.
if ! uv python find "$PYTHON_VERSION" >/dev/null 2>&1; then
  if [ "$MODE" = check ]; then problem "Python $PYTHON_VERSION is not installed for uv"; else
    say "Installing Python $PYTHON_VERSION"
    uv python install "$PYTHON_VERSION"
  fi
fi
if [ ! -f .python-version ]; then
  if [ "$MODE" = check ]; then problem ".python-version is missing"; else uv python pin "$PYTHON_VERSION"; fi
fi

# --- 4. Python packages (.venv from uv.lock) -----------------------------------------------------
package_imports() { [ -x .venv/bin/python ] && uv run --no-sync python -c "import audioconvert" >/dev/null 2>&1; }

sync_locked() { uv sync ${SYNC_ARGS[@]+"${SYNC_ARGS[@]}"} --locked "$@"; }

heal_packages() {
  if ! uv lock --check >/dev/null 2>&1; then
    say "uv.lock is out of date with pyproject.toml; re-locking"
    uv lock
  fi
  if ! sync_locked; then
    warn "uv sync failed; recreating .venv"
    rm -rf .venv
    sync_locked || die "uv sync still fails after recreating .venv (see the messages above)."
  fi
  if ! package_imports; then
    warn "audioconvert does not import; reinstalling every package"
    sync_locked --reinstall
    package_imports || die "audioconvert still does not import after a full reinstall."
  fi
}

if [ "$MODE" = check ]; then
  say "Checking Python packages"
  uv lock --check >/dev/null 2>&1 || problem "uv.lock is out of date with pyproject.toml"
  uv sync --inexact --locked --check >/dev/null 2>&1 || problem ".venv is missing or not in sync with uv.lock"
  package_imports || problem "audioconvert does not import from .venv"
else
  say "Syncing Python packages from uv.lock"
  heal_packages
fi

if [ "$MODE" = update ]; then
  backup="$(mktemp)"
  trap 'rm -f "$backup"' EXIT
  cp uv.lock "$backup"
  say "Upgrading locked Python packages"
  uv lock --upgrade
  sync_locked
  say "Running the fast tests on the upgraded packages"
  if uv run --isolated --group dev "${FAST_TESTS[@]}"; then
    say "Upgrade kept (uv.lock changed; review and commit it)"
  else
    warn "fast tests fail after the upgrade; rolling uv.lock back"
    cp "$backup" uv.lock
    sync_locked
  fi
fi

# --- 5. Final check -------------------------------------------------------------------------------
if [ "$MODE" = check ] && ! package_imports; then
  printf '%s%d problem(s) found.%s Run ./build.sh to fix them.\n' "$Y" "$PROBLEMS" "$N"
  exit 1
fi
say "Checking the environment (audioconvert doctor)"
doctor_status=0
uv run --no-sync audioconvert doctor || doctor_status=$?

if [ "$MODE" = check ] && [ "$PROBLEMS" -gt 0 ]; then
  printf '%s%d problem(s) found.%s Run ./build.sh to fix them.\n' "$Y" "$PROBLEMS" "$N"
  exit 1
fi
[ "$doctor_status" -eq 0 ] || die "audioconvert doctor found a missing requirement (exit $doctor_status)."
printf '%sReady.%s Convert with: ./run.sh FILE_OR_FOLDER   (or just ./run.sh)\n' "$G" "$N"
