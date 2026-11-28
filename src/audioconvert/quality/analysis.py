"""Streaming analysis pass and dual-mono detection (spec §8.2)."""

from pathlib import Path

import numpy as np

from audioconvert import audio_io
from audioconvert.models import AnalysisResult, ProbeInfo

N_FFT, HOP = 2048, 1024


def _stft(x: np.ndarray) -> np.ndarray:
    if len(x) < N_FFT:
        x = np.pad(x, (0, N_FFT - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, N_FFT)[::HOP]
    return np.abs(np.fft.rfft(frames * np.hanning(N_FFT), axis=1))


def analyze(path: Path, probe: ProbeInfo) -> AnalysisResult:
    channels = 2 if probe.channels > 1 else 1
    rms_db: list[float] = []
    flux: list[float] = []
    hf_ratio: list[float] = []
    side_db: list[float] = []
    n_samples = 0
    sum_s2 = 0.0
    sum_m2 = 0.0
    peak = 0.0
    prev: np.ndarray | None = None
    timeout = audio_io.full_timeout_s(probe.duration_s)
    freqs = np.fft.rfftfreq(N_FFT, 1 / 44100)
    band = (freqs >= 10_000) & (freqs < 16_000)
    for block in audio_io.stream_pcm(path, channels_out=channels, timeout_s=timeout):
        n_samples += len(block)
        m = block.mean(axis=1) if block.shape[1] == 2 else block[:, 0]
        s = (block[:, 0] - block[:, 1]) / 2 if block.shape[1] == 2 else None
        spectrum = _stft(m.astype(np.float64))
        rms_db.append(20 * np.log10(float(np.sqrt(np.mean(m**2))) + 1e-12))
        denom = spectrum.sum() + 1e-9
        if prev is not None:
            diffs = spectrum[1:] - prev if len(spectrum) > 1 else spectrum - prev
            flux.append(float(np.mean(np.maximum(0, diffs).sum(axis=1) / denom)))
        else:
            flux.append(0.0)
        prev = spectrum[-1]
        hf_ratio.append(float(spectrum[:, band].sum() / (spectrum.sum() + 1e-12)))
        if s is not None:
            side = float(np.sum(s.astype(np.float64) ** 2))
            mid = float(np.sum(m.astype(np.float64) ** 2))
            sum_s2 += side
            sum_m2 += mid
            side_db.append(10 * np.log10((side + 1e-20) / (mid + 1e-20)))
        peak = max(peak, float(np.max(np.abs(block))))
    side_ratio = 10 * np.log10((sum_s2 + 1e-20) / (sum_m2 + 1e-20)) if sum_m2 else None
    dual = (
        channels == 2
        and probe.channels == 2
        and side_ratio is not None
        and side_ratio < -50.0
        and max((v for v, r in zip(side_db, rms_db, strict=False) if r > -45), default=-1e9) < -40.0
    )
    total_rms = float(np.sqrt(np.mean(np.asarray(rms_db) ** 2))) if rms_db else 1e-12
    return AnalysisResult(
        duration_s=probe.duration_s,
        n_samples=n_samples,
        channels=channels,
        rms_db=tuple(rms_db),
        flux=tuple(flux),
        hf_ratio=tuple(hf_ratio),
        side_db=tuple(side_db) if side_db else None,
        side_ratio_db=side_ratio,
        is_dual_mono=dual,
        peak_dbfs=20 * np.log10(peak + 1e-12),
        crest_db=20 * np.log10(peak + 1e-12) - 20 * np.log10(total_rms + 1e-12),
    )
