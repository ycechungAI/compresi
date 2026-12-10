"""Settings, defaults and effort profiles (spec §8.8, §16).

Defaults here are spec values. Only [OPUS] changes them, and only with data (AGENTS §2.1 rule 6).
"""

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Literal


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
    ced_revision: str = "41da6301d76a2b289d97aca2d91daf8f0b882dc9"  # ONNX model.onnx (10.9 MB)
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
    # v0.2 image pipeline (spec §16, D-014/D-015)
    media: Literal["audio", "images", "pdf", "video", "auto"] = "audio"
    image_target_bytes: int = 1_000_000
    image_format: Literal["jpeg", "png", "webp"] = "jpeg"
    image_width: int | None = None
    image_height: int | None = None
    image_min_side: int = 1024
    image_quality_min: int = 45
    image_quality_step: int = 10
    image_ssim_floor: float = 0.98
    image_ssim_p10_floor: float = 0.95
    image_psnr_min_db: float = 35.0
    # PDF pipeline
    pdf_quality: float | None = None
    pdf_max_dpi: int | None = None
    pdf_max_px: int | None = None
    # Video pipeline (convertpsp)
    video_resolution: Literal["psp", "480pw", "480p", "480pd", "720p", "720pw"] = "psp"
    video_scale_mode: Literal["pad", "crop", "stretch"] = "pad"
    video_profile: Literal["auto", "main", "baseline"] = "auto"
    video_crf: int | None = None
    video_preset: str | None = None
    video_audio_bitrate: str = "128k"
    video_max_part_minutes: float | None = None
    video_burn_subtitles: bool = True
    video_threads: int | None = None
    # run
    jobs: int = max(1, (os.cpu_count() or 2) - 1)
    force: bool = False
    overwrite: bool = False
    dry_run: bool = False


@dataclass(frozen=True, slots=True)
class EffortProfile:
    """One column of the spec §8.8 table. There is no per-profile `-q` (D-002): see `LAME_Q`.

    The table's "excerpt picks" row follows from `n_excerpts` (§8.3), and the ABR 128 candidate
    (§8.7 step 5, D-011) is one extra evaluation outside `max_evals` in every profile, so neither
    needs a field here.
    """

    n_excerpts: int
    excerpt_s: float
    step: float  # V step of the bracket and walk (§8.7)
    downward_only: bool  # fast: never steps V up from the starting point
    tol: float | None  # bisect stops when hi_fail - lo_pass <= tol; None (n/a) = never bisects
    max_evals: int  # candidate evaluations, excluding the reference
    per_channel_visqol: bool
    holdout: bool  # max: two extra excerpts re-check the winner (§8.3)
    predictor_margin_v: float  # added to a trained predictor's V; 0.0 = use it as prior_v


EFFORT_PROFILES: dict[str, EffortProfile] = {
    "fast": EffortProfile(
        n_excerpts=2,
        excerpt_s=8.0,
        step=0.75,
        downward_only=True,
        tol=None,
        max_evals=3,
        per_channel_visqol=False,
        holdout=False,
        predictor_margin_v=-0.5,
    ),
    "normal": EffortProfile(
        n_excerpts=3,
        excerpt_s=10.0,
        step=1.0,
        downward_only=False,
        tol=0.25,
        max_evals=8,
        per_channel_visqol=False,
        holdout=False,
        predictor_margin_v=0.0,
    ),
    "max": EffortProfile(
        n_excerpts=6,
        excerpt_s=12.0,
        step=1.0,
        downward_only=False,
        tol=0.10,
        max_evals=14,
        per_channel_visqol=True,
        holdout=True,
        predictor_margin_v=0.0,
    ),
}

# spec §16: the output-affecting fields, then the gate fields. "The gate thresholds" is read as
# every field that decides a verdict, because classifications are reused under the same hash
# (§12): a changed backend, revision or UNCERTAIN policy must not keep a stale SKIPPED row.
_OUTPUT_FIELDS = (
    "effort",
    "eps_mean",
    "eps_min",
    "hf_lsd_tol_db",
    "stereo_tol_db",
    "lowpass_hz",
    "compat",
    "art",
    "art_max_px",
    "art_max_bytes",
    "tags",
    "mp3_reencode_above_kbps",
    "dual_mono_side_db",
    # v0.2 image fields (§16, D-015): a changed image setting invalidates image manifest rows.
    "media",
    "image_target_bytes",
    "image_format",
    "image_width",
    "image_height",
    "image_min_side",
    "image_quality_min",
    "image_quality_step",
    "image_ssim_floor",
    "image_ssim_p10_floor",
    "image_psnr_min_db",
    # PDF fields
    "pdf_quality",
    "pdf_max_dpi",
    "pdf_max_px",
    # Video fields
    "video_resolution",
    "video_scale_mode",
    "video_profile",
    "video_crf",
    "video_preset",
    "video_audio_bitrate",
    "video_max_part_minutes",
    "video_burn_subtitles",
)
_GATE_FIELDS = (
    "include_video",
    "classifier",
    "ced_model",
    "ced_revision",
    "min_duration_s",
    "tau_music",
    "tau_music_low",
    "tau_speech",
    "music_ratio_hi",
    "music_ratio_lo",
    "speech_ratio_max",
    "uncertain_policy",
    "force_music",
)
HASHED_FIELDS: tuple[str, ...] = _OUTPUT_FIELDS + _GATE_FIELDS


def _canonical_json(settings: Settings) -> str:
    """Sorted, whitespace-free JSON of the hashed fields: identical in every process (AGENTS §5)."""
    payload = {name: getattr(settings, name) for name in HASHED_FIELDS}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def settings_hash(settings: Settings) -> str:
    """sha256 hex digest of the output-affecting settings (spec §12, §16)."""
    return hashlib.sha256(_canonical_json(settings).encode("ascii")).hexdigest()
