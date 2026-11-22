# todo.md — Phased implementation plan

Read `agents.md` first. Every task names:
- the **model** that should do it;
- the **files** it touches;
- the **spec sections** to read (read only those);
- the tasks it **depends** on;
- the **acceptance tests** that prove it's done.

**Model tags:**
- **[OPUS]** = Claude Opus 5.5: design, algorithms, thresholds, gates, hard debugging.
- **[SONNET]** = Claude Sonnet 5.5: module implementation, plumbing, numeric code with given formulas, integration tests.
- **[HAIKU]** = Claude Haiku 5.5: fully specified small tasks, boilerplate, unit tests, docs.

Escalation rules: `agents.md` §2.1. Notes format: `agents.md` §6.

---

## Phase map and dependency graph

| Phase | Name | Main model(s) | Needs Opus? | Can run in parallel with |
|---|---|---|---|---|
| P0 | Bootstrap & fact-finding spikes | HAIKU, SONNET | **Gate** | — |
| P1 | Core plumbing | HAIKU, SONNET | Gate (light) | — |
| P2 | Music gate (classifier) | SONNET, HAIKU | **Calibration + gate** | P3 |
| P3 | Baseline encode, tags, validation | SONNET, HAIKU | Gate | P2 |
| P4 | Perceptual optimiser | SONNET (support), **OPUS (core)** | **Yes: owns the optimiser** | P5 (after T4.3) |
| P5 | Source policies & lossless post | SONNET | Gate (light) | P4 |
| P6 | Batch runner, manifest, reporting, CLI | SONNET, HAIKU | **Review + gate** | — |
| P7 | Benchmark & tuning | SONNET (harness), **OPUS (analysis)** | **Yes: sets defaults** | P8 data collection |
| P8 | Learned V predictor | SONNET, HAIKU | **Design review + gate** | — |
| P9 | Hardening, docs, release | HAIKU, SONNET | **Release gate** | — |
| P10 | Stretch (optional) | OPUS / SONNET | Varies | — |
| P11 | Version 0.2: image compression + media modes (images first) | SONNET, HAIKU, **OPUS (thresholds + gate)** | **Threshold + release gate** | — (needs T6.4) |
| P12 | Version 0.3: picker, size filter, standalone app | **OPUS (design)**, SONNET | **Design + release gate** | — (needs T6.4 and P11) |

```
P0 ─► P1 ─┬─► P2 ───────────────┐
          └─► P3 ─► P4 ─┬───────┼─► P6 ─► P7 ─► P8 ─► P9 ─► (P10)
                        │       │   └─► P11 (v0.2 images, after T6.4) ─► P12 (v0.3, after P11)
                        └─► P5 ─┘
```

---

## P0 — Bootstrap and fact-finding spikes

Goal: a runnable empty project, plus measured answers to spec §20 (F1–F13) so nobody codes against wrong assumptions.

- [x] **T0.1** [HAIKU] Project scaffold
  - Files: `pyproject.toml`, `.python-version`, `.gitignore`, `src/audioconvert/{__init__,__main__,cli}.py`, `tests/conftest.py`, `docs/facts.md`, `docs/decisions.md`
  - Spec: §5.2, §19
  - Do:
    - `git init`; `uv init --package`; `uv python pin 3.13`.
    - Add the dependency groups from §19 (runtime, extras `ml`, `predictor`, dev group).
    - Configure: ruff (line length 100; rules E, F, I, UP, B, SIM, NPY); mypy strict for `src/`; pytest markers `unit, tools, ml, slow, e2e` with `--strict-markers`; pytest-timeout 120 s.
    - Typer app with stub subcommands `convert, classify, doctor, train-predictor, bench` that print "not implemented" and exit 2.
    - `.gitignore`: `.venv/`, `corpus/`, `tests/fixtures/real/`, `.audioconvert/`, `*.mp3` outside `tests/fixtures/`, `__pycache__/`, `.mypy_cache/`, `.ruff_cache/`.
    - Create `docs/facts.md` with an F1–F13 table skeleton and `docs/decisions.md` with a header.
  - Accept: `uv run audioconvert --help` lists the 5 commands; `uv run pytest` runs (0 tests OK); ruff and mypy are clean.
  - Notes: done 2026-10-19 (haiku). `git init -b phase/0-bootstrap`, nothing committed. Python 3.13.16 via `uv python install 3.13`; `.python-version` = 3.13. Wrote `pyproject.toml` by hand rather than `uv init` so the existing spec files are not touched. `uv sync --all-extras` succeeded (torch 2.14.1, visqol-python 3.8.0). Ruff, mypy and pytest configured per §19; markers registered for `--strict-markers`. Typer stubs exit 2. `docs/facts.md` and `docs/decisions.md` are skeletons; F-question wording is left to spec §20 (not copied in).

- [x] **T0.2** [HAIKU] `doctor` command and tool discovery
  - Files: `src/audioconvert/tools.py`, `src/audioconvert/proc.py` (minimal `run()` only, to be completed in T1.3), `cli.py`
  - Spec: §17 (first two rows), §19
  - Do:
    - `find_tools()` locates `ffmpeg, ffprobe, lame, mpg123, mp3val, mp3packer` with `shutil.which` and parses versions (`ffmpeg -version` first line; `lame --version` → "3.100"; `mpg123 --version`).
    - `ffmpeg_has_soxr()` checks for `--enable-libsoxr` in the `ffmpeg -hide_banner -buildconf` output.
    - Check that Python imports succeed (`torch`, `transformers`, `visqol`, `soxr`, `mutagen`, `PIL`, `sklearn`).
    - Print a Rich table: name, required/optional, found, version, notes. Warn if LAME isn't 3.100.x. Exit 3 if a required tool is missing, with `brew install …` hints.
  - Accept: unit tests with `monkeypatch`ed `shutil.which` and canned version strings; `uv run audioconvert doctor` works on this machine.
  - Notes: done 2026-10-19 (haiku). `tools.py` (find_tools, ffmpeg_has_soxr, check_python_modules, check_environment), `proc.py` (`run()` only; ProcResult and ToolError come in T1.3), `report.py` (Rich doctor table), `models.py` (ToolCheck only; T1.1 fills the rest of §6). Decision: exit 3 when a required external tool **or** a required Python runtime module is missing, since both block the pipeline. §17 names only tools, so review if you want the stricter reading narrowed. The mp3val and mp3packer version banners in tests are canned guesses, not checked against real binaries. ffmpeg's libsoxr check reads `-buildconf` and has not been run against a real ffmpeg yet. On this machine `doctor` exits 3: ffmpeg, ffprobe, lame, mpg123, mp3val and mp3packer are not installed. Nothing was installed (needs your OK, see the brew line in agents.md §4.1). Tests: 26 unit tests in `tests/unit` pass, using `FakeTools` in `tests/conftest.py`.
  - Follow-up (2026-10-19, opus): after `brew install`, `doctor` exits 0 but shows "version not recognised" for mpg123 and mp3val. Real banners: `mpg123 --version` → `mpg123 1.33.7`; `mp3val` with no arguments → second line `Version 0.1.8.` Fix the parsers and replace the canned test banners with these. The libsoxr check works against real ffmpeg 9.0.2 (reports not compiled in, which is correct). The LAME 4.0 warning is expected; see facts F14.
  - Notes: follow-up done 2026-10-19 (sonnet). `tools.py`: mpg123 regex is now `^mpg123 (\d+(?:\.\d+)+)` and mp3val is `^Version (\d+(?:\.\d+)+)` (both MULTILINE; the trailing dot in `Version 0.1.8.` is not captured). `tests/conftest.py` canned banners replaced with the real mpg123 1.33.7 and mp3val 0.1.8 output, `test_tools.py` expects 1.33.7. `uv run audioconvert doctor` on this machine now shows 1.33.7 and 0.1.8, exit 0. The mp3packer banner in the tests is still a guess (T0.6: not installable, see F11).

- [x] **T0.3** [SONNET] Spike: LAME + FFmpeg facts (F1–F5, F9, F10, F13, F14)
  - Files: `scripts/spike_lame.py`, `docs/facts.md`
  - Spec: §8.1, §8.4, §11 V3, §20, `docs/decisions.md` D-001
  - Do:
    - Generate 3 test signals with numpy (a 30 s stereo music-like mix of harmonic tones + noise bursts + a transient click track; a dual-mono version; a mono version) and write them as WAV with stdlib `wave`.
    - If `corpus/bench/` has real tracks, use 3 of them too.
    - Measure and record:
      - F1: the lowpass stderr line and value for `-b 128`.
      - F2: lowpass and average kbps for `-V 0..9` (step 0.5) at the default lowpass and with `--lowpass 17`.
      - F3: does LAME write ID3 by default?
      - F4: raw stereo and mono input work.
      - F5: decode a VBR encode via the ffmpeg pipe; cross-correlation lag and sample-count difference.
      - F9: soxr present?
      - F10: `-q 0` vs `-q 2` bytes and encode time at `-V 5` (ViSQOL part in T0.4).
      - F13: Xing frame/byte counts vs scanned frame count.
      - F14: **LAME 4.0 CBR/ABR regression check** (D-001). Background: the 3.101 line reportedly regressed CBR/ABR quality at SVN r6147 (2024; patch in LAME ticket #516, never merged). The reported workaround is `-q 4`, and some reports say only `-q 2` and lower numbers are affected. LAME 4.0 continues that line and its notes don't mention a fix. Our reference `-b 128` uses LAME's default `-q`, so it may be affected. Steps:
        1. Confirm which `-q` LAME 4.0 uses by default for `-b 128`: is the decoded PCM bit-identical to an explicit `-q 3` encode?
        2. On every test signal (and at least 3 real tracks if `corpus/bench/` has any; transient-heavy material such as castanets or harpsichord is the most telling), encode CBR 128 with: default, `-q 0`, `-q 2`, `-q 3`, `-q 4`, `-q 5`. Also encode ABR (`--abr 128`) with default and `-q 4`.
        3. Score every encode against its source with `visqol_audio` (spec §8.5: mono mix → soxr to 48 kHz → visqol-python audio mode; it's installed) and record bytes.
        4. Healthy LAME: quality stays flat or improves as the `-q` number goes down. **Regression signature:** default, `-q 3` or `-q 2` scoring below `-q 4` by more than 0.05 MOS on any item, or below it on most items. Note any audible artefacts if you listen.
        5. Do the same check for VBR at `-V 5` with `-q 0`, `-q 2` and `-q 4`. This also covers F10's quality half; leave T0.4 to reuse the numbers.
        6. Optional, **only if the user OKs downloading the official LAME 3.100 source tarball**: build it in the scratchpad (never on PATH, never used by the project) and compare decoded PCM of `-b 128` between 3.100 and 4.0. Bit-identical means no regression.
        Record a q/bytes table per signal and setting, plus a one-line verdict (regression present / absent / inconclusive) in F14. Don't change spec or defaults: T0.7 decides.
  - Accept: `docs/facts.md` rows F1–F5, F9 (already answered; re-confirm), F10 (bytes/time) and F13 filled with numbers and the exact commands used; F14 has the table and a verdict; the script is re-runnable.
  - Notes: done 2026-10-19 (sonnet). `scripts/spike_lame.py` (+ `scripts/spike_common.py`) re-runs in about 4 minutes and writes `docs/spikes/lame.json` and `lame_report.md`; F1–F5, F9, F10 (bytes/time), F13 and F14 are in `docs/facts.md` with commands and tables. No `corpus/bench/`, so all numbers come from four synthetic 30 s signals (the three asked for plus a plucked/castanet-like extra for F14); real tracks plug in with `--corpus`. Surprises: (1) LAME writes no Xing/Info frame when its output is a pipe, so the excerpt path decodes with lag 1105 and +1800 samples, and ffmpeg from a pipe leaves +695 samples even for tagged files (F5); (2) `--lowpass <upper edge>` moves a stereo candidate up one band (F1); (3) in VBR `-q 0…4` give byte-identical streams (F10); (4) F14: CBR/ABR `-q 0` and `-q 2` score 0.14–0.55 MOS below `-q 4` at the same bytes, which is the regression signature; the default `-q 3` reference is equal to `-q 4` on 3 of 4 signals and 0.084 lower on one, so inconclusive without LAME 3.100. Step 6 (build 3.100) was not done: it needs your OK to download the source tarball.
  - Notes: step 6 done 2026-10-19 (sonnet), after the user OK'd the download. Built `lame-3.100.tar.gz` (SHA-1/MD5 match SourceForge's listing) in the scratchpad only; compared with LAME 4.0 on the four synthetic signals (no `corpus/bench/`, so no real tracks): `-b 128` default `-q` and `-q 3` decode to **bit-identical PCM on 4/4 signals** (stdout stream and file output; only the version string in stuffing bytes differs); CBR/ABR 128 at `-q 0/2/3/4`: same bytes in 32/32 cells, decoded PCM identical in 31/32, ViSQOL within 0.00012 MOS. One cell (`music_mono` CBR `-q 0`) differs locally in 3 frames (cause not investigated). The `-q 0`/`-q 2` dips in F14 are in 3.100 too, so they are not a 4.0 regression; D-001's reopen condition is not met (3.100 default minus 4.0 `-q 4` is ≤ +0.002 MOS everywhere). Verdict: **regression not present in 4.0 relative to 3.100**, recorded as F14b in `docs/facts.md`; script `scripts/spike_lame_310.py` (`--lame-310 <abs path>`, about 4 min). Side effects: renamed `input_bytes=` to `input=` in the four `proc.run` calls of `spike_common.py`/`spike_lame.py`, which T1.3 renamed in `proc.run` (spike_common and spike_lame call it, so they were broken); `spike_visqol.py` and `spike_ced.py` use no `input_bytes`. `spec.md`, defaults and `decisions.md` are untouched: D-001's "closed" text still says step 6 is waiting for the user's OK, so T0.7's owner may want to update that line.

- [x] **T0.4** [SONNET] Spike: ViSQOL facts (F6, F10 quality half)
  - Files: `scripts/spike_visqol.py`, `docs/facts.md`
  - Spec: §8.5, §8.6, §20
  - Do:
    - With `visqol-python`, time `measure_from_arrays` on 10 s, 48 kHz mono excerpts, with and without the `accel` extra.
    - Run the same pair twice to check determinism.
    - Score CBR128 vs `-V 5`, `-V 6`, `-V 7` (lowpass pinned at the F1 value) on the spike signals and any real tracks.
    - Score `-q 0` vs `-q 2` at `-V 5`.
  - Accept: F6 and the quality half of F10 recorded, including a table of q and Δq per setting.
  - Notes: done 2026-10-19 (sonnet). `scripts/spike_visqol.py` (about 15 minutes) writes `docs/spikes/visqol.json` and `visqol_report.md`; F6 and the quality half of F10 are in `docs/facts.md`. ViSQOL costs 0.38 s per 10 s excerpt with numba (1.6 s at `NUMBA_NUM_THREADS=1`, 12 s without numba); results are deterministic to ~4e-14 but not bit-exact. Reused F14's CBR 128 numbers (recomputed one as a cross-check: identical). Surprises: ViSQOL reacts to the lowpass up to 19 kHz on these synthetic signals (AGENTS §8 says it ignores > 15 kHz); a mono source's reference (128 kbps mono) is only matched at about V1, so savings there are small; the dual-mono mono-candidate reaches reference quality at V1 with −5 % bytes. Synthetic signals only, so no thresholds were derived.

- [x] **T0.5** [SONNET] Spike: CED-mini facts (F7, F8)
  - Files: `scripts/spike_ced.py`, `docs/facts.md`
  - Spec: §7.4–7.6, §14, §20
  - Do:
    - Resolve the current commit sha of `mispeech/ced-mini` with `huggingface_hub.HfApi().model_info(...).sha`.
    - Load the model at that revision. Dump `id2label` to `docs/ced_labels.txt`.
    - Confirm the exact strings for every label in `MUSIC_ANCHORS`, `SPEECH_ANCHORS` and `PREDICTOR_LABELS` (spec §7.6, §14); list near-matches for any that differ.
    - Determine whether the outputs are logits or probabilities.
    - Time a batch of 16 × 10 s windows on CPU and on MPS.
    - Check which wheels install on 3.13 and whether 3.15 works.
    - Run a macOS `say`-generated speech clip and a synthetic music clip; record the top 5 labels.
  - Accept: F7 and F8 recorded, with the sha.
  - Notes: done 2026-10-19 (sonnet). `scripts/spike_ced.py` writes `docs/spikes/ced.json` and `docs/ced_labels.txt` (527 labels as loaded); F7 and F8 are in `docs/facts.md`. Pinned sha `26c3ebcae85d4330f4fc26763f029539a3afcda0`; weights downloaded (38.8 MB, no `model.onnx`) after reading the remote code. Surprises: (1) the model's output is already sigmoid probabilities, so spec §7.5's sigmoid must be skipped; (2) the label list comes from an **unpinned** CSV in `topel/ConvNeXt-Tiny-AT` fetched at config load; the pinned `config.json` has 75 shorter names (3 speech anchors differ), the loaded names match all 27 spec strings exactly; (3) macOS `say` scores `Speech` 0.47 (default voice), below `tau_speech`; (4) torch has no `cp315` wheel, so Python 3.15 is out. 16×10 s batch: CPU 255 ms, MPS 110 ms.

- [x] **T0.6** [SONNET] Spike: mp3packer (F11) — optional, timebox 1 h
  - Files: `docs/facts.md`
  - Do: find out whether mp3packer can be installed or built on macOS (Homebrew, opam/OCaml source). If it can: flags, size gain on a VBR file, and whether the decoded PCM is identical.
  - Accept: F11 recorded (it's fine to record "not available").
  - Notes: done 2026-10-19 (sonnet), about 20 minutes. Recorded "not available" in F11: no Homebrew formula or cask, no OCaml toolchain; the original is Omion's OCaml program with a stale homepage, and a third-party C++ port (`Snesnopic/mp3packercpp`) exists. Nothing installed or built because both routes need downloads; flags, size gain and PCM identity are not measured. Say if you want me to try the OCaml or C++ route.

- [x] **T0.7** [OPUS] **Gate P0:** reconcile facts with the spec
  - Do:
    - Review `docs/facts.md`. Update `spec.md` wherever a fact differs, e.g. the lowpass regex (§8.4), label strings (§7.6, §14), `algo_quality` (§8.8), the V6 tolerance (§11), the Python pin (§19), and the `ced_revision` default (§16).
    - Log each change in `docs/decisions.md`.
    - **Settle the LAME version (D-001, F14).** Update spec R2, §1.1 (reference definition), §17, §19 and agents.md §8 to the supported version. Change the `doctor` warning to match. If F14 shows the CBR regression, decide how the reference encode avoids it (e.g. reference `-q 4`, or pinning 3.100 after all), and record what "128 kbps quality" now means.
    - Sanity-check that ViSQOL speed makes the §13 targets plausible; if not, adjust the effort profiles.
  - Accept: the spec has no remaining "verify in F*" placeholders that P1–P3 depend on; D-001 is closed with a final decision.
  - Notes: done 2026-10-19 (opus). Spec is v1.1; decisions D-001 (closed) to D-009. LAME 4.0.x is supported, and the reference is `-b 128 -q 4`; every encode uses `LAME_Q = 4`, and `lame_cmd` rejects `-q` < 3 (F14 regression at `-q 0`/`-q 2`). Lowpass pin = lower edge of the stderr band, no numeric fallback. `align()` is mandatory (stdout encodes have no tag: lag 1105). V6 decodes from the file path, exact count. `cbr128_bytes_est` is now an exact upper bound: the old one broke invariant 8 on the reference fallback (checked on 98 lengths). CED: no sigmoid, label list vendored and checked, `ced_revision` set. T2.3 uses `say -v Daniel`. §13 targets are plausible (≈44 s of ViSQOL per file at normal effort). `doctor` now expects 4.0.x (30 unit tests). Reviewed T0.1–T0.6 and ticked T0.1/T0.2; approved T0.2's exit-3-on-missing-runtime-module call (D-009). Open: F12 (T3.7). T0.3 step 6 (LAME 3.100 comparison) is still waiting for the user's OK; D-001 says when its result would reopen the decision.

---

## P1 — Core plumbing

- [x] **T1.1** [HAIKU] Data models and errors
  - Files: `models.py`, `errors.py`, `tests/unit/test_models.py`
  - Spec: §6, §17 (exception list)
  - Depends: T0.7
  - Accept: every class and field exactly as in spec §6. Tests: frozen dataclasses are immutable; `REFERENCE_PARAMS` values; enum string values.
  - Notes: done 2026-10-19 (sonnet, run by the P1 session). `models.py` has every §6 name in spec order plus `LAME_Q = 4` and `REFERENCE_PARAMS`; `ToolCheck` kept at the end. `errors.py` has the §17 hierarchy. Two small choices, both inside the spec's wording: `ToolError(args, returncode, stderr_tail)` allows `returncode=None` (timeout or failed start, with the reason in `stderr_tail`) and keeps the command in `.argv`, because `BaseException.args` must stay the constructor arguments for pickling; `ProbeError(reason, detail="")` carries the §7.2 reason code (`probe_failed`, `no_audio_stream`, `no_duration`, `undecodable`) for T1.5. Tests (`tests/unit/test_models.py`) pin field names and order, frozen/slots, enum values, `REFERENCE_PARAMS` and pickling of both errors.
  - Follow-up (2026-10-19, sonnet, asked by the user): synced to spec v1.2 (D-011, D-012). `EncodeParams.mode` gains `"abr"` and a trailing `abr_kbps: int | None = None`; new constant `ABR_KBPS = 128`; `Excerpt.reason` gains `"quiet"`; `OptimizeResult` gains a last field `vbr_v: float | None`. The `vbr_v` comment is shortened from the spec's to fit the 100-column limit. Tests pin the new field order, the `abr`/`quiet` literals and `ABR_KBPS`.

- [x] **T1.2** [HAIKU] Settings, effort profiles, settings hash
  - Files: `config.py`, `tests/unit/test_config.py`
  - Spec: §8.8, §16
  - Depends: T1.1
  - Do:
    - `Settings` dataclass with the defaults from §16 (after T0.7 updates).
    - `EffortProfile` dataclass and an `EFFORT_PROFILES` dict.
    - `settings_hash(settings) -> str`: sha256 of the sorted JSON of the listed fields.
  - Accept: the hash is stable across runs; it changes when `eps_min` changes and doesn't change when `jobs` changes.
  - Notes: done 2026-10-19 (sonnet, run by the P1 session). `Settings` is §16 verbatim (`ced_revision` pinned, no `algo_quality` anywhere). The spec names only some `EffortProfile` fields; I used `n_excerpts, excerpt_s, step, tol, max_evals, per_channel_visqol, holdout` (the names §8.3/§8.7 already use) and added two that encode the table's prose: `downward_only` (fast) and `predictor_margin_v` (−0.5 for fast, 0.0 otherwise); `tol` is `None` for fast ("n/a", it never bisects). **For the P4 Opus owner:** P4 code must handle `tol is None`. **For the P1 gate:** §16 says `settings_hash` covers a listed set "plus the gate thresholds"; I read that as every field that decides a gate verdict (`include_video, classifier, ced_model, ced_revision, min_duration_s, tau_*, music_ratio_*, speech_ratio_max, uncertain_policy, force_music`), because §12 reuses classifications under the same hash and a changed `uncertain_policy` must not leave a stale `SKIPPED_UNCERTAIN` row. `prior_v, v_min, v_max, use_repack` and run-control fields are not hashed (not in the §16 list). The set is `config.HASHED_FIELDS`; a test forces every `Settings` field to be classified as hashed or unhashed.
  - Follow-up (2026-10-19, sonnet, asked by the user): synced to spec v1.2. `hf_lsd_tol_db` is now 2.0 (D-010); nothing else in §16 changed and the hashed set is the same. §8.8's numeric rows are unchanged, and its two new rows need no `EffortProfile` field: the excerpt picks follow from `n_excerpts` (§8.3) and the ABR candidate is one extra evaluation outside `max_evals` in every profile (D-011), with the holdout requirement following from `holdout`. D-013 changes no code here (`eps_*` and `prior_v` stay).

- [x] **T1.3** [SONNET] Subprocess layer
  - Files: `proc.py`, `tests/unit/test_proc.py`
  - Spec: §5.2 (proc), §13 (timeouts), §17
  - Depends: T1.1
  - Do:
    - `ProcResult` dataclass.
    - `run(args, *, input=None, timeout_s, check=True) -> ProcResult` using `subprocess.run`, `capture_output=True`, never `shell=True`; raise `ToolError` with the last 2 KB of stderr.
    - `pipe_chain(producer_args, consumer_args, *, timeout_s) -> tuple[ProcResult, ProcResult]`: Popen the producer with stdout=PIPE into the consumer's stdin; close the producer's stdout in the parent; wait for both; kill both on timeout; collect stderr from both without deadlock (read stderr in threads).
  - Accept: tests with `python -c` child processes: success; non-zero exit raises `ToolError`; timeout kills; a 50 MB pipe between two Python children doesn't deadlock.
  - Notes: done 2026-10-19 (sonnet, run by the P1 session). Signatures as above. `run` replaces the T0.2 stub and its kwarg `input_bytes` is now `input`; `tools._probe_output` calls it with `check=False` (mp3val exits non-zero on bare invocation) and catches `ToolError`, and the `FakeTools` / `hung` doubles in `tests/` got the new signature. Choices beyond the todo text, all consistent with §17 ("subprocess error or timeout → candidate fails"): a timeout or a binary that cannot start raises `ToolError(returncode=None, ...)` from `run` and `pipe_chain` whatever `check` says, so callers catch one exception type; `pipe_chain` takes `check=True` too (non-zero exit of either child raises, blaming the producer unless it only died of a broken pipe because the consumer exited first; `check=False` returns both results); `pipe_chain`'s timeout covers the whole chain and kills + reaps both children; any other exception (Ctrl-C, a consumer that cannot start) also kills both. Reader threads are daemons with a 5 s join bound in case a grandchild keeps a pipe open. §13 timeout values are not in `proc.py`; each caller passes `timeout_s` (T1.5/T1.6 use 30 s / `max(120, 3·duration)`). Tests: 21 in `tests/unit/test_proc.py` including a 50 MiB producer→consumer chain with 200 kB of stderr from each side (0.15 s), a consumer that dies early (no hang), and pid-file checks that timed-out children are really dead.

- [x] **T1.4** [HAIKU] Discovery
  - Files: `discovery.py`, `tests/unit/test_discovery.py`
  - Spec: §7.1
  - Depends: T1.1
  - Accept: tests with `tmp_path` trees covering hidden files, `._x.flac`, a `.audioconvert` folder, an OUT folder nested inside INPUT, the extension filter, `probe_all`, non-recursive vs recursive, a symlink loop with `follow_symlinks`, zero-byte files, deterministic order, and single-file input with an unknown extension.
  - Notes: done 2026-10-19 (sonnet, run by the P1 session). **Spec gaps for the P1 gate to fold into §7.1** (resolved additively, defaults keep the spec call valid): (1) `discover` also takes `include_video: bool = False`, because the prose says VIDEO_EXTS are yielded "only with `--include-video`" but the signature has no such parameter; (2) it also takes `stats: DiscoveryStats | None = None` (mutable dataclass in `discovery.py`, one field `ignored_by_extension`, complete once the iterator is exhausted), because §7.1/§15 need that count and a generator cannot return it; `exclude` defaults to `()`. Behaviour choices: entries inside the input are sorted by name, so a folder's files appear where the folder sorts; an explicit file input skips every name/extension/size filter (a hidden name or a zero-byte file gets a visible probe result instead of silence) but must be a regular file, and its `rel_path` is the name as typed even through a symlink; the exclusion check also covers the input root itself (`-o` equal to the input yields nothing) and followed symlinks that resolve into an excluded folder; `(st_dev, st_ino)` is tracked for every directory entered, so a folder reachable by two symlinked paths is walked once, under the first path in sort order; an unreadable folder or a file that vanishes mid-walk logs a warning and is skipped; `ignored_by_extension` counts non-hidden regular files (empty or not) rejected by the extension filter; hidden, special and zero-byte-with-allowed-extension files are not counted. 35 tests.

- [x] **T1.5** [SONNET] Probe
  - Files: `probe.py`, `tests/unit/test_probe.py`, `tests/fixtures/ffprobe/*.json`
  - Spec: §7.2
  - Depends: T1.3
  - Do: `probe(src) -> ProbeInfo`, plus a `parse_ffprobe_json(dict) -> ProbeInfo` that's unit-testable.
  - Accept: canned JSON for FLAC, MP3 VBR, M4A with cover art (attached_pic must not count as video), MP4 with video, Opus, 5.1 WAV, a no-audio file and a missing duration. A `tools` test probes a generated WAV.
  - Notes: done 2026-10-19 (sonnet, run by the P1 session). Fixtures are **real ffprobe 9.0.2 captures** of 2 s files generated with the installed ffmpeg (paths scrubbed to `/music/...`), except `flac_no_duration.json`, which is the FLAC capture with its duration keys deleted. `probe()` raises `ProbeError` with the §7.2 reason (`probe_failed`, `no_audio_stream`, `no_duration`, `undecodable`) and `MissingToolError` when ffprobe is not on PATH. Things worth the gate's eye: (1) **ffprobe trusts the extension**: a text file or empty file named `x.flac` exits 0 with a "flac" stream with `sample_rate 0`, `channels 0` and no duration, so the sample-rate/channel check runs before the duration check and gives `probe_failed` (otherwise it would read as `no_duration`); (2) §7.2's "undecodable" is only partly covered here: `.m4p` is rejected before ffprobe runs and the sample-entry tags `drms`/`enca` are rejected in the parser, but those two tags are an unverified guess (no protected file on hand), and the "decoding the first second fails" half needs a decode, so it belongs to the first decode in the pipeline/analysis (P3/P6), not to `probe`; (3) duration is the stream's if it parses, else the format's, and a non-positive value is `no_duration` with no fallback to the other (strict reading of §7.2); (4) tags are the format's tags updated by the chosen audio stream's tags (stream wins), other streams' tags are ignored; (5) the codec table and the `pcm_` prefix rule follow §7.2. Added `tests/signals.py` (numpy sine/noise + `write_wav` 16/24-bit) for tools tests, and the first `tests/tools/` file, `test_probe_tools.py` (the name avoids a clash with `tests/unit/test_probe.py`, since `tests/` has no `__init__.py`).

- [x] **T1.6** [SONNET] Audio I/O (canonical chain)
  - Files: `audio_io.py`, `tests/tools/test_audio_io.py`
  - Spec: §8.1, §8.4 (decode_mp3_bytes)
  - Depends: T1.3, T1.5
  - Do:
    - `decode_cmd(...)` exactly as in spec §8.1;
    - `decode_pcm(...)` → float32 `[n, ch]`;
    - `stream_pcm(...)` → a generator of 1 s blocks;
    - `decode_mp3_bytes(...)`;
    - `to_s16le_bytes(x)` (exact inverse of the int16/32768 scaling);
    - `to_mono(x)`;
    - `resample(x, from_hz, to_hz)` with soxr VHQ.
  - Accept:
    - unit test: `decode_cmd` argv for each downmix case (stereo, >2 ch, dual-mono→mono, mono);
    - tools test: decode a generated 48 kHz/24-bit WAV → 44100 Hz s16 with the expected sample count (±1);
    - the `to_s16le_bytes` round trip is bit-exact;
    - `stream_pcm` block count equals `ceil(duration)`.
  - Notes: done 2026-10-19 (sonnet, run by the P1 session). `audio_io.py` has everything the task lists, plus `full_timeout_s` and `EXCERPT_TIMEOUT_S`. Tests: 28 unit tests (`tests/unit/test_audio_io_unit.py`) and 23 tools tests (`tests/tools/test_audio_io.py`). The 9 `proc.stream_stdout` tests are in `tests/unit/test_proc.py`.
  - RESOLVED (2026-10-19, approved by the user; was ESCALATE → OPUS under agents.md §2.1 rule 3, a new public function): `stream_pcm` has to read ffmpeg's stdout as it is produced (spec §8.2: "never hold the whole file in memory"), and invariant 10 sends every subprocess call through `proc`. T1.3 specified only `run` and `pipe_chain`, which cannot stream, so `proc.stream_stdout(args, *, chunk_bytes, timeout_s) -> Iterator[bytes]` was added (about 40 lines in `proc.py`). The child starts on the first `next()`; stderr is drained by a thread; a watchdog timer kills the child after `timeout_s` of wall-clock time (consumer time included); a non-zero exit or timeout raises `ToolError` after the last chunk; `close()`, an exception in the consumer or garbage collection kills and reaps the child. T1.7 should review that timeout and kill logic.
  - Other points for the T1.7 gate (nothing blocks on them): (1) `decode_cmd` cannot see the source, so it always adds `-ac 2` for stereo output and `-ac 1` for non-dual-mono mono output; the dual-mono case uses only the §8.1 `pan` filter. A **5.1 source that is dual-mono after the stereo downmix** would hit `pan=mono|c0=…c1` on six channels, which is not the downmix the analysis measured; decision (sonnet's recommendation, approved by the user 2026-10-19; see the pointers in T4.1 and T4.6): the pipeline passes `mono_from_stereo=True` only when `probe.channels == 2`, so any source with more than 2 channels is encoded as stereo and keeps the standard `-ac 2` downmix; the cost is a missed mono saving on a very rare file, and §8.1 stays untouched. T1.7 should fold the guard into §8.2's dual-mono rule (`channels` there means the source's channel count, not `AnalysisResult.channels`, which is the post-downmix 1 or 2). (2) Timeouts: `decode_pcm` and `decode_mp3_bytes` default to the §13 excerpt limit (`EXCERPT_TIMEOUT_S = 60`), `stream_pcm` requires `timeout_s`, and `audio_io.full_timeout_s(duration_s)` is `max(120, 3·duration)`. (3) `decode_cmd` caches `ffmpeg_has_soxr` once per process (`audio_io._ffmpeg_has_soxr`); this machine takes the swr branch, so the soxr branch is covered by argv unit tests only. (4) `tests/signals.py` holds the numpy generators the tools tests use. (5) Observations backing P4 are in `docs/facts.md` ("P1 observations"): the chain is bit-exact for 16-bit 44.1 kHz stereo, the 24→16 dither is deterministic, and `decode_mp3_bytes` reproduces F5's 1105-sample lag.

- [ ] **T1.7** [OPUS] **Gate P1 (light)**: review plumbing against spec §5, §6 and §8.1; check that the subprocess timeouts and deadlock handling are correct.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): spec v1.2 changes P1 code that is already ticked; the search review touched no `src/` or `tests/` file. Apply at this gate:
    - `models.py`: `EncodeParams.mode` gains `"abr"` plus a trailing `abr_kbps: int | None = None`; new `ABR_KBPS = 128`; `Excerpt.reason` gains `"quiet"`; `OptimizeResult` gains `vbr_v: float | None` after `predicted_v` (spec §6).
    - `config.py`: `hf_lsd_tol_db = 2.0` (D-010).
    - Tests: the 1.0 assertion in `tests/unit/test_config.py`, and the field-name/order pins in `tests/unit/test_models.py`.
    - `EFFORT_PROFILES` needs no new field: §8.8's new rows (excerpt picks, ABR candidate) are behaviour, not settings.

---

## P2 — Music gate (can run in parallel with P3)

- [ ] **T2.1** [HAIKU] AudioSet label constants
  - Files: `classify/labels.py`, `tests/unit/test_labels.py`
  - Spec: §7.6, §14, `docs/facts.md` F7
  - Depends: T0.7
  - Do: `AUDIOSET_LABELS` (the 527 names in index order, copied from `docs/ced_labels.txt`; spec §7.5, D-006), `MUSIC_ANCHORS`, `SPEECH_ANCHORS`, `PREDICTOR_LABELS` (exact strings from F7), `SPOKEN_GENRES`, `HEURISTIC_WEIGHTS` (initial values from §7.5).
  - Accept: unit tests: `AUDIOSET_LABELS` has 527 unique entries and matches `docs/ced_labels.txt` line by line (the file's sha256 is `f35ad3f1…4a70`, spec §7.5); every anchor and predictor label is in `AUDIOSET_LABELS`. An `ml`-marked test asserts the pinned model's loaded `id2label` equals `AUDIOSET_LABELS`.

- [ ] **T2.2** [SONNET] Window placement and 16 kHz decode
  - Files: `classify/windows.py`, tests
  - Spec: §7.4
  - Depends: T1.6
  - Accept: unit tests of `window_starts(duration_s)` for 5 s, 25 s, 60 s, 400 s and 3 h (count, bounds, spacing); a tools test decodes windows from a generated file; the silent-window flag works on a silent WAV.

- [ ] **T2.3** [SONNET] CED backend
  - Files: `classify/base.py`, `classify/ced.py`, `classify/__init__.py`, `tests/ml/test_ced.py`
  - Spec: §7.5
  - Depends: T2.1, T2.2
  - Do:
    - `MusicClassifier` protocol and `CedClassifier(model, revision, device=None)` (loaded once; batches of 16; **no sigmoid**: the model already returns probabilities (F7, D-006); check the loaded `id2label` against `AUDIOSET_LABELS` and every batch against [0, 1], raising `ClassifierError`; returns label→prob dicts).
    - `load_classifier(kind, ...)`: a missing torch raises `MissingToolError` with the install hint. **No silent fallback.**
  - Accept (ml): `say -v Daniel` speech → speech > 0.5 and music < 0.3 (the default voice scores 0.47, F7, D-007); batching gives the same scores as single-window calls (within 1e-5); CPU and MPS agree within 1e-3; a monkeypatched label list that differs from `AUDIOSET_LABELS` raises `ClassifierError`.

- [ ] **T2.4** [SONNET] Heuristic backend
  - Files: `classify/heuristic.py`, tests
  - Spec: §7.5
  - Depends: T2.1, T2.2
  - Accept: unit tests on synthetic signals: steady chords → music > speech; amplitude-modulated noise at 4 Hz with 40% pauses (speech-like) → speech > music; deterministic.

- [ ] **T2.5** [SONNET] Pre-gate and decision rule
  - Files: `classify/gate.py`, `tests/unit/test_gate.py`
  - Spec: §7.3, §7.6
  - Depends: T1.1, T2.1
  - Do: `pre_gate(probe, src, settings) -> Status | Classification | None` and `decide(probe, window_scores, settings, spoken_prior, backend) -> Classification`, including `label_means`.
  - Accept: a table-driven test with one case per row of the §7.6 expected-behaviour table, built from synthetic `WindowScore`s; the spoken prior raises the threshold to 0.9; the heuristic backend uses 0.8; all-silent → NOT_MUSIC("silent").

- [ ] **T2.6** [HAIKU] `classify` command
  - Files: `cli.py`, `runner.py` (a `run_classify` function only), `report.py` (classify table + JSON)
  - Spec: §4.1, §4.2 (classify flags), §15
  - Depends: T1.4, T1.5, T2.3, T2.5
  - Accept: `audioconvert classify <dir> -r --json out.json` prints a table (file, decision, music_ratio, top label) and writes JSON in the §15 `files[]` shape; an E2E test uses the mocked classifier (inject a fake `MusicClassifier`).

- [ ] **T2.7** [SONNET] Calibration script
  - Files: `scripts/calibrate_classifier.py`
  - Spec: §7.7, §18.3
  - Depends: T2.6
  - Do:
    - Read `corpus/classify/labels.csv`, run window scoring once, cache the per-window scores to `.npz`.
    - Sweep `tau_music ∈ {0.3…0.7}`, `music_ratio_hi ∈ {0.5…0.9}` and `music_ratio_lo ∈ {0.2…0.4}`.
    - Output a CSV with columns false_convert_rate, music_recall, uncertain_rate; print the confusion matrix at current defaults.
    - `--fit-heuristic`: logistic regression on the heuristic features → print the weights.
  - Accept: runs on a 10-file toy corpus; caching makes the second run take < 2 s.

- [ ] **T2.8** [OPUS] **Calibration + Gate P2**
  - Do:
    - Assemble the corpus per spec §18.3. The user can supply podcasts/voice memos/music; Sonnet can script downloads of public datasets, but **ask the user before downloading anything**.
    - Run calibration and choose thresholds by the priority in spec §7.7.
    - Update spec §7.6/§16 and the `HEURISTIC_WEIGHTS`; log the decision.
    - Review the gate code.
  - Accept: release criterion A1 met on the corpus, or a documented reason with an agreed fallback (e.g. a stricter `music_ratio_hi`).

---

## P3 — Baseline encode, tags, validation (can run in parallel with P2)

- [ ] **T3.1** [SONNET] LAME wrapper
  - Files: `encode/lame.py`, `tests/unit/test_lame_cmd.py`, `tests/tools/test_lame.py`
  - Spec: §6 (`LAME_Q`, `REFERENCE_PARAMS`), §8.4, §8.9 (`cbr128_bytes_est`), facts F1, F3, F4, F13
  - Depends: T1.3, T1.6
  - Do: `lame_cmd`, `encode_pcm`, `encode_file` (uses `pipe_chain`), `parse_lowpass_hz` (lower edge, D-003), `cbr128_bytes_est` (D-005).
  - Accept:
    - exact argv for: reference (`-b 128 --cbr -q 4`), VBR stereo, VBR mono, strict CBR, excerpt vs final; `ValueError` for `algo_quality` 0–2;
    - the parser returns 16538 for the stored real stderr sample in facts F1 (and 20094 for the mono line), None without the line;
    - `cbr128_bytes_est(1_323_000) == 481_071`; a tools test checks it is ≥ the real reference file size and within 1 byte, for 3 lengths;
    - a tools test: `-V 5 --lowpass 16.538` prints the reference band 16538–17071 Hz;
    - a tools test encodes a generated WAV with VBR -V 5 and with the reference; ffprobe says mp3, 44100 Hz, correct channels.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): D-011 adds ABR to `lame_cmd`. It emits `--abr {abr_kbps}` with `-q 4`, the pinned `--lowpass` and `--resample 44.1`, and raises `ValueError` when `abr_kbps` doesn't match the mode. Extra Accept:
    - exact ABR argv;
    - a tools test that an ABR 128 file passes §11 V3 with a `Xing` tag. F15 checked one by hand: 417-byte tag frame, frames field = scanned − 1.

- [ ] **T3.2** [SONNET] MP3 frame scanner
  - Files: `validate/frames.py`, `tests/unit/test_frames.py`
  - Spec: §11 V2, V3, fact F13
  - Depends: T1.1
  - Do: `scan(path_or_bytes) -> FrameScan(frames, id3_size, has_xing, has_lame, xing_frames, xing_bytes, problems)`. V3 relation (F13, D-004): `xing_frames == frames - 1` and `xing_bytes == file size - id3_size`.
  - Accept: unit tests with hand-built byte strings (a valid stereo frame, a valid mono frame, free-format, CRC-on, MPEG-2, Layer II, garbage between frames, trailing ID3v1, an ID3v2.4 header). A tools test scans a real LAME VBR file → no problems.

- [ ] **T3.3** [SONNET] Decoder checks and full validator
  - Files: `validate/decoders.py`, `validate/__init__.py`
  - Spec: §11 V1, V4–V8
  - Depends: T3.1, T3.2
  - Do: `validate_mp3(path, *, expected_channels, expected_samples, src_head_pcm) -> ValidationReport`. V6 decodes from the file path (never a pipe) and requires the exact sample count (F5, D-004).
  - Accept: a valid LAME file passes; a truncated file (last 3000 bytes cut), a file with 1 KB of random bytes spliced in the middle, and a 48 kHz file all fail with specific problems; if mpg123 is absent, the result is a warning, not a failure.

- [ ] **T3.4** [HAIKU] Tag reading/writing
  - Files: `post/tags.py`, `tests/unit/test_tags.py`
  - Spec: §10.1
  - Depends: T1.1
  - Do: `TagSet`, `read_tags(path, probe) -> TagSet`, `write_tags(mp3_path, tags, art, policy)`.
  - Accept:
    - round trip on generated FLAC/M4A/MP3 files (mutagen can create tags on small generated files);
    - a Latin-1 title is stored as LATIN1; "Björk – 東京" is stored as UTF-16;
    - the file contains no padding (tag size equals the sum of the frame sizes + 10);
    - the version byte is 3; `essential` excludes COMM/USLT and `all` includes them; `none` writes nothing.

- [ ] **T3.5** [HAIKU] Cover art
  - Files: `post/art.py`, `tests/unit/test_art.py`
  - Spec: §10.2, §10.3
  - Depends: T1.1
  - Accept: a 2000×2000 PNG → baseline JPEG ≤ 300 px and ≤ 48 KB (check that the progressive flag isn't set); a small JPEG original stays when it's smaller; `drop` → None; strict → ≤ 200 px and ≤ 24 KB; a CMYK JPEG is converted to RGB.

- [ ] **T3.6** [SONNET] Baseline pipeline (fixed params, no optimiser yet)
  - Files: `pipeline.py`, `tests/e2e/test_baseline.py`
  - Spec: §8.9 (steps 1, 3–5), §9.1 (lossless/lossy rows), §12 (temp/atomic only)
  - Depends: T3.1–T3.5
  - Do: `process_file(...)` with a temporary fixed `EncodeParams(vbr, 5.0, …, lowpass 16538, q 4)` → final encode → tags/art → validate → atomic rename. The optimiser hook is a function parameter, so P4 can plug in.
  - Accept: an E2E test on a generated stereo WAV with tags and art produces a valid MP3 with tags; validation failure (injected) → retry with the reference → still failing → ERROR with nothing written and tmp empty; the source hash is unchanged.

- [ ] **T3.7** [OPUS] **Gate P3**: review the encoder argv against spec §8.4, the validator against §11, and the tag writer against §10. Then personally play one output in macOS Music/QuickTime and check that tags and art display (or ask the user to, and record F12).

---

## P4 — Perceptual optimiser (Opus owns the core)

- [ ] **T4.1** [SONNET] Analysis pass and dual-mono detection
  - Files: `quality/analysis.py`, tests
  - Spec: §8.2
  - Depends: T1.6
  - Accept: tools tests on generated files: dual-mono WAV → `is_dual_mono=True`; stereo with −30 dB side → False; mono → channels 1; a 3-minute file at constant memory (just assert the block count); `rms_db` of a −20 dBFS sine ≈ −23 dB for the mid channel, within 0.2 dB (the expected sine RMS value).
  - Decision (user, 2026-10-19; see T1.6 notes): `is_dual_mono` stays computed on the post-downmix stream, but only a source with exactly 2 channels may ever be encoded as mono from it. The guard lives in T4.6 (`probe.channels == 2`); T1.7 folds it into §8.2's wording.

- [ ] **T4.2** [SONNET] Excerpt selection
  - Files: `quality/excerpts.py`, `tests/unit/test_excerpts.py`
  - Spec: §8.3
  - Depends: T1.1
  - Accept: unit tests with a synthetic `AnalysisResult`: a spike in flux is picked as "hardest"; a loud section is picked as "loudest"; no overlaps; bounds respected; a short file → one "whole" excerpt; deterministic; holdout excerpts are disjoint from the chosen ones.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): D-012 adds a `quiet` pick to §8.3: argmin `E_L` over fully valid windows, in `normal` and `max`. `spread` now uses K−3 segments; `fast` is unchanged. Extra Accept: a quiet-but-valid intro is picked as "quiet"; with no fully valid window it falls back to one `spread` pick; `max` gives hardest, loudest, quiet + 3 spread.

- [ ] **T4.3** [SONNET] ViSQOL wrapper, alignment, guards
  - Files: `quality/visqol.py`, `quality/align.py`, `quality/guards.py`, tests
  - Spec: §8.4 (alignment), §8.5 (visqol_audio), §8.6
  - Depends: T1.6
  - Accept:
    - `align` recovers shifts of 0, +577 and −1105 samples exactly;
    - `visqol_audio(x, x)` ≥ 4.7;
    - white noise added at −20 dB scores lower than at −40 dB;
    - G2: a copy lowpassed at 14 kHz fails against a 17 kHz-lowpassed reference;
    - G3: a mono-collapsed stereo signal fails;
    - G2/G3 return None (pass) in the documented N/A cases;
    - the ViSQOL API object is created once per process (patch and count).
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): `hf_lsd_tol_db` is now 2.0 dB (D-010). F15 found that 2.0 still rejects CBR 112, ABR 120 and V6 on real music, and the 14 kHz lowpassed copy still fails. Keep that test at the default tolerance.

- [ ] **T4.4** [SONNET] Candidate evaluation
  - Files: `encode/evaluate.py`, `tests/tools/test_evaluate.py`
  - Spec: §8.5
  - Depends: T3.1, T4.3
  - Accept: the reference evaluated against itself gives dq = 0 and passes; `-V 9` with lowpass 10 kHz on a bright signal fails with `hf_guard` and/or `dq_*` reasons; the cache avoids re-encoding identical params.

- [ ] **T4.5** [OPUS] Optimiser (search, effort profiles, fallbacks)
  - Files: `encode/optimizer.py`, `tests/unit/test_optimizer.py`
  - Spec: §8.7, §8.8, §8.10
  - Depends: T4.2, T4.4
  - Do: implement spec §8.7 exactly, with `evaluate` injected. Include the strict-CBR path (§8.10) and the holdout loop.
  - Accept (fake evaluator, no tools):
    - monotone threshold at V = 6.37 → returns a V in [6.12, 6.37] in normal and ≤ 8 evals;
    - all-pass → returns v_max;
    - all-fail → fallback `reference_min_v_failed`;
    - a non-monotone bump (fails at 5.5 only) → never returns a failing V;
    - the `fast` profile does ≤ 3 evals;
    - every returned candidate passed in the record.
  - Also: one `tools`+`slow` test runs the real evaluator on a 40 s generated track end to end.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): §8.7 now ends with step 5 (D-011).
    - One ABR 128 evaluation, outside `max_evals`; skipped for dual-mono sources; in `max` it must also pass the holdout.
    - It ships if it passes and either no V passed or its `excerpt_bytes` are smaller.
    - `OptimizeResult.vbr_v` is always filled.
    - `reference_min_v_failed` now means both VBR and ABR failed.
    - Extra Accept: the §18.2 ABR cases. Read the eval bounds above as VBR evals; the ABR evaluation is extra.

- [ ] **T4.6** [SONNET] Wire the optimiser into the pipeline
  - Files: `pipeline.py`
  - Spec: §8.9 (step 2), §9.1
  - Depends: T4.5, T3.6
  - Accept: an E2E test on a generated track gives a valid output, `fallback` recorded, `audio_bytes ≤ cbr128_bytes_est`; dual-mono input → mono output (ffprobe channels = 1).
  - Decision (user, 2026-10-19; see T1.6 notes): pass `mono_from_stereo=True` to `decode_cmd` / `encode_file` only when `probe.channels == 2` and `analysis.is_dual_mono`. A 5.1 (or any >2 channel) source is always encoded as stereo, even when its stereo downmix is dual-mono. Add a test: a 6-channel WAV whose front pair is identical gives a 2-channel output.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): §8.9 step 2 (the `reference_smaller` fallback) applies to ABR picks too (D-011).

- [ ] **T4.7** [OPUS] **Gate P4 + monotonicity study**
  - Do:
    - On 10–20 real tracks (from `corpus/bench`), plot or tabulate q(V) and bytes(V) for V = 0…9 step 0.5 at the pinned lowpass.
    - Check that bisection is reasonable (q roughly monotone), that the eps defaults sit above the measurement noise, and that the guards trip only where expected.
    - Adjust the §8.5–8.8 defaults if needed (decision log).
  - Accept: a written summary in `docs/decisions.md`; tests still green.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): F15 already covers part of this study on 17 real, lossy-sourced tracks, and it led to D-010–D-013. Covered:
    - q(V) and bytes(V) at the pinned lowpass;
    - noise (re-run, frame phase) and guard trip rates;
    - whole-track truth (every 10 s window).
    Still to do:
    - re-check on lossless `corpus/bench` sources with the real §8.3/§8.7 code (F15 replayed fixed tiles);
    - the quiet pick's false-reject rate;
    - ABR on true mono sources.

---

## P5 — Source policies and lossless post-processing (parallel with P4 after T4.3)

- [ ] **T5.1** [SONNET] MP3-source policy and lossless path
  - Files: `pipeline.py`, `post/tags.py` (strip helpers)
  - Spec: §9.1, §9.2
  - Depends: T3.6
  - Accept:
    - a 128 kbps CBR MP3 source with a 300 KB PNG cover and 4 KB of padding → `MP3_OPTIMIZED`, smaller, audio frames byte-identical (compare the frame bytes);
    - an already-minimal MP3 → `MP3_PASSTHROUGH`, byte-identical copy;
    - a 320 kbps source → optimiser path, accepted only if ≤ 90% of the source size.

- [ ] **T5.2** [SONNET] Optional mp3packer integration
  - Files: `post/repack.py`, tests (skipped if the tool is absent)
  - Spec: §9.3, fact F11
  - Depends: T3.3
  - Accept: if the tool exists, repack is used only when smaller and the decoded PCM SHA-256 matches; otherwise a no-op returning None.

- [ ] **T5.3** [HAIKU] Lossy-transcode note and report fields
  - Files: `pipeline.py`, `report.py`
  - Spec: §9.1 (lossy row), §15
  - Depends: T4.6
  - Accept: an AAC source run records `"lossy_transcode"` in the reasons/notes; a unit test on report serialisation.

- [ ] **T5.4** [OPUS] **Gate P5 (light)**: review the never-larger and byte-identical guarantees (invariant 8).

---

## P6 — Batch runner, manifest, reporting, full CLI

- [ ] **T6.1** [SONNET] Manifest
  - Files: `manifest.py`, `tests/unit/test_manifest.py`
  - Spec: §12
  - Depends: T1.2
  - Accept: schema created; upsert/get; the up-to-date rule (every condition, including a missing `out_path` and a changed `settings_hash`); `--force` bypass; WAL mode; only the main process writes.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): `chosen_v` stores `OptimizeResult.vbr_v` (D-011, §12, §14).

- [ ] **T6.2** [SONNET] Runner: stages A/B, pool, interrupts
  - Files: `runner.py`
  - Spec: §5.1, §13, §4.3 (collisions, existing targets), §17
  - Depends: T2.6, T4.6, T5.1, T6.1
  - Do:
    - `run_convert(input_path, output_path, settings) -> RunSummary`;
    - batched classification across files;
    - a `ProcessPoolExecutor` using `spawn` and a worker initialiser (thread env vars);
    - `as_completed` progress;
    - Ctrl-C handling;
    - temp cleanup;
    - target-collision resolution;
    - the existing-target check;
    - the abort after 3 consecutive disk errors.
  - Accept:
    - E2E (with mocked classifier and fast effort) on the spec §18.2 mixed tree: all statuses correct; sources byte-identical; second run all `SKIPPED_UP_TO_DATE`;
    - a SIGINT test (send the signal to the subprocess running the CLI) → exit 130, no stray tmp files, partial report written.

- [ ] **T6.3** [HAIKU] Report output
  - Files: `report.py`, tests
  - Spec: §15
  - Depends: T6.2
  - Accept: the JSON validates against a JSON-Schema file `tests/fixtures/report.schema.json` (write it from §15); totals are computed correctly from a synthetic list of `FileResult`s; the Rich summary renders with no exceptions (capture console).

- [ ] **T6.4** [HAIKU] Full CLI wiring for `convert`
  - Files: `cli.py`
  - Spec: §4.1–4.4
  - Depends: T6.2, T6.3
  - Accept: every flag in §4.2 maps to `Settings`; output-path defaults per §4.3 (including the `.min.mp3` case); exit codes per §4.4 (tests use `typer.testing.CliRunner`); `--dry-run` writes only the report.

- [ ] **T6.5** [OPUS] **Review + Gate P6**
  - Do:
    - Review the concurrency and failure modes: worker crash, timeout, a full disk (simulate with a tiny `hdiutil` RAM disk or a mocked `OSError`), Ctrl-C mid-encode, two runs at once on the same OUT (document "unsupported" or add a lock file `OUT/.audioconvert/lock`).
    - Run the full E2E suite. Check every invariant in agents.md §3 against the code.
  - Accept: issues fixed or ticketed; gate ticked.

---

## P7 — Benchmark and tuning (Opus decides)

- [ ] **T7.1** [SONNET] `bench` command
  - Files: `cli.py`, `runner.py` (`run_bench`), `scripts/` helpers
  - Spec: §18.4, §18.5 (A3, A4, A7)
  - Depends: T6.4
  - Do:
    - For each track in `CORPUS_DIR`, run the optimiser (`--effort` selectable); also encode the baselines CBR128, `-V 5` (default lowpass) and `-V 2`.
    - Measure holdout dq on 2 unseen excerpts and the runtime.
    - Write a CSV (columns in §18.4) and print the median savings vs CBR128.
  - Accept: runs on 3 generated tracks; the CSV has every column.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): the §18.4 CSV gained columns: shipped mode, `vbr_v`, `--abr 128` bytes, and the excerpt reasons that failed for the first failing V (D-011, D-012).

- [ ] **T7.2** [OPUS] Run the benchmark and tune defaults
  - Do:
    - Assemble the ≥ 30-track corpus (spec §18.4; **ask the user before downloading anything**). Run `bench` at normal and at max.
    - Analyse: savings distribution, holdout failures, guard trip rates, runtime vs §13, where the chosen V falls.
    - Set `prior_v` to the median chosen V. Revisit `eps_*`, the tolerances and the effort profiles. Re-check `LAME_Q = 4` on real tracks (D-001, D-002): CBR 128 at `-q 3` vs `-q 4`, and VBR `-q 0…4` still byte-identical.
    - Check A2–A4 and A7.
    - Update the spec and the decision log.
  - Accept: a decision entry with the numbers; criteria A2–A4 and A7 met, or documented follow-ups.
  - Note (2026-10-19, opus search review; F15, D-010–D-013 in `docs/decisions.md`): A4 is rewritten. Review the search space if the overall median saving is < 3 %, or if the sparse groups save less than the dense group. F15 expects about 4 % on dense lossy-sourced masters. Also check:
    - how often `quiet` is the excerpt that fails (fade-outs);
    - ABR 128 on true mono sources (untested on real music);
    - A3 holdout with the quiet pick;
    - whether picks with ΔG2 between 1 and 2 dB are audible (D-010's reopen condition).

---

## P8 — Learned V predictor

- [ ] **T8.1** [SONNET] Feature extraction
  - Files: `encode/features.py`, tests
  - Spec: §14 (features)
  - Depends: T4.1, T2.5
  - Accept: a fixed-order vector of the documented length; mono → `side_ratio_db = −60`; features are stored as JSON in the manifest for MUSIC rows (update `pipeline`/`runner`).

- [ ] **T8.2** [SONNET] Train / load / predict
  - Files: `encode/predictor.py`, `cli.py` (`train-predictor`), tests
  - Spec: §14
  - Depends: T8.1, T6.1
  - Accept: synthetic manifest rows (V = linear function of 2 features + noise) → CV MAE reported, model saved with JSON metadata; < 50 rows → exit 2; a feature-list mismatch → predictor ignored with a warning; fast mode applies the −0.5 margin.

- [ ] **T8.3** [OPUS] **Design review + Gate P8**
  - Do: train on the P7 benchmark manifests (plus the user's library runs if available). Check MAE ≤ 0.5 and coverage ≥ 0.75. Measure how many evals the predictor saves in normal mode and the quality of fast mode (holdout dq). Decide whether it's on by default.
  - Accept: a decision logged; spec §14 updated with the results.

---

## P9 — Hardening, docs, release

- [ ] **T9.1** [SONNET] Edge-case sweep. Add tests and fixes for:
  - a 3-hour file (memory, timeouts);
  - a 0.5 s file;
  - a 192 kHz/32-bit float WAV;
  - a 5.1 FLAC;
  - DSD (`.dsf`);
  - an MP3 with a broken first frame;
  - unicode/emoji filenames;
  - read-only source folders;
  - an output path with spaces;
  - a source with no tags;
  - a source with 20 MB of embedded art;
  - an `.m4b` audiobook (→ NOT_MUSIC by prior + classifier).
- [ ] **T9.2** [HAIKU] `README.md`: install, quick start, examples, how the music gate works, how "128 kbps quality" is defined, the meaning of each status, FAQ ("why wasn't my file converted?"), a privacy note (fully local; one-time model download).
- [ ] **T9.3** [HAIKU] `--help` texts polished; `doctor` hints reviewed; CHANGELOG.
- [ ] **T9.4** [SONNET] Performance pass: profile normal effort on 5 tracks (`py-spy` or cProfile); remove waste (duplicate decodes, ViSQOL API re-creation, excess ffmpeg spawns). No behaviour changes.
- [ ] **T9.5** [OPUS] **Release gate:** run the full suite, the calibration and the benchmark; verify A1–A7 (spec §18.5); review the invariants; tag v1.0.0.

---

## P10 — Stretch (optional, only after v1)

- [ ] **T10.1** [OPUS] Native Python MP3 repacker (bit-reservoir repack à la MP3packer) if F11 says mp3packer is unavailable **and** P7 shows ≥ 1% potential gain. Needs bitstream-level work: side-info parsing, `main_data_begin`, minimal frame sizes. Must pass the identical-PCM check.
- [ ] **T10.2** [SONNET] ONNX Runtime classifier backend (`optimum` export of CED-mini) to drop torch from the default install; must match torch scores within 1e-3.
- [ ] **T10.3** [SONNET] C++ ViSQOL binary backend (if on PATH) for speed; must match `visqol-python` within 1e-3 on the spike set.
- [ ] **T10.4** [OPUS] Streaming overlap of stages A/B (start encoding while classification continues).
- [ ] **T10.5** [OPUS] A second perceptual metric (e.g. PEAQ-style or a learned full-reference model) as an ensemble with ViSQOL, if P7 shows audible failures that ViSQOL misses.

---

## P11 — Version 0.2: image compression + media modes (after T6.4)

What the user asked for (2026-11-22, in chat; decisions D-014/D-015, spec §22):
- Compress **images as well**, in a pipeline **separate** from audio: Pillow + numpy only, no external image tools, no new runtime dependency.
- Every image goes to **as close to 1,000,000 bytes as possible, never above**, at the highest quality that fits, **without visible quality loss**. No blanket passthrough for already-small images; downscale only as much as needed, never below a minimum side.
- The user is **asked**: compress audio, images, or both (`--media audio|images|auto`). In `auto`, **images are processed first, then audio**.
- Image settings/options mirror audio's: `--effort`, `-j`, `-o`, `-r`, `--dry-run`, `--force`, `--overwrite`, `--report`, plus `--image-format`, `--image-width`, `--image-height`, `--image-min-side`.

Local test corpus: `/Users/ycechung/Pictures/MID img/compress img` (~50 JPEGs, 2–7 MB, 12–16 MP, plus 2 `.mp4` files to ignore). **Local only, never commit.** F16 (2026-11-22) measured that 12–16 MP photos need q ≈ 29–66 (SSIM ≈ 0.915–0.965) to fit 1 MB at original size; that fact forced the downscaling rule in §22.4.

- [ ] **T11.1** [SONNET] Image fact-finding spikes (F16–F19)
  - Files: `scripts/spike_image.py`, `docs/facts.md`, `docs/spikes/image.json`
  - Spec: §20 (F16–F19), §22, §19
  - Do: a re-runnable spike over the local corpus (small synthetic images too). Fix a proper SSIM (8×8 and 16×16 tiles, C1/C2 stated), measure quality × subsampling × downscale step × Pillow `optimize`, alpha/palette/ICC behaviour, and time per image. F16 already has quick numbers; replace them with the full table and exact commands. Record tool/package versions.
  - Accept: F16–F19 filled with numbers and commands; script re-runnable; **no threshold or default changed here** (agents.md §2.1 rule 6).
  - Notes: done 2026-11-22. `scripts/spike_image.py` re-runs with `uv run python scripts/spike_image.py --limit 6 --gaussian-limit 1` (~3 min) and writes `docs/spikes/image.json` + `image_report.md`; F16–F19 are filled with numbers and commands. Surprises: (1) C1/C2 must be the 8-bit constants `(0.01·255)²`/`(0.03·255)²` — the first quick spike's `[0,1]` constants on `[0,255]` pixels were invalid and were superseded; (2) with canonical constants the 0.98 floor is reachable on all 6 sampled photos, two of them with modest downscaling, so D-014's downscaling decision holds; (3) Gaussian-window SSIM is systematically lower than tile SSIM, so the metric choice changes the effective floor; (4) min tile SSIM is 0.50–0.97, p10 0.88–0.99 — use p10; (5) JPEG `optimize=True` fails on high-entropy synthetic images but works on all real photos, so production must fall back on `OSError`. All four are escalated under T11.2; no spec threshold was changed.

- [ ] **T11.2** [OPUS] Image thresholds and D-015 gate
  - Files: `spec.md` §16/§22, `docs/decisions.md`, `config.py` (via T11.3)
  - Spec: §16, §22.1, §22.4, fact F16–F19
  - Depends: T11.1
  - Do: from F16–F19 set the image reference params, `image_ssim_floor`, `image_psnr_min_db`, quality grid/step, scale sequence, `image_min_side` and how the effort profiles narrow the grid. Update the spec and log D-015.
  - Accept: no PROVISIONAL markers remain in the §16 image settings; decisions logged; fast tests still green.
  - RESOLVED (2026-11-22, user yes/no review; was ESCALATE from T11.1): (a) production metric = uniform 8×8/16×16 tile SSIM with 8-bit constants, Gaussian only as spike cross-check; (b) guards = mean ≥ 0.98, p10 ≥ 0.95, PSNR ≥ 35 dB, min tile SSIM dropped; (c) catch the JPEG `OSError: broken data stream` and retry with `optimize=False`, recording the fallback; (d) keep the 1024 px side floor and scale sequence, accepting scales 0.3–0.4. Logged as D-015; §16, §22.1, §22.4, §22.8, §20 and agents.md §8 updated. All PROVISIONAL image markers removed.
  - Notes: done 2026-11-22 (opus). Thresholds come from F16–F19, not estimates: chosen picks had mean SSIM 0.983–1.000, p10 0.961–1.000, PSNR 35.7–48.4 dB; the old 40 dB floor would have rejected 3/6. Added `image_ssim_p10_floor = 0.95` and `optimize_fallback` to the manifest columns. No code touched.

- [x] **T11.3** [SONNET] Image discovery, probe and media routing (images before audio)
  - Files: `discovery.py`, `image/probe.py`, `config.py`, `cli.py`, `runner.py`, `tests/unit/test_media.py`
  - Spec: §4.2, §5.1, §7.1, §13, §22.2
  - Depends: T11.2 (T6.4 is not needed for the image-only path; audio work is refused with a clear "T6.4" error until it exists)
  - Do: add `--media` and the `--image-*` flags; verify image candidates with Pillow; fill image and audio queues; run B1 to completion before B2; image results first in the report; `--media images/audio` ignore counts.
  - Accept: unit tests on `tmp_path` trees (image/audio/txt/mp4, animated GIF, explicit file input); `--media auto` orders images before audio with fake workers; every flag maps to `Settings`; images-first order in the JSON report.
  - Notes: done 2026-11-22. `discover(..., media=)` filters by audio/image/auto allowlists; `runner.run_convert` processes images first, refuses audio work until T6.4, and excludes an OUT folder inside INPUT. Smoke test found camera MPO photos reported as `n_frames=2` and skipped as animated — fixed by normalising MPO to a still JPEG and limiting the animated skip to GIF/TIFF (F20, D-016). `--media auto` cannot be fully tested with audio until T6.4; the ordering is enforced in code and image rows come first in the report.

- [x] **T11.4** [SONNET] Image optimizer and scorer
  - Files: `image/quality.py`, `image/optimizer.py`, `tests/image/test_optimizer.py`, `tests/image/test_quality.py`
  - Spec: §6 (`ImageParams`, `ImageCandidateEval`, `ImageOptimizeResult`), §22.1, §22.4
  - Depends: T11.2, T11.3
  - Do: `optimize(..., scorer=...)` with the injected scorer; numpy SSIM/PSNR; deterministic ranking (largest passing file ≤ 1 MB, then higher SSIM, then lower subsampling); downscale loop; effort grids; shortfall → passthrough. Pillow encode/decode in the real scorer, **no subprocess**.
  - Accept: fake-scorer unit tests for all-pass, all-fail, floor/min-side shortfall, tie-breaking, explicit width/height, aspect-ratio preservation; tools tests on generated images; `ssim(x, x) == 1` within tolerance; no output above `image_target_bytes`.
  - Notes: done 2026-11-22. `image/quality.py` (tile SSIM mean/p10/min, PSNR), `image/optimizer.py` (injected `scorer`, D-015 guards, downscale grid, alpha/palette lossless path, `optimize=True` fallback). Tests live in `tests/unit/test_image.py` rather than `tests/image/` (same marker, one file). Verified on a real 12–16 MP photo: 6,356,992 B → 980,114 B, matching the T11.1 spike's chosen candidate exactly.

- [x] **T11.5** [SONNET] Image validation, atomic write, manifest and report
  - Files: `image/validate.py`, `image/pipeline.py`, `manifest.py`, `report.py`, `tests/image/test_validate.py`, `tests/e2e/test_images.py`
  - Spec: §12, §15, §17, §22.5, §22.6
  - Depends: T11.4, T6.1
  - Do: V-I1–V-I6; write-to-tmp → validate → `os.replace`; one validation retry; `image_files` manifest table with the §12 up-to-date rule; report `media`/`by_media` and image row fields.
  - Accept: E2E on generated images; source SHA-256 unchanged; no output above 1,000,000 bytes unless the documented shortfall applies; failed validation writes nothing; second run all `SKIPPED_UP_TO_DATE`.
  - Notes: done 2026-11-22. V-I1–V-I6 implemented, write-to-tmp → validate → `os.replace`, one validation retry at a lower quality. `manifest.py` adds the `image_files` table with the §12 up-to-date rule and is wired into the runner; a second run returns `SKIPPED_UP_TO_DATE`. `report.py` renders the image table and writes the §15 JSON with `media`, `by_media` and image fields. Caught and fixed a bug where the final encode ignored the optimiser's downscaled dimensions (V-I3); the final encode now applies `params.width/height`.

- [x] **T11.6** [HAIKU] `run.sh` media prompt and docs
  - Files: `run.sh`, `README.md`, tests with stub `uv`/`osascript`
  - Spec: §4.2, §22.2
  - Depends: T11.3
  - Do: when no path is given, ask *audio / images / both (auto-detect)* and pass `--media`; keep the existing file/folder prompts; document that the native picker is v0.3. README roadmap: v0.2 images, v0.3 picker/size filter/standalone.
  - Accept: argv tests for all three choices; `./run.sh --help` shows the image flags; README updated.
  - Notes: done 2026-11-22. Interactive prompts now ask *audio / images / both (auto-detect)* and pass `--media`; `tests/unit/test_runsh.py` exercises all three answers with a stub `uv` and checks re-prompting on an invalid answer. `bash -n run.sh` clean; `audioconvert convert --help` lists every §4.2 flag including the new image ones. README roadmap updated earlier with v0.2/v0.3.

- [ ] **T11.7** [OPUS] **Gate v0.2**
  - Do: run the full fast suite plus image tools/E2E; process the whole local corpus once; verify every agents.md §3 invariant **including new 13**; check that image work spawns no subprocess, adds no dependency and never modifies sources. Confirm A1–A7 still hold for audio.
  - Accept: all checks green; every image output ≤ 1,000,000 bytes or a recorded shortfall; version bumped to 0.3.0; gate ticked.
  - Notes: 2026-11-22 — **image half of the gate passed** (F21): all 57 corpus images compressed, 241,140,513 → 53,733,453 B, max output 999,793 B, 0 errors/shortfalls/validation problems, sources byte-identical, 0 temp leftovers; `ruff`/format/`mypy`/346 tests green. The audio criteria A1–A7 were **not** run: the user confirmed audio is handled separately and asked not to add to it. Audio conversion was subsequently wired into the runner and CLI (2026-11-22, user request): heuristic classifier + LAME/ViSQOL/ABR path smoke-tested end to end on a generated 20 s WAV (288,287-byte MP3, all checks green). `./build.sh` installs the ML extras, but Hugging Face is unreachable in this sandbox and no CED weights are cached, so the CED gate could not be exercised here; the loader now raises `MissingToolError` with an offline/heuristic hint instead of a raw traceback. Still not run: the A1 calibration corpus and the §13 benchmark targets. Version bumped to **0.3.0** per D-017; the earlier plan's v0.2/v0.3 labels are superseded by that decision.

---

## P12 — Version 0.3: picker, size filter, standalone app (after T6.4 and P11)

What the user asked for (2026-10-19/20, in chat; recorded by the search-review session, moved here from v0.2 on 2026-11-22):
- **Picker.** `run.sh` opens an interface: choose *File* or *Folder*, then pick it from the computer with a native dialog.
- **Folders are recursive.** A folder converts every audio file in all its subfolders (and, in `auto`/`images` mode, every image).
- **Size filter.** Before converting a folder, one last choice: all files, files larger than N, or files smaller than N. It applies to both media queues.
- **Standalone app.** v0.3 also builds as a standalone application with everything inside (Python, encoder/decoder tools, model weights; no outside dependencies) for macOS, Windows and Linux, on arm64 and x86_64. It must include the v0.2 image pipeline: Pillow is pure Python, but every image format plugin used by §22 must be bundled and checked.
- **Media question.** The native picker asks *audio / images / both*, mirroring the `run.sh` prompt added in T11.6.
- **Long life.** The app should keep working as long as possible with minimal updates.
- **Freedom to restructure.** The code and architecture may change wherever that makes sense to reach these goals.

Already in 0.1/0.2 (2026-10-20 and 2026-11-22, repo root):
- `build.sh` installs what is missing and repairs a broken environment. `--check` only reports; `--update` upgrades and rolls back the Python packages if the fast tests fail.
- `run.sh FILE_OR_FOLDER [options]`, or plain `./run.sh` with terminal prompts. Folders are always recursive, it asks where the output goes, and from v0.2 it asks *audio / images / both* (`--media`).
- Both are thin wrappers around `audioconvert convert`, so nothing converts until T6.4 wires that command.

- [ ] **T12.1** [OPUS] v0.3 design, spec and decisions
  - Do: decide how v0.3 is packaged and what replaces each outside dependency. Update the spec (§1's platform line "macOS first … Windows best-effort", §4.2 size-filter flags, §5, §19) and log decisions. Settle:
    - **Packaging.** PyInstaller, Nuitka or Briefcase; app folder vs single file. Builds per platform in CI: a GitHub Actions matrix for macOS arm64/x86_64, Windows x86_64 (arm64?) and Linux x86_64/arm64.
    - **External tools** (ffmpeg/ffprobe, LAME, mpg123, mp3val): bundle pinned binaries per platform, or replace them with in-process libraries (for example PyAV for probe/decode). LAME must stay 4.0.x (D-001). F1–F16 were measured with Homebrew LAME 4.0 and FFmpeg 9, so any replacement must pass the F1 (lowpass), F5 (gapless lag), F13 (Xing counts) and F14 (`-q 4`) checks again. Images add no external tools (§22).
    - **Classifier.** torch is too heavy to bundle well, so T10.2 (ONNX Runtime CED backend, within 1e-3 of torch) becomes required. Ship the pinned weights inside the app: no download at runtime.
    - **ViSQOL.** `visqol-python` wheels must exist for every target (check Windows and Linux arm64), or fall back to T10.3.
    - **Image payload.** Bundle Pillow's codecs for every format in `IMAGE_EXTS` (§22.2) and verify that `Image.open`/`save` round trips on each target; the 1 MB cap and SSIM floor must give the same results as on macOS.
    - **Minimal updates.** Pin every version and bundle it. No network access and no auto-update at runtime. Prefer few, stable dependencies. Updating stays opt-in (`build.sh --update` for the dev setup).
    - **Licences.** LAME and mpg123 are LGPL, FFmpeg is LGPL or GPL depending on build flags, mp3val is GPL. Decide what the bundle must ship (notices, source offer).
    - **Cross-platform.** Windows paths (long paths, reserved names), subprocess behaviour, and invariants 2, 10 and 13 on every OS.
    - **Release plan.** How v0.3 fits P9 (T9.5 tags v1.0.0).
  - Accept: decisions logged; spec updated; T12.2–T12.5 refined with exact flags and files.
- [ ] **T12.2** [SONNET] Size filter in discovery and CLI (`--min-size` / `--max-size` or whatever T12.1 specifies). Files outside the range are counted like extension-ignored files and are never converted, in both the audio and image queues. Unit tests on `tmp_path` trees.
- [ ] **T12.3** [SONNET] `run.sh` picker on macOS
  - With no argument: a dialog asks File or Folder (`osascript` `display dialog`), then `choose file` / `choose folder`, then audio / images / both and the size filter.
  - A folder converts recursively; the size-filter dialog (All / Larger than… / Smaller than…, size in MB) maps to T12.2's flags.
  - Falls back to the current terminal prompts (including T11.6's media prompt) when there is no GUI (SSH, or `osascript` fails).
  - Tests: the argv run.sh builds, with stub `uv` and `osascript` on PATH.
- [ ] **T12.4** [SONNET] Standalone builds per T12.1 for every target.
  - The app shows the same picker, media choice and size filter natively on each OS (for example with tkinter, which ships with Python).
  - It runs offline, and `doctor` plus the E2E test (audio **and** image) pass on each platform.
- [ ] **T12.5** [OPUS] **Gate v0.3**
  - E2E on each platform: sources unchanged (SHA-256), every audio output passes §11 and every image output passes §22.6, no network access at runtime.
  - Cold start and size of each bundle recorded.
  - Version bumped to 0.3.0.

---

## Suggested session plan

| Session | Model | Tasks |
|---|---|---|
| 1 | HAIKU | T0.1, T0.2 |
| 2 | SONNET | T0.3, T0.4, T0.5, T0.6 |
| 3 | OPUS | T0.7 |
| 4 | HAIKU | T1.1, T1.2, T1.4 |
| 5 | SONNET | T1.3, T1.5, T1.6 → OPUS T1.7 |
| 6a ∥ 6b | SONNET + HAIKU ∥ SONNET + HAIKU | P2 (T2.1–T2.7) ∥ P3 (T3.1–T3.6) |
| 7 | OPUS | T2.8, T3.7 |
| 8 | SONNET | T4.1–T4.4 (∥ T5.1, T5.2) |
| 9 | OPUS | T4.5, T4.7 |
| 10 | SONNET + HAIKU | T4.6, T5.3, T6.1–T6.4 → OPUS T5.4, T6.5 |
| 11 | SONNET → OPUS | T7.1 → T7.2 |
| 12 | SONNET → OPUS | T8.1, T8.2 → T8.3 |
| 13 | SONNET + HAIKU → OPUS | T9.1–T9.4 → T9.5 |
| 14 | SONNET → OPUS | T11.1 → T11.2 (image thresholds) |
| 15 | SONNET + HAIKU | T11.3–T11.6 → OPUS T11.7 (v0.2 gate) |
| 16 | SONNET → OPUS | T12.1 → T12.2–T12.4 → T12.5 (v0.3 gate) |
