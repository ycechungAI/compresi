"""Candidate evaluation against the reference (spec §8.5)."""

import numpy as np

from audioconvert import audio_io
from audioconvert.config import Settings
from audioconvert.encode.lame import encode_pcm
from audioconvert.models import CandidateEval, EncodeParams
from audioconvert.quality.align import align
from audioconvert.quality.guards import hf_lsd_db, stereo_dev_db
from audioconvert.quality.visqol import visqol_audio


def evaluate(
    params: EncodeParams,
    excerpts: list[tuple[np.ndarray, int, int]],  # (pcm with roll, roll samples, core samples)
    ref: CandidateEval | None,
    settings: Settings,
    lowpass_hz: int,
    channels: int,
) -> CandidateEval:
    qs: list[float] = []
    dqs: list[float] = []
    hf: list[float | None] = []
    stereo: list[float | None] = []
    total_bytes = 0
    for i, (pcm, roll, core) in enumerate(excerpts):
        mp3, _ = encode_pcm(audio_io.to_s16le_bytes(pcm), params, channels)
        total_bytes += len(mp3)
        deg = align(audio_io.decode_mp3_bytes(mp3, channels_out=channels), pcm)
        src_core = pcm[roll : roll + core]
        deg_core = deg[roll : roll + core]
        if params.channel_mode == "m" and src_core.ndim == 2:
            src_core = src_core.mean(axis=1)
        q = visqol_audio(src_core, deg_core)
        if settings.effort == "max" and src_core.ndim == 2:
            q = min(
                q,
                visqol_audio(src_core[:, 0], deg_core[:, 0]),
                visqol_audio(src_core[:, 1], deg_core[:, 1]),
            )
        qs.append(q)
        dqs.append(q - ref.q[i] if ref else 0.0)
        hf.append(hf_lsd_db(src_core, deg_core, lowpass_hz))
        stereo.append(stereo_dev_db(src_core, deg_core))
    passed = True
    reasons: list[str] = []
    if ref is not None:
        if float(np.mean(dqs)) < -settings.eps_mean:
            passed = False
            reasons.append("dq_mean")
        if min(dqs) < -settings.eps_min:
            passed = False
            reasons.append("dq_min")
        for i, value in enumerate(hf):
            if (
                value is not None
                and ref.hf_lsd_db[i] is not None
                and (value > (ref.hf_lsd_db[i] or 0.0) + settings.hf_lsd_tol_db)
            ):
                passed = False
                reasons.append(f"hf_guard[{i}]")
        for i, value in enumerate(stereo):
            if (
                value is not None
                and ref.stereo_dev_db[i] is not None
                and (value > (ref.stereo_dev_db[i] or 0.0) + settings.stereo_tol_db)
            ):
                passed = False
                reasons.append(f"stereo_guard[{i}]")
    return CandidateEval(
        params, total_bytes, tuple(qs), tuple(dqs), tuple(hf), tuple(stereo), passed, tuple(reasons)
    )
