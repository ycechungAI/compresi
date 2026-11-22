"""ViSQOL v3 audio-mode wrapper (spec §8.5, F6). One API object per process."""

from typing import Any

import numpy as np
import soxr

_API: Any = None


def _api() -> Any:
    global _API
    if _API is None:
        from visqol import VisqolApi

        api = VisqolApi()
        api.create(mode="audio")
        _API = api
    return _API


def _prepare(x: np.ndarray, sr: int) -> np.ndarray:
    mono = np.asarray(x, dtype=np.float64)
    if mono.ndim == 2:
        mono = mono.mean(axis=1)
    return np.asarray(soxr.resample(mono, sr, 48_000, quality="VHQ"), dtype=np.float64)


def visqol_audio(ref: np.ndarray, deg: np.ndarray, sr: int = 44_100) -> float:
    a, b = _prepare(ref, sr), _prepare(deg, sr)
    n = min(len(a), len(b))
    return float(_api().measure_from_arrays(a[:n], b[:n], 48_000).moslqo)
