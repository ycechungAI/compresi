# Decision log

Every spec change is logged here (AGENTS §6.3). Only [OPUS] changes defaults, thresholds and tolerances.

Entry format:

```
## D-NNN · YYYY-MM-DD · MODEL
Context: what prompted the change.
Decision: what changed.
Evidence: measurements, test results or the spec section that forced it.
Spec sections changed: §x.y
```

## D-001 · 2026-10-19 · OPUS (user-approved) · PROVISIONAL → FINAL (see below)
Context: Homebrew now ships LAME 4.0 (released July 2026). The spec (R2, §1.1, §17, §19) assumed LAME 3.100.x. Reports say 4.0 is security and build fixes with no change to sound, but it continues the 3.101 line, which had a reported CBR/ABR quality regression at SVN r6147 (patch in LAME ticket #516, never merged; `-q 4` is the reported workaround). Our 128 kbps reference is a CBR encode at LAME's default `-q`, so it could be affected.
Decision: accept LAME 4.0 provisionally for Phase 0. `doctor` keeps warning about the version until T0.7. T0.3 measures whether the regression is present (todo T0.3, fact F14). The T0.7 gate makes the final call and updates the spec.
Evidence: `lame --version` → 4.0 on this machine (facts F14); secondary sources only so far (VideoHelp LAME page, Hydrogenaudio threads, news coverage of the 4.0 release).
Spec sections changed: none yet (deferred to T0.7).

### D-001 closed · 2026-10-19 · OPUS (T0.7 gate) · FINAL
Context: T0.3 measured LAME 4.0 (F14). CBR and ABR at `-q 0` and `-q 2` score 0.14–0.55 MOS below `-q 4` at the same bytes on 3 of 4 synthetic signals: the regression signature. VBR is unaffected (`-q 0…4` give byte-identical streams, F10). The reference's default `-q 3` is bit-identical to an explicit `-q 3`; it equals `-q 4` within 0.003 on 3 signals and is 0.084 lower on `music_stereo`. The LAME 3.100 comparison (T0.3 step 6, session "Compare LAME 3.100 and 4.0 CBR 128 output") is still waiting for the user's OK to download the source, so there is no 3.100 baseline.
Decision:
1. Supported LAME is **4.0.x**. `doctor` accepts 4.0 and 4.0.x and warns on everything else, including 3.100.x and 3.101 betas (warn and continue, spec §17).
2. The reference encode is **`-b 128 -q 4`** (`REFERENCE_PARAMS.algo_quality = LAME_Q = 4`), not LAME's default `-q 3`. "128 kbps quality" now means "as good as LAME 4.0 CBR 128 at `-q 4`, mono for mono sources" (spec §1.1).
Why `-q 4` and not the default: it is the reported workaround; on our signals it scored equal to or higher than every other `-q` from 0 to 5 at the same bytes (`-q 5` within 0.005), so it is the highest bar LAME 4.0 offers for CBR 128; it leaves the lowpass band unchanged (checked: 16538–17071 Hz stereo, 20094–20627 Hz mono at both `-q 3` and `-q 4`); and it is slightly faster. A lower reference bar would make outputs smaller by lowering the quality target, which is the wrong way to save bytes.
Why not pin 3.100: Homebrew ships 4.0, pinning would mean building LAME from source for every user, and the VBR path that produces our outputs is unaffected by the regression.
Reopen only if: the T0.3 step 6 comparison (or real tracks in P7) shows 3.100's default `-b 128` beating 4.0's `-b 128 -q 4` by more than 0.05 MOS on any item. Then [OPUS] decides between building 3.100 and accepting the gap.
Evidence: facts F1, F10, F14; this gate's lowpass check (`lame -b 128 [-q 3|-q 4]` stderr, stereo and mono, 5 s noise).
Spec sections changed: §1.1, R2, §6 (`LAME_Q`, `REFERENCE_PARAMS`), §15 (`lame_version`), §17, §19, §20; agents.md §8; `tools.is_supported_lame` and its tests.

## D-002 · 2026-10-19 · OPUS (T0.7 gate)
Context: spec §8.8 set `algo_quality = 0` for every effort profile, provisional on F10, and §8.10 used `-q 0` for strict-mode CBR candidates. F10: in LAME 4.0, VBR `-q 0…4` give byte-identical streams, so `-q 0` has no effect on VBR candidates. In CBR, `-q 0` is 4–7× slower and is inside the regression (F14).
Decision: one constant, `LAME_Q = 4`, for every encode: reference, VBR candidates, final encodes and strict-mode CBR candidates. The `algo_quality` row is removed from the effort profiles. `lame_cmd` raises `ValueError` for `algo_quality < 3`, so no code path can reach the regressed range. P7 re-checks this on real tracks (T7.2).
Evidence: F10 (byte-identical VBR streams for `-q 0…4`), F14 (CBR/ABR scores by `-q`).
Spec sections changed: §6, §8.4, §8.7 (`cand(v)`), §8.8, §8.10.

## D-003 · 2026-10-19 · OPUS (T0.7 gate)
Context: spec §8.4 had `parse_lowpass_hz` return the **upper** edge of LAME's transition band and pass it as `--lowpass`, with a 17000 Hz fallback when parsing fails. F1: `--lowpass` snaps to LAME's own steps, and the upper edge (17.071) moves stereo candidates up one step (17249–17782 Hz instead of the reference's 16538–17071). That gives candidates more treble than the reference, raises their ViSQOL score by up to 0.17 (F6, "pinning A vs B") and lets the search pick a higher V than the true bar allows. The 17000 fallback is also below a mono reference's 20094 Hz, which would break invariant 6.
Decision: `parse_lowpass_hz` returns the **lower** edge (regex group 1). This gate checked that `--lowpass 16.538` (stereo) and `--lowpass 20.094` (mono) reproduce the reference band exactly at `-V 0`, `5` and `9` with `-q 4`. There is no numeric fallback: if the stderr line is missing, the file fails with `ToolError` (spec §8.7, §17), because any guess could fall below the reference's lowpass.
Evidence: F1 tables; this gate's check (LAME 4.0, 5 s noise, stereo and mono).
Spec sections changed: §6 (`reference_lowpass_hz` comment), §8.4, §8.7, §17, §18.2; agents.md §8.

## D-004 · 2026-10-19 · OPUS (T0.7 gate)
Context: spec §8.4 assumed FFmpeg trims encoder delay and padding from the LAME tag, so excerpt alignment would find lag 0, and §11 V6 allowed ±1152 samples "if F5 shows FFmpeg isn't sample-exact". F5: LAME writes no Xing/LAME tag when its output is a pipe. Excerpt encodes therefore decode 1105 samples late (576 + 529) with extra samples at the end, from any decoder. Tagged files decode exactly from a file path (ffmpeg and mpg123), but ffmpeg reading the same file from a pipe keeps 695 padding samples (30 s).
Decision: excerpt encodes stay on stdout (no temp files), and `align()` is a required step for every excerpt (expected lag 1105; it already searches ±2400 and pads or trims to the reference length). V6 decodes the final file **from its path** and requires the sample count to equal `analysis.n_samples` exactly, with no tolerance. V3 uses the exact Xing relation from F13: frames field = scanned frames − 1, bytes field = file size − ID3v2 size.
Evidence: F5 (all 4 signals, VBR and CBR, 30 s and 10 s), F13 (16/16 files).
Spec sections changed: §8.4, §11 V3 and V6, §18.2 (tools tests); agents.md §8.

## D-005 · 2026-10-19 · OPUS (T0.7 gate)
Context: §8.9's `cbr128_bytes_est = ceil(duration_s × 16000) + 417` is 0.05% below the real CBR 128 file size (F13: 480 417 vs 481 070 bytes for 30 s). The `reference_smaller` fallback replaces the output with the reference encode, which is then *larger* than the estimate, breaking invariant 8 ("never larger than the CBR128 estimate") and acceptance A4.
Decision: `cbr128_bytes_est(n_samples) = ceil((ceil(n_samples / 1152) + 1) × 144 × 128000 / 44100) + 417`, computed from the canonical chain's `n_samples` (MP3 sources without analysis: `round(duration_s × 44100)`). This is the reference encode's file size or 1 byte more, so the reference fallback always satisfies invariant 8.
Evidence: this gate encoded noise of 98 lengths (80 random from 1000 to 4 000 000 samples, plus multiples of 1152 ± 0, 1, 575, 576, 577) with `lame -b 128 -q 4` to a file. The audio frame count is always `ceil(n / 1152) + 1`, and the audio bytes are `floor` (95 lengths) or `floor + 1` (3 lengths) of `frames × 417.959`. The ceiling therefore never undershoots. Mono gives the same sizes. F13's 30 s case: estimate 481 071, real 481 070.
Spec sections changed: §6 (`FileResult.cbr128_bytes_est` comment), §8.9, §18.2; agents.md invariant 8 wording.

## D-006 · 2026-10-19 · OPUS (T0.7 gate)
Context: F7. (a) `mispeech/ced-mini` at `26c3ebcae85d4330f4fc26763f029539a3afcda0` returns probabilities: `forward_head` applies the sigmoid and returns it in a field named `logits`. Spec §7.5 said to apply the sigmoid unless F7 showed otherwise. (b) The label names come from `class_labels_indices.csv` in a second repo (`topel/ConvNeXt-Tiny-AT`), which the model's remote config code fetches with no revision. The pinned `config.json` has 75 shorter names. So the label list isn't covered by invariant 12. All 27 anchor and predictor strings match the loaded list exactly.
Decision:
1. Use the outputs as probabilities; never apply a sigmoid or softmax; check every batch is in [0, 1] (`ClassifierError` otherwise).
2. Vendor the 527 loaded names as `labels.AUDIOSET_LABELS` (index order, from `docs/ced_labels.txt`, file sha256 `f35ad3f186c8df91020d0fd2badcc564913b729124582095e6ad4a23198a4a70`). After loading, require the loaded `id2label` to equal it exactly; any difference raises `ClassifierError` and the run exits 3. Scores are mapped through the vendored tuple.
3. `Settings.ced_revision = "26c3ebcae85d4330f4fc26763f029539a3afcda0"`. The unpinned CSV fetch is accepted as part of the one-time model download (§2.2), because a changed list now fails loudly instead of mislabelling.
Evidence: F7 (remote code review, output range 1e-11 to 0.90, label diff in `docs/spikes/ced.json`).
Spec sections changed: §2.2, §5.2, §6 (`WindowScore` comments), §7.5, §7.6, §16, §17, §18.2; agents.md §8 and invariant 12.

## D-007 · 2026-10-19 · OPUS (T0.7 gate)
Context: T2.3's acceptance needs "`say` speech → speech > 0.5". F7: the default macOS voice scores `Speech` 0.47 (top label `Speech synthesizer` 0.89); `say -v Daniel` scores 0.63 and `-v Fred` 0.60. Music stays ≤ 0.003 for every voice.
Decision: the test uses `say -v Daniel`. `tau_speech` stays 0.50: one synthetic voice is not calibration data. Whether `Speech synthesizer` joins `SPEECH_ANCHORS` is left to the §7.7 calibration in P2. This doesn't change any verdict for TTS files: with music near 0, `music_ratio` makes them NOT_MUSIC anyway.
Evidence: F7 top-5 table.
Spec sections changed: §7.6 (note), §18.2 (ML tests); todo T2.3.

## D-008 · 2026-10-19 · OPUS (T0.7 gate)
Context: T0.7 asks for a check that ViSQOL speed makes the §13 targets plausible. F6: 1.62 s per 10 s excerpt with `NUMBA_NUM_THREADS=1` (the worker setting), 0.38 s with all threads, 12 s without numba. Normal effort is at most 9 evaluations × 3 excerpts = 27 calls ≈ 44 s, plus a few seconds of LAME and ffmpeg (LAME VBR runs 100–250× real time). CED: 0.11 s per batch of 16 windows on MPS. F6 also found ViSQOL's score moving with the lowpass up to ~19 kHz on synthetic signals, against the spec's "ignores > 15 kHz".
Decision: §13 targets and effort profiles stay unchanged. Normal effort is expected at about 45–55 s per 4-minute file per worker, inside the 60 s target; `max` is about 5–7 min (no target). The `accel` extra (numba) is required in practice: without it normal effort would take about 5 minutes per file. R5 and agents.md §8 now describe ViSQOL's treble sensitivity as undocumented rather than absent. The lowpass pin and guard G2 stay; the evidence is synthetic, and real music has far less energy above 15 kHz.
Evidence: F6 speed, sanity and lowpass tables; F7 timing; F10 encode times.
Spec sections changed: R5, §3.1, §8.6 (G2 heading), §8.8 (cost note), §13; agents.md §8.

## D-009 · 2026-10-19 · OPUS (T0.7 gate)
Context: environment facts and one open judgement call from T0.1/T0.2.
Decision:
- Python stays pinned at 3.13. 3.15 can't install torch or visqol-python's `libsvm-official` from wheels (F8).
- Homebrew ffmpeg has no libsoxr (F9), so the canonical chain uses the `swr` fallback with the §8.1 parameters. No change to the chain.
- mp3packer is not available (F11). §9.3 and T5.2 stay optional; the `-z` flag is unverified, and the identical-PCM keep-rule makes a wrong guess harmless. T10.1 stays conditional on P7.
- Approved T0.2's call: `doctor` exits 3 when a **runtime-group** Python module (soxr, mutagen, Pillow, visqol-python) fails to import, as well as when a required tool is missing. The `ml` and `predictor` extras remain optional rows.
Evidence: F8, F9, F11; T0.2 notes.
Spec sections changed: §8.1, §9.3, §17, §19; agents.md §8.

## D-010 · 2026-10-19 · OPUS (search review)
Context: the P1 hand run fell back to CBR 128 on 10 of 17 tracks. F15 (17 real tracks) asked whether G2's `hf_lsd_tol_db = 1.0` is part of the cause.
Decision: `hf_lsd_tol_db` goes from 1.0 to **2.0 dB**. G2's band, frame counting and LSD formula are unchanged, and so are the lowpass pin, G3 and agents.md §8 ("never remove them"). R5 now says that on real music ViSQOL's score differences are mostly treble differences. G2 stays as a backstop against gross HF damage.
Evidence (F15 Q4, anchor, Q1):
- **Tighter than the spread between legitimate 128k encodes.**
  - LAME's own default `-b 128` (`-q 3`) has the same bytes and band as the reference and median dq +0.001, yet its ΔG2 reaches +1.32 dB.
  - The 1.0 dB rule rejects it as "not 128 kbps quality" on 2/15 tracks; 2.0 dB accepts 15/15.
  - `-q 5` stays within +0.57 dB.
- **ViSQOL already sees what G2 flags.**
  - About 90 % of the reference's own ViSQOL deficit is above 12 kHz, and corr(dq, dq of the 12 kHz+ hybrid) = 0.95.
  - In 80 of the 83 excerpts that fail G2 at 1.0 dB, ViSQOL's 12 kHz+ score is also below the reference's. HF energy is unchanged (|Δ| ≤ 0.5 dB) in 80/83.
  - So at 1.0 dB G2 double-counts ViSQOL's dominant term instead of covering a blind spot.
- **Not a noise question.** G2's frame-phase noise is 0.11–0.14 dB.
- **2.0 dB still rejects what G2 exists to stop**: `-b 112` (median +3.1 dB, 0/17 pass), ABR 120 (+2.8) and V6 (+3.4). T4.3's acceptance case (a 14 kHz lowpassed copy) fails at 2.0 too.
- **Effect.** Alone it changes little: VBR-only mean saving goes from −1.1 % to −1.5 %, median 0. It matters together with D-011, since ABR 128's ΔG2 sits at +1.0…+2.0 dB (median +1.43). At 1.5 dB the tile-replay median is −0.1 % instead of −4.1 %.
Reopen if: a listening test (or T7.2 on the §18.4 corpus, especially the SQAM treble items) shows that picks with ΔG2 between 1 and 2 dB are audibly worse than the reference.
Spec sections changed: status line (v1.2), R5, §8.6, §16, §20 (F15 row).

## D-011 · 2026-10-19 · OPUS (search review)
Context: F15 found that LAME 4.0 `-V` at the pinned lowpass is less ViSQOL-efficient than the `-b 128 -q 4` reference on dense masters.
- At the reference's whole-file size VBR scores 0.023 lower (14/17 tracks), and each 10 % of bytes saved costs another 0.022. So the VBR search almost never ends below the reference's size: v1.1 replay median 0 %, mean −1.1 %, 3/17 tracks saving.
- Among `--vbr-old`, `-Y`, ABR 104–128 and `-b 112` (all at `-q 4`), only **ABR 128** is smaller than the reference and still at parity: −4.5 % median whole file, excerpt dq −0.013, whole-track dq −0.016, worst window −0.042.
Decision:
1. **New mode.** `EncodeParams.mode` becomes `Literal["vbr", "cbr", "abr"]`, with a new trailing field `abr_kbps: int | None = None` (set if and only if mode is "abr"). New constant `ABR_KBPS = 128` in `models.py`.
2. **Command line.** `lame_cmd` emits `--abr {abr_kbps}` for ABR, with the same `-q LAME_Q`, pinned `--lowpass` and `--resample 44.1`. The output is a standard 44.1 kHz MPEG-1 Layer III file with a `Xing` + LAME tag frame: 417 bytes, frames field = scanned − 1, bytes field = file size (checked on a real excerpt). §11 V3 now names `Xing` for VBR and ABR.
3. **Optimiser.** A new step 5 runs after the VBR search and its holdout loop.
   - The ABR candidate is evaluated once, outside `max_evals`, unless the candidates are mono from a stereo source (dual-mono): there, ABR 128 mono would be the size of the stereo reference.
   - In `max` effort it must also pass the holdout excerpts.
   - It ships when it passes and either no V passed, or its `excerpt_bytes` is smaller than the VBR pick's. Picking by excerpt bytes matched the smaller whole file in 12 of 13 F15 cases; the one miss cost 0.5 %.
   - `fallback = "reference_min_v_failed"` now means that neither VBR nor ABR passed.
4. **Fallback (§8.9).** The size fallback applies to any non-reference pick (VBR or ABR). The other candidate is not re-encoded.
5. **Predictor field.** `OptimizeResult` gains `vbr_v: float | None`: the V the VBR search returned, kept even when ABR or the reference ships, and None if no V passed. The manifest's `chosen_v` stores it, so the §14 predictor keeps learning the VBR threshold.
6. **Unchanged.** `--compat strict` (§8.10) stays CBR only. ABR 124 is not added: in the excerpt-path replay it gains 0.5 points of mean saving for +0.8 evals, and its whole-track dq is −0.029.
Cost: one more evaluation per file in every profile. On F15, mean evals go from 4.3 to 5.2. The `normal` worst case is 10 × 3 = 30 ViSQOL calls ≈ 48 s per worker for a 4-minute track, still inside §13's 60 s target.
Evidence: F15 exchange-rate, Q3 and proposal tables. Excerpt-path replay with D-010: median −4.1 %, mean −3.7 %, 13/17 tracks save (v1.1: 0 %, −1.1 %, 3/17). ABR 128 picks reach whole-track dq ≥ −0.02 on 7/8 tracks. True mono sources (CBR 128 mono reference) are untested on real music; F14's synthetic `music_mono` gave ABR 128 −4.2 % at dq −0.012. T7.2 checks this.
Spec sections changed: R1, §5 (pipeline sketch), §6 (`EncodeParams`, `ABR_KBPS`, `OptimizeResult.vbr_v`), §8.4, §8.7, §8.8, §8.9, §8.10, §11 V3, §12 (`chosen_v` comment), §13, §14, §18.2, §18.4.

## D-012 · 2026-10-19 · OPUS (search review)
Context: F15 Q2 scored every 10 s window of whole-file encodes on 15 tracks.
- The §8.3 excerpts are lenient, not strict. At the V they choose, the whole-track dq has a median of −0.014, and they allow a higher V than the whole track does on 9/15 tracks.
- The cause: high-V VBR starves quiet passages. Bring Me to Life V6.50 scores −0.343 in its −26 dBFS intro and −0.564 in its −16 dBFS outro. 化凡 V5.50 scores −0.326 in its intro.
- With K = 3, hardest, loudest and spread (one segment, i.e. the second-hardest window) all land in the loud body.
- So all three of v1.1's VBR picks are below parity over the whole track: −0.022, ≤ −0.039 and −0.075. Two of them have 12 % and 30 % of windows below −0.08.
Decision: **the first `spread` pick becomes a `quiet` pick** in `normal` and `max`; `fast` (K = 2) is unchanged.
- `quiet` = argmin of `E_L` over starts whose L seconds are all valid (`rms_db > −45`). It follows the same bounds and non-overlap rules as the other picks.
- If no start qualifies, it falls back to the `spread` rule.
- `normal` becomes hardest, loudest, quiet. `max` becomes hardest, loudest, quiet plus `spread` over K−3 = 3 segments.
- `Excerpt.reason` gains "quiet". Holdout excerpts are unchanged.
Evidence: tile replay (`sim_quiet.py`, F15 Q2) with D-010 and D-011.
- Median −4.1 % and mean −3.2 %; 12/15 tracks save.
- Shipped files reach whole-track dq ≥ −0.02 on 10/12, worst −0.027. With the v1.1 excerpts the same rule gives 9/13, worst −0.039 (化凡 ships V5.5 with 12 % of windows below −0.08).
- VBR-only savings fall to 1–2 tracks, so those "wins" were the blind spot.
- A quiet window added as a 4th excerpt gives the same picks for a third more ViSQOL time, so K stays 3.
- The quietest scored windows sat at −14 to −36 dBFS, with reference ViSQOL 3.6–4.7.
Caveat: this is a replay on fixed tiles cut from whole-file encodes (excerpt path vs cut: dq sd 0.009) on a 0.5-step V grid, not the §8.3/§8.7 code. T4.7 re-checks it on real excerpts, and T7.2 reports how often the quiet excerpt is the one that fails.
Spec sections changed: §6 (`Excerpt.reason`), §8.3, §8.8 (excerpt-picks row), §18.2, §18.4.

## D-013 · 2026-10-19 · OPUS (search review)
Context: the brief asked whether eps_mean 0.02 → 0.03/0.05 is justified, and what A4 should expect after F15.
Decision:
- `eps_mean` stays 0.02 and `eps_min` stays 0.08; `prior_v` stays 5.0 until T7.2.
- §18.5 **A4 is rewritten**.
  - The size bound stays hard.
  - The median saving vs CBR 128 is reported overall and per §18.4 group.
  - The expectation is about 4 % median on dense, lossy-sourced commercial masters, and more on sparse material.
  - The [OPUS] review triggers when the overall median falls below 3 %, or when a sparse group (solo piano, SQAM) saves less than the dense group.
Evidence (F15 Q1 and Q2):
- **Relaxing eps only lowers the bar.**
  - With G2 at 1.0 dB, eps_mean 0.03 still gives a median of 0 %.
  - Only 0.05 with G2 off reaches −7.3 %, and only by accepting VBR whose ViSQOL matches ABR 116 or `-b 112` (median dq −0.042 / −0.041).
  - Against whole-track truth, 0.05 ships a file at dq −0.100, with windows below −0.08 on 3–4 tracks.
  - 0.03 with D-010–D-012 adds 0.3 points of median for no clear quality cost, but parity means 0.02.
- **The gap is not noise.** ViSQOL re-runs are exact; frame-phase sd is 0.004–0.005 per excerpt and 0.0025 for the 3-excerpt mean. The equal-size gap is 0.023 with a consistent sign.
- **Shipped files already sit near the bound.** With 0.02 they land at a median whole-track dq of −0.016, so there is no hidden margin to spend.
- **A4's 10 % target is out of reach for dense masters.** At parity they allow about 4 %: excerpt path −4.1 % median, tile replay −4.1 %. The hand run's solo-piano track (−33.6 %) shows where VBR pays.
Spec sections changed: §18.5 A4.

## D-014 · 2026-11-22 · OPUS (user-approved) · PROVISIONAL numbers, FINAL architecture
Context: the user asked to add image compression as a pipeline separate from audio, to move the old v0.2 picker/size-filter/standalone plan to v0.3, and to let the user choose audio, images or both (auto-detect), with images processed before audio. They then supplied a local JPEG corpus (`/Users/ycechung/Pictures/MID img/compress img`, ~50 files, 2–7 MB, 12–16 MP) and specified a 1 MB target with no quality loss. A quick measurement (F16) showed a hard 1 MB cap at original dimensions needs q ≈ 29–66 and SSIM ≈ 0.915–0.965, so the initially proposed 0.98 floor could not hold without downscaling. In a yes/no review the user decided every point below.
Decision:
1. **Packaging/versions.** Old v0.2 plan (picker, size filter, standalone app) becomes **v0.3** (todo P12, version 0.3.0); new v0.2 is images + media modes (todo P11, version 0.2.0). `spec.md` is v1.3.
2. **Objective.** For **every** image, write the highest perceptual quality file as close to **1,000,000 bytes** (decimal MB, hard cap) as possible, never above it. **No blanket passthrough for already-small images** (the user explicitly rejected it); passthrough is only the safety fallback when the cap and the quality floor cannot both be met above the minimum side.
3. **Formats/options.** JPEG for photos without alpha; PNG/WebP with alpha or palette keep their format via lossless Pillow `optimize=True`. Add `--image-format jpeg|png|webp`, `--image-width`, `--image-height`, `--image-min-side`; expose the same run options as audio (`--effort`, `-j`, `-o`, `-r`, `--dry-run`, `--force`, `--overwrite`, `--report`) and an `ImageParams` dataclass analogous to `EncodeParams`.
4. **Quality.** Hard SSIM floor ≈ 0.98 against the (possibly downscaled) reference, plus PSNR floor. Pillow + numpy only: no external image tool, no subprocess, no new runtime dependency. Preserve alpha and ICC; drop EXIF/XMP/IPTC/thumbnails.
5. **Downscaling.** Oversized images are shrunk in aspect-ratio-preserving LANCZOS steps until the highest-quality encode fits 1 MB; floor of 1024 px longest side (provisional), shortfall reported. This **supersedes** the user's earlier "never resize" answer and resolves the F16 conflict.
6. **Modes/order.** `--media audio|images|auto` (CLI default `audio` for compatibility; interactive wrapper asks). `auto` discovers both and runs **all images before any audio** (stages B1 → B2), with image rows first in the report.
7. **Thresholds.** All image quality numbers are PROVISIONAL until T11.1 measures them (F17–F19) and T11.2 [OPUS] fixes them in D-015. T11.3–T11.6 must not hard-code them.
Evidence: user chat 2026-11-22 (seven yes/no decisions plus follow-ups); F16 quick spike (`docs/facts.md`); `spec.md` §22.
Spec sections changed: status line, §1, §1.1, §1.2, §2, §4.1–4.3, §5.1–5.2, §6, §7.1, §13, §15–17, §18.2, §20, §21, new §22; `agents.md` §1, §3, §7; `todo.md` P11/P12; README.

## D-015 · 2026-11-22 · OPUS (user-approved via yes/no review) · FINAL
Context: §16 and §22 marked the image thresholds PROVISIONAL. T11.1 (`scripts/spike_image.py`, F16–F19) measured six real photos from `/Users/ycechung/Pictures/MID img/compress img` with canonical 8-bit SSIM constants and found: the 0.98 floor is reachable on all six with downscaling (scales 0.3–1.0, longest sides 1,474–4,912 px); Gaussian-window SSIM reads 0.01–0.05 lower than tile SSIM on the same encode; minimum tile SSIM falls to 0.50–0.97 while p10 stays at 0.88–1.00; chosen PSNR goes as low as 35.7 dB; and JPEG `optimize=True` fails on high-entropy synthetic images but works on all real photos.
Decision:
1. **Metric:** uniform non-overlapping **8×8/16×16 tile SSIM** on RGB float32 in [0,255] with `C1=(0.01·255)²=6.5025`, `C2=(0.03·255)²=58.5225`, compared against the decoded q95/sub0/`optimize=False` reference at the *same output dimensions*. The Gaussian-window variant stays a spike cross-check only, not a production guard.
2. **Guards:** mean tile SSIM ≥ **0.98**, **p10 tile SSIM ≥ 0.95** (new setting `image_ssim_p10_floor`), PSNR ≥ **35 dB** (was provisionally 40). The minimum-tile statistic is explicitly **not** a guard. These pass all six measured picks (mean 0.983–1.000, p10 0.961–1.000, PSNR 35.7–48.4 dB).
3. **`optimize=True` fallback:** catch `OSError: broken data stream` (and the equivalent for other formats), retry once with `optimize=False`, and record `optimize_fallback=True` in the evaluation/report. Real photos keep `optimize=True`.
4. **Downscale:** keep the 1024 px longest-side floor and the scale sequence `(1.0, 0.9, …, 0.15)` unchanged; the floor was never hit on the corpus and scales 0.3–0.4 are accepted for the densest photos.
5. **Search grid:** `normal` tries quality 95→45 step 10 (one `optimize` pass, subsampling 4:4:4 before 4:2:0); `fast` step 20 and scales (1.0, 0.8); `max` step 5 plus the 16 px tile size. `image_quality_min = 45`, `image_quality_step = 10`.
Evidence: F16–F19 in `docs/facts.md`; full tables in `docs/spikes/image_report.md`; user yes/no decisions 2026-11-22.
Spec sections changed: status line, §6 (`REFERENCE_IMAGE_PARAMS`), §16 (final values, new `image_ssim_p10_floor`, settings_hash), §20 (F16–F19), §22.1, §22.4, §22.8; `todo.md` T11.2; `agents.md` §8.

## D-016 · 2026-11-22 · OPUS (T11.3 smoke test) · FINAL
Context: F20. Real camera JPEGs in the local corpus are multi-picture objects (Pillow `format="MPO"`, `n_frames=2`). Spec §22.2's blanket "animated images (`n_frames > 1`) are `SKIPPED_ANIMATED_IMAGE`" skipped every one of them on the first end-to-end run, so the tool did nothing on the user's actual photos.
Decision: normalise MPO to a still JPEG (encode the first frame) and apply the animated skip only to GIF and TIFF with `n_frames > 1`. This is a factual clarification of "animated", not a threshold change; the quality/1 MB rules are untouched.
Evidence: `probe_image` on DSC08364.JPG → `MPO, RGB, n_frames=2`; after the fix a full run produced a valid 980,114-byte JPEG from a 6,356,992-byte source.
Spec sections changed: §22.2; `docs/facts.md` F20.

## D-017 · 2026-11-22 · OPUS (user decision) · FINAL
Context: at release time the user chose "Bump to 0.3.0 and push" when asked what "version 0.3" meant. The written plan (D-014) called image compression v0.2 and the picker/size-filter/standalone phase v0.3.
Decision: ship this image-compression build as **0.3.0**. `pyproject.toml`, `audioconvert.__version__`, the JSON report's `tool_version` and the image manifest's `tool_version` are set to `0.3.0`. README and the spec status line note that earlier plan documents used different labels; todo P12 (picker/size filter/standalone apps) remains unbuilt and is now simply "planned". Historical entries D-014–D-016 are not rewritten.
Evidence: user choice 2026-11-22; F21 full-corpus gate (image half).
Spec sections changed: status line; README status/roadmap; `todo.md` T11.7; version strings in `pyproject.toml`, `__init__.py`, `report.py`, `manifest.py`.
