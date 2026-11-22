# Changelog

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
