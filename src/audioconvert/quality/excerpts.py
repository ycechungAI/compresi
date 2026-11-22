"""Deterministic excerpt selection (spec §8.3, D-012)."""

import numpy as np

from audioconvert.config import EffortProfile
from audioconvert.models import AnalysisResult, Excerpt


def _z(values: np.ndarray) -> np.ndarray:
    std = float(values.std())
    return (values - values.mean()) / (std + 1e-12) if std > 0 else np.zeros_like(values)


def select_excerpts(analysis: AnalysisResult, profile: EffortProfile) -> list[Excerpt]:
    k, length, roll = profile.n_excerpts, profile.excerpt_s, 1.0
    duration = analysis.duration_s
    if duration < k * length + 2 * roll:
        return [Excerpt(0.0, duration, 0.0, "whole")]
    rms = np.asarray(analysis.rms_db, dtype=np.float64)
    flux = np.asarray(analysis.flux, dtype=np.float64)
    hf = np.asarray(analysis.hf_ratio, dtype=np.float64)
    valid = rms > -45
    if valid.sum() < length:
        valid = np.ones_like(valid, dtype=bool)
    difficulty = np.full_like(rms, -np.inf)
    difficulty[valid] = _z(flux[valid]) + _z(hf[valid]) + 0.5 * _z(rms[valid])
    n = len(rms)
    window = int(np.ceil(length))

    def moving(score: np.ndarray) -> np.ndarray:
        out = np.full(n, -np.inf)
        for t in range(n - window + 1):
            seg = score[t : t + window]
            if np.all(np.isfinite(seg)):
                out[t] = float(seg.mean())
        return out

    dl, el = moving(difficulty), moving(rms)
    low, high = roll, duration - length - roll
    chosen: list[Excerpt] = []

    def pick(start: int, reason: str) -> None:
        if np.isfinite(dl[start]):
            chosen.append(Excerpt(float(start), length, roll, reason))  # type: ignore[arg-type]

    candidates = np.arange(max(0, int(low)), min(n - window, int(high)) + 1)
    if len(candidates):
        pick(int(candidates[np.argmax(dl[candidates])]), "hardest")
        pick(int(candidates[np.argmax(el[candidates])]), "loudest")
        if profile.n_excerpts >= 3:
            quiet = [t for t in candidates if np.all(valid[t : t + window])]
            if quiet:
                pick(int(quiet[int(np.argmin(el[quiet]))]), "quiet")
            else:
                pick(int(candidates[np.argmax(dl[candidates])]), "spread")
    # Remaining picks are spread over disjoint segments; held out starts avoid chosen ones.
    need = k - len(chosen)
    if need > 0:
        segments = np.array_split(candidates, need)
        for seg in segments:
            if len(seg):
                t = int(seg[np.argmax(dl[seg])])
                if all(abs(t - c.core_start_s) >= length + 2 * roll for c in chosen):
                    pick(t, "spread")
    return chosen[:k]
