# agents.md — How AI agents work on audioconvert

This file is for every coding agent on this repo: Claude Opus 5.5, Sonnet 5.5, Haiku 5.5, or any other.
Read it fully before touching code. Then read only the `spec.md` sections your task lists.

| File | Role |
|---|---|
| `spec.md` | **Source of truth.** What to build, exact interfaces, defaults, algorithms. |
| `todo.md` | Phased task list. Each task names its model, dependencies, spec sections and acceptance tests. |
| `docs/facts.md` | Measured facts from Phase 0 spikes. These override assumptions in the spec until the spec is updated. |
| `docs/decisions.md` | Log of every spec change: date, ID, decision, reason, who decided. |

> Tip: Claude Code loads `CLAUDE.md` automatically. If you want this file loaded too, add a one-line `CLAUDE.md` containing `@agents.md`.

---

## 1. Project in three lines
A Python 3.13 CLI that takes a file or folder, uses a neural classifier (CED-mini) to skip anything that isn't music, and converts music to the smallest fully-standard MP3 that matches a 128 kbps CBR LAME encode in perceptual quality. It does that by searching LAME VBR settings per file and scoring each candidate with ViSQOL v3 plus two guard metrics. Sources are never modified.

From v0.2 it also compresses images in a **separate, Python-only pipeline** (Pillow + numpy): every image is written at the highest quality that fits a hard 1 MB (1,000,000-byte) budget, downscaling only as needed. `--media audio|images|auto` selects the pipeline; `auto` runs images first, then audio. Spec §22 is the source of truth for images; §1–§21 remain the audio spec.

---

## 2. Model routing — who does what

| Tag | Model | Use for | Don't use for |
|---|---|---|---|
| **[OPUS]** | Claude Opus 5.5 (`claude-opus-5-5`) | Designing or changing algorithms (optimiser search, decision rule, guards); setting or changing thresholds and defaults from data; phase gate reviews; cross-module refactors; debugging that two lower-model attempts couldn't fix; any edit to `spec.md` | Boilerplate, simple CRUD, formatting, docs |
| **[SONNET]** | Claude Sonnet 5.5 | Implementing a module from the spec end to end: subprocess plumbing, numeric/DSP code where the formula is given, SQLite, concurrency, integration and E2E tests, scripts | Changing the spec, inventing thresholds, adding dependencies |
| **[HAIKU]** | Claude Haiku 5.5 | Fully specified, self-contained work: dataclasses, config, CLI wiring, simple parsers, tag mapping tables, unit tests for given cases, docs, README, fixtures | Anything that touches subprocess pipes, concurrency, numeric algorithms, or needs judgement |

### 2.1 Escalation rules (mandatory)
Stop, write a note under the task in `todo.md` (format in §6), and hand the task to the next model up (HAIKU → SONNET → OPUS) when any of these happen:
1. The spec is ambiguous, contradictory, or silent on something that affects behaviour.
2. A test still fails after **two** honest fix attempts.
3. You think a new dependency, a new public function, or a changed dataclass field is needed.
4. A measured fact contradicts the spec (record it in `docs/facts.md` first).
5. A performance target in spec §13 is missed by more than 2×.
6. You're about to change any default, threshold or tolerance (spec §7.6, §8.5–8.8, §16). **Only [OPUS] changes these, and only with data.**
7. (Haiku only) The task turns out bigger than ~200 lines or touches more than 2 modules.

Never "work around" an escalation by loosening a test, skipping a check, or adding a `try/except: pass`.

### 2.2 Running a task with the right model in Claude Code
- Pick the model before starting: the model picker in the Claude desktop app, `/model` in the CLI, or `claude --model sonnet` / `--model haiku` / `--model opus`.
- Or, from an Opus orchestrating session, delegate one task per subagent and pass the model explicitly.
- One task (or a tight group of tasks from the same phase) per session keeps context small.

**Kickoff prompt template** (paste into a fresh session for the chosen model):
```
You are implementing task <ID> of audioconvert.
1. Read agents.md fully.
2. Read todo.md task <ID> (and its "Depends" tasks' notes).
3. Read ONLY these spec.md sections: <list from the task's "Spec" line>, plus docs/facts.md.
4. Implement exactly what the task says. Write the tests listed under "Accept".
5. Run: uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest -m "not ml and not slow"
6. If everything passes, tick the checkbox in todo.md and add a short "Notes:" line (what you did, anything surprising).
7. If you hit an escalation rule in agents.md §2.1, stop and write an ESCALATE note instead.
```

---

## 3. Non-negotiable invariants
Breaking any of these is a release blocker. Tests exist for each one; don't weaken them.

1. **Never modify, move or delete a source file.** Read-only access to inputs. (E2E checks SHA-256 before and after.)
2. **Never write outside the output folder.** All temp files go in `OUT/.audioconvert/tmp/`.
3. **Atomic writes only:** write to tmp, validate, then `os.replace`.
4. **Never write an MP3 that failed validation** (spec §11).
5. **Never convert `NOT_MUSIC`.** Never convert `UNCERTAIN` unless `--uncertain convert`. Never fall back silently from the CED classifier to the heuristic one.
6. **The lowpass is never below the reference's measured lowpass.** The sample rate is always 44.1 kHz, MPEG-1 Layer III.
7. **Stereo → mono only for provably dual-mono sources** (spec §8.2).
8. **Output audio is never larger than the CBR128 estimate** (spec §8.9: an exact upper bound of the reference encode's size). MP3 sources never come out larger than the input.
9. **ID3v2.3 only, zero padding.** No ID3v1, no APE, no ID3v2.4.
10. **All subprocess calls go through `audioconvert.proc`.** Never `shell=True`. Always pass `-nostdin` to ffmpeg. Always set timeouts.
11. **No new runtime dependencies** without an [OPUS] decision in `docs/decisions.md`.
12. **Model weights are pinned to a revision sha.** No `trust_remote_code` without `revision=`. The AudioSet label list is vendored in `labels.py` and checked against the loaded model (spec §7.5).
13. **(v0.2) An output image never exceeds 1,000,000 bytes**, and no image output is written that failed validation. If the cap and the perceptual quality floor cannot both be met above the minimum side, keep the source and report the shortfall (spec §22.1).

---

## 4. Environment and commands

### 4.1 One-time setup (macOS)
```bash
brew install ffmpeg lame mpg123 mp3val
uv python install 3.13
uv python pin 3.13
uv sync --all-extras
uv run audioconvert doctor
```
`./build.sh` runs these same steps, skips what is already done and repairs a broken `.venv`. `./build.sh --check` only reports. `./run.sh FILE_OR_FOLDER` wraps `audioconvert convert` for users (README).

The machine's default `python3` is 3.15.0. **Always use `uv run …`** so the pinned 3.13 interpreter is used.

### 4.2 Everyday commands
| Purpose | Command |
|---|---|
| Lint + format check | `uv run ruff check . && uv run ruff format --check .` |
| Auto-format | `uv run ruff format . && uv run ruff check --fix .` |
| Types | `uv run mypy src` |
| Fast tests | `uv run pytest -m "not ml and not slow"` |
| Tool tests | `uv run pytest -m tools` |
| ML tests | `uv run pytest -m ml` (downloads pinned CED weights once) |
| Everything | `uv run pytest` |
| Run CLI | `uv run audioconvert convert <path> -r --dry-run` |

A task is not done until lint, types and the fast tests are green.

---

## 5. Code conventions
- **Python 3.13**, `from __future__ import annotations` not needed. Full type hints on every function; `mypy --strict` on `src/`.
- Shared data types live only in `models.py`, as `@dataclass(frozen=True, slots=True)`. Don't create parallel ad-hoc dicts.
- **Units in names:** `_s`, `_ms`, `_hz`, `_db`, `_dbfs`, `_kbps`, `_bytes`, `_samples`.
- `pathlib.Path` everywhere; resolve input paths once in discovery.
- Logging: `log = logging.getLogger(__name__)`. No `print` except in `cli.py` and `report.py` (through Rich).
- Pure functions where possible; I/O at the edges. The optimiser takes `evaluate` as a parameter so it can be tested without tools.
- Determinism: no unseeded randomness; sort directory listings; stable JSON (`sort_keys=True`).
- Errors: raise the specific `errors.py` exceptions. `pipeline.process_file` is the **only** place that turns exceptions into `Status.ERROR`.
- Numeric code: `numpy` float32 for audio buffers, float64 for metrics. Guard every `log10` with `+ 1e-12`.
- Keep modules under ~400 lines; split by responsibility as in spec §5.2.
- Comments explain *why* (cite the spec section, e.g. `# spec §8.6 G2`), not *what*.
- No ad-hoc CLI flags. Every flag is listed in spec §4.2.

---

## 6. Workflow, notes and handoffs

### 6.1 Ticking tasks
When a task is done, tick it in `todo.md` and add one indented `Notes:` line:
```
- [x] **T3.5** [SONNET] Frame scanner ...
  - Notes: done 2026-10-21 (sonnet). Frame-length formula verified on 3 LAME files; see tests/unit/test_frames.py.
```

### 6.2 Escalation note format
```
  - ESCALATE → OPUS (2026-10-21, haiku): spec §10.1 doesn't say how to map "TRACKNUMBER=3/12" when TRACKTOTAL also exists. Tried X and Y; tests Z fail.
```
The receiving model resolves it, updates `spec.md` / `docs/decisions.md` if needed, and replaces the line with `RESOLVED: …`.

### 6.3 Decision log entry (`docs/decisions.md`)
```
## D-007 · 2026-10-25 · OPUS
Context: Phase 7 benchmark, 34 tracks.
Decision: prior_v 5.0 → 5.75; eps_min stays 0.08.
Evidence: median chosen V 5.8; no holdout failures at 5.75 start.
Spec sections changed: §8.7, §16.
```

### 6.4 Phase gates
A phase ends with an **[OPUS] gate** task in `todo.md`. The gate reviews the diff against the spec, runs the full test suite, checks the invariants in §3, and either approves (ticks the gate) or opens fix tasks. A new phase starts only after its dependency gates are ticked. Phases with no dependency between them may run in parallel sessions (see the graph in `todo.md`).

### 6.5 Git
- Phase 0 runs `git init`. One branch per phase (`phase/3-encode`); commits are small and scoped to one task ID (`T3.5: frame scanner`).
- Never commit `corpus/`, real audio fixtures, model weights, `.audioconvert/` folders or reports. They're in `.gitignore`.

---

## 7. Architecture quick map
```
cli.py ─► runner.py ─► discovery → probe → classify/gate  (main process, stage A)
                     └► ProcessPool ─► pipeline.process_file  (stage B)
                                         ├ quality/analysis → quality/excerpts
                                         ├ encode/optimizer ─(evaluate)─► encode/lame + audio_io + quality/{visqol,guards,align}
                                         ├ post/{repack,tags,art}
                                         └ validate/{frames,decoders}
                     └► manifest.py (single writer) → report.py

v0.2 adds a second, independent pass that runs BEFORE the audio pipeline:
  image/probe.py (Pillow) → image/optimizer.py (numpy SSIM/PSNR, 1 MB budget,
  optional downscale) → image/validate.py → atomic rename. No subprocess, no torch.
  Stage B1 (images) drains before stage B2 (audio) is submitted (spec §5.1, §22).
```
Spec §5 has the full layout; spec §6 has every dataclass.

---

## 8. Gotchas (read before coding the related module)

| Area | Gotcha |
|---|---|
| ViSQOL | Audio mode needs **48 kHz** input; we resample with `soxr` VHQ. It downmixes to mono, and its treble sensitivity is undocumented (it's said to stop at 15 kHz, yet F6 saw scores move with the lowpass up to ~19 kHz on synthetic signals). **That's why the lowpass is pinned and the G2/G3 guards exist.** Never remove them. |
| ViSQOL | Create `VisqolApi` once per process. Feed float64 mono arrays of **equal length** (a length mismatch silently drops patches, F6). Scores are deterministic to ~1e-13, not bit-exact: never compare them with `==`. |
| CED | The pinned CED-mini **already outputs probabilities** (sigmoid inside the model, F7): never apply sigmoid or softmax again. Map columns to names with the vendored `labels.AUDIOSET_LABELS`, after checking it equals the loaded `model.config.id2label` (that list comes from an unpinned CSV, spec §7.5). Never hard-code indices. Input is 16 kHz mono. |
| CED | `trust_remote_code=True` runs code from the Hub. It's only allowed with the pinned `revision` from `docs/facts.md`. |
| torch | Import torch only in the main process (classification). Workers must not import it: this saves memory and avoids fork issues. Use the `spawn` start method. |
| LAME | Raw stdin input needs `-r -s 44.1 --bitwidth 16 --signed --little-endian`. Mono raw input needs `-m m`. Always pass `--resample 44.1` so LAME never switches to 32 kHz or MPEG-2. `--lowpass` takes **kHz** and snaps to LAME's own steps: pin with the **lower** edge of the reference's stderr transition band (16.538 stereo, 20.094 mono); the upper edge moves candidates up a step (F1, spec §8.4). |
| LAME | The encoder delay/padding lives in the Xing/LAME tag, and LAME **can't write the tag to stdout**. So excerpt encodes (stdout) decode 1105 samples late with extra samples at the end: `align()` is mandatory. Final encodes go to a file and decode sample-exact **from the file path**; decoding a file through a pipe keeps 695 padding samples (F5). |
| LAME | Supported version is **4.0.x** (D-001). The 3.101/4.0 line has a CBR/ABR regression at low `-q` (F14), so every encode passes `-q 4` (`LAME_Q`), the reference too, and `lame_cmd` rejects `-q` below 3. In VBR, `-q 0…4` give identical bytes (F10). |
| ffmpeg | Always pass `-nostdin`; otherwise it eats the terminal's stdin in parallel runs. For piping use `subprocess.run(input=…)` / `communicate()`, never write-then-read on `Popen` pipes (deadlock). |
| ffmpeg | Homebrew's ffmpeg has no libsoxr (F9): the canonical chain uses `swr`. The Python `soxr` package (ViSQOL resampling) is separate and present. |
| ffmpeg | `-ss` before `-i` is fast input seeking. We don't rely on its sample accuracy: each excerpt is decoded once and that array is both encoder input and reference. |
| Paths | macOS creates `._*` AppleDouble files on external drives. They start with `.` and must be skipped. Output inside input must be excluded from discovery. |
| mutagen | Call `update_to_v23()` before `save(v2_version=3, v1=0, padding=lambda info: 0)`. ID3v2.3 can't store UTF-8; use Latin-1 or UTF-16. |
| Python | System Python is 3.15.0; torch and `libsvm-official` have no wheels for it (F8). Always use `uv run` (3.13). |
| Threads | Workers set `OMP_NUM_THREADS=1` and `NUMBA_NUM_THREADS=1`; otherwise N workers × M threads oversubscribe the CPU. |
| Images (v0.2) | Pillow + numpy only: no external image tools, no subprocess, no new dependency. SSIM is **8×8/16×16 uniform tiles with 8-bit constants** `C1=(0.01·255)²`, `C2=(0.03·255)²`, measured against the *downscaled* q95/sub0 reference, never the original pixels (F16, D-015). Guards: mean ≥ 0.98, p10 ≥ 0.95, PSNR ≥ 35 dB; **min tile SSIM is not a guard** (F17). Alpha and ICC must survive; EXIF/XMP/IPTC are dropped. Downscaling is allowed (LANCZOS, aspect-ratio preserving, min side 1024 px) — the lever that makes the floor compatible with 1 MB. JPEG `optimize=True` can raise `OSError: broken data stream` on high-entropy images: catch it and retry with `optimize=False` (F18). Every image is re-encoded toward the cap; there is no blanket passthrough for small files. |

---

## 9. Definition of done (every task)
- [ ] Code matches the spec sections named in the task (names, signatures, defaults).
- [ ] Tests listed under the task's **Accept** exist and pass; no skipped tests without a marker reason.
- [ ] `ruff check`, `ruff format --check`, `mypy src` clean.
- [ ] No invariant in §3 weakened.
- [ ] `todo.md` ticked with a Notes line; facts/decisions logged if anything was measured or decided.
