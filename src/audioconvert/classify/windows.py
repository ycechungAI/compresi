"""CED window placement and 16 kHz decode (spec §7.4)."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from audioconvert import proc

WINDOW_S = 10.0
SAMPLE_RATE_HZ = 16_000
_TIMEOUT_S = 30.0
_SILENCE_DBFS = -50.0


@dataclass(frozen=True, slots=True)
class Window:
    start_s: float
    pcm: np.ndarray  # float32, 16 kHz mono, zero-padded to W samples
    silent: bool


def window_times(duration_s: float) -> list[tuple[float, float]]:
    """(start, length) for every window; deterministic (spec §7.4)."""
    if duration_s <= 0:
        return []
    if duration_s < 30:
        n = max(1, int(duration_s // WINDOW_S))
        width = min(WINDOW_S, duration_s)
    else:
        n = min(12, max(3, int(np.ceil(duration_s / 30))))
        width = WINDOW_S
    out = []
    for i in range(n):
        start = (i + 0.5) * duration_s / n - width / 2
        start = min(max(0.0, start), max(0.0, duration_s - width))
        out.append((start, width))
    return out


def decode_windows(path: Path, times: list[tuple[float, float]]) -> list[Window]:
    """Decode each window through ffmpeg; mark silent ones (spec §7.4)."""
    out: list[Window] = []
    for start, width in times:
        argv = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-ss",
            f"{start:.3f}",
            "-i",
            str(path),
            "-t",
            f"{width:.3f}",
            "-map",
            "0:a:0",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE_HZ),
            "-f",
            "f32le",
            "pipe:1",
        ]
        raw = proc.run(argv, timeout_s=_TIMEOUT_S).stdout
        pcm = np.frombuffer(raw, dtype="<f4").copy()
        want = int(round(width * SAMPLE_RATE_HZ))
        if len(pcm) < want:
            pcm = np.pad(pcm, (0, want - len(pcm)))
        rms = float(np.sqrt(np.mean(pcm.astype(np.float64) ** 2)))
        dbfs = 20.0 * np.log10(rms + 1e-12)
        out.append(Window(start, pcm[:want], bool(dbfs < _SILENCE_DBFS)))
    return out
