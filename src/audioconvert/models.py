"""Shared data types (spec §6, v1.2). Frozen, slotted dataclasses only (AGENTS §5).

Names, fields and order follow spec §6 exactly. `ToolCheck` is the one extra: a `doctor` row
that is not part of the processing pipeline.
"""

from dataclasses import dataclass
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
    # v0.2 image pipeline (spec §22)
    IMAGE_COMPRESSED = "image_compressed"  # highest quality within the 1 MB budget
    IMAGE_OPTIMIZED = "image_optimized"  # lossless Pillow re-write kept
    IMAGE_PASSTHROUGH = "image_passthrough"  # source kept: cap and quality floor incompatible
    SKIPPED_NOT_IMAGE = "skipped_not_image"
    SKIPPED_ANIMATED_IMAGE = "skipped_animated_image"
    # PDF pipeline
    PDF_COMPRESSED = "pdf_compressed"
    PDF_PASSTHROUGH = "pdf_passthrough"
    SKIPPED_NOT_PDF = "skipped_not_pdf"
    SKIPPED_ENCRYPTED_PDF = "skipped_encrypted_pdf"
    # Video pipeline (convertpsp)
    VIDEO_COMPRESSED = "video_compressed"
    SKIPPED_NOT_VIDEO = "skipped_not_video"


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
    vbr_v: float | None  # V from the VBR search (§8.7 steps 2–4); None if none passed (D-011)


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


class MediaKind(StrEnum):
    AUDIO = "audio"
    IMAGE = "image"
    PDF = "pdf"
    VIDEO = "video"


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
    format: Literal["jpeg", "png", "webp"]
    width: int | None  # output width in px; None = source width before auto-downscale
    height: int | None  # output height in px; None = source height
    quality: int  # Pillow quality for jpeg/webp; ignored for png
    subsampling: Literal[0, 1, 2]  # Pillow: 0=4:4:4, 1=4:2:2, 2=4:2:0
    optimize: bool
    keep_alpha: bool
    scale: float = 1.0  # auto-downscale factor; 1.0 = none


REFERENCE_IMAGE_PARAMS = ImageParams(
    format="jpeg",
    width=None,
    height=None,
    quality=95,
    subsampling=0,
    optimize=False,
    keep_alpha=False,
)  # D-015 (spec §22.1)


@dataclass(frozen=True, slots=True)
class ImageCandidateEval:
    params: ImageParams
    bytes: int  # encoded file size
    ssim: float  # mean 8x8 tile SSIM vs the reference at the same dimensions
    ssim_p10: float  # 10th-percentile tile SSIM (D-015)
    ssim_min: float  # reported, not a guard
    psnr_db: float
    passed: bool
    fail_reasons: tuple[str, ...]
    optimize_fallback: bool = False


@dataclass(frozen=True, slots=True)
class ImageOptimizeResult:
    chosen: ImageParams | None  # None = passthrough
    reference: ImageCandidateEval
    evaluations: tuple[ImageCandidateEval, ...]
    fallback: Literal[
        "none",
        "passthrough_not_smaller",
        "quality_floor",
        "budget_unmet",
        "min_side",
        "validation_retry",
    ]
    target_bytes: int  # 1_000_000 by default (D-014)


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


@dataclass(frozen=True, slots=True)
class PdfFileResult:
    source: SourceFile
    status: Status
    pages: int | None
    strategy: str | None
    out_path: Path | None
    out_bytes: int | None
    error: str | None
    elapsed_s: float


@dataclass(frozen=True, slots=True)
class VideoFileResult:
    source: SourceFile
    status: Status
    resolution: str
    parts: int
    out_path: Path | None
    out_bytes: int | None
    error: str | None
    elapsed_s: float


@dataclass(frozen=True, slots=True)
class ToolCheck:
    """One row of `audioconvert doctor`: an external tool, a Python dependency or a capability."""

    name: str
    required: bool
    found: bool
    version: str | None
    notes: str
    warn: bool = False
