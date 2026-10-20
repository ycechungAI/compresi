"""Synthetic signals and WAV writing for tools tests. Pure numpy and stdlib: no external tools."""

import wave
from pathlib import Path

import numpy as np
import numpy.typing as npt


def sine(
    freq_hz: float,
    duration_s: float,
    sample_rate_hz: int,
    *,
    channels: int = 1,
    amplitude: float = 0.5,
) -> npt.NDArray[np.float64]:
    """A sine as float64 `[n, channels]`, the same signal in every channel."""
    n = round(duration_s * sample_rate_hz)
    t = np.arange(n) / sample_rate_hz
    mono = amplitude * np.sin(2 * np.pi * freq_hz * t)
    return np.repeat(mono[:, None], channels, axis=1)


def noise(
    duration_s: float,
    sample_rate_hz: int,
    *,
    channels: int = 1,
    amplitude: float = 0.25,
    seed: int = 0,
) -> npt.NDArray[np.float64]:
    """Seeded white noise as float64 `[n, channels]` (AGENTS §5: no unseeded randomness)."""
    rng = np.random.default_rng(seed)
    n = round(duration_s * sample_rate_hz)
    return amplitude * rng.uniform(-1.0, 1.0, size=(n, channels))


def write_wav(
    path: Path,
    samples: npt.NDArray[np.float64],
    sample_rate_hz: int,
    *,
    bits: int = 16,
) -> Path:
    """Write float samples in [-1, 1) as PCM WAV (16 or 24 bit) and return the path."""
    if bits not in (16, 24):
        raise ValueError("bits must be 16 or 24")
    full_scale = float(2 ** (bits - 1))
    ints = np.clip(np.round(samples * full_scale), -full_scale, full_scale - 1).astype("<i4")
    if bits == 16:
        frames = ints.astype("<i2").tobytes()
    else:  # keep the three low bytes of each little-endian int32
        frames = ints.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(samples.shape[1])
        wav.setsampwidth(bits // 8)
        wav.setframerate(sample_rate_hz)
        wav.writeframes(frames)
    return path
