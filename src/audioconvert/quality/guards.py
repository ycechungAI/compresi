"""G2 high-frequency and G3 stereo-image guards (spec §8.6)."""

import numpy as np

N_FFT, HOP = 2048, 1024


def _power(x: np.ndarray) -> np.ndarray:
    mono = np.asarray(x, dtype=np.float64)
    if mono.ndim == 2:
        mono = mono.mean(axis=1)
    if len(mono) < N_FFT:
        return np.zeros((0, N_FFT // 2 + 1))
    frames = np.lib.stride_tricks.sliding_window_view(mono, N_FFT)[::HOP]
    return np.abs(np.fft.rfft(frames * np.hanning(N_FFT), axis=1)) ** 2


def hf_lsd_db(src: np.ndarray, deg: np.ndarray, lowpass_hz: int) -> float | None:
    """LSD over [12 kHz, lowpass-200] when there is enough signal there (G2)."""
    hi = lowpass_hz - 200
    if hi <= 12_000:
        return None
    freqs = np.fft.rfftfreq(N_FFT, 1 / 44_100)
    band = (freqs >= 12_000) & (freqs <= hi)
    a, b = _power(src), _power(deg)
    if len(a) == 0 or len(b) == 0:
        return None
    ea = 10 * np.log10(a[:, band].mean(axis=1) + 1e-12)
    counted = ea > -70
    if counted.sum() < 0.1 * len(ea):
        return None
    eb = 10 * np.log10(b[:, band].mean(axis=1) + 1e-12)
    vals = np.sqrt(np.mean((eb[counted] - ea[counted]) ** 2))
    return float(vals)


def stereo_dev_db(src: np.ndarray, deg: np.ndarray) -> float | None:
    """Absolute deviation of the side/mid ratio (G3); None for mono or no stereo content."""
    if np.asarray(src).ndim != 2 or np.asarray(deg).ndim != 2:
        return None

    def ratio(x: np.ndarray) -> float:
        m = x.mean(axis=1).astype(np.float64)
        s = ((x[:, 0] - x[:, 1]) / 2).astype(np.float64)
        return float(10 * np.log10((np.sum(s**2) + 1e-20) / (np.sum(m**2) + 1e-20)))

    ref = ratio(src)
    if ref < -40:
        return None
    return abs(ratio(deg) - ref)
