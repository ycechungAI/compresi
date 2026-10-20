"""The canonical PCM chain and sample conversions (spec §8.1, §8.4).

Every encode, excerpt and analysis decodes through `decode_cmd`, so what we measure on an excerpt
is what the full encode will contain. No other code may build ffmpeg decode commands for encoder
input. Audio buffers are float32 `[n, channels]`, `int16 / 32768.0` (AGENTS §5).
"""

import functools
import shutil
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import numpy.typing as npt
import soxr

from audioconvert import proc, tools

SAMPLE_RATE_HZ = 44_100
_BYTES_PER_SAMPLE = 2  # s16le

# spec §13: excerpt encode/decode 60 s; a full decode/encode gets max(120, 3 x duration).
EXCERPT_TIMEOUT_S = 60.0

Pcm = npt.NDArray[np.float32]


def full_timeout_s(duration_s: float) -> float:
    """Time limit for decoding or encoding a whole file (spec §13)."""
    return max(120.0, 3.0 * duration_s)


@functools.cache
def _ffmpeg_has_soxr() -> bool:
    ffmpeg = shutil.which("ffmpeg")
    return ffmpeg is not None and tools.ffmpeg_has_soxr(ffmpeg)


def decode_cmd(
    path: Path,
    *,
    start_s: float | None = None,
    dur_s: float | None = None,
    channels_out: int,
    mono_from_stereo: bool = False,
) -> list[str]:
    """ffmpeg argv that decodes `path` to 44.1 kHz s16le on stdout (spec §8.1).

    `channels_out` is 2 for stereo output (stereo sources pass through; sources with more channels
    get FFmpeg's standard downmix) or 1 for mono. `mono_from_stereo` is for dual-mono sources
    (spec §8.2): mono output is the mean of the two channels.
    """
    if channels_out not in (1, 2):
        raise ValueError(f"channels_out must be 1 or 2, got {channels_out}")
    if mono_from_stereo and channels_out != 1:
        raise ValueError("mono_from_stereo needs channels_out=1")

    downmix = "pan=mono|c0=0.5*c0+0.5*c1," if mono_from_stereo else ""
    if _ffmpeg_has_soxr():
        resampler = "soxr:precision=28"
    else:  # Homebrew's ffmpeg has no libsoxr (F9)
        resampler = "swr:filter_size=64:phase_shift=10:cutoff=0.97"
    audio_filter = (
        f"{downmix}aresample={SAMPLE_RATE_HZ}:resampler={resampler}:dither_method=triangular"
    )

    argv = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error"]
    if start_s is not None:
        argv += ["-ss", f"{start_s:.6f}"]
    argv += ["-i", str(path)]
    if dur_s is not None:
        argv += ["-t", f"{dur_s:.6f}"]
    argv += ["-map", "0:a:0", "-vn", "-sn", "-dn", "-af", audio_filter]
    if not mono_from_stereo:  # the pan filter already outputs one channel
        argv += ["-ac", str(channels_out)]
    argv += ["-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"]
    return argv


def _to_float32(raw: bytes, channels: int) -> Pcm:
    """Interleaved s16le bytes -> float32 `[n, channels]`; a trailing partial frame is dropped."""
    frame_bytes = _BYTES_PER_SAMPLE * channels
    usable = len(raw) - len(raw) % frame_bytes
    ints = np.frombuffer(raw, dtype="<i2", count=usable // _BYTES_PER_SAMPLE)
    pcm: Pcm = (ints.astype(np.float32) / np.float32(32768.0)).reshape(-1, channels)
    return pcm


def decode_pcm(
    path: Path,
    *,
    start_s: float | None = None,
    dur_s: float | None = None,
    channels_out: int,
    mono_from_stereo: bool = False,
    timeout_s: float = EXCERPT_TIMEOUT_S,
) -> Pcm:
    """Decode all of `path` (or the `-ss`/`-t` window) through the canonical chain.

    Holds the result in memory: for excerpts. Whole files go through `stream_pcm`. The default
    timeout is the excerpt one; pass `full_timeout_s(duration_s)` for anything longer.
    """
    cmd = decode_cmd(
        path,
        start_s=start_s,
        dur_s=dur_s,
        channels_out=channels_out,
        mono_from_stereo=mono_from_stereo,
    )
    result = proc.run(cmd, timeout_s=timeout_s)
    return _to_float32(result.stdout, channels_out)


def stream_pcm(
    path: Path,
    *,
    channels_out: int,
    mono_from_stereo: bool = False,
    timeout_s: float,
) -> Iterator[Pcm]:
    """Yield the canonical decode of `path` in 1-second blocks, never holding the whole file.

    Every block is `[44100, channels_out]` except the last, which is the remainder, so the block
    count is `ceil(duration)`. `timeout_s` limits the whole iteration (see `proc.stream_stdout`);
    use `full_timeout_s(duration_s)`.
    """
    cmd = decode_cmd(path, channels_out=channels_out, mono_from_stereo=mono_from_stereo)
    block_bytes = SAMPLE_RATE_HZ * channels_out * _BYTES_PER_SAMPLE
    for chunk in proc.stream_stdout(cmd, chunk_bytes=block_bytes, timeout_s=timeout_s):
        block = _to_float32(chunk, channels_out)
        if len(block):
            yield block


def decode_mp3_bytes(mp3: bytes, *, channels_out: int, timeout_s: float = EXCERPT_TIMEOUT_S) -> Pcm:
    """Decode an in-memory MP3 (an excerpt encode) to 44.1 kHz float32 `[n, channels_out]`.

    No gapless trimming happens, on purpose. LAME cannot write its Xing/LAME tag to a pipe (F5),
    so the decode comes back 1105 samples late with extra samples at the end; `align()` removes
    both (spec §8.4, D-004).
    """
    cmd = _mp3_decode_cmd(channels_out)
    result = proc.run(cmd, input=mp3, timeout_s=timeout_s)
    return _to_float32(result.stdout, channels_out)


def _mp3_decode_cmd(channels_out: int) -> list[str]:
    if channels_out not in (1, 2):
        raise ValueError(f"channels_out must be 1 or 2, got {channels_out}")
    return [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-f",
        "mp3",
        "-i",
        "pipe:0",
        "-map",
        "0:a:0",
        "-c:a",
        "pcm_s16le",
        "-ac",
        str(channels_out),
        "-ar",
        str(SAMPLE_RATE_HZ),
        "-f",
        "s16le",
        "pipe:1",
    ]


def to_s16le_bytes(x: npt.NDArray[np.floating]) -> bytes:
    """Float samples to interleaved little-endian int16: the exact inverse of `int16 / 32768.0`.

    Values are rounded to the nearest integer and clipped to the int16 range.
    """
    scaled = np.rint(np.asarray(x) * 32768.0)
    return np.clip(scaled, -32768.0, 32767.0).astype("<i2").tobytes()


def to_mono(x: npt.NDArray[np.floating]) -> npt.NDArray[np.float32]:
    """Mean of the channels as float32 `[n]`; a 1-D input is returned as is (cast to float32)."""
    if x.ndim == 1:
        return x.astype(np.float32, copy=False)
    return x.mean(axis=1, dtype=np.float64).astype(np.float32)


def resample(x: npt.NDArray[np.floating], from_hz: int, to_hz: int) -> npt.NDArray[np.floating]:
    """Resample `[n]` or `[n, channels]` audio with soxr at VHQ quality (dtype is kept)."""
    if from_hz == to_hz:
        return x
    resampled: npt.NDArray[np.floating] = soxr.resample(x, from_hz, to_hz, quality="VHQ")
    return resampled
