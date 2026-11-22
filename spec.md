# audioconvert — Specification

> **Status:** Draft v1.3 · 2026-11-22 (Phase 0 gate T0.7: facts F1–F14 reconciled, decisions D-001–D-009; search review: fact F15, decisions D-010–D-013; image pipeline and media modes: D-014; image thresholds: facts F16–F19 reconciled by D-015)
> **This file is the source of truth.** Implementation agents follow it to the letter. Any change to behaviour, defaults, thresholds or public interfaces needs an **[OPUS]** review and an entry in `docs/decisions.md` (see `agents.md`).
> Companion files: `agents.md` (how agents work on this repo, which model does what), `todo.md` (phased task list).
> **Roadmap:** image compression + audio/image/auto selection (§22, todo P11) is shipped as **v0.3.0** (D-017); earlier plan documents call it v0.2. The picker/size-filter/standalone-app phase (todo P12) was labelled v0.3 in those documents and is not built. Audio conversion (§1–§21) is wired into the runner and CLI; the CED gate needs the `ml` extra, and the `--classifier heuristic` fallback works without torch.

---

## 1. Goal and definitions

A command-line tool that takes **one audio file or a folder** (optionally recursive), decides for every file whether it is **music**, and converts each music file into the **smallest possible MP3 that is perceptually at least as good as a standard 128 kbps MP3**, while staying a **fully standard MP3 that plays everywhere**.

Non-music audio (podcasts, audiobooks, lectures, voice memos, phone recordings, sound effects, field recordings, silence) is **never converted**. When in doubt, the tool does not convert.

From v0.2 the tool runs **two independent media pipelines** over one input: **audio** (§1–§21) and **images** (§22). A run is one of `--media audio`, `--media images` or `--media auto`. The two pipelines never touch each other's outputs; they share only discovery, the runner, the manifest, the report and the atomic-write rules. In `auto` mode **every image is processed first, then every audio file** (§22.2).

The image objective is deliberately different from the audio one: bring **every** image **as close to 1 MB as possible, never above it, without losing picture quality** (§22.1). For every image — including one already below 1 MB — the tool searches for the **highest-quality encode that fits the 1 MB budget** and passes the perceptual floor (user decision 2026-11-22; there is *no* automatic passthrough for small images). Copying the source unchanged is only the safety fallback when no encode can meet both the cap and the quality floor; in that case the shortfall is reported.

### 1.1 Normative definitions

| Term | Definition |
|---|---|
| **Reference encode** | The same source PCM (§8.1) encoded with LAME 4.0.x using `-b 128 -q 4` and otherwise LAME defaults (CBR 128 kbps, joint stereo, or mono for true mono sources; LAME's own lowpass; 44.1 kHz). This is what "128 kbps quality" means in this project. `-q 4` replaces LAME's default `-q 3` because the 3.101/4.0 line has a CBR/ABR regression at low `-q` values, and `-q 4` scored equal to or better than the default on every measured signal (D-001, F14). |
| **128 kbps quality** | A candidate MP3 meets the bar when, on the evaluated excerpts, its perceptual score is no worse than the reference encode's score by more than the tolerances in §8.5, **and** it passes every guard metric in §8.6. |
| **Fully compatible MP3** | MPEG-1 Audio Layer III; 44.1 kHz; mono or joint stereo; standard bitrate indices only (no free-format); no CRC; a Xing/Info + LAME header frame (duration, seeking, gapless); ID3v2.3 tags only (no ID3v2.4, no APEv2, no ID3v1); cover art as baseline JPEG. Must decode with zero errors in two independent decoders (FFmpeg and mpg123). Full checklist in §11. |
| **Music file** | A decodable audio file whose verdict from the music gate (§7) is `MUSIC`. |
| **Image compression** | The v0.2 pipeline (§22) that re-encodes **every** image to the highest perceptual quality achievable within a hard 1,000,000-byte budget, downscaling only as much as necessary. It is separate from the audio optimiser. |
| **Image budget** | 1,000,000 bytes (decimal MB), user-specified 2026-11-22 and configurable as `image_target_bytes`; an output image must never exceed it. |
| **Media mode** | `audio`, `images` or `auto` (§4.2, §22.2). `auto` discovers both kinds, processes images before audio, and reports both. |
| **Smallest** | For audio: minimum total bytes on disk (audio frames + Xing frame + tags + art), subject to the two constraints above. For images the objective is **best quality under the budget**, not minimum bytes (§22.1). |

### 1.2 What "use current research and AI" means here

Three AI/ML components, each with a fallback:

1. **Neural music detector.** CED-mini, a 2024 ViT audio tagger trained on AudioSet, scores sampled windows of each file for *Music* vs *Speech*. A rule layer turns the scores into a decision (§7).
2. **Closed-loop perceptual optimisation.** This is the "per-title encoding" idea from video streaming, applied to audio. Encode candidates, score each one with **ViSQOL v3** (Google's full-reference perceptual model, which maps similarity to MOS through a trained SVR), then keep the cheapest candidate that matches the 128 kbps reference (§8).
3. **Learned shortcut.** A gradient-boosted quantile regressor learns to predict the best LAME `-V` level from acoustic features plus CED tag probabilities. It trains on the user's own past runs and makes the search faster (§14).

Images deliberately use **no learned model**: §22 scores candidates with classical full-reference SSIM/PSNR computed in numpy. The image pipeline adds no new runtime dependency (agents.md invariant 11).

---

## 2. Scope

### 2.1 In scope (v1; v0.2 adds the image items)
- macOS (Apple Silicon) first; Linux should work; Windows best-effort only.
- Input: one file, or a folder with optional recursion.
- Output: MP3 files in a mirrored folder tree; a JSON report; a resumable manifest.
- Subcommands: `convert`, `classify`, `doctor`, `train-predictor`, `bench` (dev).
- **v0.2:** image files in the same input tree, compressed by a separate Python-only pipeline (§22); `--media audio|images|auto` with images processed before audio; `--image-format`, `--image-width`, `--image-height`.
- **v0.2:** image and audio results share one report and manifest, but no code path is shared between the two encoders.

### 2.2 Non-goals (do not build)
- Deleting, moving or modifying source files. **Ever.** There is no `--in-place` in v1.
- Changing audio content: no denoising, loudness normalisation, EQ, silence trimming or "enhancement".
- Any output format other than MP3 (audio). No video output. Images write JPEG/PNG/WebP only (§22.3).
- GUI, web service, daemon or watch mode.
- Network access at runtime, except the one-time download of the pinned model (weights, remote code and its label CSV, §7.5).
- Applying the music gate or ViSQOL to images, or the image pipeline to audio (§22).
- New runtime dependencies for image work: Pillow and numpy are already in §19 (agents.md invariant 11).
- Cropping, rotating, sharpening or colour grading images. Downscaling is allowed only by §22.4.

---

## 3. Research basis and design rationale

| # | Finding | Consequence for the design |
|---|---|---|
| R1 | LAME VBR targets a quality level rather than a bitrate, and fractional `-V` values are accepted. LAME's own docs put `-V5` at about 132 kbps average on typical music. | The main lever is a **per-file search over fractional `-V`**, not a fixed bitrate. On dense masters VBR rarely gets below the reference's size at parity (F15), so the search also tries one **ABR 128** candidate and keeps the smaller passing one (§8.7 step 5, D-011). |
| R2 | The latest LAME release is 4.0 (July 2026), which continues the 3.101 development line; the previous release is 3.100 (2017) / 3.100.1. That line has a reported CBR/ABR quality regression (SVN r6147, LAME ticket #516; `-q 4` is the reported workaround). F14 measured the signature in LAME 4.0: CBR and ABR at `-q 0` and `-q 2` score 0.14–0.55 MOS below `-q 4` at the same bytes; VBR is unaffected (`-q 0…4` give byte-identical streams). | Support **LAME 4.0.x** (what Homebrew ships). Every encode passes **`-q 4`**, including the reference; `lame_cmd` rejects `-q` below 3. `doctor` warns on any other version (D-001). |
| R3 | Per-title encoding: pick encoding parameters per item by measuring quality, instead of one global ladder (Netflix per-title / dynamic optimiser with VMAF). | The optimiser encodes candidates, scores them, and keeps the cheapest one that passes (§8.7). |
| R4 | ViSQOL v3 audio mode is free (Apache-2.0) and designed for low-bitrate codecs. The pure-Python port `visqol-python` matches the C++ v3.3.3 reference to ≤1.2e-4 in audio mode. | ViSQOL v3 audio mode is the primary quality metric (G1). |
| R5 | **ViSQOL blind spots:** audio mode needs 48 kHz input, is documented to analyse bands from 50 Hz to 15 kHz, and **downmixes to mono**. A DAFx-2025 evaluation found it weak on hum and glitches, with low sensitivity to genre. F6 found that on broadband synthetic signals the score still moves with the lowpass up to ~19 kHz. On real music (F15) the opposite of a blind spot shows: most of the score gap between encodes at the same lowpass comes from above 12 kHz (corr 0.95 with a 12 kHz+ hybrid). | An optimiser scored only by ViSQOL could "cheat" by cutting treble and collapsing stereo. So: **pin the lowpass to the reference's lowpass**; add an **HF guard** (G2) as a backstop against gross treble damage, with a tolerance wider than the spread between legitimate 128 kbps encodes (D-010), and a **stereo-image guard** (G3); only collapse to mono when the channels are provably identical; in `max` effort, also score L and R separately. |
| R6 | CED (Consistent Ensemble Distillation, ICASSP 2024): small ViT audio taggers trained on AudioSet's 527 labels. CED-mini has 9.6M params and 49.0 mAP on AS-2M, Apache-2.0, loads with HF `transformers` (with `trust_remote_code`) and has an ONNX path through `optimum`. | Default music gate backend is CED-mini, with a **pinned model revision**. |
| R7 | MP3packer can shrink MP3s without re-encoding by choosing minimum frame sizes and repacking the bit reservoir: up to ~10% on CBR 320, much less on VBR. | Optional lossless post-step (§9.3), used only when the tool is installed and the result is verified bit-identical after decoding. |
| R8 | Cover art and tag padding often account for 5–30% of a small MP3's bytes. | Tags are rewritten with **zero padding**; art is downscaled by default (§10). |
| R9 | ID3v2.3 is still the most widely supported tag version (older Windows, car stereos, many hardware players). | Write ID3v2.3 only. Use Latin-1 text when possible (1 byte/char), otherwise UTF-16. |

### 3.1 Rejected ideas (do NOT implement; listed so nobody re-proposes them)

| Idea | Why rejected |
|---|---|
| Resample to 32 kHz or use MPEG-2 22.05 kHz | Forces the lowpass below the reference's (~17 kHz) and fails "128 kbps quality". MPEG-2/2.5 support is weaker on old hardware. |
| Free-format bitrates | Many decoders don't support them; breaks "fully compatible". |
| Drop the Xing/LAME frame | Breaks duration display, seeking and gapless playback; saves only ~400 bytes. |
| mp3PRO / mp3HD / mp3 Surround / SBR tricks | Non-standard extensions. |
| Neural denoise/enhance before encoding | Changes the content. Out of scope. |
| Silence trimming | Changes content and breaks gapless albums. |
| Optimising the lowpass freely against ViSQOL | ViSQOL's treble sensitivity is undocumented and unreliable (R5, F6). The lowpass is pinned instead. |
| Collapsing "nearly mono" stereo to mono | ViSQOL can't see stereo collapse. Only *provably* dual-mono sources become mono (§8.2). |

---

## 4. Command-line interface

Framework: **Typer** + **Rich**. Entry point: `audioconvert` (also `python -m audioconvert`).

### 4.1 Commands

```
audioconvert convert INPUT [options]        # main command
audioconvert classify INPUT [options]       # music gate only; prints and/or writes JSON
audioconvert doctor                         # checks external tools, Python deps, model cache
audioconvert train-predictor OUT_DIR...     # trains §14 model from one or more output manifests
audioconvert bench CORPUS_DIR [--csv PATH]  # dev: benchmark harness (§18.4)
```

`convert` serves both media pipelines: `--media` selects audio, images or both (§4.2, §22.2). `classify` remains audio-only; `doctor` also checks the Python image libraries.

### 4.2 `convert` options

| Option | Default | Meaning |
|---|---|---|
| `INPUT` | required | A file or a folder. |
| `--media audio\|images\|auto` | `audio` | Which pipeline(s) run. `auto` discovers both, runs **all images first, then audio**, and reports both (§22.2). The interactive wrapper asks this question. |
| `-o, --output PATH` | file input: the file's own folder; folder input: sibling folder `<INPUT>_mp3` | Where outputs go. For a file input, `PATH` may be a folder or a path ending in `.mp3`. Shared by both pipelines. |
| `--image-format jpeg\|png\|webp` | `jpeg` | Output format for image re-encodes (§22.3, §22.4). PNG/WebP are kept when alpha/palette requires them, regardless of this flag. |
| `--image-width PX`, `--image-height PX` | auto | Explicit output dimensions (§22.4). Give one to preserve aspect ratio, or both for an exact size. Auto-downscaling overrides only when the 1 MB budget requires it; dimensions never fall below `--image-min-side`. |
| `--image-min-side PX` | `1024` | Longest-side floor when downscaling (§22.4, F19, D-015). If 1 MB cannot be met above it, the source is kept and a shortfall is reported. |
| `-r, --recursive` | off | Descend into subfolders (folder input only). |
| `--effort fast\|normal\|max` | `normal` | Search effort (§8.8). |
| `-j, --jobs N` | `max(1, os.cpu_count() - 1)` | Parallel encode workers. |
| `--uncertain skip\|convert` | `skip` | What to do with `UNCERTAIN` gate verdicts. |
| `--force-music` | off | Bypass the music gate (prints a warning; meant for single files). |
| `--min-duration SEC` | `15` | Shorter files are `NOT_MUSIC (too_short)`. |
| `--art keep\|shrink\|drop` | `shrink` | Cover art policy (§10.3). |
| `--tags essential\|all\|none` | `essential` | Tag policy (§10.1). |
| `--compat standard\|strict` | `standard` | `strict` = CBR-only output for very old players (§8.10). |
| `--mp3-reencode-above KBPS` | `160` | MP3 sources at or below this average bitrate are never re-encoded (§9.2). |
| `--include-video` | off | Treat the first audio track of video files as input. |
| `--probe-all` | off | Probe files whose extension isn't on the audio allowlist. |
| `--follow-symlinks` | off | Follow symlinks (with loop protection). |
| `--overwrite` | off | Overwrite an existing output file that this tool didn't create. |
| `--force` | off | Ignore the manifest and re-process everything. |
| `--dry-run` | off | Discover, probe and classify only. Print the plan; write nothing except the report. |
| `--report PATH` | `<OUT>/.audioconvert/report-<UTC timestamp>.json` | JSON report path. |
| `--classifier ced\|heuristic` | `ced` | Music gate backend (§7.5). |
| `--eps-mean F`, `--eps-min F` | `0.02`, `0.08` | Advanced: quality tolerances (§8.5). |
| `-v, --verbose` / `-q, --quiet` | off | Log level DEBUG / WARNING. |

`classify` accepts `-r`, `--min-duration`, `--classifier`, `--include-video`, `--probe-all`, `--follow-symlinks`, `--json PATH`.

### 4.3 Output naming
- Folder input: `OUT / rel_path.with_suffix(".mp3")`. The suffix is always lowercase `.mp3`.
- File input with no `-o`: `<dir>/<stem>.mp3`. If that equals the input path (an MP3 source), use `<dir>/<stem>.min.mp3`.
- **Images (v0.2):** same mirrored-tree rule. A JPEG/WebP re-encode uses the lowercase suffix of `--image-format`; the lossless fallback keeps the source suffix. If that equals the source path, append `.min.<ext>` (matching the MP3 rule).
- If `OUT` lies inside `INPUT`, discovery excludes the `OUT` subtree (§7.1).
- **Target collisions:** two sources mapping to one target (`song.flac` and `song.wav`). Keep the higher-priority source (lossless > lossy; then larger file) and mark the others `SKIPPED_DUPLICATE_TARGET`. The rule spans both media (an image conversion of `photo.png` and a source `photo.jpg` can collide).
- An existing target that isn't recorded in the manifest is an error for that file (`ERROR target_exists`) unless `--overwrite` is set.

### 4.4 Exit codes
`0` finished (skips are not failures) · `1` at least one file ended in `ERROR` · `2` usage error · `3` missing required dependency · `130` interrupted.

---

## 5. Architecture

### 5.1 Pipeline

```
INPUT ─► discover ─► probe ─► pre-gate ─► classify (CED, batched, main process)
                                               │
                     ┌─────────────────────────┴──────────────┐
                     ▼                                        ▼
               MUSIC (or forced)                    NOT_MUSIC / UNCERTAIN / not audio
                     │                                        │
                     ▼                                        ▼
   ProcessPool worker: source policy (§9)              recorded as SKIPPED_*
     ├─ analysis pass (features, dual-mono)
     ├─ excerpt selection
     ├─ reference encode + ViSQOL baseline
     ├─ search over -V, then one ABR 128 try (encode excerpt → decode → align → G1/G2/G3)
     ├─ final full encode (ffmpeg | lame)
     ├─ optional lossless repack (verified)
     ├─ tags + art (ID3v2.3, zero padding)
     └─ validation (§11) ─► atomic rename into OUT
                     │
                     ▼
   main process: manifest upsert (single writer) ─► JSON report + Rich summary
```

v1 runs in two stages: (A) discover + probe + classify everything, then (B) encode in a process pool. Stage B begins after stage A finishes. Streaming overlap is a stretch goal.

From v0.2, stage A also routes each discovered file into an **image queue** or an **audio queue** (extension allowlist, verified with Pillow or ffprobe) and stage B is split: **B1 = images, B2 = audio**. B2 is not submitted until B1 has finished; the report lists image results first. `--media images` skips B2, `--media audio` skips B1. Both passes use the same `spawn` pool convention, tmp folder and single manifest writer; image workers never import torch or visqol. The image worker runs `image.pipeline.process_image`, which encodes, scores, validates and atomically renames (§22).

### 5.2 Repository layout

```
audioconvert/
├── pyproject.toml            # uv-managed; Python ==3.13.*
├── .python-version           # 3.13
├── spec.md  agents.md  todo.md
├── docs/
│   ├── facts.md              # measured facts from Phase 0 spikes (§20)
│   └── decisions.md          # ADR-lite log of spec changes
├── src/audioconvert/
│   ├── __init__.py  __main__.py
│   ├── cli.py                # Typer app; argument parsing only, no logic
│   ├── config.py             # Settings dataclass + defaults (§16) + effort profiles
│   ├── models.py             # all shared dataclasses/enums (§6)
│   ├── errors.py             # exception hierarchy
│   ├── proc.py               # the ONLY place that calls subprocess
│   ├── tools.py              # find external tools, parse versions, capability checks
│   ├── discovery.py          # walk input, filters
│   ├── probe.py              # ffprobe wrapper
│   ├── audio_io.py           # canonical decode chain, streaming, mp3 decode, resample
│   ├── classify/
│   │   ├── __init__.py       # load_classifier(), classify_files()
│   │   ├── base.py           # MusicClassifier protocol
│   │   ├── labels.py         # AUDIOSET_LABELS (vendored, F7), anchors, PREDICTOR_LABELS
│   │   ├── windows.py        # window placement + 16 kHz decode
│   │   ├── ced.py            # CED backend
│   │   ├── heuristic.py      # fallback backend
│   │   └── gate.py           # pre-gate + decision rule
│   ├── quality/
│   │   ├── analysis.py       # analysis pass, dual-mono detection
│   │   ├── excerpts.py       # excerpt selection
│   │   ├── visqol.py         # ViSQOL wrapper (48 kHz, cached API object)
│   │   ├── guards.py         # G2 HF-LSD, G3 stereo image
│   │   └── align.py          # cross-correlation alignment
│   ├── encode/
│   │   ├── lame.py           # command builder, runner, stderr parsing
│   │   ├── evaluate.py       # evaluate one candidate on all excerpts
│   │   ├── optimizer.py      # search (§8.7), effort profiles, fallbacks
│   │   ├── features.py       # predictor features (§14)
│   │   └── predictor.py      # train/load/predict (§14)
│   ├── post/
│   │   ├── tags.py           # read source tags, write ID3v2.3
│   │   ├── art.py            # extract + shrink cover art
│   │   └── repack.py         # optional mp3packer integration
│   ├── image/                # v0.2: Python-only image pipeline (§22)
│   │   ├── __init__.py
│   │   ├── probe.py          # Pillow probe (format, mode, size, ICC, frames)
│   │   ├── quality.py        # numpy SSIM/PSNR + guards
│   │   ├── optimizer.py      # quality/dimension search against the 1 MB budget
│   │   ├── validate.py       # §22.6 checks
│   │   └── pipeline.py       # process_image(): one image end-to-end (worker)
│   ├── validate/
│   │   ├── frames.py         # pure-Python MP3 frame scanner
│   │   └── decoders.py       # ffmpeg/mpg123 strict decode, PCM sanity
│   ├── pipeline.py           # process_file(): one file end-to-end (runs in a worker)
│   ├── runner.py             # run_convert()/run_classify(): batching, pool, interrupts
│   ├── manifest.py           # SQLite state
│   └── report.py             # JSON report + Rich tables
├── scripts/
│   ├── spike_*.py            # Phase 0 fact-finding scripts
│   ├── spike_image.py        # v0.2: F16–F19 image spikes
│   ├── calibrate_classifier.py
│   └── fetch_fixtures.py
└── tests/
    ├── conftest.py           # fixtures + synthetic signal generators + markers
    ├── unit/   tools/   ml/   image/   e2e/
    └── fixtures/             # small committed synthetic files only; real clips are gitignored
```

---

## 6. Data models (`models.py`)

Implement **exactly** these names and fields. Every dataclass is `@dataclass(frozen=True, slots=True)` unless marked mutable. Units go in field names.

```python
from enum import StrEnum
from pathlib import Path
from typing import Literal


class Decision(StrEnum):
    MUSIC = "music"
    NOT_MUSIC = "not_music"
    UNCERTAIN = "uncertain"


class Status(StrEnum):
    CONVERTED = "converted"  # new MP3 written via the optimiser
    MP3_OPTIMIZED = "mp3_optimized"  # MP3 source, lossless path made it smaller
    MP3_PASSTHROUGH = "mp3_passthrough"  # MP3 source copied unchanged (already optimal)
    SKIPPED_NOT_MUSIC = "skipped_not_music"
    SKIPPED_UNCERTAIN = "skipped_uncertain"
    SKIPPED_NOT_AUDIO = "skipped_not_audio"  # undecodable, no audio stream, DRM
    SKIPPED_VIDEO = "skipped_video"
    SKIPPED_UP_TO_DATE = "skipped_up_to_date"
    SKIPPED_DUPLICATE_TARGET = "skipped_duplicate_target"
    PLANNED = "planned"  # --dry-run only
    ERROR = "error"
    # v0.2 image pipeline (§22)
    IMAGE_COMPRESSED = (
        "image_compressed"  # re-encoded to the highest quality within the 1 MB budget
    )
    IMAGE_OPTIMIZED = "image_optimized"  # lossless Pillow re-write kept (alpha/palette path)
    IMAGE_PASSTHROUGH = "image_passthrough"  # source copied: quality floor or cap could not be met
    SKIPPED_NOT_IMAGE = "skipped_not_image"
    SKIPPED_ANIMATED_IMAGE = "skipped_animated_image"


@dataclass(frozen=True, slots=True)
class SourceFile:
    path: Path  # absolute, resolved
    rel_path: Path  # relative to the input root (file input: just the name)
    size_bytes: int
    mtime_ns: int


@dataclass(frozen=True, slots=True)
class ProbeInfo:
    container: str  # ffprobe format_name
    codec_name: str  # first audio stream codec
    duration_s: float
    sample_rate_hz: int
    channels: int
    bit_rate_bps: int | None  # stream bit_rate, else format bit_rate, else None
    has_video: bool  # True only for real video streams (attached_pic excluded)
    is_lossless: bool  # codec_name in LOSSLESS_CODECS
    tags: dict[str, str]  # lower-cased keys, from format + stream tags


@dataclass(frozen=True, slots=True)
class WindowScore:
    start_s: float
    music: float  # max probability over MUSIC_ANCHORS
    speech: float  # max probability over SPEECH_ANCHORS
    silent: bool
    top_labels: tuple[tuple[str, float], ...]  # top 5, for reports/debugging


@dataclass(frozen=True, slots=True)
class Classification:
    decision: Decision
    music_ratio: float
    speech_ratio: float
    windows: tuple[WindowScore, ...]
    reasons: tuple[str, ...]  # machine-readable, e.g. ("too_short",), ("spoken_prior",)
    backend: str  # "ced-mini@<rev>" | "heuristic" | "forced"
    label_means: dict[str, float]  # mean prob of PREDICTOR_LABELS (§14), empty for heuristic


@dataclass(frozen=True, slots=True)
class EncodeParams:
    mode: Literal["vbr", "cbr", "abr"]
    vbr_quality: float | None  # LAME -V, 0.0..9.0, rounded to 2 decimals
    cbr_kbps: int | None
    channel_mode: Literal["j", "m"]
    lowpass_hz: int | None  # None = LAME default (reference only); else the pinned value (§8.4)
    algo_quality: int | None  # LAME -q; v1 uses LAME_Q = 4 (D-002); None omits -q
    strict_iso: bool = False
    abr_kbps: int | None = None  # LAME --abr target; set iff mode == "abr" (D-011)


LAME_Q = 4  # LAME -q for every encode (D-001, D-002); lame_cmd rejects values below 3
ABR_KBPS = 128  # the one ABR candidate the optimiser tries (§8.7 step 5, D-011)

REFERENCE_PARAMS = EncodeParams(
    mode="cbr",
    vbr_quality=None,
    cbr_kbps=128,
    channel_mode="j",
    lowpass_hz=None,
    algo_quality=LAME_Q,
)


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    duration_s: float
    n_samples: int  # at 44.1 kHz, from the canonical chain
    channels: int  # 1 or 2 (after >2ch downmix)
    rms_db: tuple[float, ...]  # per second, mid channel, dBFS
    flux: tuple[float, ...]  # per second, normalised positive spectral flux
    hf_ratio: tuple[float, ...]  # per second, energy 10–16 kHz / total
    side_db: tuple[float, ...] | None  # per second, 10*log10(S²/M²); None if mono
    side_ratio_db: float | None  # whole file
    is_dual_mono: bool
    peak_dbfs: float
    crest_db: float


@dataclass(frozen=True, slots=True)
class Excerpt:
    core_start_s: float
    core_dur_s: float
    roll_s: float  # pre-roll and post-roll (each), clamped at file edges
    reason: Literal["hardest", "loudest", "quiet", "spread", "whole", "holdout"]  # "quiet": D-012


@dataclass(frozen=True, slots=True)
class CandidateEval:
    params: EncodeParams
    excerpt_bytes: int  # sum of excerpt MP3 sizes (informational)
    q: tuple[float, ...]  # ViSQOL MOS-LQO per excerpt
    dq: tuple[float, ...]  # q - q_ref per excerpt (all zeros for the reference)
    hf_lsd_db: tuple[float | None, ...]
    stereo_dev_db: tuple[float | None, ...]
    passed: bool
    fail_reasons: tuple[str, ...]  # e.g. ("dq_mean", "hf_guard[1]")


@dataclass(frozen=True, slots=True)
class OptimizeResult:
    chosen: EncodeParams
    reference: CandidateEval
    evaluations: tuple[CandidateEval, ...]  # in evaluation order
    reference_lowpass_hz: int  # lower edge of the reference's transition band (§8.4)
    fallback: Literal[
        "none", "reference_min_v_failed", "reference_smaller", "reference_validation_retry"
    ]
    predicted_v: float | None
    vbr_v: (
        float | None
    )  # V the VBR search returned (§8.7 steps 2–4), kept when ABR or the reference ships; None if no V passed (D-011)


@dataclass(frozen=True, slots=True)
class ValidationReport:
    ok: bool
    problems: tuple[str, ...]
    frames: int
    duration_s: float
    decoded_samples: int


@dataclass(frozen=True, slots=True)
class FileResult:
    source: SourceFile
    status: Status
    probe: ProbeInfo | None
    classification: Classification | None
    out_path: Path | None
    out_bytes: int | None
    audio_bytes: int | None  # out_bytes minus ID3 tag bytes
    cbr128_bytes_est: int | None  # cbr128_bytes_est(n_samples), §8.9
    optimize: OptimizeResult | None
    validation: ValidationReport | None
    error: str | None  # one line, no traceback
    elapsed_s: float


# ---- v0.2 image pipeline (§22) ----
class MediaKind(StrEnum):
    AUDIO = "audio"
    IMAGE = "image"


@dataclass(frozen=True, slots=True)
class ImageProbeInfo:
    format: str  # Pillow format, e.g. "JPEG", "PNG", "WEBP"
    mode: str  # Pillow mode, e.g. "RGB", "RGBA", "P"
    width: int
    height: int
    n_frames: int
    has_alpha: bool
    has_icc: bool
    has_exif: bool


@dataclass(frozen=True, slots=True)
class ImageParams:
    format: Literal["jpeg", "png", "webp"]  # output format (§22.3)
    width: int | None  # output width in px; None = source width (before any auto-downscale)
    height: int | None  # output height in px; None = source height
    quality: int  # Pillow quality for jpeg/webp; ignored for png
    subsampling: Literal[0, 1, 2]  # Pillow: 0=4:4:4, 1=4:2:2, 2=4:2:0
    optimize: bool  # Pillow optimize=True
    keep_alpha: bool  # True if the source has alpha (forces a format that can store it)
    scale: float = 1.0  # auto-downscale factor applied to width/height; 1.0 = none


REFERENCE_IMAGE_PARAMS = ImageParams(
    format="jpeg",
    width=None,
    height=None,
    quality=95,
    subsampling=0,
    optimize=False,
    keep_alpha=False,
)  # reference params fixed by D-015 from F16–F19 (§22.1)


@dataclass(frozen=True, slots=True)
class ImageCandidateEval:
    params: ImageParams
    bytes: int  # encoded file size in bytes
    ssim: float  # mean tile SSIM vs the (possibly downscaled) reference
    ssim_min: float  # worst tile
    psnr_db: float
    passed: bool
    fail_reasons: tuple[str, ...]  # e.g. ("budget", "ssim_floor", "min_side")


@dataclass(frozen=True, slots=True)
class ImageOptimizeResult:
    chosen: ImageParams | None  # None = passthrough
    reference: ImageCandidateEval
    evaluations: tuple[ImageCandidateEval, ...]
    fallback: Literal["none", "quality_floor", "budget_unmet", "min_side", "validation_retry"]
    target_bytes: int  # 1_000_000 by default (§22.1)


@dataclass(frozen=True, slots=True)
class ImageValidationReport:
    ok: bool
    problems: tuple[str, ...]
    format: str
    width: int
    height: int
    mode: str


@dataclass(frozen=True, slots=True)
class ImageFileResult:
    source: SourceFile
    status: Status
    image_probe: ImageProbeInfo | None
    optimize: ImageOptimizeResult | None
    validation: ImageValidationReport | None
    out_path: Path | None
    out_bytes: int | None
    error: str | None
    elapsed_s: float
```

---

## 7. Discovery, probing and the music gate

### 7.1 Discovery (`discovery.py`)
- `discover(input_path, *, recursive, follow_symlinks, probe_all, exclude, media="audio") -> Iterator[SourceFile]`; the `media` parameter is new in v0.2 (`audio|images|auto`) and selects which allowlists are used.
- File input: yield that one file, whatever its extension (the user named it explicitly). In v0.2 an explicitly named file is routed by its extension when it is on an allowlist, otherwise by whichever decoder opens it (Pillow first for `images`, ffprobe first for `audio`).
- Folder input: `os.scandir` walk, sorted by name for deterministic order; descend only if `recursive`.
- Always skip: names starting with `.` (covers `.DS_Store` and macOS `._*` AppleDouble files), any directory named `.audioconvert`, every path under an `exclude` root (the output folder), sockets, FIFOs, devices, and zero-byte files.
- Symlinks: skipped unless `follow_symlinks`. When following, track `(st_dev, st_ino)` of visited directories to break loops.
- Extension filter (case-insensitive), unless `probe_all`:
  - `AUDIO_EXTS = {mp3, flac, wav, wave, aif, aiff, aifc, m4a, m4b, mp4, aac, alac, caf, ogg, oga, opus, wma, wv, ape, tta, mka, dsf, dff, mpc, ac3, amr, au, snd, w64, rf64}`
  - `VIDEO_EXTS = {mkv, mov, webm, avi, m4v, wmv, flv, ts, mts}`. Not yielded unless `--include-video` (`mp4` is in `AUDIO_EXTS`, and probing decides whether it's video).
  - `IMAGE_EXTS = {jpg, jpeg, png, webp, tif, tiff, bmp, gif}` (v0.2, §22.2). HEIC/AVIF are ignored: no new dependency (invariant 11).
- Anything else is ignored silently. It is counted in the report as `ignored_by_extension` but gets no per-file record. In `--media images`, audio/video files are counted as ignored; in `--media audio`, image files are.

### 7.2 Probe (`probe.py`)
- Command: `ffprobe -v error -print_format json -show_format -show_streams <path>`; timeout 30 s.
- Pick the first stream with `codec_type == "audio"`. If there is none, or ffprobe fails, the file is `SKIPPED_NOT_AUDIO` with reason `no_audio_stream` / `probe_failed`.
- `has_video` = any stream with `codec_type == "video"` and `disposition.attached_pic != 1`.
- `duration_s`: stream duration, else format duration. If missing or ≤ 0 → `SKIPPED_NOT_AUDIO (no_duration)`.
- `LOSSLESS_CODECS = {flac, alac, ape, wavpack, tta, mlp, truehd, dsd_lsbf, dsd_msbf, dsd_lsbf_planar, dsd_msbf_planar}` plus every codec starting with `pcm_`.
- Encrypted/DRM (`.m4p`, or ffprobe reports an encrypted codec), or decoding of the first second fails → `SKIPPED_NOT_AUDIO (undecodable)`.

### 7.3 Pre-gate rules (`gate.py`, before the classifier runs)
In order; the first match wins:
1. `has_video and not include_video` → `SKIPPED_VIDEO`.
2. `--force-music` → `Classification(decision=MUSIC, backend="forced", reasons=("forced",))`.
3. `duration_s < min_duration_s` → `NOT_MUSIC (too_short)`.
4. Otherwise compute **spoken prior** = any of:
   - extension `.m4b`;
   - `tags.genre` (case-insensitive, trimmed) in `{"podcast", "podcasts", "audiobook", "audiobooks", "audio book", "speech", "spoken word", "spoken", "books & spoken", "lecture", "talk", "news", "comedy"}`;
   - an iTunes podcast flag (`tags` contains key `podcast` or `itunes_podcast` with a truthy value).
   The spoken prior doesn't decide anything by itself. It raises the music threshold (§7.6).

### 7.4 Classifier windows (`classify/windows.py`)
- Window length `W = 10.0 s` (CED's training clip length). Number of windows `N = clamp(ceil(duration_s / 30), 3, 12)`. If `duration_s < 30`, use `N = max(1, floor(duration_s / 10))` with `W = min(10, duration_s)`.
- Window *i* (0-based): `start_i = clamp((i + 0.5) * duration_s / N - W/2, 0, duration_s - W)`.
- Decode each window separately: `ffmpeg -nostdin -v error -ss {start:.3f} -i SRC -t {W:.3f} -map 0:a:0 -ac 1 -ar 16000 -f f32le pipe:1` → `np.float32`. Zero-pad to exactly `16000*W` samples.
- `silent` = RMS of the window < −50 dBFS. Silent windows are not sent to the model.

### 7.5 Classifier backends
`MusicClassifier` protocol (`classify/base.py`):
```python
class MusicClassifier(Protocol):
    name: str  # used in Classification.backend

    def score(self, windows: Sequence[np.ndarray]) -> list[dict[str, float]]:
        ...
        # one dict per window: AudioSet label name -> probability in [0,1]
```

**CED backend (`ced.py`, default)**
- Model `mispeech/ced-mini`, **pinned** with `revision="26c3ebcae85d4330f4fc26763f029539a3afcda0"` (`Settings.ced_revision`, F7). Load with `AutoFeatureExtractor` / `AutoModelForAudioClassification` and `trust_remote_code=True`. The pinned revision is mandatory because remote code runs locally.
- Device: `mps` if `torch.backends.mps.is_available()`, else `cpu`. Use `torch.inference_mode()` and batches of 16 windows (F7: 110 ms per batch on MPS, 255 ms on CPU; CPU and MPS agree within 7e-7).
- **The model already returns probabilities.** Its `forward_head` applies the sigmoid and returns the result in the field named `logits` (F7). Use these values as they are: **never apply a sigmoid or softmax again**. Check `0 ≤ p ≤ 1` for every batch; otherwise raise `ClassifierError`.
- **Labels are vendored and checked (D-006).** The model's remote config code fetches the AudioSet label CSV from a second repo (`topel/ConvNeXt-Tiny-AT`) without a revision, so `model.config.id2label` is not covered by the pin (invariant 12). `labels.py` holds `AUDIOSET_LABELS: tuple[str, ...]`, the 527 names in index order, copied from `docs/ced_labels.txt` (file sha256 `f35ad3f186c8df91020d0fd2badcc564913b729124582095e6ad4a23198a4a70`). After loading, require `tuple(model.config.id2label[i] for i in range(527)) == AUDIOSET_LABELS`; on any difference raise `ClassifierError("CED label list differs from the vendored list")`. Then map output column *i* to `AUDIOSET_LABELS[i]`. Never hard-code individual indices; look names up in the tuple.
- Load the model once per process. Weights and the label CSV are cached by HF in `~/.cache/huggingface` after the first download (§2.2).

**Heuristic backend (`heuristic.py`, fallback, no torch)**
- Per window (16 kHz mono), 25 ms frames with 10 ms hop:
  - `low_energy_ratio` = fraction of frames whose RMS < 0.5 × the window's mean frame RMS. (Speech is high; Scheirer & Slaney 1997.)
  - `mod4` = energy of the frame-RMS envelope in 2–8 Hz ÷ energy in 0.5–20 Hz. (Syllable rate; speech is high.)
  - `tonality` = mean over frames of `max(|X|) / mean(|X|)` within 100–4000 Hz. (Music is high.)
  - `flux_var` = variance of the normalised spectral flux.
- `music = sigmoid(w · [tonality, low_energy_ratio, mod4, flux_var, 1])`. `speech = 1 - music`.
- Initial weights `w = [0.8, -4.0, -3.0, -0.5, 1.0]`, to be replaced by logistic-regression weights from `calibrate_classifier.py --fit-heuristic` and stored in `labels.py` as `HEURISTIC_WEIGHTS`.
- With this backend the music threshold `music_ratio_hi` is raised to **0.8**.
- The CLI falls back to it only when the user passes `--classifier heuristic`. If `ced` was requested and torch/transformers are missing, exit code 3 with an install hint. **Never fall back silently.**

### 7.6 Decision rule (`gate.py::decide`)

```
MUSIC_ANCHORS  = ("Music", "Musical instrument")                    # exact strings, verified in F7
SPEECH_ANCHORS = ("Speech", "Narration, monologue", "Conversation",
                  "Male speech, man speaking", "Female speech, woman speaking")

window.music  = max(p[l] for l in MUSIC_ANCHORS)
window.speech = max(p[l] for l in SPEECH_ANCHORS)

nonsilent = windows where not silent
if not nonsilent:                         -> NOT_MUSIC ("silent")
music_ratio  = |{w : w.music >= tau_music}| / |nonsilent|                         # tau_music = 0.50
speech_ratio = |{w : w.speech >= tau_speech and w.music < tau_music_low}| / |nonsilent|
                                                                     # tau_speech = 0.50, tau_music_low = 0.30
hi = music_ratio_hi (0.60; heuristic backend 0.80)
if spoken_prior: hi = max(hi, 0.90)
if music_ratio >= hi and speech_ratio <= speech_ratio_max (0.30):  -> MUSIC
elif music_ratio <= music_ratio_lo (0.30):                         -> NOT_MUSIC ("low_music_ratio")
else:                                                              -> UNCERTAIN ("ambiguous")
```
All anchor strings exist exactly in `AUDIOSET_LABELS` (F7). Add `"spoken_prior"` to `reasons` whenever the prior was set. `label_means` = mean probability over non-silent windows for every label in `PREDICTOR_LABELS` (§14).

Expected behaviour (used as test cases):

| Content | Expected |
|---|---|
| Song with vocals, instrumental, classical, electronic, a cappella, rap | MUSIC |
| Podcast with music intro/outro only | NOT_MUSIC (music_ratio low) |
| Audiobook, lecture, voice memo, phone call | NOT_MUSIC |
| Rain, birds, city ambience, white noise, sound-effect pack | NOT_MUSIC |
| Talk radio with constant music bed, DJ talking over tracks | UNCERTAIN (skip by default) |
| Spoken-word poetry over music | UNCERTAIN or MUSIC |
| Ringtone (≥ 15 s) | MUSIC |
| Files shorter than 15 s | NOT_MUSIC (too_short) |

Synthetic speech: macOS `say` voices score `Speech synthesizer` ≈ 0.9 but `Speech` only 0.47 (default voice) to 0.63 (`-v Daniel`) (F7). Music stays < 0.01, so such files are still NOT_MUSIC through `music_ratio`. `Speech synthesizer` is not an anchor; the §7.7 calibration decides whether it should be.

### 7.7 Calibration
The thresholds above are starting values. `scripts/calibrate_classifier.py` (§18.3) sweeps them on a labelled corpus. The **[OPUS]** gate picks the final values with this priority: **(1)** false-convert rate on non-music ≤ 1%, **(2)** music recall ≥ 97%, **(3)** UNCERTAIN ≤ 5% of all files. Results are recorded in `docs/decisions.md`.

---

## 8. Perceptual optimiser

### 8.1 Canonical PCM chain (`audio_io.py`)
Every encode, excerpt and analysis uses this one decode chain, so excerpt measurements represent the full encode:

```
ffmpeg -nostdin -hide_banner -v error
       [-ss {start_s:.6f}] -i {src} [-t {dur_s:.6f}]
       -map 0:a:0 -vn -sn -dn
       -af "{downmix}aresample=44100:resampler={soxr|swr}{:precision=28 if soxr}:dither_method=triangular"
       -c:a pcm_s16le -f s16le pipe:1
```
- `downmix`:
  - output stereo, source stereo → empty;
  - source > 2 ch → empty filter, and add `-ac 2` (FFmpeg's standard downmix matrix);
  - output mono, source stereo (dual-mono) → `pan=mono|c0=0.5*c0+0.5*c1,`;
  - source mono → empty, with `-ac 1`.
- `resampler=soxr` if `tools.ffmpeg_has_soxr()`, else `swr` with `filter_size=64:phase_shift=10:cutoff=0.97`. Homebrew's `ffmpeg` is built without libsoxr (F9), so `swr` is the normal path on macOS. (The Python `soxr` package used by ViSQOL in §8.5 is separate and always present.)
- Output: little-endian signed 16-bit interleaved PCM at 44 100 Hz. As float: `x = int16 / 32768.0` (exact round trip back to int16).
- `decode_cmd(path, *, start_s=None, dur_s=None, channels_out, mono_from_stereo=False) -> list[str]` builds this. **No other code may build ffmpeg decode commands for encoder input.**

### 8.2 Analysis pass (`quality/analysis.py`)
`analyze(path, probe) -> AnalysisResult`. Stream the canonical chain in 1-second blocks (`44100 × ch` samples); never hold the whole file in memory.

Per 1-second block, with `M = (L+R)/2` and `S = (L−R)/2` (for mono, `M = x`, no S):
- `rms_db = 20·log10(rms(M) + 1e-12)`.
- STFT of M: `n_fft = 2048`, `hop = 1024`, Hann window. Magnitude `|X|`.
- `flux = mean_t( Σ_k max(0, |X_t,k| − |X_{t−1},k|) / (Σ_k |X_t,k| + 1e-9) )`. Carry the previous frame across blocks.
- `hf_ratio = Σ_{10k ≤ f < 16k} |X|² / (Σ_all |X|² + 1e-12)`.
- `side_db = 10·log10((Σ S² + 1e-20) / (Σ M² + 1e-20))`.

Whole file: `n_samples`, `peak_dbfs`, `crest_db = peak_dbfs − 20·log10(rms_total)`, and `side_ratio_db = 10·log10(ΣS²/ΣM²)`.

**Dual-mono rule:** `is_dual_mono = channels == 2 and side_ratio_db < −50.0 and max(side_db over seconds with rms_db > −45) < −40.0`. True dual-mono 16-bit sources give S = 0 exactly (→ −inf, which passes). Mono sources (`channels == 1`) encode as mono with `is_dual_mono = False`.

### 8.3 Excerpt selection (`quality/excerpts.py`)
`select_excerpts(analysis, profile) -> list[Excerpt]`, deterministic.
- Let `K = profile.n_excerpts`, `L = profile.excerpt_s`, `R = 1.0 s` roll.
- If `duration_s < K·L + 2·R`: return one `Excerpt(core_start_s=0, core_dur_s=duration_s, roll_s=0, reason="whole")`.
- Valid seconds: `rms_db > −45`. If fewer than `L` are valid, fall back to all seconds.
- `difficulty[t] = z(flux)[t] + z(hf_ratio)[t] + 0.5·z(rms_db)[t]` (z-score over valid seconds; invalid seconds get −inf).
- `D_L[t]` = moving mean of `difficulty` over `[t, t+L)`, and `E_L[t]` = moving mean of `rms_db`.
- Pick, never overlapping within `L + 2R` of an already chosen start, and always inside `[R, duration − L − R]`:
  1. `hardest` = argmax `D_L`;
  2. `loudest` = argmax `E_L`;
  3. `quiet` (`normal` and `max` only, D-012) = argmin `E_L` over starts whose `L` seconds are all valid. If no start qualifies, take one `spread` pick instead (rule 4 over the whole timeline);
  4. `spread`: split the timeline into `K−3` equal segments (`K−2` in `fast`, which has no `quiet` pick); in each one, take argmax `D_L`. So `fast` = hardest + loudest, `normal` = hardest + loudest + quiet, `max` = those three + 3 spread.
- Why `quiet` (F15 Q2): high-V VBR starves quiet passages (intros, outros, breakdowns) first, by up to −0.56 dq on real tracks. With hardest/loudest/spread the three v1.1 excerpts usually all sat in the loud body, so they passed V values that fall below parity over the whole track.
- Holdout excerpts (`max` effort, §8.8): two more using the `spread` rule on the segment midpoints that are furthest from the chosen ones. `reason="holdout"`.
- Each excerpt decodes `[core_start − roll, core_start + core_dur + roll]` through the canonical chain (`-ss`/`-t`). That one decoded array is the encoder input **and** the comparison reference, so alignment between source and encode never depends on seek accuracy.

### 8.4 Encode/decode primitives (`encode/lame.py`, `audio_io.py`)

**LAME command** (`lame_cmd(params, *, channels, excerpt) -> list[str]`):
```
lame -r -s 44.1 --bitwidth 16 --signed --little-endian
     -m {j|m}                              # 'm' iff PCM is mono
     --resample 44.1                       # never let LAME change the output rate
     {VBR: -V {v:.2f} | CBR: -b {kbps} --cbr | ABR: --abr {abr_kbps}}
     [-q {algo_quality}]                   # always LAME_Q = 4 in v1 (D-002); omitted only when None
     [--lowpass {lowpass_hz/1000:.3f}]     # kHz; omitted when None (reference)
     [--noreplaygain]                      # excerpt encodes only
     [--strictly-enforce-ISO]              # compat=strict only
     --nohist
     - -                                   # stdin -> stdout (excerpts)  |  - <out_path> (final)
```
- `lame_cmd` raises `ValueError` if `algo_quality` is not None and below 3: LAME 4.0's CBR/ABR regression sits at low `-q` values (F14, D-002).
- `--cbr` is a no-op after `-b` (F1: byte-identical streams); keep it for readability.
- ABR (D-011) takes the same `-q LAME_Q`, pinned `--lowpass` and `--resample 44.1` as VBR. Its output is standard 44.1 kHz MPEG-1 Layer III with a `Xing` + LAME tag frame, like VBR (§11 V3; F15). Raises `ValueError` if `mode == "abr"` and `abr_kbps` is None, or if `abr_kbps` is set for another mode.
- `encode_pcm(pcm_s16le: bytes, params, channels) -> tuple[bytes, str]`: runs `proc.run(cmd, input=pcm)` and returns `(mp3_bytes, stderr_text)`.
- `parse_lowpass_hz(stderr) -> int | None`: matches `r"lowpass filter, transition band:\s*(\d+)\s*Hz\s*-\s*(\d+)\s*Hz"` and returns the **lower** edge (group 1); None if the line is missing. LAME 4.0 prints `Using polyphase lowpass filter, transition band: 16538 Hz - 17071 Hz` for `-b 128` stereo and `20094 Hz - 20627 Hz` for mono, at any `-q` (F1).
- **Why the lower edge (D-003):** `--lowpass` snaps to LAME's own filter steps. Passing the lower edge (`--lowpass 16.538`) reproduces the reference's band exactly for every `-V` from 0 to 9, stereo and mono. Passing the upper edge (`17.071`) moves stereo candidates up one step to 17249–17782 Hz, which gives them more treble than the reference and inflates their ViSQOL score by up to 0.17 (F1, F6).
- `encode_file(src, out_path, params, *, channels_out, mono_from_stereo) -> int`: `proc.pipe_chain(decode_cmd(...), lame_cmd(..., out=out_path))`; returns bytes written.

**MP3 decode for evaluation** (`decode_mp3_bytes(mp3, *, channels_out) -> np.ndarray`):
`ffmpeg -nostdin -v error -f mp3 -i pipe:0 -map 0:a:0 -c:a pcm_s16le -ac {ch} -ar 44100 -f s16le pipe:1`.
Excerpt encodes go to stdout, and LAME cannot write its Xing/LAME tag into a pipe (F5). Without the tag there is no gapless trimming: every decoder returns the excerpt **1105 samples late** (576 encoder delay + 529 decoder delay) with extra samples at the end (+1368 for a 10 s excerpt). `align()` removes both, so it is a required step for every excerpt, not a safety net (D-004).

**Alignment** (`quality/align.py::align(deg, ref, max_lag=2400) -> np.ndarray`): cross-correlate the mono mixes of the first `min(len, 5 s)` with an FFT and find the lag in `[−max_lag, max_lag]`. Shift `deg` (pad or trim) to `len(ref)`. If the peak normalised correlation is < 0.5, raise `AlignmentError` (the candidate counts as failed, reason `"align"`). Log the lag at DEBUG. For excerpt encodes the lag is 1105 with LAME 4.0 and FFmpeg 9 (F5; peak correlation 0.97–1.0 on the spike signals).

### 8.5 Candidate evaluation and pass rule (`encode/evaluate.py`)

```python
def evaluate(params, excerpts_pcm, ref_eval | None, profile, lowpass_hz) -> CandidateEval
```
For each excerpt *i*:
1. `mp3 = encode_pcm(excerpt_i.pcm_with_roll, params, channels)` (with `--noreplaygain`). For a mono candidate from a stereo (dual-mono) excerpt, the encoder input is `np.round((L + R) / 2)` as int16. L ≈ R, so this matches the final encode's `pan` within ±1 LSB.
2. `deg = align(decode_mp3_bytes(mp3), excerpt_i.pcm_with_roll)`.
3. Trim both to the core: `[roll_samples, roll_samples + core_samples)`.
4. If `params.channel_mode == "m"` and the source excerpt is stereo, compare against `src_core.mean(axis=1)`.
5. `q_i = visqol_audio(src_core, deg_core)`. In `max` effort with stereo output: `q_i = min(visqol(L), visqol(R))`. The reference uses the same definition.
6. `hf_i = hf_lsd_db(src_core, deg_core, lowpass_hz)` (G2). `st_i = stereo_dev_db(src_core, deg_core)` (G3).

**Pass rule** (reference `q_ref_i` from the same excerpts):
```
dq_i = q_i − q_ref_i
passed = mean(dq) >= −eps_mean            # eps_mean = 0.02
     and min(dq)  >= −eps_min             # eps_min  = 0.08
     and all G2 checks pass and all G3 checks pass
```
`visqol_audio(ref, deg, sr=44100) -> float` (`quality/visqol.py`): mono mix → `soxr.resample(..., 44100, 48000, quality="VHQ")` → float64 → `VisqolApi` created once per process with `create(mode="audio")` → `measure_from_arrays(ref, deg, sample_rate=48000).moslqo`. Cache results in-process by `(excerpt index, params)`.

### 8.6 Guard metrics (`quality/guards.py`)

**G1 — ViSQOL** (above).

**G2 — HF fidelity** (a backstop for gross treble damage; R5, F6, F15):
```
band = [12_000 Hz, lowpass_hz − 200 Hz]; if band is empty -> None (pass)
STFT on mono mix: n_fft 2048, hop 1024, Hann; P = |X|²
frame counts if source band energy (mean P over band bins, as dBFS) > −70
if counted frames < 10% of frames -> None (pass)
LSD(deg) = mean_counted( sqrt( mean_band( (10·log10(P_deg+1e-12) − 10·log10(P_src+1e-12))² ) ) )
pass iff LSD(cand) <= LSD(ref) + hf_lsd_tol_db (2.0)
```
The tolerance is 2.0 dB (D-010; it was 1.0 in v1.1). On real music, LAME's own default `-b 128` (`-q 3`) differs from the reference by up to +1.32 dB, and most G2 failures at 1.0 dB were cases ViSQOL had already scored lower. At 2.0 dB, G2 still rejects `-b 112` (median +3.1 dB), ABR 120 (+2.8) and V6 (+3.4), and the 14 kHz lowpassed copy (T4.3). Frame-phase noise is 0.11–0.14 dB (F15).

**G3 — Stereo image** (covers ViSQOL's mono downmix; stereo output only, else None):
```
sr(x) = 10·log10(ΣS²/ΣM²) over the core
if sr(src) < −40 dB -> None (pass; there's no meaningful stereo content)
dev(x) = |sr(x) − sr(src)|
pass iff dev(cand) <= dev(ref) + stereo_tol_db (0.5)
```

### 8.7 Search algorithm (`encode/optimizer.py`) — **[OPUS] owns this module**

The optimiser takes `evaluate` as an injected callable so it can be unit-tested with a fake evaluator.

```
def optimize(src, probe, analysis, settings, profile, prior_v=None, evaluate=evaluate) -> OptimizeResult:
    channel_mode = "m" if analysis.channels == 1 or analysis.is_dual_mono else "j"
    excerpts = select_excerpts(analysis, profile); pcm = decode each excerpt (§8.3)

    # 1. Reference: reference encode is ALWAYS stereo joint (that's what a "128 kbps MP3" is),
    #    except true mono sources (channels == 1), which use -m m.
    ref_params = REFERENCE_PARAMS with channel_mode="m" if analysis.channels == 1
    # pin the lowpass (R5) FIRST: parse LAME stderr of one reference encode of excerpt 0
    #    lower edge of the transition band (§8.4, D-003): 16538 Hz stereo, 20094 Hz mono with LAME 4.0
    lowpass = settings.lowpass_hz or parse_lowpass_hz(encode_pcm(pcm[0], ref_params)[1])
    if lowpass is None: raise ToolError(...)   # never guess: a guess could fall below the reference (invariant 6)
    ref = evaluate(ref_params, pcm, None, profile, lowpass)   # q_ref, hf_lsd_ref, stereo_dev_ref baselines

    cand(v) = EncodeParams("vbr", round(v, 2), None, channel_mode, lowpass, LAME_Q)
    abr     = EncodeParams("abr", None, None, channel_mode, lowpass, LAME_Q, abr_kbps=ABR_KBPS)  # D-011

    # Steps 2–4: VBR search. Its answer is vbr_v (a V, or None if no V passes).
    # 2. Bracket
    v0 = clamp(prior_v if prior_v is not None else settings.prior_v, v_min, v_max)
    lo_pass, hi_fail = None, None
    e = evaluate(cand(v0)); record
    if e.passed:
        lo_pass = v0
        v = v0 + profile.step
        while v <= v_max and evals < profile.max_evals:
            e = evaluate(cand(v)); if e.passed: lo_pass = v; v += profile.step
            else: hi_fail = v; break
        if hi_fail is None: vbr_v = lo_pass; go to 5      # even v_max passes
    else:
        hi_fail = v0
        v = v0 − profile.step
        while v >= v_min and evals < profile.max_evals:
            e = evaluate(cand(v)); if e.passed: lo_pass = v; break
            hi_fail = v; v −= profile.step
        if lo_pass is None and v_min was not evaluated:
            if evaluate(cand(v_min)).passed: lo_pass = v_min
        if lo_pass is None: vbr_v = None; go to 5         # no V passes

    # 3. Bisect (assumes rough monotonicity; we always keep the best *passing* point seen)
    while hi_fail − lo_pass > profile.tol and evals < profile.max_evals:
        mid = round((lo_pass + hi_fail) / 2, 2)
        if evaluate(cand(mid)).passed: lo_pass = mid else: hi_fail = mid

    # 4. Holdout check (max effort only)
    while profile.holdout and not passes_on_holdout(cand(lo_pass)) and lo_pass > v_min:
        lo_pass = max(v_min, lo_pass − 0.5)
    vbr_v = lo_pass

    # 5. ABR 128 (D-011): one evaluation, outside max_evals. Skipped when the candidates are mono
    #    but the reference is joint stereo (dual-mono sources): mono ABR 128 is the reference's size.
    chosen = cand(vbr_v) if vbr_v is not None else None
    if channel_mode == ref_params.channel_mode:
        a = evaluate(abr); record
        if a.passed and (not profile.holdout or passes_on_holdout(abr)):
            if chosen is None or a.excerpt_bytes < excerpt_bytes_of(chosen):
                chosen = abr
    if chosen is None: fallback "reference_min_v_failed": return REFERENCE_PARAMS   # neither VBR nor ABR passed
    return chosen                                       # OptimizeResult.vbr_v = vbr_v whatever ships
```
Constants: `v_min = 0.0`, `v_max = 9.0`, `settings.prior_v = 5.0` until Phase 7 replaces it with the corpus median. Every evaluation, including the reference, goes into `OptimizeResult.evaluations`.

`excerpt_bytes_of(p)` is the `excerpt_bytes` of p's evaluation on the main excerpts. If step 4 lowered V in `max`, that V has none yet. Evaluate it on the main excerpts (outside `max_evals`); only its bytes are used.

Why step 5 (F15, D-011): at the pinned lowpass, LAME 4.0 VBR is less ViSQOL-efficient than the reference on dense music.
- At the reference's size it scores 0.023 lower, so the VBR search rarely ends below that size.
- ABR 128 is the one other standard mode that is smaller than the reference at parity: −4.5 % median whole file over 17 tracks, whole-track dq −0.016.
- Comparing `excerpt_bytes` picked the smaller whole file in 12 of 13 F15 cases; the miss cost 0.5 %.
- `vbr_v` keeps the VBR search's answer, so the §14 predictor still learns the VBR threshold when ABR ships.

### 8.8 Effort profiles (`config.py::EFFORT_PROFILES`)

| Field | `fast` | `normal` (default) | `max` |
|---|---|---|---|
| `n_excerpts` | 2 | 3 | 6 |
| `excerpt_s` | 8.0 | 10.0 | 12.0 |
| `step` | 0.75 (downward only) | 1.0 | 1.0 |
| `tol` | n/a | 0.25 | 0.10 |
| `max_evals` (excl. reference) | 3 | 8 | 14 |
| `per_channel_visqol` | no | no | yes |
| `holdout` | no | no | yes (2 excerpts) |
| excerpt picks (§8.3) | hardest, loudest | hardest, loudest, quiet | hardest, loudest, quiet, 3 × spread |
| ABR 128 candidate (§8.7 step 5) | +1 eval | +1 eval | +1 eval, must also pass the holdout |
| uses predictor if trained | yes (with −0.5 margin) | as `prior_v` | as `prior_v` |

`fast` without a trained predictor uses `prior_v` and only steps downward. There is no per-profile `-q`: every encode uses `LAME_Q = 4` (D-002). In LAME 4.0, VBR `-q 0…4` produce byte-identical streams (F10), so a lower `-q` buys nothing for VBR candidates, and for CBR it triggers the regression (F14).

Expected cost per file per worker (`NUMBA_NUM_THREADS=1`, F6: 1.6 s per ViSQOL call on a 10 s excerpt), counting the reference and the ABR candidate: `fast` ≤ 5 × 2 = 10 calls ≈ 15 s; `normal` ≤ 10 × 3 = 30 calls ≈ 48 s; `max` ≤ 16 × 6 × 2 (per channel) calls plus holdout ≈ 5–7 min. On F15's 17 tracks, `normal` averaged 5.2 candidate evaluations with ABR vs 4.3 without (D-011). LAME and ffmpeg add a few seconds (LAME VBR runs at 100–250× real time, F10).

### 8.9 Final encode and fallbacks (`pipeline.py`)
1. `encode_file(...)` with the chosen params into `OUT/.audioconvert/tmp/<uuid>.mp3`. ReplayGain analysis stays on (LAME default) for the final encode.
2. If chosen is not the reference (VBR or ABR) and `audio_bytes ≥ cbr128_bytes_est`, re-encode with `REFERENCE_PARAMS` (`fallback = "reference_smaller"`). The other candidate mode is not tried. **Output audio is never larger than the reference.**
   `cbr128_bytes_est(n_samples) -> int` (`encode/lame.py`, D-005) is the size of the reference encode written to a file, before tags:
   ```
   frames = ceil(n_samples / 1152) + 1                 # audio frames LAME writes (delay + padding fill the extra frame)
   est    = ceil(frames × 144 × 128000 / 44100) + 417  # 417.96 bytes per frame on average, plus the 417-byte Xing/LAME frame
   # integer form: frames = -(-n // 1152) + 1;  est = -(-(frames * 18_432_000) // 44_100) + 417
   ```
   With LAME 4.0 it equals the real size or exceeds it by 1 byte (98 of 98 lengths checked, stereo and mono), so the reference fallback itself always satisfies invariant 8. The v1 draft formula `ceil(duration_s × 16000) + 417` was 0.05% low (F13) and would have let the reference fallback break that invariant. Use `analysis.n_samples`; for MP3 sources without an analysis pass use `round(duration_s × 44100)`.
3. Optional repack (§9.3) → tags/art (§10) → validation (§11).
4. If validation fails: re-encode once with `REFERENCE_PARAMS` and validate again (`fallback = "reference_validation_retry"`). If that fails too → `ERROR`, delete temp files, write nothing.
5. `os.replace(tmp, final)` (same filesystem, so it's atomic). Create parent directories first.

### 8.10 `--compat strict`
For very old hardware players. Candidates are **CBR only**: `cbr ∈ (96, 112, 128)` evaluated in ascending order, with `algo_quality = LAME_Q` (4; never lower, F14), pinned lowpass and `strict_iso = True`. The first one that passes wins; if none does, use `REFERENCE_PARAMS` with `strict_iso=True`. There is no ABR candidate in strict mode (D-011). Art max 200 px and ≤ 24 KB. Latin-1 tags only (characters that don't encode are transliterated with `unicodedata` NFKD + ASCII fallback). The Xing "Info" frame is still written.

---

## 9. Source policies (`pipeline.py`)

### 9.1 Policy table
| Source | Action |
|---|---|
| Lossless (`ProbeInfo.is_lossless`) | Full optimiser (§8). |
| Lossy, not MP3 (AAC, Vorbis, Opus, WMA, AC3, …) | Full optimiser. The decoded source is the reference signal. Report note `lossy_transcode`. |
| MP3 with average bitrate ≤ `mp3_reencode_above_kbps` (160) | **No re-encode.** Lossless path only (§9.2). |
| MP3 above that bitrate | Full optimiser. Accept only if `out_bytes ≤ 0.90 × source size_bytes`; otherwise discard and use the lossless path. |

### 9.2 Lossless path for MP3 sources
1. Copy the source's MPEG audio frames byte-for-byte into a temp file (strip all ID3v2/ID3v1/APE tags with mutagen: `mutagen.File(tmp).delete()`, plus an APEv2 delete).
2. Optional repack (§9.3).
3. Write tags/art per §10.
4. Validate (§11, but the duration check is against the source).
5. If the result is smaller than the source: `MP3_OPTIMIZED`. Otherwise copy the source unchanged: `MP3_PASSTHROUGH`.

### 9.3 Optional lossless repack (`post/repack.py`)
- Only if `mp3packer` is on `PATH`. Run `mp3packer -z <in> <out>`. F11: mp3packer has no Homebrew formula and was not built in Phase 0, so the `-z` flag and its handling of the LAME tag are **unverified**. The keep-rules below make a wrong guess harmless: a result that loses the gapless info or changes the audio decodes to different PCM and is discarded.
- Keep the result only if **all** of these hold: it's smaller; the frame scanner (§11) passes; and decoding both files with ffmpeg gives **identical** PCM (compare SHA-256 of the s16le output, after gapless trimming).
- Never required. `doctor` shows it as optional.

---

## 10. Metadata and cover art (`post/tags.py`, `post/art.py`)

### 10.1 Tags
- Read source tags with `mutagen.File(path, easy=True)` when supported; otherwise use `ProbeInfo.tags`.
- `TagSet` dataclass: `title, artist, album, album_artist, track, track_total, disc, disc_total, year, genre, composer, compilation: bool, replaygain: dict[str,str], extra: dict[str,str]`.
- **`essential`** writes: `TIT2, TPE1, TALB, TPE2, TRCK ("n" or "n/total"), TPOS, TDRC→TYER (4-digit year), TCON, TCOM, TCMP ("1" only if compilation)`, plus `TXXX:REPLAYGAIN_TRACK_GAIN/PEAK` and `ALBUM_GAIN/PEAK` if present.
- **`all`** adds `COMM` (first comment), `USLT` (lyrics), and every other text tag as `TXXX:<KEY>`.
- **`none`** writes no tags (art is also dropped).
- Text encoding per frame: `Encoding.LATIN1` if the text encodes as Latin-1, otherwise `Encoding.UTF16`.
- Save: build an `ID3()`, add the frames, `id3.update_to_v23()`, then `id3.save(path, v2_version=3, v1=0, padding=lambda info: 0)`. **Zero padding.**

### 10.2 Art extraction
Order: FLAC `pictures` → ID3 `APIC` → MP4 `covr` → Vorbis/Opus `metadata_block_picture` (base64 FLAC Picture). Prefer picture type 3 (front cover), else the first picture. Folder images (`cover.jpg`, …) are **not** used in v1.

### 10.3 Art policy
- `keep`: embed the original bytes, unchanged MIME type (JPEG or PNG only; anything else gets converted to JPEG q=90).
- `shrink` (default): Pillow → `ImageOps.exif_transpose` → RGB → downscale only, longest side ≤ **300 px** (200 in strict) with LANCZOS → baseline JPEG, `quality=75, optimize=True, progressive=False`, no EXIF/ICC. If the result is > 48 KB (24 KB strict), retry at quality 60, then 45. If the original is a JPEG that's already smaller than the result, keep the original.
- `drop`: no art.
- Embed as `APIC(encoding=0, mime="image/jpeg", type=3, desc="", data=...)`.

---

## 11. Compatibility validation (`validate/`)

An output is written only if **all** of these pass. Each failure adds a string to `ValidationReport.problems`.

| # | Check | How |
|---|---|---|
| V1 | Container | `ffprobe`: `format_name == "mp3"`, exactly one stream, `codec_name == "mp3"`, `sample_rate == 44100`, `channels` as expected. |
| V2 | Frame scan | `frames.scan(path)` (pure Python): optional ID3v2.3 header at offset 0 (version byte `0x03`, no unsynchronisation flag) followed directly by frames until EOF. Every header: 11-bit sync; MPEG-1 (`11`); Layer III (`01`); protection bit `1` (no CRC); bitrate index 1–14; sample-rate index `00` (44.1 kHz); emphasis `00`; frame length `144·br/44100 + pad`. No garbage between frames, no trailing bytes, no ID3v1/APE. |
| V3 | Xing/LAME frame | First frame contains `Xing` (VBR, ABR) or `Info` (CBR) at offset `4 + side_info` (32 stereo, 17 mono) and `LAME` at Xing+120; it is a 417-byte frame. Its frames field equals the scanned frame count **minus 1** (the tag frame is not counted), and its bytes field equals the file size minus the ID3v2 tag size (the tag frame is counted) (F13). |
| V4 | Strict FFmpeg decode | `ffmpeg -v error -xerror -err_detect +crccheck+bitstream+buffer+explode -i out.mp3 -f null -`: exit 0 and empty stderr. |
| V5 | Second decoder | `mpg123 -t -q out.mp3`: exit 0 and empty stderr. If mpg123 is missing, the check is skipped with a warning in the report (`doctor` recommends installing it). |
| V6 | Duration/PCM sanity | Decode the output **from its file path** (`ffmpeg -nostdin -v error -i <out.mp3> -map 0:a:0 -c:a pcm_s16le -f s16le pipe:1`, never `-i pipe:0`). The decoded sample count equals `analysis.n_samples` **exactly** (no tolerance). F5: a file-path decode of a tagged LAME file is sample-exact in ffmpeg and mpg123, while a pipe decode keeps up to 695 padding samples (D-004). Peak normalised cross-correlation with the source over the first 30 s ≥ 0.9. |
| V7 | Tags | mutagen reads back ID3v2.3 with the same essential fields; at most one APIC, with MIME `image/jpeg` or `image/png`. |
| V8 | (info only) | `mp3val` output, if installed, goes into the report; it never fails a file. |

---

## 12. Output, manifest and resume (`manifest.py`)

- State folder: `OUT/.audioconvert/` holding `manifest.sqlite`, `tmp/` and reports.
- The temp folder is cleaned at start (stale `tmp/*`) and at exit.
- The manifest has a single writer: the main process.

```sql
CREATE TABLE IF NOT EXISTS files (
  source_path    TEXT PRIMARY KEY,   -- absolute
  source_size    INTEGER NOT NULL,
  source_mtime_ns INTEGER NOT NULL,
  tool_version   TEXT NOT NULL,      -- audioconvert version + lame version
  settings_hash  TEXT NOT NULL,      -- sha256 of output-affecting settings (effort, eps, art, tags, compat)
  status         TEXT NOT NULL,
  decision       TEXT, music_ratio REAL, reasons TEXT,       -- reasons: JSON array
  params         TEXT,               -- JSON EncodeParams
  out_path       TEXT, out_bytes INTEGER, audio_bytes INTEGER, cbr128_bytes_est INTEGER,
  q_ref_mean     REAL, q_out_mean REAL, evals INTEGER, fallback TEXT,
  features       TEXT,               -- JSON predictor features (§14), MUSIC only
  chosen_v       REAL,               -- OptimizeResult.vbr_v: the VBR search's V, also when ABR or the reference ships (D-011)
  error          TEXT,
  elapsed_s      REAL,
  updated_at     TEXT NOT NULL       -- ISO-8601 UTC
);
```
**Up-to-date rule:** skip a file (`SKIPPED_UP_TO_DATE`) when a row exists with the same `source_size`, `source_mtime_ns`, `tool_version` and `settings_hash`, its status isn't `ERROR`, and (for converted rows) `out_path` still exists with size `out_bytes`. `--force` ignores the rule. Classification results are reused under the same rule, so re-runs don't need the model.

---

## 13. Concurrency and resources (`runner.py`)

- **Stage A** (main process):
  - discovery;
  - probing with a `ThreadPoolExecutor(8)` of ffprobe calls;
  - classification: one model instance; windows from all files are queued and scored in batches of 16 (window decoding runs in a thread pool of 4).
- **Stage B:** `ProcessPoolExecutor(max_workers=jobs, mp_context=spawn)`, one file per task (`pipeline.process_file`). The worker initialiser sets `OMP_NUM_THREADS=1`, `NUMBA_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1`, and imports nothing from torch.
- Results stream back with `as_completed`. The main process upserts the manifest and updates a Rich progress bar.
- **v0.2 image pass:** stage A also probes images with Pillow (in the same thread pool) and fills a second queue. Stage **B1** (image workers, `image.pipeline.process_image`) drains completely before stage **B2** (audio) is submitted. Image work is pure Python (Pillow + numpy), spawns no subprocess and imports neither torch nor visqol. Effort profiles (§8.8) control the image search grid: `fast` = one quality/scale pass, `normal` = full grid, `max` = full grid plus a second SSIM window. `-j` sizes both passes. Image timeout: 60 s per image (`max(60, 4 × megapixels)` for very large sources).
- **Subprocess timeouts:** probe 30 s; window decode 30 s; excerpt encode/decode 60 s; full decode/encode `max(120, 3 × duration_s)` s. Images spawn no subprocess.
- **Ctrl-C:** stop submitting; cancel pending futures; give running workers 10 s, then terminate the pool; delete `tmp/`; write a partial report; exit 130.
- **Memory:** workers hold only excerpt arrays (≤ 6 × 14 s × 2 ch × 44.1 kHz float32 ≈ 30 MB). The analysis pass streams.
- **Targets** (normal effort, Apple Silicon, 4-minute track; measured in Phase 7, escalate if missed by > 2×): classification ≤ 2 s per file; optimise + encode + validate ≤ 60 s per file per worker. Phase 0 check (F6, F7, F10; D-008): ViSQOL alone is ≈ 48 s at normal effort with one thread per worker (worst case, including the ABR candidate, D-011), and a CED batch of 16 windows takes 0.11 s on MPS, so both targets are plausible. The first ViSQOL call in a fresh worker process costs about 2 s extra (numba loads its cached kernels).

---

## 14. Learned V predictor (`encode/features.py`, `encode/predictor.py`)

- **Features** (fixed order, stored as JSON in the manifest for every MUSIC file processed with `normal` or `max` effort):
  - `duration_s`, `mean_rms_db`, `std_rms_db`, `mean_flux`, `p90_flux`, `mean_hf_ratio`, `p90_hf_ratio`, `side_ratio_db` (−60 if mono or None), `crest_db`, `is_dual_mono`, `src_is_lossless`, `src_bitrate_kbps` (0 if lossless);
  - `label_means[l]` for `PREDICTOR_LABELS` — 20 AudioSet labels, frozen in `labels.py` after F7: Classical music, Rock music, Heavy metal, Electronic music, Hip hop music, Jazz, Pop music, Piano, Guitar, Drum kit, Orchestra, Singing, Choir, Ambient music, Techno, Acoustic guitar, Bass guitar, Synthesizer, Folk music, Noise.
- **Target:** `chosen_v` (the VBR search's V, D-011) for rows with `fallback == "none"` and a non-NULL `chosen_v`, whether VBR or ABR shipped.
- **Model:** `sklearn.ensemble.HistGradientBoostingRegressor(loss="quantile", quantile=0.2, max_iter=300, learning_rate=0.05, max_leaf_nodes=15, random_state=0)`. Quantile 0.2 biases predictions toward lower V (higher quality), so a predicted start is usually safe.
- **Training** (`train-predictor`): requires ≥ 50 rows (else exit 2 with a message). 5-fold CV reports MAE and *coverage* (the fraction of rows with `pred ≤ true`). Save `~/.cache/audioconvert/predictor.joblib` plus `predictor.json` (feature list, sklearn version, n_rows, CV metrics, created_at).
- **Use:** if the file exists and its feature list matches, `prior_v = predict(features)`; in `fast` effort, `prior_v − 0.5`. On any load error, log a warning and ignore the predictor.
- **Acceptance:** CV MAE ≤ 0.5 V and coverage ≥ 0.75 on the Phase 7 corpus. Otherwise the predictor stays off by default.

---

## 15. Reporting (`report.py`)

**Console** (Rich):
- a progress bar per stage;
- a final table of counts by `Status`;
- totals: input bytes (music files), output bytes, **savings vs the CBR 128 estimate** and **vs source**;
- the 10 largest savings;
- every `ERROR` with its one-line message;
- **v0.2:** the image pass is printed before the audio pass; totals split into audio and image bytes, and images report how many landed near the 1 MB cap versus hit the quality floor or minimum-size shortfall.

**JSON report** (`report-<ts>.json`):
```json
{
  "tool_version": "...", "lame_version": "4.0", "started_at": "...", "finished_at": "...",
  "input": "...", "output": "...", "settings": { ... }, "media": "audio",
  "totals": { "found": 0, "ignored_by_extension": 0, "by_status": {"converted": 0, ...},
              "by_media": {"audio": {}, "image": {}},
              "music_bytes_in": 0, "bytes_out": 0, "cbr128_bytes_est": 0,
              "savings_vs_cbr128_pct": 0.0, "median_chosen_v": 0.0, "mean_dq": 0.0,
              "image_bytes_in": 0, "image_bytes_out": 0, "image_at_cap": 0,
              "image_shortfalls": 0 },
  "files": [ { "media": "audio", "source": "...", "status": "...", "decision": "...", "music_ratio": 0.0,
               "reasons": [], "out": "...", "out_bytes": 0, "cbr128_bytes_est": 0,
               "params": {...}, "q_ref_mean": 0.0, "q_out_mean": 0.0, "evals": 0,
               "fallback": "none", "validation_problems": [], "error": null, "elapsed_s": 0.0 },
             { "media": "image", "source": "...", "status": "...", "out": "...", "out_bytes": 0,
               "params": {"format": "jpeg", "width": 0, "height": 0, "quality": 0,
                          "subsampling": 2, "scale": 1.0},
               "ssim": 0.0, "ssim_min": 0.0, "psnr_db": 0.0, "fallback": "none",
               "validation_problems": [], "error": null, "elapsed_s": 0.0 } ]
}
```
`classify --json` writes the same `files[]` shape, with only gate fields filled in. Image rows always precede audio rows in `files[]`, matching execution order (§5.1).

---

## 16. Settings and defaults (`config.py`)

```python
@dataclass(frozen=True, slots=True)
class Settings:
    # paths & discovery
    recursive: bool = False
    follow_symlinks: bool = False
    probe_all: bool = False
    include_video: bool = False
    # gate
    classifier: Literal["ced", "heuristic"] = "ced"
    ced_model: str = "mispeech/ced-mini"
    ced_revision: str = "26c3ebcae85d4330f4fc26763f029539a3afcda0"  # F7, D-006
    min_duration_s: float = 15.0
    tau_music: float = 0.50
    tau_music_low: float = 0.30
    tau_speech: float = 0.50
    music_ratio_hi: float = 0.60
    music_ratio_lo: float = 0.30
    speech_ratio_max: float = 0.30
    uncertain_policy: Literal["skip", "convert"] = "skip"
    force_music: bool = False
    # optimiser
    effort: Literal["fast", "normal", "max"] = "normal"
    eps_mean: float = 0.02
    eps_min: float = 0.08
    hf_lsd_tol_db: float = 2.0  # D-010 (was 1.0)
    stereo_tol_db: float = 0.5
    prior_v: float = 5.0
    v_min: float = 0.0
    v_max: float = 9.0
    lowpass_hz: int | None = None  # None = pin to reference's measured lowpass
    dual_mono_side_db: float = -50.0
    compat: Literal["standard", "strict"] = "standard"
    mp3_reencode_above_kbps: int = 160
    # post
    art: Literal["keep", "shrink", "drop"] = "shrink"
    art_max_px: int = 300
    art_max_bytes: int = 48_000
    tags: Literal["essential", "all", "none"] = "essential"
    use_repack: bool = True  # only if mp3packer exists
    # v0.2 image pipeline (§22; values fixed by F16–F19 and D-015)
    media: Literal["audio", "images", "auto"] = "audio"
    image_target_bytes: int = 1_000_000  # user-specified 2026-11-22; hard cap
    image_format: Literal["jpeg", "png", "webp"] = "jpeg"
    image_width: int | None = None  # explicit output width; None = auto
    image_height: int | None = None  # explicit output height; None = auto
    image_min_side: int = 1024  # longest-side floor for auto-downscaling
    image_quality_min: int = 45  # lowest Pillow quality tried (D-015)
    image_quality_step: int = 10  # grid step in normal effort (fast 20, max 5)
    image_ssim_floor: float = 0.98  # mean 8x8 tile SSIM vs the downscaled reference
    image_ssim_p10_floor: float = 0.95  # 10th-percentile tile SSIM (D-015)
    image_psnr_min_db: float = 35.0  # guard (D-015; was provisionally 40)
    # run
    jobs: int = max(1, (os.cpu_count() or 2) - 1)
    force: bool = False
    overwrite: bool = False
    dry_run: bool = False
```
`settings_hash` covers: `effort, eps_mean, eps_min, hf_lsd_tol_db, stereo_tol_db, lowpass_hz, compat, art, art_max_px, art_max_bytes, tags, mp3_reencode_above_kbps, dual_mono_side_db`, plus the gate thresholds and (from v0.2) `media, image_target_bytes, image_format, image_width, image_height, image_min_side, image_quality_min, image_quality_step, image_ssim_floor, image_ssim_p10_floor, image_psnr_min_db`. A changed image setting must invalidate image manifest rows just as an audio setting invalidates audio rows (§12, §22.5).

---

## 17. Error handling

| Condition | Behaviour | Status |
|---|---|---|
| Required tool missing (`ffmpeg`, `ffprobe`, `lame`), or a runtime-group Python module (§19) fails to import | Abort before any work, exit 3 with a `brew install …` or `uv sync` hint (D-009) | — |
| LAME version not 4.0.x | Warn and continue (D-001) | — |
| ffprobe fails / no audio / DRM | Skip the file | `SKIPPED_NOT_AUDIO` |
| Window decode fails for some windows | Score the rest; if > 50% fail → `SKIPPED_NOT_AUDIO (undecodable)` | — |
| Classifier exception on a batch | Retry that batch on CPU once; then `ERROR` for the affected files | `ERROR` |
| CED label list at load differs from `AUDIOSET_LABELS` | `ClassifierError`; abort before any work, exit 3 (no silent fallback, §7.5) | — |
| CED batch has a probability outside [0, 1] | Same as a classifier exception on that batch | `ERROR` |
| Reference lowpass line missing from LAME stderr | `ToolError` for that file (never guess the lowpass, §8.7) | `ERROR` |
| Encode/decode subprocess error or timeout | That candidate fails (`fail_reasons += ("tool",)`); 3 tool failures in a row → `ERROR` | — |
| Alignment failure | Candidate fails with `"align"` | — |
| Validation fails twice | No output, temp deleted | `ERROR` |
| Disk full / permission error on OUT | `ERROR` for the file; if 3 in a row, abort the run (exit 1) | `ERROR` |
| Unexpected exception in a worker | Caught in `process_file`; message logged, traceback at DEBUG | `ERROR` |
| Image cannot be opened/decoded by Pillow (v0.2) | Skip the file with a one-line reason | `SKIPPED_NOT_IMAGE` |
| Animated image (v0.2) | Skip: only the first frame would be converted | `SKIPPED_ANIMATED_IMAGE` |
| No encode fits the 1 MB cap at the quality floor above `image_min_side` (v0.2) | Keep the source, report the shortfall (`fallback = "min_side"` or `"quality_floor"`) | `IMAGE_PASSTHROUGH` |
| Image validation fails (v0.2) | Re-encode once at a safer quality; if it still fails, write nothing and delete temp | `ERROR` |

Exceptions (`errors.py`): `AudioconvertError` ← `MissingToolError`, `ToolError(args, returncode, stderr_tail)`, `ProbeError`, `AlignmentError`, `ValidationError`, `ClassifierError`. Image failures that are per-file skips use the `Status` values above; a genuinely unexpected image error follows the same worker rule as audio.

---

## 18. Testing and evaluation

### 18.1 Test markers
- `unit` (default, no external tools)
- `tools` (needs ffmpeg/lame)
- `ml` (needs torch and the CED weights)
- `slow` (> 10 s)
- `e2e`

The fast loop is `pytest -m "not ml and not slow"`.

### 18.2 What must be tested
- **Unit:**
  - dataclasses and config;
  - discovery (with `tmp_path` trees: hidden files, symlink loop, nested OUT);
  - ffprobe JSON parsing (canned JSON);
  - decision rule (synthetic `WindowScore`s, every row of the §7.6 table);
  - excerpt selection (synthetic `AnalysisResult`; the `quiet` pick lands in a quiet, valid passage and falls back to `spread` when none qualifies, D-012);
  - guards (synthetic numpy: an identical signal passes, low-passed fails G2, mono-collapsed fails G3);
  - alignment (a known shift is recovered);
  - **optimiser with a fake evaluator** (monotone, noisy-but-monotone, all-fail, all-pass, non-monotone bump; ABR 128 (D-011): ships when no V passes, ships when its `excerpt_bytes` are smaller, loses when larger, is skipped for dual-mono sources, must pass the holdout in `max`; `vbr_v` is kept in every case);
  - LAME command builder (exact argv for VBR, CBR and ABR; `-q 4` everywhere; `ValueError` for `-q` < 3 and for an `abr_kbps` that doesn't match the mode);
  - lowpass stderr parser (returns the lower edge; None without the line);
  - `cbr128_bytes_est` against the F13 numbers (`n_samples = 1_323_000` → 481 071; the real file is 481 070);
  - frame scanner (synthetic valid frames; a free-format header, CRC on, MPEG-2, garbage between frames and an ID3v2.4 header must all fail);
  - tag writer round trip (Latin-1 vs UTF-16; zero padding: file size equals the frames plus the exact tag size);
  - art shrink (2000 px PNG → ≤ 300 px baseline JPEG ≤ 48 KB);
  - manifest up-to-date rule;
  - report JSON schema.
- **Tools:** canonical chain output length; dual-mono detection on generated WAVs; `encode_pcm` → `decode_mp3_bytes` → `align` round trip (lag 1105, output length equals input); reference lowpass parse (16538 stereo, 20094 mono) and a `-V 5 --lowpass 16.538` candidate printing the same band; `cbr128_bytes_est` ≥ the real reference file size and within 1 byte of it on a few lengths; full `validate` on a real LAME output, VBR, CBR and ABR (ABR carries a `Xing` frame, F15).
- **ML:** CED loads at the pinned revision; the loaded `id2label` equals `AUDIOSET_LABELS`; outputs lie in [0, 1]; label anchors exist in `AUDIOSET_LABELS`; macOS `say -v Daniel -o speech.aiff` speech → speech > 0.5, music < 0.3 and NOT_MUSIC (the default voice scores `Speech` 0.47, F7, D-007); real fixture clips (gitignored, from `scripts/fetch_fixtures.py`) → expected verdicts. Skip if absent.
- **E2E:** a temp tree with music, speech, a `.txt`, a `.jpg`, a corrupt `.flac`, a 5 s clip, a nested folder, a duplicate target and an OUT folder inside INPUT. Assert statuses, that outputs exist and validate, that **source files are byte-identical before and after** (SHA-256), and that a second run gives only `SKIPPED_UP_TO_DATE`.
- **Image unit (v0.2):** `ImageParams` round trip; the optimizer with an injected fake scorer (highest quality under budget wins; SSIM floor and min-side shortfall → passthrough; never writes above `image_target_bytes`; explicit width/height and aspect-ratio preservation; deterministic); media routing and image-before-audio ordering; manifest/report rows.
- **Image tools (v0.2):** Pillow encode → decode round trip; SSIM of identical images = 1 and of a degraded image < 1; PSNR sanity; validation rejects a truncated JPEG and a wrong-format file; downscaling preserves aspect ratio; ICC/alpha survive the chosen path.
- **Image E2E (v0.2):** a temp tree with a large JPEG, a PNG with alpha, a tiny icon, an animated GIF, an audio file and a `.txt`; with `--media auto`, image rows precede audio rows, sources keep their SHA-256, every output is ≤ 1,000,000 bytes unless the shortfall rule applies, and a second run is all `SKIPPED_UP_TO_DATE`.
- **Image corpus (v0.2, local, never committed):** `/Users/ycechung/Pictures/MID img/compress img` (~50 JPEGs, 2–7 MB, 12–16 MP, plus 2 `.mp4` files that must be ignored). T11.1 uses it to calibrate F16–F19 and T11.7 checks a full pass over it. Do not copy these files into the repo.

### 18.3 Classifier calibration corpus (local, never committed)
`corpus/classify/{music,not_music,edge}/…` with `labels.csv` (path, label, note). At least 300 files. Sources:
- GTZAN music/speech set;
- MUSAN (OpenSLR 17: music / speech / noise);
- LibriVox public-domain audiobooks;
- the user's own podcasts and voice memos;
- macOS `say` output;
- the user's own music library, sampled across genres.

`scripts/calibrate_classifier.py` outputs a confusion matrix and a threshold sweep (CSV), and can fit the heuristic weights.

### 18.4 Compression benchmark corpus (local)
At least 30 lossless tracks:
- EBU SQAM codec torture items (castanets, harpsichord, glockenspiel, speech-with-music);
- several genres, including dense rock/metal, solo piano, orchestral, electronic, lo-fi, and mono/dual-mono recordings;
- at least two 48 kHz/24-bit sources.

`audioconvert bench` writes a CSV with these columns:
- file, duration, chosen params, evals, fallback;
- shipped mode (VBR / ABR / reference) and `vbr_v`;
- bytes for: ours, CBR128, `--abr 128`, `-V 5` default, `-V 2`;
- the excerpt `reason`s that failed for the first failing V above `vbr_v`, so `quiet` false rejects (fade-outs, D-012) show up;
- q_ref, q_out, holdout dq;
- runtime.

### 18.5 Release acceptance criteria
| ID | Criterion |
|---|---|
| A1 | Calibration corpus at default thresholds: non-music false-convert ≤ 1%, music recall ≥ 97%, UNCERTAIN ≤ 5%. |
| A2 | 100% of benchmark outputs pass §11 (V1–V7). |
| A3 | Holdout check (2 unseen excerpts per track, measured by `bench`) passes `eps_min` on ≥ 95% of tracks in `normal` effort and 100% in `max`. |
| A4 | No output audio is larger than its CBR128 estimate (hard). Median savings vs CBR128 are reported overall and per §18.4 group, with the shipped mode (VBR / ABR / reference) counts. Expectation (F15, D-013): about 4 % median on dense, lossy-sourced commercial masters (mostly ABR 128), more on sparse material such as solo piano (a hand-run piano track saved 33.6 %). The **[OPUS]** gate reviews the search space before release if the overall median is < 3 %, or if a sparse group (solo piano, SQAM) saves less than the dense group. |
| A5 | Re-running on the same input converts 0 files. |
| A6 | Sources are byte-identical after any run (E2E hash check). |
| A7 | `normal` effort meets the §13 runtime targets within 2×. |

---

## 19. Dependencies and environment

**System (Homebrew):**
- `ffmpeg` (provides ffprobe; libsoxr preferred, but Homebrew's build has none, F9), `lame` (4.0.x, D-001) — required;
- `mpg123` — strongly recommended;
- `mp3val`, `mp3packer` — optional (mp3packer has no Homebrew formula, F11).

**Python:** **3.13** pinned with uv (`uv python install 3.13 && uv python pin 3.13`). The machine's default Python is 3.15.0, which can't run this project: torch and visqol-python's `libsvm-official` have no `cp315` wheels (F8). Don't change the pin without an [OPUS] decision.

`pyproject.toml` dependencies (minimum versions; uv lockfile pins exact versions):

| Group | Packages |
|---|---|
| runtime | `typer>=0.12`, `rich>=13.7`, `numpy>=2.0`, `scipy>=1.13`, `soxr>=0.5`, `mutagen>=1.47`, `pillow>=11`, `visqol-python[accel]>=3.7` |
| extra `ml` (default install path) | `torch>=2.5`, `torchaudio>=2.5`, `transformers>=4.46` |
| extra `predictor` | `scikit-learn>=1.5`, `joblib>=1.4` |
| dev | `pytest>=8`, `pytest-timeout`, `ruff>=0.7`, `mypy>=1.13` |

No other runtime dependencies without an [OPUS] decision.

---

## 20. Phase 0 facts (answered in `docs/facts.md`)

Measured in Phase 0 (T0.3–T0.6) and reconciled by the T0.7 gate on 2026-10-19 (decisions D-001–D-009). F1–F14 audio numbers come from synthetic signals; P4/P7 re-check them on real tracks. F15 (search review, D-010–D-013) uses 17 real, lossy-sourced tracks. `docs/facts.md` has the commands, tables and caveats.

| ID | Question | Answer | Used by |
|---|---|---|---|
| F1 | Stderr wording and value of the lowpass for `-b 128` | `Using polyphase lowpass filter, transition band: 16538 Hz - 17071 Hz` (stereo), `20094 Hz - 20627 Hz` (mono), at any `-q`. Pin with the **lower** edge (D-003). | §8.4, §8.7 |
| F2 | Lowpass and average bitrate for `-V 0…9` | Table in facts. `-V 5` has the reference's band; from `-V 6.5` the default lowpass is lower. | §8.7 tuning |
| F3 | LAME writes no ID3 tag by default | Confirmed. | §10 |
| F4 | Raw input flags, stereo and mono | Work. `-m m` is required for mono; `--resample 44.1` is mandatory. | §8.4 |
| F5 | FFmpeg pipe decode gapless-exact? | No for stdout encodes (no tag: lag 1105, extra samples). Tagged files decode exactly from a file path; a pipe decode keeps 695 padding samples (D-004). | §8.4, V6 |
| F6 | ViSQOL speed, determinism, CBR128 vs `-V 5` | 0.38 s per 10 s excerpt (all threads), 1.6 s single-threaded; deterministic to 4e-14, not bit-exact; reacts to the lowpass up to ~19 kHz on synthetic signals (D-008). | §8.5, §8.8, §13 |
| F7 | CED-mini sha, label strings, logits vs probabilities, timing | sha `26c3ebcae85d4330f4fc26763f029539a3afcda0`; all anchors exact; outputs are probabilities; labels come from an unpinned CSV, so they are vendored (D-006); 110 ms (MPS) / 255 ms (CPU) per batch of 16. | §7.5, §7.6, §14, §16 |
| F8 | Wheels on Python 3.13 and 3.15 | 3.13 works; 3.15 has no torch or `libsvm-official` wheels. Keep 3.13. | §19 |
| F9 | Homebrew ffmpeg includes libsoxr | No; `swr` fallback. | §8.1 |
| F10 | `-q 0` vs `-q 2` | VBR `-q 0…4` are byte-identical; CBR `-q 0` is 4–7× slower and worse. Every encode uses `-q 4` (D-002). | §8.8, §8.10 |
| F11 | mp3packer availability | Not available (no Homebrew formula); flags unverified. | §9.3 |
| F12 | Players display Latin-1 and UTF-16 ID3v2.3 frames (manual) | **Open**: checked in T3.7. | §10 |
| F13 | Xing frame and byte counts vs scanned frames | Frames field = scanned − 1; bytes field = file size without ID3; tag frame 417 bytes. Exact CBR 128 size formula (D-005). | V3, §8.9 |
| F14 | Installed LAME version and the 3.101-line CBR/ABR regression | LAME 4.0; regression signature at `-q 0`/`-q 2` for CBR and ABR, VBR unaffected; `-q 4` ≥ default `-q 3` on all signals (D-001). | R2, §1.1, §6, §17, §19 |
| F15 | Why VBR rarely beats CBR 128 at ViSQOL parity (real music) | An encoder property. VBR at the reference's size scores 0.023 lower. The v1.1 excerpts miss quiet passages, where high V fails. G2 at 1.0 dB rejects LAME's own `-b 128`. ABR 128 is −4.5 % at whole-track dq −0.016 (D-010–D-013). | R5, §6, §8.3–§8.9, §11, §14, §16, A4 |
| F16 | Image 1 MB feasibility on the local photo corpus | **Measured (T11.1, canonical SSIM constants):** 2/6 photos fit ≤1,000,000 B at original size (q75); the other 4 reach the 0.98 mean tile floor at scales 0.3–0.8. Downscaling works; no image failed above the 1024 px floor. | §22.1, §22.4, §16 |
| F17 | Image quality/bytes curve with a proper SSIM metric | **Measured (T11.1):** q95→45 step 10, SSIM8 0.985–0.999, p10 0.965–0.997, PSNR 36–48 dB; Gaussian-window SSIM reads 0.01–0.05 lower, so tile SSIM was chosen as the production metric (D-015). | §22.1, §22.4, §16 |
| F18 | Pillow preserve/drop behaviour for alpha, palette and ICC | **Measured (T11.1):** PNG/WEBP keep RGBA alpha; JPEG rejects RGBA/P; ICC survives JPEG/WEBP, not PNG. JPEG `optimize=True` raises `OSError: broken data stream` on high-entropy images → fallback to `optimize=False` (D-015). | §22.3, §22.4, §22.6 |
| F19 | Downscale step and minimum-side behaviour | **Measured (T11.1):** first passing scales 1.0/0.8/0.4/0.3; aspect-ratio delta ≤0.0012; smallest output 1,474×979, longest side ≥1024. The 1024 px floor was never hit. | §22.4, §16 |
| F20 | Camera MPO photos vs the animated rule | Pillow reports `MPO`, `n_frames=2` for real camera JPEGs; treat them as still JPEGs, skip only GIF/TIFF animations (D-016). | §22.2, §22.3 |

A fact that later contradicts this spec goes to `docs/facts.md` first; the **[OPUS]** owner of the affected phase updates the spec and logs a decision. F16 (with non-canonical constants) originally suggested the 0.98 floor was unreachable; the full T11.1 spike disproved that with correct constants and produced D-015's final values.

---

## 21. References

- LAME project: https://lame.sourceforge.io/
- LAME USAGE (`-V5` ≈ 132 kbps on typical music): https://git.stg.centos.org/source-git/lame/blob/c8/f/USAGE
- Hydrogenaudio wiki, LAME (fractional `-V`, recommended settings): https://wiki.hydrogenaudio.org/index.php?title=LAME
- LAME 3.101 beta builds and the CBR/ABR regression note: https://www.videohelp.com/software/Lame-MP3 (regression measured for LAME 4.0 in F14)
- Hydrogenaudio wiki, MP3packer: https://wiki.hydrogenaudio.org/index.php/MP3packer
- ViSQOL (Google): https://github.com/google/visqol
- ViSQOL v3 paper: https://arxiv.org/abs/2004.09584
- ViSQOLAudio, a metric for low-bitrate codecs: https://research.google/pubs/visqolaudio-an-objective-audio-quality-metric-for-low-bitrate-codecs/
- `visqol-python` (pure-Python port, audio mode, Apache-2.0): https://pypi.org/project/visqol-python/
- He, Williams & Fazenda, objective audio quality metrics under common degradations (DAFx 2025): https://dafx.de/paper-archive/details/zPYxwsZQRNgBM4XY2Azt4A
- CED (ICASSP 2024): https://github.com/RicherMans/CED
- CED-mini model card: https://huggingface.co/mispeech/ced-mini
- Netflix per-title encode optimisation: https://netflixtechblog.com/per-title-encode-optimization-7e99442b62a2
- AudioSet ontology: https://research.google.com/audioset/ontology/index.html
- MUSAN corpus (OpenSLR 17): https://www.openslr.org/17/
- EBU SQAM: https://tech.ebu.ch/publications/sqamcd
- mutagen: https://mutagen.readthedocs.io/
- Pillow documentation (image I/O, `optimize`, `subsampling`, ICC): https://pillow.readthedocs.io/
- Wang, Bovik & Sheikh, "Image quality assessment: from error visibility to structural similarity" (SSIM, 2004): https://www.cns.nyu.edu/~lcv/ssim/
- JPEG (ISO/IEC 10918-1) overview and libjpeg-turbo: https://github.com/libjpeg-turbo/libjpeg-turbo

---

## 22. Image compression (v0.2)

This section is the source of truth for the image pipeline. It is **additive**: §1–§21 still describe the audio pipeline unchanged. The image pipeline lives in `image/` (§5.2), is selected by `--media` (§4.2), and is **separate** from the audio optimiser: no ViSQOL, no CED, no LAME, no MP3, and **no external image tools**. The thresholds below were measured in T11.1 (F16–F19) and fixed by the T11.2 [OPUS] gate (D-015); they are final for v0.2.

### 22.1 Goal, definitions, invariants

- **Objective (user, 2026-11-22):** for **every** image, write the **highest perceptual quality** file whose size is **as close to 1,000,000 bytes as possible, and never above it**, without visible quality loss. There is **no automatic passthrough for small images**: even a 200 KB source is re-encoded toward the cap (D-014).
- **Image budget:** `image_target_bytes = 1_000_000` — decimal MB, user-specified 2026-11-22, a hard cap. An output above it is never written.
- **Image reference:** the source at the chosen output dimensions (after any downscale) encoded with Pillow as baseline JPEG `quality=95`, `subsampling=0`, `optimize=False` and decoded. SSIM/PSNR are measured against this reference, not the original pixels — otherwise downscaling would always look like a failure. `REFERENCE_IMAGE_PARAMS` (§6) holds it (D-015).
- **Perceptual floor ("without losing picture quality" made testable):** against that reference, candidate **mean tile SSIM ≥ 0.98**, **10th-percentile tile SSIM ≥ 0.95** and **PSNR ≥ 35 dB** (D-015). The SSIM is the uniform non-overlapping 8×8 tile statistic on RGB float32 pixels in [0,255] with `C1=(0.01·255)²=6.5025`, `C2=(0.03·255)²=58.5225`; `max` effort also checks 16 px tiles. The **minimum** tile score is reported but is *not* a guard (it reaches 0.50 on detailed photos; F17). The Gaussian-window variant is a spike cross-check only, not a production guard. Concretely the floor is met by downscaling rather than by crushing JPEG quality (F16, user decision 2026-11-22).
- **Fully standard image (v0.2):** JPEG output is baseline (no progressive, arithmetic or lossless mode), RGB (never CMYK), subsampling ≤ 4:2:0, aspect ratio preserved; PNG/WebP are used only where alpha/palette requires them. The output opens and `load()`s cleanly in Pillow (§22.6). No second decoder is required.
- **Invariants:** sources never modified/moved/deleted (agents.md 1); temp files only under `OUT/.audioconvert/tmp/` (2); write-to-tmp → validate → `os.replace` (3); never write a failed image (4). New **invariant 13**: an output image never exceeds the 1 MB budget. If the cap **and** the quality floor cannot both be met above `image_min_side`, write nothing and keep the source (`IMAGE_PASSTHROUGH`, `fallback = "min_side"` or `"quality_floor"`) with a reported shortfall.

### 22.2 Media modes and ordering

- `--media audio|images|auto` (§4.2) defaults to `audio` so existing scripts keep working. The interactive `run.sh` prompt **asks** every time: *audio*, *images*, or *both (auto-detect)*; the answer is passed as the flag. The v0.3 native picker (todo P12) asks the same question.
- `audio`: discovery uses `AUDIO_EXTS` only; stage B1 (images) is skipped.
- `images`: discovery uses `IMAGE_EXTS` only; stage B2 (audio) is skipped.
- `auto`: discovery walks both allowlists and verifies each file with the matching decoder (ffprobe, or Pillow for images). **B1 runs to completion before B2 is submitted**; the report lists image rows first (§5.1, §13). `--probe-all` applies to both decoders.
- `IMAGE_EXTS = {jpg, jpeg, png, webp, tif, tiff, bmp, gif}`. HEIC/AVIF are ignored in v0.2: no new dependency (invariant 11). **GIF/TIFF with `n_frames > 1`** are `SKIPPED_ANIMATED_IMAGE` — converting only the first frame would change the content. Camera MPO photos are normalised to a still JPEG (first frame): Pillow reports `format="MPO"`, `n_frames=2` for them, and a blanket `n_frames > 1` rule would skip every real photo (F20, D-016).
- Output naming follows §4.3; image and audio outputs cannot collide in practice because their suffixes differ.

### 22.3 Source policy, formats and parameters

`ImageParams` (§6) is the image analogue of `EncodeParams`: `format, width, height, quality, subsampling, optimize, keep_alpha, scale`.

| Source | Action |
|---|---|
| JPEG, no alpha | Re-encode as baseline JPEG (the `--image-format` default), highest quality within the budget (§22.4). |
| PNG/WebP/TIFF/BMP, no alpha, photographic | Re-encode to the `--image-format` target (JPEG by default); keep the lossless Pillow re-write only if it fits the budget and scores higher. |
| PNG/WebP with alpha or palette | **Never drop transparency.** Keep a format that stores it (PNG/WebP); lossless `optimize=True` re-write, kept only if smaller. `--image-format jpeg` on such a file prints a warning and is overridden. |
| Tiny images (longest side < `image_min_side`) | Downscaling is not applied; the search still runs at original dimensions (no blanket passthrough). |

- `--image-format jpeg|png|webp` sets `ImageParams.format` (default `jpeg`). `--image-width PX` / `--image-height PX` set explicit output dimensions: give one to preserve aspect ratio, both for an exact size. They are the *starting* dimensions; auto-downscaling may reduce them further but never below `image_min_side`.
- **Preserved:** alpha channel, ICC profile. **Dropped:** EXIF, XMP, IPTC, thumbnails, ID3 tails. **Never done:** rotation (including applying EXIF orientation), cropping, sharpening, colour changes. The only geometry change is the aspect-ratio-preserving downscale of §22.4.

### 22.4 Search algorithm (`image/optimizer.py`)

`optimize(image_probe, settings, profile, scorer=score)` takes the scorer as an injected callable, like §8.7's `evaluate`, so it is unit-testable without Pillow. The scorer encodes the candidate, decodes it, computes SSIM/PSNR against the reference of the *same dimensions*, and returns `ImageCandidateEval` (§6).

```
base_w, base_h = explicit width/height, else source dimensions
reference = score(REFERENCE_IMAGE_PARAMS at (base_w, base_h))
best = None
for scale in (1.0, 0.9, 0.8, ...):              # effort narrows this sequence
    w, h = round(base_w * scale), round(base_h * scale)
    if max(w, h) < image_min_side: break          # shortfall -> passthrough
    for quality in grid(high -> low, step = image_quality_step):
        for subsampling in (0, 1, 2):             # 4:4:4 -> 4:2:2 -> 4:2:0
            p = ImageParams(format, w, h, quality, subsampling,
                            optimize=True, keep_alpha, scale)
            e = score(p)                          # OSError -> retry optimize=False, record fallback
            if e.bytes <= target and e.passed:
                # "as close to 1 MB as possible" = largest passing file;
                # ties: higher ssim, then lower subsampling number
                if best is None or better(e, best): best = e
    if best is not None: break                    # no further downscale needed
if best is None: return passthrough(shortfall)
return best
```

- **Selection order (deterministic):** passing candidates are ranked by (1) largest `bytes ≤ target` — closest to 1 MB; (2) higher mean SSIM; (3) lower `subsampling` value (more chroma detail). All ties are broken in that order; no randomness.
- **Guard failures** are recorded in `ImageCandidateEval.fail_reasons`: `budget`, `ssim_floor`, `ssim_p10_floor`, `psnr_floor`, `min_side`, `alpha_lost`, `tool`. A failing candidate is never written.
- **`optimize` fallback (D-015):** Pillow 13 raises `OSError: broken data stream when writing image file` for JPEG `optimize=True` on high-entropy images (F18). The scorer catches it, retries the same candidate with `optimize=False` and sets `optimize_fallback=True` in the evaluation and report. Real corpus photos keep `optimize=True`.
- **Effort profiles (§8.8) apply to images too:** `fast` = quality step 20 and scales `(1.0, 0.8)`; `normal` = quality 95→45 step 10 and the full scale sequence; `max` = step 5 plus the 16 px tile check. Every profile enforces the *same* hard cap and guards; effort trades runtime for how close to the cap the result gets.
- **Efficiency:** stop at the first scale that yields a passing candidate, and within a scale stop trying more subsampling modes once one passes at that quality. Image work is Pillow+numpy only (≈0.05–0.09 s per encode on a 12–16 MP photo, F17).
- **F16 reconciliation:** with the canonical 8-bit SSIM constants, 2/6 sampled photos fit 1 MB at original size (q75); the other 4 reach the 0.98 mean tile floor at scales 0.3–0.8 with longest sides 1,474–4,912 px. Downscaling is the intended lever, applied only as far as needed, with the floor measured against the downscaled reference; `image_min_side = 1024` was never hit (F19).

### 22.5 Atomic write, manifest and report

1. Write the candidate to `OUT/.audioconvert/tmp/<uuid>.<ext>` (same filesystem as the target).
2. Validate (§22.6). If validation fails, re-encode once at a quality one step lower with `subsampling=0`; if that also fails → `ERROR`, delete temp, write nothing.
3. `os.replace(tmp, final)`; create parent directories first. Copy the source unchanged for `IMAGE_PASSTHROUGH` (still via tmp + atomic rename).
4. `manifest.py` gains an `image_files` table with the same discipline as §12 (single writer = main process, WAL, up-to-date rule on size + mtime + tool version + settings_hash). Columns: `source_path PRIMARY KEY, source_size, source_mtime_ns, tool_version (audioconvert + Pillow), settings_hash, status, params (JSON ImageParams), out_path, out_bytes, ssim, ssim_p10, psnr_db, optimize_fallback, fallback, error, elapsed_s, updated_at`.
5. `report.py` implements §15's `media`, `by_media` and image row fields; image rows precede audio rows.

### 22.6 Validation (`image/validate.py`, analogous to §11)

| # | Check | How |
|---|---|---|
| V-I1 | Pillow decode | `Image.open(path).verify()` then a fresh open and `load()`: no exception. |
| V-I2 | Format | `img.format` matches `ImageParams.format` (`JPEG`, `PNG`, `WEBP`). |
| V-I3 | Dimensions | `img.size == (params.width, params.height)`; aspect ratio matches the source (unless explicit exact size). |
| V-I4 | Appearance payload | Alpha present iff source had it; ICC present iff source had it; mode is RGB/L for JPEG (CMYK fails). |
| V-I5 | No junk metadata | No EXIF/XMP/IPTC/thumbnail/ID3 tail; JPEG is baseline (`progressive=False`, no arithmetic coding), `subsampling ≤ 2`. |
| V-I6 | Budget and source safety | `out_bytes ≤ image_target_bytes`; source SHA-256 unchanged from before the run. |

If V-I3–V-I5 fail only because of an unsupported save option, retry once with `optimize=False`; if that still fails, the file is an `ERROR` and nothing is written.

### 22.7 Testing and corpus

Covered by §18.2's image bullets. The local calibration/E2E corpus is `/Users/ycechung/Pictures/MID img/compress img` (~50 JPEGs 2–7 MB, 12–16 MP, plus 2 `.mp4` files that must be ignored by `--media images`). **Local only — never commit these files** (`.gitignore`). Small synthetic images for unit/tools tests live in `tests/fixtures/`.

Full-corpus check (F21, 2026-11-22): all 57 images compressed, 241,140,513 → 53,733,453 B, max output 999,793 B, 0 errors/shortfalls/validation problems, sources byte-identical.

### 22.8 Decisions and open items

- D-014 (2026-11-22) records the user's choices: 1,000,000-byte hard cap; no blanket passthrough; format policy; SSIM floor; Pillow+numpy only; preserve alpha/ICC; **allow downscaling** (this supersedes the earlier "never resize" answer); 1024 px floor; mirror audio's options; `--image-format`/`--image-width`/`--image-height`; images before audio; old v0.2 plan moves to v0.3.
- D-015 (2026-11-22, from F16–F19) fixes the thresholds: tile SSIM as the production metric; mean ≥ 0.98, p10 ≥ 0.95, PSNR ≥ 35 dB; `optimize=True` fallback on `OSError`; 1024 px floor and scale sequence unchanged; quality grid 95→45 step 10 in `normal` (fast 20, max 5).
- Open for the v0.2 gate: whether a second decoder should be optional later; whether 1 MB decimal should become user-configurable in the picker (v0.3); whether `auto` should become the CLI default after user feedback.
