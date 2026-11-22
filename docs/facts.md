# Measured facts (Phase 0 spikes)

Measured answers that override assumptions in `spec.md` until the spec is updated (AGENTS §2.1 rule 4).
Each row is filled in by the spike named in the last column. Record the exact commands and
the environment (tool versions, macOS, Python) next to the numbers.

Question wording for each fact is in `spec.md` §20 (the topic cells for F7 and F8 below follow it).
Nothing in `spec.md`, the defaults or the thresholds was changed by these spikes. The [OPUS] gate T0.7 (2026-10-19) reconciled them into spec v1.1: see `docs/decisions.md` D-001 to D-009.

**Read this first: all signals are synthetic.** `corpus/bench/` does not exist, so every number below
comes from four generated 30 s signals (`scripts/spike_common.py`, fixed seeds): `music_stereo`
(chords, bass, hi-hat noise bursts, 2.3 kHz click track, decorrelated L/R), `music_dualmono` (its mid mix
in both channels), `music_mono` (its mid mix, 1 channel) and `transient_stereo` (Karplus-Strong plucks and
castanet-like noise clicks; an extra for F14). They exercise the tools, but kbps-per-V and ViSQOL values
are **not** representative of real music (e.g. V5 averages 160 kbps on `music_stereo`; real music is nearer 130).
Do not set `prior_v`, tolerances or defaults from them. Re-run the scripts with `--corpus corpus/bench`
(up to 3 real 30 s slices are added) once real tracks exist.

**Exception: F15** uses 17 real tracks (lossy library files, no lossless sources) and a separate harness
in `.spike_work/search_review/`; its setup paragraph says what it does and does not cover.

| ID | Topic (spec §20) | Answer | Measured by | Date | Status |
|---|---|---|---|---|---|
| F1 | Lowpass stderr line and value for `-b 128` | Line is `Using polyphase lowpass filter, transition band: 16538 Hz - 17071 Hz`; the §8.4 regex matches. Stereo 16538–17071 Hz (upper edge 17071), mono 20094–20627 Hz. `qval=3` is printed. Details: F1 | T0.3 | 2026-10-19 | done |
| F2 | Lowpass and kbps for `-V 0…9` | Tables below. Default lowpass falls from none (V0) to 7824 Hz (V9); with `--lowpass 17` it stays 16538–17071 Hz. Numbers are for synthetic signals. | T0.3 | 2026-10-19 | done (synthetic) |
| F3 | LAME writes no ID3 tag by default | **Confirmed**: no ID3v2 header and no ID3v1 tail in 16/16 cases (file and stdout output). | T0.3 | 2026-10-19 | done |
| F4 | Raw input flags, stereo and mono | **Work.** Mono needs `-m m` (without it LAME writes a 2-channel file). `--resample 44.1` is mandatory: without it `-b 32`, `-b 64` and `-V 9` come out as 16/24/22.05 kHz MPEG-2. | T0.3 | 2026-10-19 | done |
| F5 | FFmpeg pipe decode gapless-exact | **No, not in general.** Encodes written to stdout have no Xing/Info frame, so decoders return lag **+1105** and **+1800** extra samples (30 s). Encodes written to a file are exact when decoded from a file path (ffmpeg or mpg123) but ffmpeg from a pipe leaves **+695** end-padding samples. Details: F5 | T0.3 | 2026-10-19 | done (contradicts §8.4) |
| F6 | ViSQOL speed, determinism, CBR128 vs `-V 5` | 0.38 s per 10 s excerpt (numba, all threads), 1.6 s with `NUMBA_NUM_THREADS=1`, 12 s without numba. Deterministic to ~4e-14, not bit-exact. Tables in F6. | T0.4 | 2026-10-19 | done (synthetic) |
| F7 | CED-mini sha, label strings, logits vs probabilities, ms per batch | Sha `26c3ebcae85d4330f4fc26763f029539a3afcda0`. All spec anchors and predictor labels exist **exactly** in the loaded `config.id2label` (not in the pinned `config.json` for 3 speech anchors). Outputs are **probabilities** (sigmoid is inside the model). 16×10 s batch: CPU 255 ms, MPS 110 ms. Details: F7 | T0.5 | 2026-10-19 | done (contradicts §7.5 sigmoid) |
| F8 | torch / torchaudio / visqol-python / numba wheels on 3.13 and 3.15 | **3.13 works** (every package has a wheel). **3.15 does not:** torch has no `cp315` wheel (torch 2.14.1: cp310–cp314), and `libsvm-official` (needed by visqol-python) has none either (source build only). Keep the 3.13 pin. The model loads with transformers 5.20.2 + `trust_remote_code`. Details: F8 | T0.5 | 2026-10-19 | done |
| F9 | ffmpeg has libsoxr | **No.** Homebrew `ffmpeg` 9.0.2 is built without `--enable-libsoxr` (`ffmpeg -hide_banner -buildconf`), so spec §8.1's `swr` fallback applies. Re-confirmed in T0.3 (also visible in `doctor`). (Homebrew's `ffmpeg-full` may include it; not tested.) | doctor run (opus), T0.3 | 2026-10-19 | done |
| F10 | `-q 0` vs `-q 2`: bytes, ViSQOL, encode time | **In VBR, `-q 0…4` give byte-identical streams in LAME 4.0** (so bytes, time and ViSQOL are identical); `-q 5` is 0.7–1.0 % larger. In CBR 128, `-q 0` is 4–7× slower than `-q 3` and scores lower (see F14). Details: F10 | T0.3, T0.4 | 2026-10-19 | done (contradicts §8.8 premise) |
| F11 | mp3packer availability | **Not available** here: no Homebrew formula or cask, no OCaml toolchain. Not installed or built (needs downloads). Details: F11 | T0.6 | 2026-10-19 | done: not available |
| F12 | Tags and cover art display in macOS Music / QuickTime | — | T3.7 (personal check) | — | open |
| F13 | Xing frame and byte counts vs scanned frames | For LAME **file** output: tag frames field = scanned frames − 1 (the tag frame is not counted); tag bytes field = file size (tag frame included). 16/16 cases. Stdout output has no tag. Details: F13 | T0.3 | 2026-10-19 | done |
| F14 | Installed LAME version | **4.0** (Homebrew; July 2026), not 3.100.x. **Regression signature present for `-q 0`/`-q 2` in CBR 128 and ABR 128** on 3 of 4 synthetic signals (Δ MOS −0.14 to −0.55 vs `-q 4`, same bytes in CBR); VBR unaffected. The reference's default `-q 3` is bit-identical to explicit `-q 3` and equals `-q 4` within 0.003 on 3 of 4 signals but is 0.084 lower on `music_stereo`. No LAME 3.100 to compare, so the reference itself: **inconclusive/borderline**. Details: F14, F14b (step 6: LAME 3.100 and 4.0 give bit-identical decoded PCM for `-b 128`; the `-q 0`/`-q 2` dips are in 3.100 too) | T0.3 | 2026-10-19 | done; decided in D-001 (reference `-b 128 -q 4`) |
| F15 | Why VBR rarely beats CBR 128 at ViSQOL parity (search-space review after the P1 hand run; **real music**, 17 tracks) | **An encoder property, not a measurement artefact.** At the reference's whole-file size, LAME 4.0 `-V` at the pinned lowpass scores 0.023 below the reference (median; below it on 14/17 tracks), and every 10 % of bytes saved costs another 0.022. Noise is far smaller (re-run 0; frame phase ≤ 0.005 per excerpt). The excerpts are **lenient**, not strict: high-V VBR fails in quiet intros and outros that hardest/loudest/spread never pick, so v1.1's three VBR picks are all below parity over the whole track (mean dq −0.022, ≤ −0.039, −0.075). G2's 1.0 dB rejects LAME's own default `-b 128` on 2/15 tracks, and ViSQOL already penalises what G2 flags (corr 0.95 with the 12 kHz+ band). **ABR 128** (`--abr 128 -q 4`, pinned lowpass) is −4.4 % in size at whole-track dq −0.016 (medians over the 15 tracks with whole-track data; −4.5 % over all 17). Details: F15 | search-review session (opus) | 2026-10-19 | done; decided in D-010–D-013 |
| F16 | Image 1 MB feasibility on the local photo corpus | **Measured (T11.1, 6 photos, canonical SSIM constants).** At original size, 2/6 images fit ≤1,000,000 B at q75 (959,058–788,586 B, SSIM8 0.989–0.996); the other 4 need downscaling to scale 0.3–0.8. The provisional 0.98 SSIM floor **is reachable** on all 6 with the ASAP-preserving scale loop and longest sides 1,474–4,912 px (≥1024). Details: F16–F19 | T11.1 `scripts/spike_image.py` | 2026-11-22 | done |
| F17 | Image quality/bytes curve with a proper SSIM metric | **Measured (T11.1).** q95→45 step 10, subsampling 0/1/2; at original size bytes fall e.g. 4,905,724→1,184,456 (DSC08364) and SSIM8 0.9988→0.9851, SSIM8 p10 0.9971→0.9654, SSIM16 0.9990→0.9870, PSNR 48.36→36.44 dB. **Gaussian-window SSIM is systematically lower than tile SSIM** at the same encode (0.9734 vs 0.9889 for DSC07722 q75; 0.9375 vs 0.9853 for DSC08364's chosen q55/sub2). Min tile SSIM can be as low as 0.50 on detailed images — use p10, not min, as a guard. Details: F17 | T11.1 | 2026-11-22 | done; **metric choice escalated to T11.2** |
| F18 | Pillow preserve/drop behaviour for alpha, palette and ICC | **Measured (T11.1).** RGBA PNG → PNG/WEBP keeps alpha (RGBA mode); JPEG refuses RGBA and P modes. Palette PNG → PNG keeps P mode/16 colours; WEBP converts to RGB (alpha lost). ICC survives JPEG and WEBP when passed explicitly, is dropped by PNG. **JPEG `optimize=True` fails with `OSError: broken data stream` on high-entropy synthetic images** (400×300 noise) but works on real corpus photos; the spike falls back to `optimize=False` and records it. Details: F18 | T11.1 | 2026-11-22 | done; **escalated to T11.2/T11.4** |
| F19 | Downscale step and minimum-side behaviour | **Measured (T11.1).** Scale loop (1.0, 0.9, …, 0.15) with round(w·s), round(h·s), LANCZOS: first passing scale 1.0 (2/6), 0.8, 0.4, 0.3, 0.3. Aspect-ratio delta ≤0.0012; smallest output 1,474×979 (longest side 1,474 ≥ 1024). All 6 pass at the reported floor without hitting the min-side cutoff. Details: F19 | T11.1 | 2026-11-22 | done |
| F20 | Camera MPO photos and the animated-image rule | **Measured 2026-11-22 (T11.3 smoke test).** Pillow reports `format="MPO"`, `n_frames=2`, `is_animated=True` for real camera JPEGs (e.g. DSC08364.JPG) because they embed a second frame. A blanket `n_frames > 1` rule skipped them as animated. Treat MPO as a still JPEG (first frame); skip only GIF/TIFF with `n_frames > 1`. | T11.3 smoke test | 2026-11-22 | done; decided in D-016 |
| F21 | Full local image corpus run (image half of the v0.2 gate) | **Measured 2026-11-22:** 57 images, 241,140,513 B → 53,733,453 B (−77.7 %); all 57 `image_compressed`, 0 errors, 0 validation problems, 0 shortfalls; max output 999,793 B, min 727,431 B. All source SHA-256 unchanged; 2 `.mp4` files ignored; no temp leftovers. Wall time 23m32s with `-j 4`. | `audioconvert convert <corpus> -o <temp> --media images -j 4` | 2026-11-22 | done |

## Environment at last measurement

- macOS (Darwin 27.0.0, arm64, Apple M4, 10 cores, 16 GB)
- Python 3.13.16 via `uv` (`.python-version`); numpy 2.5.4, scipy 1.18.1
- Homebrew, 2026-10-19: ffmpeg/ffprobe 9.0.2 (no libsoxr, links Homebrew's libmp3lame = the same LAME 4.0), lame 4.0, mpg123 1.33.7, mp3val 0.1.8; mp3packer not installed
- Python packages: torch 2.14.1, torchaudio 2.11.0, transformers 5.20.2, huggingface-hub 2.2.0, visqol-python 3.8.0, numba 0.68.0, soxr 1.1.0, mutagen 1.48.1, Pillow 13.0.0, scikit-learn 1.9.1
- `uv run audioconvert doctor` exits 0 (LAME 4.0 version warning only)

## How to reproduce

```bash
uv run python scripts/spike_lame.py     # F1–F5, F10 (bytes/time), F13, F14  → docs/spikes/lame.json, lame_report.md  (~4 min)
uv run python scripts/spike_visqol.py   # F6, F10 quality half (run after spike_lame)  → docs/spikes/visqol.json, visqol_report.md  (~15 min)
uv run python scripts/spike_lame_310.py --lame-310 <abs path to a scratch LAME 3.100 build>   # F14b → docs/spikes/lame_310.json, lame_310_report.md  (~4 min)
uv run python scripts/spike_ced.py --revision 26c3ebcae85d4330f4fc26763f029539a3afcda0   # F7, F8 → docs/spikes/ced.json, docs/ced_labels.txt  (~1 min after the first download)
```

Scratch files go to `.spike_work/` (git-ignored). `docs/spikes/*_report.md` has every table in full; this file keeps the summaries.
Encode command used throughout (spec §8.4 with the spike's `lame_argv`): PCM on stdin, MP3 on stdout (the excerpt path), or a file path as the last argument (the final-encode path):

```
lame -r -s 44.1 --bitwidth 16 --signed --little-endian -m {j|m} --resample 44.1 {-b 128 --cbr | -V N | --abr 128} [-q Q] [--lowpass KHZ] [--noreplaygain] --nohist - {- | out.mp3}
ffmpeg -nostdin -hide_banner -v error -f mp3 -i pipe:0 -map 0:a:0 -c:a pcm_s16le -ac CH -ar 44100 -f s16le pipe:1      # decode_mp3_bytes
```

---

## F1 · lowpass of the reference (`-b 128`)

Command: reference above (`-b 128 --cbr`, no `-q`, no `--lowpass`), stdin → stdout. Full stderr (stereo):

```
Assuming raw pcm input file
LAME 4.0 64bits (https://lame.sourceforge.io)
Using polyphase lowpass filter, transition band: 16538 Hz - 17071 Hz
Encoding <stdin> to <stdout>
Encoding as 44.1 kHz j-stereo MPEG-1 Layer III (11x) 128 kbps qval=3
```

| signal | stderr band (Hz) | upper edge | lowpass byte in the LAME tag (file output) |
|---|---|---|---|
| music_stereo, music_dualmono, transient_stereo | 16538 – 17071 | 17071 | 17000 |
| music_mono (`-m m`, 128 kbps on one channel) | 20094 – 20627 | 20627 | 20500 |

- The §8.4 regex `lowpass filter, transition band:\s*(\d+)\s*Hz\s*-\s*(\d+)\s*Hz` matches. The "≈17 kHz" expectation holds for stereo. **A mono source gets 20.6 kHz**, not 17 kHz.
- `--cbr` is a no-op: `-b 128` and `-b 128 --cbr` give byte-identical streams (4/4 signals).
- Default `-q` for `-b 128` is **3** (`qval=3` in stderr, and see F14 step 1).
- **Pinning (matters for §8.7 and R5).** `--lowpass X` snaps to LAME's own steps. Passing the **upper edge** from stderr (spec: `--lowpass {lowpass_hz/1000:.3f}`) moves a stereo candidate **up one step**; passing the lower edge or the value in the LAME tag reproduces the reference band exactly:

| argument (music_stereo, `-V 5`) | band it produces |
|---|---|
| reference `-b 128` | 16538 – 17071 |
| `--lowpass 16.538` (lower edge) | 16538 – 17071 |
| `--lowpass 17.000` (tag value) | 16538 – 17071 |
| `--lowpass 17.071` (upper edge, as in the spec) | **17249 – 17782** |
| `--lowpass 17.500` | 17249 – 17782 |
| `--lowpass 18.000` | 17960 – 18494 |

For `music_mono` the upper edge (20.627) happens to land in the same band as the reference (20.0, 20.5 and 20.627 all give 20094–20627; 21.0 gives 20805–21339). Effect on quality: F6, "pinning A vs B".

## F2 · `-V 0…9` (step 0.5 in `docs/spikes/lame_report.md`)

Command: `-V N` (no `-q`), stdin → stdout, with and without `--lowpass 17`; 30 s signals. Half-steps are in the report. Stereo default-lowpass bands by V (Hz): 0: none printed · 0.5: 21517–22050 · 1: 19383–19916 · 2: 18671–19205 · 3: 17960–18494 · 4: 17249–17782 · 5–6: 16538–17071 · 6.5: 15826–16360 · 7–8: 15115–15648 · 8.5: 10847–11381 · 9: 7291–7824.

**default lowpass** (average kbps of the stdout stream, i.e. audio frames only; last column = stderr transition band of music_stereo)

| V | music_stereo | music_dualmono | music_mono | transient_stereo | band Hz |
|---|---|---|---|---|---|
| 0 | 305 | 191 | 161 | 186 | none printed |
| 1 | 262 | 157 | 133 | 156 | 19383–19916 |
| 2 | 227 | 133 | 114 | 137 | 18671–19205 |
| 3 | 209 | 119 | 105 | 126 | 17960–18494 |
| 4 | 185 | 102 | 94 | 114 | 17249–17782 |
| 5 | 160 | 87 | 82 | 98 | 16538–17071 |
| 6 | 143 | 79 | 73 | 86 | 16538–17071 |
| 7 | 123 | 69 | 64 | 74 | 15115–15648 |
| 8 | 118 | 67 | 60 | 70 | 15115–15648 |
| 9 | 81 | 48 | 42 | 62 | 7291–7824 |

**`--lowpass 17`** (average kbps of the stdout stream, i.e. audio frames only; last column = stderr transition band of music_stereo)

| V | music_stereo | music_dualmono | music_mono | transient_stereo | band Hz |
|---|---|---|---|---|---|
| 0 | 269 | 162 | 136 | 184 | 16538–17071 |
| 1 | 242 | 144 | 122 | 155 | 16538–17071 |
| 2 | 214 | 125 | 108 | 136 | 16538–17071 |
| 3 | 201 | 114 | 102 | 126 | 16538–17071 |
| 4 | 182 | 101 | 92 | 114 | 16538–17071 |
| 5 | 160 | 87 | 82 | 98 | 16538–17071 |
| 6 | 143 | 79 | 73 | 86 | 16538–17071 |
| 7 | 129 | 72 | 66 | 76 | 16538–17071 |
| 8 | 124 | 70 | 63 | 71 | 16538–17071 |
| 9 | 121 | 69 | 59 | 69 | 16538–17071 |

Notes: `-V 5` has the **same band as the reference** (16538–17071). From V6.5 up the default lowpass drops below the reference's, so pinning it matters there. With `--lowpass 17`, V0 is limited to 17 kHz (269 kbps instead of 305 on music_stereo). The V→kbps mapping is for synthetic signals only.

## F3 · ID3 by default

Command: reference and `-V 5`, all four signals, file and stdout output. Result: no `ID3` header at offset 0 and no `TAG` at the end in 16/16 cases. File output starts with an `Info` (CBR) or `Xing` (VBR) frame; stdout output starts with a normal audio frame (no tag frame at all, see F5).

## F4 · raw input

| case | ffprobe result |
|---|---|
| stereo raw, `-m j --resample 44.1`, `-V 5` | mp3, 44100 Hz, 2 ch (`j-stereo MPEG-1 Layer III`) |
| mono raw, `-m m --resample 44.1`, `-V 5` | mp3, 44100 Hz, **1 ch** (`single-ch`) |
| mono raw **without** `-m m` | mp3, 44100 Hz, **2 ch** (LAME duplicates the channel) |
| `-b 32 --cbr` without / with `--resample 44.1` | 16000 Hz **MPEG-2** / 44100 Hz MPEG-1 |
| `-b 64 --cbr` without / with `--resample 44.1` | 24000 Hz **MPEG-2** / 44100 Hz MPEG-1 |
| `-V 9` without / with `--resample 44.1` | 22050 Hz **MPEG-2** / 44100 Hz MPEG-1 |
| `-b 128 --cbr` without / with `--resample 44.1` | 44100 Hz MPEG-1 both |

Raw flags `-r -s 44.1 --bitwidth 16 --signed --little-endian` work for stereo and mono on stdin. `--resample 44.1` (invariant 6) and `-m m` for mono are both required.

## F5 · gapless decode and alignment

Commands: encode 30 s signals and 10 s excerpts (5–15 s) with `-V 5 -q 0 --lowpass 17 --noreplaygain` and with the reference; LAME output to **stdout** and to a **file**; decode with `ffmpeg -f mp3 -i pipe:0 …` (spec §8.4), `ffmpeg -i FILE …` and `mpg123 -q --encoding s16 -r 44100 -s FILE`. Lag by FFT cross-correlation of mono mixes over the first 5 s, ±2400 samples (positive = decoded is late).

| LAME output | decoder | decoded − source, 30 s | lag, 30 s | decoded − source, 10 s excerpt | lag, 10 s |
|---|---|---|---|---|---|
| stdout | ffmpeg pipe (-f mp3 -i pipe:0) | +1800 | 1105 | +1368 | 1105 |
| stdout | ffmpeg file path | +1800 | 1105 | +1368 | 1105 |
| stdout | mpg123 | +1800 | 1105 | +1368 | 1105 |
| file | ffmpeg pipe (-f mp3 -i pipe:0) | +695 | 0 | +263 | 0 |
| file | ffmpeg file path | +0 | 0 | +0 | 0 |
| file | mpg123 | +0 | 0 | +0 | 0 |

Identical for all four signals and for VBR -V5 and CBR 128. Lowest peak normalised cross-correlation: 0.968 (transient_stereo); music signals 0.99–0.999.

- **LAME cannot rewrite its tag when stdout is a pipe**, so the excerpt-path encode (`- -`) contains no Xing/Info frame (not even with `-T`). Without the delay/padding info every decoder returns the stream as is: 576 encoder delay + 529 decoder delay = lag **1105** (inside the §8.4 `max_lag=2400`), and extra samples at the end. `align()` is therefore needed for every excerpt, not only as a safety net; the spec sentence "with correct gapless decoding the lag should be 0" holds only for tagged files.
- File output has an `Info`/`Xing` frame (delay 576, padding 1224 for 30 s). Decoded from a **file path**, ffmpeg and mpg123 are sample-exact. ffmpeg from a **pipe** gets the start right (lag 0) but does not trim the end padding (+695 samples at 30 s, +263 at 10 s). So V6 ("decoded sample count equals `analysis.n_samples` exactly") needs a file-path decode or a tolerance of one padding length; ±1152 would cover it.
- Cross-correlation peak after alignment: 0.968–0.999 (lowest on `transient_stereo`).

## F6 · ViSQOL (`visqol-python` 3.8.0, audio mode)

**Speed.** `measure_from_arrays`, one 10 s, 48 kHz, mono float64 pair (CBR 128 vs source), 10 cores:

| config | VisqolApi.create() s | first call s | warm call s (median) | calls |
|---|---|---|---|---|
| accel, warm numba cache, all threads | 0.022 | 0.90 | 0.38 | 6 |
| accel, cold numba cache (fresh NUMBA_CACHE_DIR) | 0.017 | 6.07 | 0.36 | 3 |
| accel, NUMBA_NUM_THREADS=1 (worker setting) | 0.017 | 2.10 | 1.62 | 4 |
| no accel (numba import blocked = extra not installed) | 0.016 | 12.21 | 12.23 | 2 |

- "accel" = numba (the `accel` extra). The no-accel row blocks the numba import, which is what a plain install without the extra does. Numba caches compiled kernels on disk (`cache=True`): the first call in a fresh process costs 0.9 s, a completely cold cache 6 s (once per machine).
- A normal-effort file needs 1 reference + up to 8 candidate evaluations on 3 excerpts = up to 27 ViSQOL calls ≈ 44 s with `NUMBA_NUM_THREADS=1` workers, ≈ 10 s with all threads (excluding LAME and ffmpeg). `max` effort (15 evaluations, 6 excerpts, per-channel) ≈ 5 min single-threaded. The whole evaluation of one excerpt (encode + decode + align + ViSQOL) took 0.5–0.6 s with all threads. T0.7 should check these against §13.

**Determinism.** The same pair scored 5 times in one process, and 6/3/4/2 times in four separate processes: results differ by at most **4.3e-14** (e.g. 3.4203472183289…). Numba and non-numba agree to 3e-14. So it is deterministic to ~1e-13 but **not bit-exact**; caches keyed on exact floats are fine (same inputs → one cached value) but never compare scores with `==`.

**Sanity.** `visqol_audio(x, x)` = 4.732 (≥ 4.7 as T4.3 expects). White noise added to the source at −40 / −30 / −20 dB: 4.705 / 4.537 / 4.004 (monotone). Scoring an 8 s degraded signal against a 10 s reference prints "Duration mismatch" and drops patches (4.578), so always pass equal lengths.

**Quality: CBR 128 vs VBR.** Method (spec §8.5): three 9 s cores (starts 1.0, 10.5 and 20.0 s) each with 1 s roll, encoded separately, decoded from the pipe, aligned, trimmed, scored with `visqol_audio` (mono mix → soxr VHQ 48 kHz). Δq = q(VBR) − q(CBR 128 of the same excerpt); mean and minimum over the 3 excerpts; bytes summed over the 3 excerpts. VBR candidates use `-q 0` and `--lowpass` pinned as in "B" below. Values for V1–V8 and the V5 `-q` checks are in `docs/spikes/visqol_report.md`.

**music_stereo** (reference band 16538–17071 Hz, `--lowpass 17`)

| setting (-q 0) | mean MOS-LQO | Δq mean | Δq min | bytes vs CBR 128 |
|---|---|---|---|---|
| CBR 128 (reference) | 3.447 | +0.000 | +0.000 | +0.0% |
| V0 | 3.855 | +0.408 | +0.388 | +108.4% |
| V1 | 3.854 | +0.406 | +0.388 | +88.0% |
| V2 | 3.835 | +0.388 | +0.365 | +66.1% |
| V3 | 3.813 | +0.366 | +0.338 | +56.3% |
| V4 | 3.761 | +0.313 | +0.270 | +41.2% |
| V5 | 3.686 | +0.238 | +0.201 | +24.6% |
| V6 | 3.627 | +0.179 | +0.115 | +11.6% |
| V7 | 3.535 | +0.088 | +0.012 | +0.2% |
| V8 | 3.497 | +0.049 | -0.018 | -3.6% |

**music_dualmono** (reference band 16538–17071 Hz, `--lowpass 17`)

| setting (-q 0) | mean MOS-LQO | Δq mean | Δq min | bytes vs CBR 128 |
|---|---|---|---|---|
| CBR 128 (reference) | 3.843 | +0.000 | +0.000 | +0.0% |
| V0 | 3.857 | +0.014 | +0.011 | +25.7% |
| V1 | 3.854 | +0.011 | +0.007 | +11.9% |
| V2 | 3.843 | +0.000 | -0.003 | -2.8% |
| V3 | 3.825 | -0.018 | -0.024 | -11.2% |
| V4 | 3.789 | -0.054 | -0.070 | -21.7% |
| V5 | 3.699 | -0.143 | -0.160 | -32.0% |
| V6 | 3.633 | -0.210 | -0.240 | -38.7% |
| V7 | 3.541 | -0.302 | -0.353 | -43.8% |
| V8 | 3.521 | -0.322 | -0.376 | -45.4% |
| V0 mono cand | 3.855 | +0.013 | +0.009 | +5.6% |
| V1 mono cand | 3.844 | +0.001 | -0.002 | -4.9% |
| V2 mono cand | 3.822 | -0.021 | -0.027 | -16.3% |
| V3 mono cand | 3.805 | -0.038 | -0.048 | -21.2% |
| V4 mono cand | 3.768 | -0.074 | -0.089 | -28.4% |
| V5 mono cand | 3.694 | -0.149 | -0.176 | -36.4% |
| V6 mono cand | 3.633 | -0.210 | -0.241 | -43.0% |
| V7 mono cand | 3.534 | -0.309 | -0.358 | -48.2% |
| V8 mono cand | 3.489 | -0.354 | -0.384 | -50.9% |

**music_mono** (reference band 20094–20627 Hz, `--lowpass 20.5`)

| setting (-q 0) | mean MOS-LQO | Δq mean | Δq min | bytes vs CBR 128 |
|---|---|---|---|---|
| CBR 128 (reference) | 4.644 | +0.000 | +0.000 | +0.0% |
| V0 | 4.660 | +0.016 | +0.013 | +17.8% |
| V1 | 4.646 | +0.002 | -0.002 | +5.3% |
| V2 | 4.602 | -0.043 | -0.055 | -8.2% |
| V3 | 4.566 | -0.078 | -0.096 | -14.0% |
| V4 | 4.465 | -0.179 | -0.221 | -22.7% |
| V5 | 4.269 | -0.375 | -0.429 | -32.4% |
| V6 | 4.126 | -0.519 | -0.579 | -39.9% |
| V7 | 3.980 | -0.665 | -0.753 | -45.9% |
| V8 | 3.882 | -0.762 | -0.822 | -49.0% |

**transient_stereo** (reference band 16538–17071 Hz, `--lowpass 17`)

| setting (-q 0) | mean MOS-LQO | Δq mean | Δq min | bytes vs CBR 128 |
|---|---|---|---|---|
| CBR 128 (reference) | 4.496 | +0.000 | +0.000 | +0.0% |
| V0 | 4.585 | +0.089 | +0.078 | +44.5% |
| V1 | 4.581 | +0.085 | +0.072 | +21.9% |
| V2 | 4.570 | +0.074 | +0.066 | +7.6% |
| V3 | 4.568 | +0.071 | +0.063 | -0.9% |
| V4 | 4.555 | +0.058 | +0.046 | -10.3% |
| V5 | 4.524 | +0.028 | +0.010 | -22.7% |
| V6 | 4.511 | +0.015 | -0.012 | -32.3% |
| V7 | 4.475 | -0.021 | -0.040 | -40.3% |
| V8 | 4.449 | -0.047 | -0.069 | -43.6% |

**Pinning A (spec §8.7 literal: upper edge) vs B (value in the LAME tag = reference band).** A moves the stereo candidates up one band (17249–17782 Hz instead of 16538–17071) and so rewards them by +0.04 to +0.17 MOS and about +1.3 % bytes at the same V (e.g. music_stereo V5: Δq +0.390 with A, +0.238 with B; transient_stereo V5: +0.072 vs +0.028). For mono, A and B are the same band. A rows:

| signal | setting | --lowpass kHz (upper edge) | resulting band Hz | Δq mean | Δq min | bytes vs CBR 128 |
|---|---|---|---|---|---|---|
| music_stereo | V4 | 17.071 | 17249–17782 | +0.484 | +0.437 | +43.5% |
| music_stereo | V5 | 17.071 | 17249–17782 | +0.390 | +0.339 | +26.3% |
| music_stereo | V6 | 17.071 | 17249–17782 | +0.307 | +0.227 | +12.8% |
| music_stereo | V7 | 17.071 | 17249–17782 | +0.205 | +0.107 | +1.2% |
| music_stereo | V8 | 17.071 | 17249–17782 | +0.161 | +0.077 | -2.8% |
| music_mono | V4 | 20.627 | 20094–20627 | -0.179 | -0.221 | -22.7% |
| music_mono | V5 | 20.627 | 20094–20627 | -0.375 | -0.429 | -32.4% |
| music_mono | V6 | 20.627 | 20094–20627 | -0.519 | -0.579 | -39.9% |
| music_mono | V7 | 20.627 | 20094–20627 | -0.665 | -0.753 | -45.9% |
| music_mono | V8 | 20.627 | 20094–20627 | -0.762 | -0.822 | -49.0% |
| transient_stereo | V4 | 17.071 | 17249–17782 | +0.104 | +0.088 | -10.0% |
| transient_stereo | V5 | 17.071 | 17249–17782 | +0.072 | +0.050 | -22.4% |
| transient_stereo | V6 | 17.071 | 17249–17782 | +0.056 | +0.023 | -32.1% |
| transient_stereo | V7 | 17.071 | 17249–17782 | +0.018 | -0.001 | -40.1% |
| transient_stereo | V8 | 17.071 | 17249–17782 | -0.009 | -0.035 | -43.4% |

**Dual-mono.** `music_dualmono` stereo-coded candidates vs mono candidates (`-m m` on `round((L+R)/2)`, spec §8.5 step 1), reference = joint-stereo CBR 128 of the dual-mono file:

| setting (-q 0, --lowpass 17) | mean MOS-LQO | Δq mean | Δq min | bytes vs CBR 128 stereo |
|---|---|---|---|---|
| V0 | 3.857 | +0.014 | +0.011 | +25.7% |
| V1 | 3.854 | +0.011 | +0.007 | +11.9% |
| V2 | 3.843 | +0.000 | -0.003 | -2.8% |
| V3 | 3.825 | -0.018 | -0.024 | -11.2% |
| V4 | 3.789 | -0.054 | -0.070 | -21.7% |
| V5 | 3.699 | -0.143 | -0.160 | -32.0% |
| V6 | 3.633 | -0.210 | -0.240 | -38.7% |
| V7 | 3.541 | -0.302 | -0.353 | -43.8% |
| V8 | 3.521 | -0.322 | -0.376 | -45.4% |
| V0 mono cand | 3.855 | +0.013 | +0.009 | +5.6% |
| V1 mono cand | 3.844 | +0.001 | -0.002 | -4.9% |
| V2 mono cand | 3.822 | -0.021 | -0.027 | -16.3% |
| V3 mono cand | 3.805 | -0.038 | -0.048 | -21.2% |
| V4 mono cand | 3.768 | -0.074 | -0.089 | -28.4% |
| V5 mono cand | 3.694 | -0.149 | -0.176 | -36.4% |
| V6 mono cand | 3.633 | -0.210 | -0.241 | -43.0% |
| V7 mono cand | 3.534 | -0.309 | -0.358 | -48.2% |
| V8 mono cand | 3.489 | -0.354 | -0.384 | -50.9% |

The mono candidate reaches the reference's quality at V1 with 5 % fewer bytes (stereo-coded: V2, −2.8 %). A true mono source is different: its reference is CBR 128 mono (4.644 MOS on `music_mono` against 3.84 for the same audio as dual-mono stereo), and candidates only match it at V1 (+5.3 % bytes), V2 is −0.043 at −8 %. So for real mono sources the §8.7 search can end in `reference_smaller` fallbacks.

**Is ViSQOL blind above 15 kHz?** (AGENTS §8 says it ignores > 15 kHz.) On these broadband synthetic signals it is not: `-V 5 -q 0` with a lower `--lowpass`, Δq / bytes vs the default lowpass (band 16538–17071), 3 excerpts:

| --lowpass kHz | music_stereo | music_dualmono | music_mono | transient_stereo |
|---|---|---|---|---|
| 10.0 | -1.77 / -25.8% | -1.79 / -24.1% | -1.78 / -25.2% | -0.80 / -9.2% |
| 12.0 | -1.48 / -19.9% | -1.49 / -18.4% | -1.49 / -19.3% | -0.55 / -6.8% |
| 14.0 | -0.88 / -10.4% | -0.88 / -9.6% | -0.88 / -10.0% | -0.27 / -3.3% |
| 15.0 | -0.55 / -5.7% | -0.56 / -5.1% | -0.55 / -5.3% | -0.11 / -1.9% |
| 16.0 | -0.25 / -1.6% | -0.26 / -1.4% | -0.25 / -1.5% | -0.05 / -0.6% |
| 17.071 | +0.15 / +1.3% | +0.15 / +1.3% | +0.15 / +1.3% | +0.04 / +0.4% |
| 19.0 | +0.42 / +3.9% | +0.44 / +3.7% | +0.43 / +3.9% | +0.10 / +1.0% |

Δq keeps rising up to 19 kHz, and a 16 kHz lowpass already costs −0.25. Real music has far less energy above 15 kHz than hi-hat bursts and clicks, so this is an upper bound; re-check on real tracks before relying on G2 being the only guard for the 15–17 kHz region.

**`-q` for VBR (quality half of F10).** `-V 5 -q 0` and `-q 2` give byte-identical streams, so Δq between them is exactly 0 (differences of 1e-14 are ViSQOL noise); `-q 5` costs +0.7 % bytes with the same score to three decimals (see F10 and the table above).

## F7 · CED-mini

- Revision: **`26c3ebcae85d4330f4fc26763f029539a3afcda0`** (HEAD of `mispeech/ced-mini` on 2026-10-19, last modified 2026-03-30). Resolved with `huggingface_hub.HfApi().model_info("mispeech/ced-mini").sha` (one call took 35 s; an earlier one stalled for over 2 min and was cancelled, so expect slow first requests).
- Files fetched at that revision (no `model.onnx`): `model.safetensors` 38 802 804 bytes (sha256 `e4070d02…b215`), `modeling_ced.py` (sha256 `c8a8e8b8…9327`), `configuration_ced.py`, `feature_extraction_ced.py`, `config.json`, `preprocessor_config.json`, `README.md`. Full hashes in `docs/spikes/ced.json`. Download took 10 s.
- **Remote code reviewed before it ran** (3 files, 856 lines): grepped all three for imports and for process, network and `exec`/`eval` calls (imports are only torch, torchaudio, transformers, csv, stdlib; none found), and read the config, the feature extractor and the classification head in full; the ViT blocks were skimmed, not read line by line. **But `CedConfig.__init__` fetches `class_labels_indices.csv` from another repo, `topel/ConvNeXt-Tiny-AT`, with no revision** (`cached_file(...)`, i.e. `main`). Snapshot fetched: `e3eaf4c49769f034942da9062d0fee436657560b`, file sha256 `cdd1049833c4b86127c2773ac0d14a2754b6a6d0d1798002ed5c66e699708429`. That repo is outside the pin (invariant 12) and the labels come from it, not from the pinned `config.json`.
- **Labels.** 527 outputs. `model.config.id2label` after loading has 527 unique entries (no gaps) with the full AudioSet display names. The pinned `config.json` has 75 shorter names instead (e.g. `Male speech` vs `Male speech, man speaking`, `Narration` vs `Narration, monologue`, `Pigeon` vs `Pigeon, dove`) and duplicates `Inside`, `Outside`. The full list as loaded is in `docs/ced_labels.txt`; the 75 differences are in `docs/spikes/ced.json` (`labels.differences`).
  - **Every string in `MUSIC_ANCHORS` (2), `SPEECH_ANCHORS` (5) and `PREDICTOR_LABELS` (20) exists exactly in the loaded `id2label`** (27/27, no near-match needed). In the pinned `config.json` three speech anchors do not match: `Narration, monologue` (has `Narration`), `Male speech, man speaking` (`Male speech`), `Female speech, woman speaking` (`Female speech`).
- **Outputs are probabilities.** `CedForAudioClassification.forward_head` applies `.sigmoid()` for `pooling == "mean"` (this model's setting) before returning it in a field named `logits`. Measured: values in [1e-11, 0.90]; applying a sigmoid again would squeeze everything into [0.5, 0.71]. Spec §7.5 says to skip the sigmoid in that case, so **skip it**. Input: 16 kHz mono float32, `CedFeatureExtractor` → `[batch, 64, 1001]` for 10 s (`target_length` 1012; variable lengths work).
- Timing, batch of 16 × 10 s windows (`[16, 64, 1001]`), median of 5 after a warm-up, torch 2.14.1 (4 intra-op threads by default): **CPU 255 ms, MPS 110 ms** for the forward pass; feature extraction (torchaudio mel on CPU) 27–36 ms per batch. CPU vs MPS max |Δ| = 7.0e-7 (limit 1e-3); batch vs single-window max |Δ| = 4.4e-7 (limit 1e-5). Load: 1.1 s after the files are cached.
- Top-5 labels, first 10 s window (from 1 s):

| clip | top 5 (probability) | max music anchor | max speech anchor |
|---|---|---|---|
| `say` default voice (results identical to `-v Samantha`), 12 s | Speech synthesizer 0.89, Speech 0.47, Narration, monologue 0.09, Female speech, woman speaking 0.05, Male speech, man speaking 0.01 | 0.001 | **0.470** |
| `say -v Daniel` | Speech synthesizer 0.93, Speech 0.63, Narration, monologue 0.04, Male speech, man speaking 0.03, Inside, small room 0.004 | 0.002 | 0.628 |
| `say -v Fred` | Speech synthesizer 0.94, Speech 0.60, Narration, monologue 0.04, Male speech, man speaking 0.03, Tick 0.01 | 0.003 | 0.596 |
| synthetic music (`music_stereo`, resampled to 16 kHz by ffmpeg) | Music 0.83, Synthesizer 0.22, Musical instrument 0.14, Drum machine 0.07, Electronic music 0.07 | 0.828 | 0.000 |
| white noise | White noise 0.52, Static 0.28, Noise 0.15, Pink noise 0.09, Speech 0.02 | 0.016 | 0.018 |
| 440 Hz sine | Sine wave 0.90, Chirp tone 0.03, Sound effect 0.02, Dial tone 0.01, Busy signal 0.01 | 0.002 | 0.002 |

macOS `say` voices are recognised as `Speech synthesizer` first. With the default voice the best speech anchor (`Speech`) is **0.47, below `tau_speech` = 0.50**, so the T2.3 acceptance "`say` speech → speech > 0.5" fails for that voice and passes for Daniel (0.63) and Fred (0.60). Music stays < 0.3 in all cases.

## F8 · wheels and Python version

- Installed on 3.13.16 (all native wheels, via `uv sync --all-extras`): torch 2.14.1, torchaudio 2.11.0, transformers 5.20.2, numba 0.68.0, llvmlite 0.50.0, visqol-python 3.8.0, soxr 1.1.0, numpy 2.5.4, scipy 1.18.1. `import torchaudio` and `torchaudio.transforms.MelSpectrogram` work with torch 2.14.1 even though the versions differ. CED-mini loads and runs with transformers 5.20.2 and `trust_remote_code=True` at the pinned revision (no compatibility errors).
- Resolution check, metadata only, nothing installed: `uv pip compile reqs.in --python-version {3.13|3.15} --only-binary :all:` on the host platform (macOS 27 arm64; `--python-platform aarch64-apple-darwin` assumes an older macOS and hides the `macosx_15` wheels). `reqs.in` = the spec §19 packages: torch, torchaudio, transformers, numba, llvmlite, visqol-python[accel], soxr, numpy, scipy, mutagen, pillow, scikit-learn, joblib.
  - **3.13: resolves, wheels only** (torch 2.14.1, torchaudio 2.11.0, transformers 5.20.2, numba 0.68.0, llvmlite 0.50.0, visqol-python 3.8.0, soxr 1.1.0, libsvm-official 3.37.0 with its `cp313` `macosx_15_0_arm64` wheel).
  - **3.15: fails on torch**: "wheels for `torch` (v2.14.1) with Python ABI tags cp310, cp311, cp312, cp313, cp314, cp314t" (no `cp315`).
  - **3.15 without torch/transformers: still fails wheels-only**, because `libsvm-official` (a visqol-python dependency) has no `cp315` wheel. With `--no-binary libsvm-official` (source build) the rest resolves (numba, llvmlite, scipy, soxr, visqol-python, numpy, mutagen, pillow, scikit-learn, joblib).
  - Nothing was installed for 3.15, so import behaviour there is untested.
- Verdict: keep Python 3.13.

## F10 · `-q 0` vs `-q 2` (LAME 4.0, default lowpass, stdin → stdout)

Bytes and encode time (30 s signals; median of 3 runs; one process at a time):

| signal | mode (30 s) | bytes q0 | q0=q1=q2=q3=q4 byte-identical | bytes q5 | q5 vs q0 | encode s q0..q4 | x realtime | encode s q5 |
|---|---|---|---|---|---|---|---|---|
| music_stereo | VBR -V2 | 849629 | yes | 857509 | +0.93% | 0.344 | 87x | 0.279 |
| music_stereo | VBR -V5 | 600802 | yes | 605190 | +0.73% | 0.305 | 98x | 0.272 |
| music_stereo | VBR -V7 | 461508 | yes | 465248 | +0.81% | 0.278 | 108x | 0.257 |
| music_dualmono | VBR -V2 | 497715 | yes | 502219 | +0.90% | 0.234 | 128x | 0.196 |
| music_dualmono | VBR -V5 | 327336 | yes | 329861 | +0.77% | 0.208 | 144x | 0.188 |
| music_dualmono | VBR -V7 | 259187 | yes | 261372 | +0.84% | 0.194 | 155x | 0.180 |
| music_mono | VBR -V2 | 428514 | yes | 432963 | +1.04% | 0.155 | 194x | 0.120 |
| music_mono | VBR -V5 | 306158 | yes | 308726 | +0.84% | 0.135 | 222x | 0.115 |
| music_mono | VBR -V7 | 238472 | yes | 240593 | +0.89% | 0.122 | 247x | 0.108 |
| transient_stereo | VBR -V2 | 514742 | yes | 518920 | +0.81% | 0.235 | 128x | 0.206 |
| transient_stereo | VBR -V5 | 367012 | yes | 369416 | +0.66% | 0.220 | 137x | 0.197 |
| transient_stereo | VBR -V7 | 279247 | yes | 281364 | +0.76% | 0.201 | 149x | 0.188 |

CBR 128 encode time for 30 s of audio, s (x realtime), median of 3, one process, `--noreplaygain`, stdout:

| signal | -q 0 | -q 1 | -q 2 | -q 3 | -q 4 | -q 5 |
|---|---|---|---|---|---|---|
| music_stereo | 1.81 (17x) | 1.29 (23x) | 0.77 (39x) | 0.45 (67x) | 0.41 (73x) | 0.39 (78x) |
| music_dualmono | 1.31 (23x) | 0.65 (46x) | 0.60 (50x) | 0.26 (117x) | 0.25 (119x) | 0.21 (144x) |
| music_mono | 1.35 (22x) | 0.56 (54x) | 0.56 (54x) | 0.19 (154x) | 0.19 (158x) | 0.14 (209x) |
| transient_stereo | 1.80 (17x) | 1.02 (29x) | 0.70 (43x) | 0.37 (82x) | 0.35 (87x) | 0.32 (94x) |

ReplayGain on (final-encode setting) vs `--noreplaygain`, V5 -q 0: music_stereo 0.334 s vs 0.305 s, music_dualmono 0.236 s vs 0.208 s, music_mono 0.166 s vs 0.135 s, transient_stereo 0.246 s vs 0.220 s.

- **For VBR, `-q 0`, `1`, `2`, `3`, `4` produce byte-identical streams** at V2, V5 and V7 on all four signals (checked by comparing the bytes; decoded PCM is therefore identical too). `-q 5` is different, 0.7–1.0 % larger and ~10 % faster. So in LAME 4.0 `-q 0` buys nothing over `-q 2` for the candidate encodes, and spec §8.8's `algo_quality = 0` is harmless there but has no effect.
- For CBR 128, `-q` does change the stream (groups of identical streams: {default, q3}, {q0}, {q1}, {q2}, {q4}, {q5, q6}, {q7, q8, q9}), `-q 0` costs 4–7× the time of `-q 3` (stereo: 1.8 s vs 0.45 s per 30 s), and it scores **lower** than `-q 3`/`-q 4` (F14). This matters for the §8.10 strict path, which uses `algo_quality = 0` with CBR candidates.
- Quality half: Δq(`-q 0` − `-q 2`) at `-V 5` = 0 (same stream); table in F6.

## F11 · mp3packer (T0.6, about 20 min)

- Homebrew: `brew search mp3packer` / `brew info mp3packer` → no formula and no cask. No `opam`, `ocaml` or `ocamlfind` installed.
- What the web says (secondary sources only, not verified by running anything): mp3packer is Omion's OCaml program (Hydrogenaudio). A Mageia package lists version 2.04, GPLv2+; Omion's own site was reported offline; a Hydrogenaudio post says a 1.19 source build failed on Ubuntu while 1.16 built. There is a **third-party C++17 port, `Snesnopic/mp3packercpp`** (CMake, bundled minimp3, 80 commits, 1 star, empty Releases; it says only the Huffman recompression and bit-reservoir solving are ported). The Hydrogenaudio wiki page returned HTTP 403.
- A build would need downloads that this task forbids without your OK: either the OCaml toolchain (`brew install ocaml opam`) plus a source archive of unknown, possibly dead location, or a `git clone` of the unreviewed third-party port. Not attempted. CLI flags, size gain and PCM-identity are therefore **not measured**.
- Answer for §9.3 / T5.2: treat as **not available** (the step is already optional, no-op if absent). T10.1 (native repacker) stays conditional on P7.

## F13 · Xing / Info frame (LAME file output)

Command: `-b 128 --cbr`, `-V 5`, `-V 0`, `-V 9` written to a file; frame walk with the spike's `scan_mp3`.

| signal | mode | tag | scanned frames (incl. tag frame) | tag frames field | tag bytes field | file bytes | LAME-tag music length | delay | padding | tag lowpass Hz |
|---|---|---|---|---|---|---|---|---|---|---|
| music_stereo | CBR128 | Info | 1151 | 1150 | 481070 | 481070 | 481070 | 576 | 1224 | 17000 |
| music_stereo | V5 | Xing | 1151 | 1150 | 601219 | 601219 | 601219 | 576 | 1224 | 17000 |
| music_stereo | V0 | Xing | 1151 | 1150 | 1145006 | 1145006 | 1145006 | 576 | 1224 | 22100 |
| music_stereo | V9 | Xing | 1151 | 1150 | 303563 | 303563 | 303563 | 576 | 1224 | 7200 |
| music_dualmono | CBR128 | Info | 1151 | 1150 | 481070 | 481070 | 481070 | 576 | 1224 | 17000 |
| music_dualmono | V5 | Xing | 1151 | 1150 | 327753 | 327753 | 327753 | 576 | 1224 | 17000 |
| music_dualmono | V0 | Xing | 1151 | 1150 | 718298 | 718298 | 718298 | 576 | 1224 | 22100 |
| music_dualmono | V9 | Xing | 1151 | 1150 | 179518 | 179518 | 179518 | 576 | 1224 | 7200 |
| music_mono | CBR128 | Info | 1151 | 1150 | 481070 | 481070 | 481070 | 576 | 1224 | 20500 |
| music_mono | V5 | Xing | 1151 | 1150 | 306575 | 306575 | 306575 | 576 | 1224 | 17000 |
| music_mono | V0 | Xing | 1151 | 1150 | 602656 | 602656 | 602656 | 576 | 1224 | 22100 |
| music_mono | V9 | Xing | 1151 | 1150 | 157020 | 157020 | 157020 | 576 | 1224 | 7200 |
| transient_stereo | CBR128 | Info | 1151 | 1150 | 481070 | 481070 | 481070 | 576 | 1224 | 17000 |
| transient_stereo | V5 | Xing | 1151 | 1150 | 367429 | 367429 | 367429 | 576 | 1224 | 17000 |
| transient_stereo | V0 | Xing | 1151 | 1150 | 698772 | 698772 | 698772 | 576 | 1224 | 22100 |
| transient_stereo | V9 | Xing | 1151 | 1150 | 231641 | 231641 | 231641 | 576 | 1224 | 7200 |

- The first frame is the tag frame (`Info` for CBR, `Xing` for VBR) at offset `4 + side_info` (32 stereo, 17 mono); it is always a **417-byte** (128 kbps) frame, also for mono and VBR. Encoder string `LAME4.0 ` (9 bytes), TOC present.
- **Frames field = scanned frames − 1** (1150 vs 1151 scanned): the tag frame itself is not counted. **Bytes field = file size** (481 070 for CBR 128; includes the tag frame; no ID3 present). The LAME tag's "music length" is also the whole file size. 16/16 cases; no trailing bytes.
- Delay 576, padding 1224 samples (30 s: 1150 × 1152 − 576 − 1224 = 1 323 000).
- Lowpass byte in the tag: 17000 (V5, CBR stereo), 20500 (CBR mono), 22100 (V0), 7200 (V9).
- Observation for §8.9: `cbr128_bytes_est = ceil(30 × 16000) + 417 = 480 417`; the real CBR 128 stream is 480 653 bytes (1150 audio frames, stdout) and 481 070 as a file, so the estimate is 0.05 % low (frame padding). Harmless but not exact.
- Stdout output has no tag frame at all (see F5), so V3 applies to final (file) encodes only.

## F14 · LAME 4.0 and the reported CBR/ABR regression (D-001)

Environment: LAME 4.0 64bits (Homebrew). No LAME 3.100 is on this machine (ffmpeg links the same LAME 4.0), and downloading its source needs your OK, so step 6 of T0.3 was **not done** when this section was written. It was done afterwards: see **F14b** below.

**Step 1 — default `-q`.** `-b 128` prints `qval=3`. CBR 128 streams for default, `-q 0…9` on all four signals fall in the same groups: {default, 3}, {0}, {1}, {2}, {4}, {5, 6}, {7, 8, 9}. **Default is bit-identical to explicit `-q 3`** (stream and decoded PCM, 4/4 signals).

**Steps 2–5 — encodes scored against their source** (`visqol_audio` of the full 30 s file; decoded from the pipe and aligned; stdout output, so no tag frame; lowpass not pinned). SNR is an extra, plain waveform SNR of the aligned mono mix. Δ is MOS-LQO minus the `-q 4` value of the same family and signal.

| signal | family | -q | bytes | kbps | ViSQOL MOS-LQO | Δ vs -q 4 | SNR dB |
|---|---|---|---|---|---|---|---|
| music_stereo | CBR128 | default | 480653 | 128.2 | 3.451 | -0.084 | 20.03 |
| music_stereo | CBR128 | 0 | 480653 | 128.2 | 3.382 | -0.154 | 19.85 |
| music_stereo | CBR128 | 2 | 480653 | 128.2 | 3.393 | -0.142 | 19.90 |
| music_stereo | CBR128 | 3 | 480653 | 128.2 | 3.451 | -0.084 | 20.03 |
| music_stereo | CBR128 | 4 | 480653 | 128.2 | 3.535 | 0 | 20.18 |
| music_stereo | CBR128 | 5 | 480653 | 128.2 | 3.530 | -0.005 | 20.15 |
| music_stereo | ABR128 | default | 483590 | 129.0 | 3.500 | -0.042 | 20.21 |
| music_stereo | ABR128 | 0 | 470016 | 125.3 | 3.381 | -0.162 | 19.90 |
| music_stereo | ABR128 | 2 | 472775 | 126.1 | 3.389 | -0.153 | 19.97 |
| music_stereo | ABR128 | 3 | 483590 | 129.0 | 3.500 | -0.042 | 20.21 |
| music_stereo | ABR128 | 4 | 477823 | 127.4 | 3.542 | 0 | 20.20 |
| music_stereo | VBR-V5 | default | 600802 | 160.2 | 3.690 | 0 | 22.42 |
| music_stereo | VBR-V5 | 0 | 600802 | 160.2 | 3.690 | 0 | 22.42 |
| music_stereo | VBR-V5 | 2 | 600802 | 160.2 | 3.690 | 0 | 22.42 |
| music_stereo | VBR-V5 | 4 | 600802 | 160.2 | 3.690 | 0 | 22.42 |
| music_dualmono | CBR128 | default | 480653 | 128.2 | 3.849 | +0.000 | 21.32 |
| music_dualmono | CBR128 | 0 | 480653 | 128.2 | 3.631 | -0.218 | 20.44 |
| music_dualmono | CBR128 | 2 | 480653 | 128.2 | 3.703 | -0.146 | 20.67 |
| music_dualmono | CBR128 | 3 | 480653 | 128.2 | 3.849 | +0.000 | 21.32 |
| music_dualmono | CBR128 | 4 | 480653 | 128.2 | 3.849 | 0 | 21.27 |
| music_dualmono | CBR128 | 5 | 480653 | 128.2 | 3.847 | -0.002 | 21.27 |
| music_dualmono | ABR128 | default | 341857 | 91.2 | 3.785 | +0.002 | 21.05 |
| music_dualmono | ABR128 | 0 | 287233 | 76.6 | 3.515 | -0.268 | 19.99 |
| music_dualmono | ABR128 | 2 | 298659 | 79.6 | 3.565 | -0.218 | 20.20 |
| music_dualmono | ABR128 | 3 | 341857 | 91.2 | 3.785 | +0.002 | 21.05 |
| music_dualmono | ABR128 | 4 | 339868 | 90.6 | 3.783 | 0 | 20.99 |
| music_dualmono | VBR-V5 | default | 327336 | 87.3 | 3.704 | 0 | 22.45 |
| music_dualmono | VBR-V5 | 0 | 327336 | 87.3 | 3.704 | 0 | 22.45 |
| music_dualmono | VBR-V5 | 2 | 327336 | 87.3 | 3.704 | 0 | 22.45 |
| music_dualmono | VBR-V5 | 4 | 327336 | 87.3 | 3.704 | 0 | 22.45 |
| music_mono | CBR128 | default | 480653 | 128.2 | 4.645 | +0.000 | 23.36 |
| music_mono | CBR128 | 0 | 480653 | 128.2 | 4.243 | -0.402 | 22.04 |
| music_mono | CBR128 | 2 | 480653 | 128.2 | 4.349 | -0.296 | 22.24 |
| music_mono | CBR128 | 3 | 480653 | 128.2 | 4.645 | +0.000 | 23.36 |
| music_mono | CBR128 | 4 | 480653 | 128.2 | 4.645 | 0 | 23.31 |
| music_mono | CBR128 | 5 | 480653 | 128.2 | 4.642 | -0.003 | 23.31 |
| music_mono | ABR128 | default | 461985 | 123.2 | 4.634 | +0.001 | 23.46 |
| music_mono | ABR128 | 0 | 345844 | 92.2 | 4.086 | -0.547 | 21.64 |
| music_mono | ABR128 | 2 | 377625 | 100.7 | 4.198 | -0.435 | 22.07 |
| music_mono | ABR128 | 3 | 461985 | 123.2 | 4.634 | +0.001 | 23.46 |
| music_mono | ABR128 | 4 | 460709 | 122.9 | 4.633 | 0 | 23.44 |
| music_mono | VBR-V5 | default | 306158 | 81.6 | 3.696 | 0 | 22.43 |
| music_mono | VBR-V5 | 0 | 306158 | 81.6 | 3.696 | 0 | 22.43 |
| music_mono | VBR-V5 | 2 | 306158 | 81.6 | 3.696 | 0 | 22.43 |
| music_mono | VBR-V5 | 4 | 306158 | 81.6 | 3.696 | 0 | 22.43 |
| transient_stereo | CBR128 | default | 480653 | 128.2 | 4.473 | -0.002 | 13.33 |
| transient_stereo | CBR128 | 0 | 480653 | 128.2 | 4.482 | +0.007 | 13.19 |
| transient_stereo | CBR128 | 2 | 480653 | 128.2 | 4.486 | +0.011 | 13.38 |
| transient_stereo | CBR128 | 3 | 480653 | 128.2 | 4.473 | -0.002 | 13.33 |
| transient_stereo | CBR128 | 4 | 480653 | 128.2 | 4.476 | 0 | 14.17 |
| transient_stereo | CBR128 | 5 | 480653 | 128.2 | 4.474 | -0.002 | 14.15 |
| transient_stereo | ABR128 | default | 462149 | 123.2 | 4.495 | -0.009 | 13.74 |
| transient_stereo | ABR128 | 0 | 413146 | 110.2 | 4.464 | -0.040 | 13.17 |
| transient_stereo | ABR128 | 2 | 423862 | 113.0 | 4.495 | -0.009 | 13.51 |
| transient_stereo | ABR128 | 3 | 462149 | 123.2 | 4.495 | -0.009 | 13.74 |
| transient_stereo | ABR128 | 4 | 457503 | 122.0 | 4.504 | 0 | 14.36 |
| transient_stereo | VBR-V5 | default | 367012 | 97.9 | 4.515 | 0 | 14.46 |
| transient_stereo | VBR-V5 | 0 | 367012 | 97.9 | 4.515 | 0 | 14.46 |
| transient_stereo | VBR-V5 | 2 | 367012 | 97.9 | 4.515 | 0 | 14.46 |
| transient_stereo | VBR-V5 | 4 | 367012 | 97.9 | 4.515 | 0 | 14.46 |

**What the table shows.**
- **CBR 128** (bytes identical for every `-q`, so this is pure quality): `-q 0` and `-q 2` score below `-q 4` on `music_stereo` (−0.154, −0.142), `music_dualmono` (−0.218, −0.146) and `music_mono` (−0.402, −0.296), and have 0.3–1.3 dB lower SNR; on `transient_stereo` the five settings are within ±0.011. `-q 5` equals `-q 4` within 0.005. Default/`-q 3`: equal to `-q 4` within 0.0004 on `music_dualmono` and `music_mono`, −0.002 on `transient_stereo`, **−0.084 on `music_stereo`** (SNR 20.03 vs 20.18 dB, 12–16 kHz log-spectral distance 6.7 vs 5.5 dB).
- **ABR 128**: the same pattern, much stronger on bitrate: `-q 0`/`-q 2` land far below the 128 kbps target (`music_mono` 92 / 101 kbps, `music_dualmono` 77 / 80 kbps vs 123 / 91 at default) and score −0.01 to −0.55 below `-q 4`. Default = `-q 3` is within −0.042 (music_stereo) of `-q 4`.
- **VBR -V5**: `-q 0`, `2`, `4` and default are byte-identical and identical in score.
- Healthy LAME should keep quality flat or improving as `-q` falls. Here `-q 2` and `-q 0` are **worse** than `-q 4` at the same bytes by more than 0.05 MOS on 3 of 4 items for CBR 128 and ABR 128. That is the regression signature from the todo.
- I cannot listen, so no audibility claim; SNR agrees with ViSQOL in direction.

**Verdict.** **Regression signature present in LAME 4.0 for CBR and ABR at `-q ≤ 2`** (synthetic music signals; absent for VBR and for the click/pluck signal). For the reference itself (`-b 128`, default `-q 3`) the evidence is **inconclusive**: equal to `-q 4` on 3 of 4 signals, 0.084 below on one. It cannot be compared with LAME 3.100 here (**update: F14b compared them: bit-identical decoded PCM for the reference, and the same `-q` dips in 3.100**). Caveats: synthetic signals only; ViSQOL on 30 s files. Open options for T0.7 (not decided here): (a) ask the user to OK the optional step 6 (build 3.100 in the scratchpad, compare decoded PCM of `-b 128`; bit-identical means no regression for the reference); (b) re-run `spike_lame.py --corpus corpus/bench` on real tracks; (c) define the reference with an explicit `-q 4`. Whatever is chosen, CBR/ABR candidates with `algo_quality = 0` (spec §8.10) hit the affected range.

### F14b · LAME 3.100 against 4.0 (T0.3 step 6, user-approved download; 2026-10-19)

**Setup.** `lame-3.100.tar.gz` (1,524,133 bytes) from `downloads.sourceforge.net/project/lame/lame/3.100/`; SHA-1 `64c53b1a4d493237cef5e74944912cd9f98e618d` and MD5 `83e260acbe4389b54fe08e0bdbf7cddb` equal the values SourceForge lists for that file (SHA-256 `ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e`). Built out of tree in the session scratchpad with Apple clang 21.0.0 (`configure --disable-shared --disable-gtktest --disable-dependency-tracking`, `make`; no patches), `lame --version` → `LAME 64bits version 3.100`. It is not installed, not on PATH, and the project never uses it. Compared with Homebrew LAME 4.0 (`/opt/homebrew/bin/lame`) on the same four synthetic signals, the same argv (spec §8.4 form, PCM on stdin, MP3 on stdout; plus a file-output encode in Part A), decoded with the same ffmpeg. No `corpus/bench/`, so no real tracks. Re-run: `uv run python scripts/spike_lame_310.py --lame-310 <absolute path to the 3.100 frontend/lame>` (about 4 min). Raw numbers: `docs/spikes/lame_310.json`, tables: `docs/spikes/lame_310_report.md`.

**A. The reference encode (`-b 128 --cbr`, default `-q`, and explicit `-q 3`: identical results).** Both builds print `qval=3`, the same lowpass line (16538–17071 Hz stereo, 20094–20627 Hz mono) and produce the same size on every signal.

| signal | stream bytes (3.100 / 4.0) | stream bytes that differ | decoded PCM, stdout stream | decoded PCM, file output (with Info tag) |
|---|---|---|---|---|
| music_stereo | 480653 / 480653 | 4 | bit-identical | bit-identical (481070 / 481070 bytes) |
| music_dualmono | 480653 / 480653 | 1960 | bit-identical | bit-identical (481070 / 481070 bytes) |
| music_mono | 480653 / 480653 | 12 | bit-identical | bit-identical (481070 / 481070 bytes) |
| transient_stereo | 480653 / 480653 | 676 | bit-identical | bit-identical (481070 / 481070 bytes) |

The few differing stream bytes are LAME's version string in stuffing bytes (`LAME3.10…` in 3.100, `LAME4.0` plus filler in 4.0; a 4-byte change per occurrence, some split across a frame boundary); they carry no audio. **Decoded PCM is bit-identical on 4/4 signals for both the stdout stream and the file output.**

**B. CBR 128 and ABR 128 at `-q 0, 2, 3, 4`, scored with `visqol_audio` (same method as F14).** Byte counts are equal in 32/32 cells and decoded PCM is bit-identical in 31/32. The largest ViSQOL difference between the two builds is 0.00012 MOS and the largest SNR difference is 0.00004 dB.

| signal | family | bytes at -q 0 / 2 / 3 / 4 (same in both builds) | MOS 3.100 / 4.0 at -q 0 | -q 2 | -q 3 | -q 4 |
|---|---|---|---|---|---|---|
| music_stereo | CBR128 | 480653 / 480653 / 480653 / 480653 | 3.382 / 3.382 | 3.393 / 3.393 | 3.451 / 3.451 | 3.535 / 3.535 |
| music_stereo | ABR128 | 470016 / 472775 / 483590 / 477823 | 3.381 / 3.381 | 3.389 / 3.389 | 3.500 / 3.500 | 3.542 / 3.542 |
| music_dualmono | CBR128 | 480653 / 480653 / 480653 / 480653 | 3.631 / 3.631 | 3.703 / 3.703 | 3.849 / 3.849 | 3.849 / 3.849 |
| music_dualmono | ABR128 | 287233 / 298659 / 341857 / 339868 | 3.515 / 3.515 | 3.565 / 3.565 | 3.785 / 3.785 | 3.783 / 3.783 |
| music_mono | CBR128 | 480653 / 480653 / 480653 / 480653 | 4.243 / 4.243† | 4.349 / 4.349 | 4.645 / 4.645 | 4.645 / 4.645 |
| music_mono | ABR128 | 345844 / 377625 / 461985 / 460709 | 4.086 / 4.086 | 4.198 / 4.198 | 4.634 / 4.634 | 4.633 / 4.633 |
| transient_stereo | CBR128 | 480653 / 480653 / 480653 / 480653 | 4.482 / 4.482 | 4.486 / 4.486 | 4.473 / 4.473 | 4.476 / 4.476 |
| transient_stereo | ABR128 | 413146 / 423862 / 462149 / 457503 | 4.464 / 4.464 | 4.495 / 4.495 | 4.495 / 4.495 | 4.504 / 4.504 |

† The only cell whose decoded PCM differs: `music_mono` CBR 128 `-q 0`, 1251 samples in 3 frames (stream frames 695–697, around sample 803637), max |difference| 212 of 32768, 3.100-vs-4.0 SNR 64.7 dB; MOS 4.2426 vs 4.2427. Cause not investigated: a real code difference, or a floating-point difference between my build and Homebrew's, in the slowest search (`-q 0`).

**What it shows.**
- The Δ-vs-`-q 4` table in F14 is the same for 3.100: `-q 0` and `-q 2` score below `-q 4` at equal bytes (CBR: `music_stereo` −0.154 / −0.142, `music_dualmono` −0.218 / −0.146, `music_mono` −0.402 / −0.296; ABR down to −0.547), and the default `-q 3` is 0.084 below `-q 4` on `music_stereo` (CBR) and 0.042 (ABR). So the "regression signature" in F14 is a property of LAME's `-q` on these signals, not something LAME 4.0 introduced. As a test it cannot tell 3.100 from 4.0: 3.100 meets it too.
- Timing is not like for like (different compiler flags): median CBR 128 encode of 30 s, `-q 0` / `-q 3` / `-q 4`: 3.100 1.31 / 0.34 / 0.30 s, 4.0 1.68 / 0.38 / 0.36 s.
- D-001's reopen condition (3.100's default `-b 128` beating 4.0's `-b 128 -q 4` by more than 0.05 MOS on any item) is **not met**: 3.100 default minus 4.0 `-q 4`, CBR 128: `music_stereo` −0.084, `music_dualmono` 0.000, `music_mono` 0.000, `transient_stereo` −0.002 (ABR 128: −0.042, +0.002, +0.001, −0.009).

**Verdict (F14b). Regression not present in LAME 4.0 relative to 3.100:** for the reference encode 3.100 and 4.0 decode to bit-identical PCM on 4/4 signals, and for CBR/ABR at `-q 0…4` the outputs match in size and (31/32 cells) in decoded PCM, so scores agree to ≤ 0.0002 MOS. Caveats: four synthetic signals, no real tracks (transient-heavy real material is still untested); the 3.100 binary is my build (default flags), not a distribution build; one `-q 0` mono CBR cell differs locally. This does not change D-001/D-002 (reference `-q 4`, `LAME_Q = 4`); it removes the stated reason that 4.0 itself regressed, while the measured `-q 4` ≥ `-q 3`/`-q 2`/`-q 0` ordering holds for both versions. Not decided here.

## F15 · Search-space review: why VBR rarely beats CBR 128 at ViSQOL parity (real music, 2026-10-19)

**Question.** The P1 hand run (`.spike_work/music_test/`, spec v1.1 rules) fell back to the reference on 10 of 17 tracks and saved 4.5 % in total. Is that a measurement artefact (noise, excerpt choice, G2) or a property of the encoder, and which change to the search space or thresholds would help? Q1: tolerances and noise. Q2: excerpt bias. Q3: other LAME 4.0 modes at `-q 4`. Q4: what G2 measures.

**Setup.**
- **Tracks.** 17 real commercial tracks from one library, all **lossy sources**. No lossless, classical, SQAM or mono material.
  - At the user's request, the hand run's 17 sources were replaced in the library by their converted MP3s at 20:23 on 2026-10-19. The orchestrating session moved the originals to the macOS Trash. From then on, the library paths hold 128 kbps-quality transcodes and must not be read as sources.
  - So 15 tracks are a substitute set from the same library, none modified that day. They are copied into `.spike_work/search_review/src/` with SHA-256 checked against the library files (`manifest.tsv`).
  - At the user's request, the library originals of all 15 were later replaced too: they are in the 4–6 MB and 6–10 MB batches (`.spike_work/music_*_replace.tsv`), with the originals moved to the Trash. The copies in `src/` are what a re-run must use. The harness reads only those (`common.py::_manifest`), and all 15 still matched `manifest.tsv` at 22:20 on 2026-10-19.
  - Of the 15: 11 AAC (10 at 254–291 kbps, 1 at 130 kbps/48 kHz) and 4 MP3 at 320 kbps (3 of them 48 kHz).
  - Two hand-run originals were measured on excerpts before the replacement: `o04` Koi no Shirushi (Ayumi Version) and `o05` Horaism, both MP3 320 kbps. They have no whole-track data.
  - Genres: anime J-pop, C-pop ballads, US pop and hip-hop, K-pop, metal and rock, and one jazz-pop vocal.
  - Every job hashed its source before and after: unchanged on 15/15.
- **Harness.** `.spike_work/search_review/` (git-ignored) re-implements spec v1.1 §8.1–8.6 outside `src/`:
  - canonical decode;
  - §8.3 excerpts (K = 3, L = 10 s, R = 1 s);
  - §8.4 argv: `-q 4`, `--lowpass 16.538`, stdin → stdout, aligned (lag 1105);
  - visqol-python 3.8.0 in audio mode;
  - G2 and G3 as in §8.6, and `cbr128_bytes_est` (D-005).
- **Scripts.**
  - `excerpt_grid.py` encodes every config on three excerpt sets, plus a whole-file encode to get real bytes.
    - Sets: `spec` (hardest/loudest/spread); `spread3` (argmax difficulty in 3 equal segments); `even3` (content-blind cores at 1/6, 1/2 and 5/6 of the track).
    - Configs: `-V` 3.00–7.00 in steps of 0.25; `--vbr-old -V` 4.0–6.0 in steps of 0.5; `--abr` 104–128 in steps of 4; `-b 112`.
  - `fulltrack.py` encodes the whole file per config (file output, sample-exact decode from the path, F5). It scores every 10 s tile ("window") of the track with ViSQOL and G2, and also the spec cores cut from the same file.
    - Configs: ref, V3.5–6.5 in steps of 0.5, V5.25, ABR 120/124/128, OLD5.00.
  - `noise.py` measures frame-phase noise: the core stays fixed and the lead-in grows by 0, 144, …, 1008 samples.
  - `hf_visqol.py` runs the 12 kHz split; `anchor.py` scores other legitimate 128k encodes.
  - The §8.7 normal-effort search is replayed on the grid with the rules varied: `analyze_grid.py`, `proposal.py`, `pick_check.py`, `abr_check.py`. Whole-track checks: `analyze_full.py`, `whole_check.py`, `sim_quiet.py`. Tables: `f15_final.py`.
  - About 3 h on 9 workers (M4, 10 cores).
- **Re-run** (from `.spike_work/search_review/`, with `uv run --project ../.. python`):
  ```
  excerpt_grid.py N ; fulltrack.py N ; fulltrack.py N ref ABR128 ABR124 V5.25 ; hf_visqol.py N ; hf_visqol.py N ABR124 ABR128 V5.25 ; noise.py N ; anchor.py N
  analyze_grid.py ; analyze_full.py ; proposal.py ; whole_check.py ; sim_quiet.py ; f15_final.py
  ```
- **Terms.**
  - **dq** = ViSQOL(candidate) − ViSQOL(reference) on the same audio. "Excerpt path" = the §8.5 pipeline on the excerpts.
  - **Whole track** = the mean over every 10 s window of the whole-file encode. Windows quieter than −45 dBFS are not scored.
  - **ΔG2** = the candidate's G2 LSD minus the reference's.
  - Sizes are of the whole file, relative to the reference (= `cbr128_bytes_est` within 1 byte).

**Per track.**
- The "tile replay" column is the D-010–D-012 rule replayed on the 10 s windows of the whole-file encodes (`sim_quiet.py`; caveats under Q2).
- "≤ (V5.50)" means the pick (V5.75) has no whole-file run, so it was scored at the lower grid V; its true value is at most this.

| # | track | source | v1.1, excerpt path | v1.1 pick over the whole track: mean dq / worst window | VBR at the CBR 128 size: dq / ΔG2 dB | ABR 128: whole file vs CBR 128 / whole-track mean dq / worst window | +ABR 128, G2 2.0 (excerpt path) | + quiet excerpt (tile replay) |
|---|---|---|---|---|---|---|---|---|
| 01 | Gurenge (From "Demon Slayer") | AAC 266k | V3.75 → ref (§8.9) | — | −0.021 / +2.5 | −4.4 % / −0.019 / −0.039 | ref | ABR128, −4.4 % |
| 02 | Crossing Field (From "Sword Art Online") | AAC 265k | V4.50 → ref (§8.9) | — | −0.038 / +1.7 | −4.7 % / −0.024 / −0.059 | ref | ref |
| 03 | Problem (feat. Iggy Azalea) | AAC 271k | V4.00 → ref (§8.9) | — | −0.023 / +2.5 | −3.7 % / −0.016 / −0.046 | ABR128, −3.7 % | ABR128, −3.7 % |
| 04 | Help! ~Hell Side~ | MP3 320k | no V passes → ref | — | −0.046 / +2.5 | −5.0 % / −0.022 / −0.037 | ref | ABR128, −5.0 % |
| 05 | DDU-DU DDU-DU | MP3 320k/48k | V4.25 → ref (§8.9) | — | −0.026 / +2.7 | −3.8 % / −0.013 / −0.042 | ABR128, −3.8 % | ABR128, −3.8 % |
| 06 | bad guy | AAC 272k | V5.25 → ref (§8.9) | — | −0.044 / −1.5 | +4.5 % / +0.013 / +0.000 | ref | ref |
| 07 | England's Dreaming | MP3 320k/48k | V4.75 → ref (§8.9) | — | −0.026 / +1.4 | −4.1 % / −0.027 / −0.123 | ABR128, −4.1 % | ABR128, −4.1 % |
| 08 | This Love | AAC 283k | V5.00, −0.1 % | −0.022 / −0.058 | −0.017 / +1.0 | −5.1 % / −0.013 / −0.027 | ABR128, −5.1 % | ABR128, −5.1 % |
| 09 | In My Feelings | MP3 320k/48k | V4.75 → ref (§8.9) | — | −0.025 / +0.4 | −0.3 % / −0.002 / −0.013 | ABR128, −0.3 % | ABR128, −0.3 % |
| 10 | Unbreakable Love (Demo Version) | AAC 259k | V3.50 → ref (§8.9) | — | −0.030 / −0.7 | −4.1 % / −0.015 / −0.067 | ABR128, −4.1 % | ABR128, −4.1 % |
| 11 | Bring Me to Life | AAC 278k | V6.50, −12.5 % | **−0.075 / −0.564** | +0.006 / −0.4 | −5.3 % / −0.020 / −0.118 | V6.50, −12.5 % | ABR128, −5.3 % |
| 12 | After The Rain | AAC 254k | V4.25 → ref (§8.9) | — | −0.003 / +0.7 | −4.5 % / −0.017 / −0.032 | V4.75, −5.0 % | ABR128, −4.5 % |
| 13 | Masterpiece | AAC 268k | V4.00 → ref (§8.9) | — | +0.000 / +3.5 | −4.7 % / −0.011 / −0.044 | ABR128, −4.7 % | ABR128, −4.7 % |
| 14 | Don't Know Why | AAC 291k | V4.75 → ref (§8.9) | — | −0.053 / n/a (G2 not counted) | −3.4 % / −0.012 / −0.038 | ABR128, −3.4 % | ABR128, −3.4 % |
| 15 | 化凡 (Renegade Immortal EP58 insert song) | AAC 130k/48k | V5.75, −6.3 % | **≤ (V5.50) −0.039 / −0.326** | +0.006 / −0.3 | −5.7 % / −0.022 / −0.061 | V5.75, −6.3 % | ref |
| o04 | Koi no Shirushi (Ayumi Version) | MP3 320k | V5.00 → ref (§8.9) | n/a | −0.016 / −0.8 | −4.9 % / n/a | ABR128, −4.9 % | n/a |
| o05 | Horaism | MP3 320k | V4.50 → ref (§8.9) | n/a | −0.017 / +2.2 | −5.4 % / n/a | ABR128, −5.4 % | n/a |
| | **summary** | | median 0.0 %, mean −1.1 %, 3/17 save | 3 picks, 0 at ≥ −0.02 | median −0.023 / +1.19 | median −4.5 % / −0.016 / −0.042 | **median −4.1 %, mean −3.7 %, 13/17 save** | **median −4.1 %, mean −3.2 %, 12/15 save** |

In v1.1, "→ ref (§8.9)" means the search passed a V on the excerpts but the whole file was not smaller than the reference, so the reference shipped (13/17 tracks). The search usually stops at V3.5–4.75, which is 8–23 % larger than CBR 128.

**Why VBR loses: the exchange rate.** Medians over tracks. Sizes and excerpt columns use the excerpt-path grid (17 tracks); whole-track columns use the 15 tracks with whole-file runs.

| config | whole file vs CBR 128 | dq, spec excerpts | ΔG2 dB, excerpts | passes v1.1 rule | whole-track mean dq | worst window | windows < −0.08 |
|---|---|---|---|---|---|---|---|
| `-V 4.00` | +15.2 % | +0.004 | −0.00 | 14/17 | +0.014 | −0.030 | 0 % |
| `-V 4.50` | +10.4 % | −0.005 | +0.40 | 10/17 | +0.002 | −0.041 | 0 % |
| `-V 5.00` | −0.0 % | −0.019 | +1.40 | 5/17 | −0.026 | −0.088 | 5 % |
| `-V 5.25` | −2.2 % | −0.026 | +1.84 | 3/17 | −0.037 | −0.122 | 9 % |
| `-V 5.50` | −4.3 % | −0.032 | +2.33 | 2/17 | −0.047 | −0.165 | 14 % |
| `-V 6.00` | −10.8 % | −0.053 | +3.43 | 1/17 | −0.087 | −0.316 | 29 % |
| `-V 6.50` | −13.3 % | −0.070 | +4.01 | 1/17 | −0.109 | −0.474 | 58 % |
| `--vbr-old -V 5` | +2.1 % | −0.010 | +1.30 | 5/17 | −0.000 | −0.042 | 0 % |
| `--abr 128` | −4.5 % | −0.013 | +1.43 | 5/17 | −0.016 | −0.042 | 0 % |
| `--abr 124` | −7.3 % | −0.022 | +2.14 | 1/17 | −0.029 | −0.062 | 0 % |
| `--abr 120` | −9.8 % | −0.029 | +2.79 | 1/17 | −0.041 | −0.108 | 4 % |
| `-b 112` | −12.5 % | −0.041 | +3.14 | 0/17 | — | — | — |

**Equal-size comparison.** Each family was interpolated at the reference's whole-file size, on the spec excerpts.
- VBR (`-V`): dq −0.023 and ΔG2 +1.19 dB (n = 17). It is below the reference on 14/17 tracks.
- `--vbr-old`: dq −0.022 and ΔG2 +1.91 dB (n = 14).
- At −10 % size: VBR −0.049 and ABR −0.035.

**Exchange rate.** VBR loses dq 0.022 per 10 % of bytes saved (median; tracks range from −0.009 to −0.068). With eps_mean = 0.02, parity on dense masters therefore sits at about the CBR 128 size. The search can only win where a track's VBR curve is unusually efficient, or where the excerpts are optimistic (Q2).

The size step from V4.75 to V5.00 is unusually large: +7.8 % → −0.0 % for dq −0.009. Elsewhere a 0.25 step moves size about 2.5 %.

ABR 128 keeps the bit budget near CBR but moves bits between frames. Of all configs it is the only one below the reference's size that stays within eps_mean on the median track.

**Q1 — tolerances and noise.**
- **Noise.**
  - ViSQOL re-run on identical arrays: |Δq| = 0.
  - Frame phase (6 tracks × 3 excerpts × 8 phases): sd of dq is 0.004–0.005 per excerpt (range 0.012–0.015), and 0.0023–0.0027 for the 3-excerpt mean. G2 Δlsd sd is 0.11–0.14 dB.
  - The pass/fail decision is the same at all 8 phases in 23 of 24 (track, V) cells. The exception is Masterpiece V4.00, where G2 passes 2/8.
  - Excerpt path vs the same cores cut from the whole-file encode: dq differs with sd 0.009 (median 0.000, n = 405).
- **Window-to-window spread.** The spread over a track's 10 s windows is much larger than the measurement noise. Median sd of dq is 0.019 at V4, 0.022 at V4.5, 0.028 at V5, 0.040 at V5.5, 0.061 at V6 and 0.094 at V6.5. So 3 random excerpts would estimate the mean with SE ≈ 0.011 at V4 and 0.016 at V5.
- **The gap is not noise.** The equal-size gap (−0.023) is 5–10× the phase noise and has the same sign on 14/17 tracks.
- **Levers** (excerpt-path replay of the §8.7 search, 17 tracks; median / mean saving / tracks saving > 1 %; "off" = no G2 check):

  | eps_mean (eps_min 0.08) | G2 +1.0 dB | G2 +1.5 dB | G2 +2.0 dB | G2 off |
  |---|---|---|---|---|
  | 0.02 | 0.0 / −1.1 % / 2 | 0.0 / −1.4 % / 4 | 0.0 / −1.5 % / 4 | 0.0 / −1.9 % / 6 |
  | 0.03 | 0.0 / −1.7 % / 3 | 0.0 / −2.1 % / 5 | 0.0 / −2.3 % / 5 | −1.3 % / −4.3 % / 10 |
  | 0.05 | 0.0 / −2.6 % / 4 | 0.0 / −3.8 % / 7 | −0.2 % / −4.2 % / 8 | −7.3 % / −8.8 % / 15 |

  - eps_min 0.12 adds nothing over 0.08 (0.05 with G2 off: −7.3 % / −9.2 %).
  - G2 variants on other HF metrics do no better: `band_dev` +0.5 dB gives 0.0 / −1.1 %, and LSD above the absolute threshold of hearing +1 dB gives 0.0 / −0.8 %.
  - Against whole-track truth (tile replay with ABR 128, G2 2.0 and the quiet excerpt):
    - eps_mean 0.03 → median −4.4 %, and shipped files stay at whole-track dq ≥ −0.027.
    - eps_mean 0.05 → median −4.5 %, but one shipped file is at whole-track dq −0.100 and 3–4 tracks have windows below −0.08.
- **Answer.** No tolerance setting turns VBR into a winner at parity. eps_mean 0.05 only "wins" by accepting candidates whose ViSQOL is at ABR 116 / CBR 112 level (median dq −0.042 / −0.041).

**Q2 — excerpt bias.**
- **Excerpt set.** spec, spread3 and even3 give the same median (0.0 %); means are −1.1 %, −0.8 % and −1.3 %.
- **Bytes.** The excerpts overstate VBR's whole-file size by about 2 points:
  - V4.5 +12.5 % vs +10.4 %; V5 +2.2 % vs −0.0 %; V6 −8.0 % vs −10.8 %;
  - ABR 120: −9.4 % vs −9.8 %.
  - This slightly favours ABR when the two are compared on excerpt bytes. On 13 tracks where both passed, that comparison picked the larger whole file once, costing 0.5 %.
- **Pass/fail: the excerpts are lenient, not strict.**
  - Highest V passing on ViSQOL alone (eps 0.02, 0.5 grid), excerpts vs whole track: higher on the excerpts for 9/15 tracks, equal for 4, lower for 2 (Help!, bad guy).
  - Whole-track dq at the V the excerpts chose: median −0.014; floored to the grid, so the true values are worse.
- **Where they go wrong: quiet passages.** High-V VBR starves quiet passages, and hardest/loudest/spread never pick them. With K = 3, `spread` has one segment, the whole track, so it is just the second-hardest window, and all three cores land in the loud, dense body.
  - Bring Me to Life at V6.50: intro (window RMS −26 dBFS) dq −0.343, outro (−16 dBFS) −0.564, body −0.05…+0.03. Its spec cores (159/171/201 s) all sit at −9 dBFS.
  - 化凡 at V5.50: intro −0.326 and −0.223.
  - The quietest scored window of each of the 15 tracks sits at −14 to −36 dBFS, with reference ViSQOL 3.6–4.7.
- **v1.1's three VBR picks over the whole track:**
  - This Love V5.00: −0.022, worst window −0.058.
  - 化凡 V5.75: ≤ −0.039, worst −0.326, 12 % of windows < −0.08.
  - Bring Me to Life V6.50: −0.075, worst −0.564, 30 % of windows < −0.08.
  - None meets eps_mean over the whole track, and two would fail an eps_min holdout placed in a quiet passage.
- **Tile replay of a quiet excerpt** (`sim_quiet.py`, 15 tracks): replace `spread` with the quietest scored window, K stays 3.
  - VBR-only savings fall to 1–2 tracks: VBR's wins were mostly the blind spot.
  - With ABR 128 and G2 2.0: median −4.1 %, mean −3.2 %, 12/15 tracks save. Shipped files reach whole-track dq ≥ −0.02 on 10/12, worst −0.027. With the spec excerpts the same rule gives 9/13, worst −0.039.
  - Adding the quiet window as a 4th excerpt instead gives the same picks at 4/3 of the cost (median −3.8 %).
  - Caveats: cores here are fixed 10 s tiles cut from whole-file encodes, not §8.3 placements. The V grid is coarse (0.5 steps plus 5.25), so this is not the exact §8.7 search.

**Q3 — other LAME 4.0 modes (all at `-q 4`).**
- **Standards and switches.**
  - `--abr N` and `--vbr-old` write standard 44.1 kHz MPEG-1 Layer III frames with a Xing/LAME tag (file output). They accept the pinned lowpass (stderr prints the 16538–17071 Hz band) and honour `-q`.
  - A CBR 120 or 124 does not exist: MPEG-1 Layer III has no such bitrate index (112 and 128 do), so ABR 120/124 are the in-between options.
  - `-b 112` and `--abr 112` move the default lowpass down to 15115–15648 Hz; pinned, they use 16538 Hz.
  - `-Y` (sfb21) is byte-identical to the default for `-V 4`, `-V 5`, `-V 6`, `--abr 128` and `--vbr-old -V 5` on two real 30 s excerpts. It is no lever.
  - `--ns-sfb21`, `--noshort` and `--sfscale` are ignored by LAME 4.0's front end ("ignoring developer-only switch"). `-Z` changes ≤ 0.2 % of bytes (not scored).
- **Families** (excerpt path, v1.1 rule, cheapest passing member, tracks with a saving): `-V` search 3/17; `--vbr-old` 1/17 (Koi no Shirushi −3.2 %); ABR 104–128 5/17; `-b 112` 0/17.
- **ABR pass rates on the excerpts:**

  | rule | ABR 120 | ABR 124 | ABR 128 | `-b 112` | V5.00 | V5.50 |
  |---|---|---|---|---|---|---|
  | v1.1 (G2 1.0) | 1/17 | 1/17 | 5/17 | 0/17 | 5/17 | 2/17 |
  | G2 2.0 | 1/17 | 4/17 | 13/17 | 0/17 | 6/17 | 2/17 |
  | G2 off | 2/17 | 8/17 | 13/17 | 1/17 | 9/17 | 3/17 |

- **ABR 128 in detail.**
  - Whole file vs `cbr128_bytes_est`: −5.7 … −3.4 % on 15 tracks, −0.3 % on In My Feelings, +4.5 % on bad guy (so §8.9 falls back).
  - Over the whole track (15): median mean dq −0.016, worst window −0.042, windows < −0.08 0 %. Compare V5.50, which is about the same size (−4.3 %): −0.047, −0.165, 14 %.
  - The eight ABR picks of the excerpt-path rule land at whole-track dq −0.002 … −0.027, 7/8 at ≥ −0.02.
  - One track has bad windows: England's Dreaming, 2 of 21 windows at −0.123 and −0.086 (at −21 and −19 dBFS, not its quietest).
- **ABR 124.** Trying it after ABR 128 passes adds 0.5 points of mean saving for +0.8 evals, with the median unchanged. Its whole-track dq is −0.029: not worth it.

**Q4 — what G2 measures.** Each spec excerpt (15 tracks × 3) was split at 12 kHz with an FFT brick wall. Hybrids were scored against the source:
- **HF-only**: source < 12 kHz plus decoded ≥ 12 kHz, so only the treble degradation is present.
- **LF-only**: the reverse.
- **Low-passed**: source low-passed at 12 kHz.

| config | ViSQOL full | LF-only | HF-only | ΔG2 LSD dB | Δ band deviation dB | Δ HF energy dB | Δ spectral holes |
|---|---|---|---|---|---|---|---|
| reference | 4.438 | 4.699 | 4.469 | 0 | 0 | 0 | 0 |
| `-V 4.00` | 4.441 | 4.703 | 4.469 | −1.02 | −0.22 | +0.26 | −0.007 |
| `-V 5.00` | 4.424 | 4.692 | 4.463 | +0.97 | +0.15 | +0.35 | +0.005 |
| `-V 6.00` | 4.385 | 4.678 | 4.447 | +2.25 | +0.66 | +0.31 | +0.022 |
| `-b 112` | 4.412 | 4.685 | 4.439 | +2.77 | +0.82 | −0.07 | +0.031 |

Medians.
- **Where ViSQOL loses points.** Source vs itself scores 4.732; source low-passed at 12 kHz scores 3.470 (min 3.10). About 90 % of the reference's own deficit (4.732 → 4.438) is above 12 kHz, including the lowpass.
- **Correlations across encodes.** corr(dq, dq_HF-only) = +0.95 and corr(dq, dq_LF-only) = +0.60. corr(dq_HF-only, ΔG2) = −0.77; with Δholes −0.76; with Δband_dev −0.63.
- **The 83 V/CBR excerpts that fail G2 at 1.0 dB.**
  - ViSQOL HF-only is below the reference in 80 of them.
  - |Δ HF energy| ≤ 0.5 dB in 80, so no treble is cut (the lowpass is pinned).
  - Δband_dev ≤ 0.5 dB in only 31.
- **Added configs** (median dq full / HF-only / LF-only; ΔG2; G2 fails with HF-only below the reference):
  - ABR 128: −0.015 / −0.011 / −0.003; +1.28 dB; 26/26.
  - ABR 124: −0.025 / −0.018 / −0.005; +1.80 dB; 31/32.
  - V5.25: dq −0.034; +1.11 dB; 18/19.
- **What G2 sees.** It measures a real HF error: coarser quantisation and more spectral holes, not missing treble. ViSQOL sees the same error and already counts it in dq, so G2 at 1.0 dB double-counts ViSQOL's dominant term rather than covering a blind spot.
- **Audibility.** Whether 1–2 dB of extra LSD on a reference LSD of 10–14 dB is audible cannot be measured here (no listening).

**Anchor: other legitimate 128 kbps encodes against the reference** (spec excerpts, 15 tracks; same bytes and band in every row):

| encode | median dq | min dq | median ΔG2 | max ΔG2 | ΔG2 > 1.0 dB | ΔG2 > 2.0 dB |
|---|---|---|---|---|---|---|
| `-b 128` (LAME's default `-q 3`) | +0.0013 | −0.0141 | −0.02 | **+1.32** | 2/37 | 0/37 |
| `-b 128 -q 5` | −0.0047 | −0.0181 | +0.23 | +0.57 | 0/37 | 0/37 |
| `-b 128 -q 4 --lowpass 16.538` | 0 | 0 | 0 | 0 | 0/37 (byte-identical to the reference) | 0/37 |

The v1.1 rule (G2 +1.0 dB) rejects LAME's own default 128 kbps encode as "not 128 kbps quality" on 2 of 15 tracks: bad guy (+1.32) and England's Dreaming (+1.18). At +2.0 dB it accepts 15/15 and still rejects `-b 112` (median +3.1), ABR 120 (+2.8) and V6 (+3.4).

**Proposals replayed on the excerpt path** (17 tracks; ABR 128 tried once after the VBR search; the smaller passing whole file ships; §8.9 applies):

| rule | median | mean | tracks saving | mean evals (excl. reference) |
|---|---|---|---|---|
| P0 v1.1 | 0.0 % | −1.1 % | 3 | 4.3 |
| P1 +ABR 128, G2 1.0 | 0.0 % | −1.9 % | 7 | 5.3 |
| P2 +ABR 128, G2 2.0 | −4.1 % | −3.7 % | 13 | 5.2 |
| P3 +ABR 128 then 124, G2 2.0 | −4.1 % | −4.2 % | 13 | 6.0 |
| P4 VBR only, G2 2.0 | 0.0 % | −1.5 % | 4 | 4.2 |

Choosing between the VBR result and ABR 128 by total excerpt bytes, instead of whole-file bytes, gives the same P2 numbers: wrong once in 13 cases, costing 0.5 %. So a single `chosen` in `OptimizeResult` is enough.

**Verdict (F15).**
1. **Encoder property, not artefact.**
   - LAME 4.0 VBR at the pinned lowpass is less ViSQOL-efficient than `-b 128 -q 4` on dense masters: 0.023 lower at the reference's size (14/17 tracks), and 0.022 more for each 10 % of bytes.
   - Noise (≤ 0.005 per excerpt, 0 on re-run) does not explain it. Neither does excerpt choice (the excerpts are lenient) or `--vbr-old` / `-Y`.
   - Loosening eps_mean buys bytes only by lowering the bar.
2. **The excerpts miss the quiet passages, which is exactly where high-V VBR breaks.** All three of v1.1's VBR picks are below parity over the whole track (−0.022, ≤ −0.039, −0.075). → D-012.
3. **G2 at 1.0 dB is too tight.** It is tighter than the spread between legitimate 128k encodes (LAME's default `-b 128` exceeds it on 2/15 tracks), and what it flags ViSQOL already penalises. 2.0 dB still blocks `-b 112`, ABR 120 and V6. → D-010.
4. **ABR 128 is the one mode below the reference's size that holds parity on dense material**: −4.4 % whole file (15 tracks; −4.5 % over all 17), whole-track dq −0.016, few bad windows. → D-011.
5. **Expected savings on dense commercial masters: about 4 % median.**
   - Excerpt path −4.1 % median / −3.7 % mean, 13/17 tracks; tile replay with the quiet excerpt −4.1 % / −3.2 %, 12/15.
   - A4's 10 % target is out of reach for this material at ViSQOL parity. VBR pays on sparse material (the hand run's solo-piano track saved 33.6 %), which this set does not contain. → D-013.
6. **Caveats.**
   - 17 lossy-sourced tracks from one library; no lossless, classical, SQAM, mono or dual-mono material.
   - No listening.
   - The quiet-excerpt numbers are a tile replay, not the §8.7 code path.
   - P4's gate (T4.7) and P7's §18.4 corpus (T7.2) must re-check all of this.

## Spec items these facts touch (F1–F14 reconciled by T0.7, F15 by the search review, both on 2026-10-19; decision per row)

| Spec | Fact | Resolved by |
|---|---|---|
| R2, §1.1, §17, §19, AGENTS §8 (LAME 3.100.x) | F14: LAME is 4.0; regression signature at `-q ≤ 2` for CBR/ABR; reference (`-q 3`) inconclusive. | D-001, D-002 |
| §8.4 `parse_lowpass_hz` + `--lowpass {upper edge}` | F1: regex matches, but the upper edge shifts stereo candidates up one band; use the lower edge or the tag value. Mono reference lowpass is 20.6 kHz. | D-003 |
| §8.4 "with correct gapless decoding the lag should be 0", V6 exact sample count | F5: stdout encodes have no tag, lag is 1105 and +1800/+1368 samples; file encodes decode exactly from a file path, +695 from a pipe. | D-004 |
| §8.8 `algo_quality = 0`, §8.10 | F10, F14: no effect for VBR in LAME 4.0; harmful and 4× slower for CBR. | D-002 |
| §8.9 `cbr128_bytes_est` | F13: 0.05 % below the real CBR 128 size. | D-005 |
| §7.5 sigmoid | F7: outputs are already probabilities. | D-006 |
| §7.6 label strings, §16 `ced_revision`, invariant 12 | F7: sha `26c3ebcae85d4330f4fc26763f029539a3afcda0`; strings exact only in the runtime-loaded labels, which come from an unpinned repo; pin the label list. | D-006 |
| T2.3 acceptance (`say` speech > 0.5) | F7: 0.47 for the default voice (label `Speech synthesizer` 0.89). | D-007 |
| §19 Python pin | F8: 3.15 is impossible for torch (no `cp315` wheel) and for visqol-python's `libsvm-official` without a source build. | D-009 |
| AGENTS §8 "ViSQOL ignores > 15 kHz" | F6: on synthetic broadband signals Δq keeps changing up to 19 kHz. | D-008 |
| §13 targets | F6 timings: 0.38 s (all threads) / 1.6 s (1 thread) per 10 s excerpt; LAME VBR ~100–250× realtime. | D-008 |
| R5, §8.6 G2 `hf_lsd_tol_db = 1.0`, §16 | F15: on real music ViSQOL's differences between encodes are dominated by the ≥ 12 kHz band (corr 0.95); G2 at 1.0 dB rejects LAME's own default `-b 128` on 2/15 tracks. | D-010 |
| §6 `EncodeParams.mode`, §8.4, §8.7, §8.8, §8.9 (VBR-only search) | F15: VBR is 0.023 below the reference at its size; ABR 128 is −4.4 % at whole-track dq −0.016. | D-011 |
| §6 `Excerpt.reason`, §8.3 (hardest/loudest/spread) | F15: high-V VBR fails in quiet passages that no excerpt samples; v1.1's three VBR picks are below parity over the whole track. | D-012 |
| §8.5 eps, §18.5 A4 (target ≥ 10 %, review < 5 %) | F15: eps relaxations only lower the bar; about 4 % median is what dense lossy-sourced masters allow at parity. | D-013 |

## P1 observations (T1.5, T1.6; 2026-10-19, ffmpeg/ffprobe 9.0.2, LAME 4.0, Homebrew)

Nothing here contradicts the spec. The first row bears on how §7.2's reasons are assigned; the rest back P4's alignment code.

- **ffprobe trusts the file extension.** A text file or an empty file named `x.flac` makes `ffprobe` exit 0 and print a `flac` audio stream with `sample_rate: "0"`, `channels: 0` and no duration. Junk with an unknown extension either fails (exit 1) or sniffs as a non-audio format (no audio stream). `probe.parse_ffprobe_json` therefore checks sample rate and channels before duration and reports such files as `probe_failed`.
- **The canonical chain is a bit-exact pass-through for 16-bit 44.1 kHz stereo.** A WAV of 44 100 random int16 stereo frames decodes through `decode_cmd` (swr branch, `-ac 2`, triangular dither requested) to the identical int16 values, so `-ac 2` on a stereo source and the dither setting change nothing when no bit-depth or rate conversion is needed.
- **24-bit → 16-bit dither is deterministic.** Two decodes of one 48 kHz/24-bit WAV through the chain are identical, so analysis and the final encode see the same samples.
- **`decode_mp3_bytes` on a LAME stdout stream reproduces F5.** 4 s of stereo noise, `-V 5 -q 4`, no tag: lag +1105 (FFT cross-correlation), 178 560 samples back for 176 400 in (+2 160), mono and stereo alike.
- **Block structure of the streamed decode.** A 3.4 s, 48 kHz, 24-bit WAV streams as blocks of 44 100, 44 100, 44 100 and 17 640 frames (`ceil(3.4)` = 4).

---

## F16–F19 · Image compression spike (T11.1, 2026-11-22)

Re-runnable: `uv run python scripts/spike_image.py --limit 6 --gaussian-limit 1`. Outputs: `docs/spikes/image.json` (full numbers) and `docs/spikes/image_report.md` (all tables). Local corpus: `/Users/ycechung/Pictures/MID img/compress img` (~50 JPEGs, 2–7 MB, 12–16 MP, plus two `.mp4` files ignored by the image allowlist). **Local only, never commit.** The six sampled images are spread across the sorted file list.

**Method.** Pillow 13.0.0, numpy 2.5.4, Python 3.13.18, no subprocess. Reference per spec §22.1: source encoded at q95 / subsampling 0 / `optimize=False` and decoded. SSIM: uniform non-overlapping 8×8 and 16×16 tiles on RGB float32 pixels in [0,255] with canonical 8-bit constants `C1=(0.01·255)²=6.5025`, `C2=(0.03·255)²=58.5225` — an early quick spike used `[0,1]` constants on `[0,255]` pixels and is superseded. A Gaussian-window (σ=1.5, 11×11-equivalent) SSIM is computed on chosen candidates as a cross-check. PSNR: `10·log10(255²/(MSE+1e-12))`.

**F16 — feasibility.** At original size, 2/6 images fit ≤1,000,000 B: DSC07722 q75/sub2 959,058 B / SSIM8 0.9889, and DSC07939 q75/sub2 788,586 B / 0.9962. The four larger/denser ones need downscaling to scale 0.3–0.8. No image failed at the reported 0.98 floor above the 1024 px minimum side. The earlier quick spike (non-canonical constants) had suggested the floor was unreachable; the full spike disproves that.

**F17 — quality/bytes curves (original size, sub 4:2:0).** Example DSC08364 (6,356,992 B source): q95 4,905,724 B / SSIM8 0.9988 / p10 0.9971 / min 0.9605 / PSNR 48.36 dB; q85 2,709,469 / 0.9947 / 0.9876 / 0.8862 / 41.09; q75 1,995,199 / 0.9920 / 0.9809 / 0.8342 / 39.32; q65 1,616,790 / 0.9897 / 0.9758 / 0.8180 / 38.17; q55 1,361,178 / 0.9875 / 0.9706 / 0.7776 / 37.27; q45 1,184,456 / 0.9851 / 0.9654 / 0.7273 / 36.44. Encode time ≈0.05–0.09 s per 12–16 MP image.

**F18 — formats.** RGBA PNG → PNG and WEBP keep alpha (RGBA mode); JPEG refuses RGBA and P modes (`cannot write mode RGBA/P as JPEG`). Palette PNG → PNG keeps mode P with 16 colours; WEBP converts to RGB and loses palette/alpha. ICC survives JPEG and WEBP when passed via `icc_profile`, is dropped by PNG. **`optimize=True` on JPEG fails with `OSError: broken data stream when writing image file` on high-entropy synthetic images** (400×300 noise; also emits "Suspension not allowed here"), but works on all real corpus photos (verified at q75/sub2 on DSC08364 and DSC07939). A gradient image at the same size works with `optimize=True`, so the trigger is content entropy, not size alone. The spike catches `OSError`, falls back to `optimize=False` and records `optimize_fallback=True`.

**F19 — downscale.** Scale sequence (1.0, 0.9, …, 0.15), `w=round(W·s)`, `h=round(H·s)`, LANCZOS; stop at the first scale with a passing candidate; minimum longest side 1024. First passing scales: 1.0 (DSC07722, DSC07939), 0.8 (DSC08364), 0.4 (20180522), 0.3 (20180608, DSC08021). Aspect-ratio delta ≤0.0012; longest sides 1,474–4,912 px. Chosen examples: DSC08021 at 0.3 → 1,474×979, q95/sub0, 745,302 B, SSIM8 1.0000; DSC08364 at 0.8 → 3,930×2,611, q55/sub2, 980,114 B, SSIM8 0.9853.

**Escalations for T11.2 [OPUS] — this spike changed no threshold:**
1. **Metric choice.** Gaussian-window SSIM is systematically lower than tile SSIM at the same encode (DSC07722 q75: 0.9734 vs 0.9889; DSC08364 chosen: 0.9375 vs 0.9853). A 0.98 floor means very different things under the two metrics. Decide the production metric and re-derive the floor.
2. **Guard statistic.** Minimum tile SSIM ranges 0.50–0.97 and would reject otherwise-passing candidates on detailed images; prefer mean + p10 (0.88–0.99), not min. §22.1's "ssim" wording needs an OPUS decision on which statistic feeds the floor.
3. **`optimize=True` fallback.** Production code must accept and fall back on `OSError: broken data stream` (F18); §22.4 currently says `optimize=True` unconditionally.
4. **Downscaling extent.** Two photos needed scale 0.3–0.4 (≈1,500–2,100 px longest side) to meet the 0.98 tile floor under 1 MB. The 1024 px floor was never hit, but the resolution-vs-quality trade-off needs an OPUS call.

---

## F21 · Full local image corpus run (2026-11-22, v0.2 gate image half)

Command: `uv run audioconvert convert "/Users/ycechung/Pictures/MID img/compress img" -o <temp out> --media images -j 4 --report <temp out>/report.json`. **Local corpus, never commit.** Output went to a temp folder outside the corpus; sources were hashed before and after.

| Metric | Result |
|---|---|
| Images processed | 57 (2 `.mp4` ignored by extension) |
| Bytes in → out | 241,140,513 → 53,733,453 (−77.7 %) |
| Statuses | 57 × `image_compressed`; 0 errors; 0 shortfalls (`fallback=none` for all) |
| Output size | min 727,431 B, max 999,793 B — **all ≤ 1,000,000** (invariant 13) |
| Validation | 0 files with validation problems |
| Source integrity | all 59 source SHA-256 identical before/after (invariant 1) |
| Temp files | 0 leftovers in `OUT/.audioconvert/tmp/` |
| Wall time | 23m32s with 4 workers (≈25 s/image wall, no image runtime target in spec) |

This is the image half of T11.7. The audio acceptance criteria A1–A7 in that gate were **not** run here: the user confirmed the audio side is handled separately and asked that it not be modified.

