"""Torch-free fallback classifier (spec §7.5). Initial weights from §7.5."""

from collections.abc import Sequence

import numpy as np
from scipy import signal as sps

from audioconvert.classify.labels import HEURISTIC_WEIGHTS


def _features(pcm: np.ndarray) -> tuple[float, float, float, float]:
    sr = 16_000
    n_fft, hop = 400, 160  # 25 ms frames, 10 ms hop
    if len(pcm) <= n_fft:
        return (0.0, 0.0, 0.0, 0.0)
    frames = np.lib.stride_tricks.sliding_window_view(pcm, n_fft)[::hop]
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    mean = float(rms.mean()) + 1e-12
    low_energy_ratio = float(np.mean(rms < 0.5 * mean))
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(n_fft), axis=1))
    freqs = np.fft.rfftfreq(n_fft, 1 / sr)
    band = (freqs >= 100) & (freqs <= 4000)
    tonality = float(
        np.mean(np.max(spectrum[:, band], axis=1) / (np.mean(spectrum[:, band], axis=1) + 1e-9))
    )
    env = rms - rms.mean()
    rate = sr / hop
    f, p = sps.welch(env, fs=rate, nperseg=min(256, len(env)))

    def band_energy(lo: float, hi: float) -> float:
        sel = (f >= lo) & (f <= hi)
        return float(np.sum(p[sel]))

    mod4 = band_energy(2.0, 8.0) / (band_energy(0.5, 20.0) + 1e-12)
    flux = np.maximum(0.0, np.diff(spectrum, axis=0)).sum(axis=1)
    flux = flux / (spectrum[:-1].sum(axis=1) + 1e-9)
    flux_var = float(np.var(flux))
    return tonality, low_energy_ratio, mod4, flux_var


def _sigmoid(x: float) -> float:
    clamped = max(-500.0, min(500.0, x))
    return 1.0 / (1.0 + float(np.exp(-clamped)))


class HeuristicClassifier:
    name = "heuristic"

    def score(self, windows: Sequence[np.ndarray]) -> list[dict[str, float]]:
        out: list[dict[str, float]] = []
        for pcm in windows:
            tonality, low_energy, mod4, flux_var = _features(pcm)
            w = HEURISTIC_WEIGHTS
            z = w[0] * tonality + w[1] * low_energy + w[2] * mod4 + w[3] * flux_var + w[4]
            music = _sigmoid(z)
            out.append({"Music": music, "Speech": 1.0 - music})
        return out
