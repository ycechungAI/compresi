"""Per-file perceptual optimiser (spec §8.7, §8.8; D-011)."""

from collections.abc import Callable
from pathlib import Path

import numpy as np

from audioconvert import audio_io
from audioconvert.config import Settings
from audioconvert.encode.evaluate import evaluate as default_evaluate
from audioconvert.encode.lame import encode_pcm, parse_lowpass_hz
from audioconvert.errors import ToolError
from audioconvert.models import (
    ABR_KBPS,
    LAME_Q,
    REFERENCE_PARAMS,
    AnalysisResult,
    CandidateEval,
    EncodeParams,
    OptimizeResult,
    ProbeInfo,
)

Evaluate = Callable[..., CandidateEval]
V_MIN, V_MAX = 0.0, 9.0


def _cand(v: float, channel_mode: str, lowpass: int) -> EncodeParams:
    return EncodeParams("vbr", round(v, 2), None, channel_mode, lowpass, LAME_Q)  # type: ignore[arg-type]


def optimize(
    src: Path,
    probe: ProbeInfo,
    analysis: AnalysisResult,
    settings: Settings,
    profile: object,
    *,
    evaluate: Evaluate = default_evaluate,
) -> OptimizeResult:
    """Search fractional -V, then try ABR 128 (spec §8.7)."""
    from audioconvert.quality.excerpts import select_excerpts

    channel_mode = "m" if analysis.channels == 1 or analysis.is_dual_mono else "j"
    channels = 1 if channel_mode == "m" else 2
    excerpts = select_excerpts(analysis, profile)  # type: ignore[arg-type]
    pcm: list[tuple[np.ndarray, int, int]] = []
    for ex in excerpts:
        start = max(0.0, ex.core_start_s - ex.roll_s)
        dur = ex.core_dur_s + 2 * ex.roll_s
        data = audio_io.decode_pcm(src, start_s=start, dur_s=dur, channels_out=channels)
        pcm.append((data, round(ex.roll_s * 44_100), round(ex.core_dur_s * 44_100)))

    target_kbps = ABR_KBPS // 2 if settings.effort == "max" else ABR_KBPS
    ref_params = EncodeParams(
        "cbr", None, target_kbps, "m" if analysis.channels == 1 else "j", None, LAME_Q
    )
    _, stderr = encode_pcm(audio_io.to_s16le_bytes(pcm[0][0]), ref_params, channels)
    lowpass = settings.lowpass_hz or parse_lowpass_hz(stderr)
    if lowpass is None:
        raise ToolError(("lame",), None, "lowpass line missing from LAME stderr")
    ref = evaluate(ref_params, pcm, None, settings, lowpass, channels)
    evaluations = [ref]

    def run(params: EncodeParams) -> CandidateEval:
        ev = evaluate(params, pcm, ref, settings, lowpass, channels)
        evaluations.append(ev)
        return ev

    step = profile.step  # type: ignore[attr-defined]
    lo_pass, hi_fail = None, None
    v = min(V_MAX, max(V_MIN, settings.prior_v))
    e = run(_cand(v, channel_mode, lowpass))
    if e.passed:
        lo_pass = v
        cur = v + step
        while cur <= V_MAX and len(evaluations) <= profile.max_evals:  # type: ignore[attr-defined]
            if run(_cand(cur, channel_mode, lowpass)).passed:
                lo_pass = cur
                cur += step
            else:
                hi_fail = cur
                break
    else:
        hi_fail = v
        cur = v - step
        while cur >= V_MIN and len(evaluations) <= profile.max_evals:  # type: ignore[attr-defined]
            if run(_cand(cur, channel_mode, lowpass)).passed:
                lo_pass = cur
                break
            hi_fail = cur
            cur -= step
        if lo_pass is None and run(_cand(V_MIN, channel_mode, lowpass)).passed:
            lo_pass = V_MIN
    tolerance = getattr(profile, "tol", None)
    if lo_pass is not None and hi_fail is not None and tolerance is not None:
        while hi_fail - lo_pass > tolerance and len(evaluations) <= profile.max_evals:  # type: ignore[attr-defined]
            mid = round((lo_pass + hi_fail) / 2, 2)
            if run(_cand(mid, channel_mode, lowpass)).passed:
                lo_pass = mid
            else:
                hi_fail = mid
    vbr_v = lo_pass

    chosen: EncodeParams | None = _cand(vbr_v, channel_mode, lowpass) if vbr_v is not None else None
    fallback = "none"
    if channel_mode == ref_params.channel_mode:
        abr = EncodeParams("abr", None, None, channel_mode, lowpass, LAME_Q, abr_kbps=target_kbps)
        a = run(abr)
        if a.passed and (
            chosen is None
            or a.excerpt_bytes
            < next((ev.excerpt_bytes for ev in evaluations if ev.params == chosen), a.excerpt_bytes)
        ):
            chosen = abr
    if chosen is None:
        chosen = ref_params if settings.effort == "max" else REFERENCE_PARAMS
        fallback = "reference_min_v_failed"
    return OptimizeResult(
        chosen,
        ref,
        tuple(evaluations),
        lowpass,
        fallback,  # type: ignore[arg-type]
        None,
        vbr_v,
    )
