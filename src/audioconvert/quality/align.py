"""Cross-correlation alignment of decoded excerpt MP3s (spec §8.4, D-004)."""

import numpy as np

from audioconvert.errors import AlignmentError

MAX_LAG = 2400
DEFAULT_LAME_LAG = 1105  # 576 encoder + 529 decoder delay (F5)
_MAX_CORR_SAMPLES = 44_100 * 30  # up to 30 s so quiet/silent intros never hide speech


def _to_mono_f64(x: np.ndarray) -> np.ndarray:
    arr = np.asarray(x, dtype=np.float64)
    return arr.mean(axis=1) if arr.ndim == 2 else arr.reshape(-1)


def _xcorr_lag(a: np.ndarray, b: np.ndarray, max_lag: int) -> tuple[int, float]:
    """Return (lag, normalised_peak) in [-max_lag, +max_lag] where lag > 0 means `a` is late."""
    n = min(len(a), len(b), _MAX_CORR_SAMPLES)
    if n == 0:
        return 0, 0.0
    a0 = a[:n] - float(np.mean(a[:n]))
    b0 = b[:n] - float(np.mean(b[:n]))
    denom = float(np.linalg.norm(a0) * np.linalg.norm(b0))
    if denom <= 1e-12:
        return 0, 0.0
    limit = min(max_lag, n - 1)
    size = 1 << (2 * n - 1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(a0, size) * np.conj(np.fft.rfft(b0, size)), size)
    neg = corr[size - limit : size] if limit > 0 else np.empty(0, dtype=np.float64)
    pos = corr[: limit + 1]
    window = np.concatenate([neg, pos])
    lags = np.arange(-limit, limit + 1, dtype=np.int64)
    idx = int(np.argmax(np.abs(window)))
    return int(lags[idx]), float(abs(window[idx]) / (denom + 1e-12))


def _shift_and_fit(deg: np.ndarray, target_len: int, lag: int) -> np.ndarray:
    if lag > 0:
        shifted = deg[lag:]
    elif lag < 0:
        pad_shape = (-lag,) if deg.ndim == 1 else (-lag, deg.shape[1])
        shifted = np.concatenate([np.zeros(pad_shape, dtype=deg.dtype), deg])
    else:
        shifted = deg
    if len(shifted) < target_len:
        pad_shape = (
            (target_len - len(shifted),)
            if deg.ndim == 1
            else (target_len - len(shifted), deg.shape[1])
        )
        shifted = np.concatenate([shifted, np.zeros(pad_shape, dtype=deg.dtype)])
    return shifted[:target_len]


def align(deg: np.ndarray, ref: np.ndarray, max_lag: int = MAX_LAG) -> np.ndarray:
    """Shift `deg` onto `ref` and pad/trim to its length (expected LAME lag 1105, F5)."""
    a = _to_mono_f64(deg)
    b = _to_mono_f64(ref)
    n = min(len(a), len(b), _MAX_CORR_SAMPLES)
    if n == 0:
        return _shift_and_fit(deg, len(ref), 0)

    # Purely silent/near-silent excerpts have no waveform features; use known LAME pipe delay.
    if float(np.sqrt(np.mean(b[:n] ** 2))) < 1e-4:
        fallback_lag = DEFAULT_LAME_LAG if len(deg) > len(ref) else 0
        return _shift_and_fit(deg, len(ref), fallback_lag)

    lag, peak = _xcorr_lag(a, b, max_lag)
    if peak < 0.5:
        # Low-bitrate (e.g. 64 kbps max-effort) speech can shift waveform phase while preserving
        # the amplitude envelope; fall back to envelope cross-correlation before giving up.
        env_lag, env_peak = _xcorr_lag(np.abs(a), np.abs(b), max_lag)
        if env_peak >= 0.5:
            lag = env_lag
        elif peak >= 0.2 and abs(lag - DEFAULT_LAME_LAG) <= 32:
            pass
        else:
            raise AlignmentError(f"alignment peak {peak:.3f} below 0.5")

    return _shift_and_fit(deg, len(ref), lag)
