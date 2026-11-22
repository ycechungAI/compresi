"""Pre-gate and music decision rule (spec §7.3, §7.6)."""

from pathlib import Path

from audioconvert.classify.labels import MUSIC_ANCHORS, SPEECH_ANCHORS, SPOKEN_GENRES
from audioconvert.config import Settings
from audioconvert.models import Classification, Decision, ProbeInfo, Status, WindowScore

TAU_MUSIC = 0.50
TAU_MUSIC_LOW = 0.30
TAU_SPEECH = 0.50
MUSIC_RATIO_HI = 0.60
MUSIC_RATIO_LO = 0.30
SPEECH_RATIO_MAX = 0.30
HEURISTIC_HI = 0.80


def has_spoken_prior(probe: ProbeInfo, src: Path, settings: Settings) -> bool:
    """Spec §7.3: extension, genre tag or iTunes podcast flag."""
    if src.suffix.lower() == ".m4b":
        return True
    genre = probe.tags.get("genre", "").strip().lower()
    if genre in SPOKEN_GENRES:
        return True
    return any(
        probe.tags.get(key, "").strip().lower() not in ("", "0", "false", "no")
        for key in ("podcast", "itunes_podcast")
    )


def pre_gate(probe: ProbeInfo, src: Path, settings: Settings) -> Status | Classification | None:
    """Rules before the classifier; None means 'run the model'."""
    if probe.has_video and not settings.include_video:
        return Status.SKIPPED_VIDEO
    if settings.force_music:
        return Classification(Decision.MUSIC, 1.0, 0.0, (), ("forced",), "forced", {})
    if probe.duration_s < settings.min_duration_s:
        return Classification(Decision.NOT_MUSIC, 0.0, 1.0, (), ("too_short",), "gate", {})
    return None


def decide(
    probe: ProbeInfo,
    windows: tuple[WindowScore, ...],
    settings: Settings,
    spoken_prior: bool,
    backend: str,
    *,
    label_means: dict[str, float] | None = None,
) -> Classification:
    """Turn window probabilities into MUSIC / NOT_MUSIC / UNCERTAIN (spec §7.6)."""
    assert MUSIC_ANCHORS and SPEECH_ANCHORS
    nonsilent = [w for w in windows if not w.silent]
    if not nonsilent:
        return Classification(
            Decision.NOT_MUSIC, 0.0, 0.0, windows, ("silent",), backend, label_means or {}
        )
    music_ratio = sum(w.music >= settings.tau_music for w in nonsilent) / len(nonsilent)
    speech_ratio = sum(
        w.speech >= settings.tau_speech and w.music < settings.tau_music_low for w in nonsilent
    ) / len(nonsilent)
    hi = settings.music_ratio_hi
    if backend == "heuristic":
        hi = HEURISTIC_HI
    if spoken_prior:
        hi = max(hi, 0.90)
    reasons: list[str] = []
    if spoken_prior:
        reasons.append("spoken_prior")
    if music_ratio >= hi and speech_ratio <= settings.speech_ratio_max:
        decision = Decision.MUSIC
    elif music_ratio <= settings.music_ratio_lo:
        decision = Decision.NOT_MUSIC
        reasons.append("low_music_ratio")
    else:
        decision = Decision.UNCERTAIN
        reasons.append("ambiguous")
    return Classification(
        decision, music_ratio, speech_ratio, windows, tuple(reasons), backend, label_means or {}
    )
