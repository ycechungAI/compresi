"""Cross-correlation alignment of decoded excerpt MP3s (spec §8.4, D-004)."""

import numpy as np

from audioconvert.errors import AlignmentError

MAX_LAG = 2400


def align(deg: np.ndarray, ref: np.ndarray, max_lag: int = MAX_LAG) -> np.ndarray:
    """Shift `deg` onto `ref` and pad/trim to its length (expected LAME lag 1105, F5)."""
    n = min(len(deg), len(ref), 220_500)  # first 5 s
    a = deg[:n].astype(np.float64)
    b = ref[:n].astype(np.float64)
    if a.ndim == 2:
        a, b = a.mean(axis=1), b.mean(axis=1)
    corr = np.fft.irfft(np.fft.rfft(a, 2 * n) * np.conj(np.fft.rfft(b, 2 * n)), 2 * n)
    lags = np.concatenate([np.arange(n, 2 * n), np.arange(-n, 0)])
    order = np.argsort(lags)
    lags, corr = lags[order], corr[order]
    sel = np.abs(lags) <= max_lag
    idx = int(np.argmax(np.abs(corr[sel])))
    lag = int(lags[sel][idx])
    peak = abs(corr[sel][idx]) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12)
    if peak < 0.5:
        raise AlignmentError(f"alignment peak {peak:.3f} below 0.5")
    if lag > 0:
        shifted = deg[lag:]
    elif lag < 0:
        shifted = np.concatenate([np.zeros((-lag, deg.shape[1]), dtype=deg.dtype), deg])
    else:
        shifted = deg
    if len(shifted) < len(ref):
        pad = np.zeros((len(ref) - len(shifted), deg.shape[1]), dtype=deg.dtype)
        shifted = np.concatenate([shifted, pad])
    return shifted[: len(ref)]
