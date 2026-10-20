"""Shared helpers for the Phase 0 spike scripts (T0.3-T0.5). Not part of the product.

Spike code only measures; it never defines behaviour. Production versions of these helpers are
written in P1/P3/P4 against the spec, informed by docs/facts.md.
All subprocess calls go through audioconvert.proc (AGENTS section 3, invariant 10).
"""

import json
import struct
import subprocess
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import signal as sps

from audioconvert import proc

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
SPIKE_DIR = ROOT / "docs" / "spikes"
DEFAULT_WORKDIR = ROOT / ".spike_work"

TOOL_TIMEOUT_S = 300.0

I16 = NDArray[np.int16]
F64 = NDArray[np.float64]


# --------------------------------------------------------------------------------------
# Synthetic test signals (deterministic: fixed seeds, no unseeded randomness)
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Signal:
    name: str
    pcm: I16  # shape [n, channels], int16
    note: str = ""

    @property
    def channels(self) -> int:
        return int(self.pcm.shape[1])

    @property
    def duration_s(self) -> float:
        return self.pcm.shape[0] / SR

    def raw_bytes(self) -> bytes:
        return self.pcm.astype("<i2").tobytes()


def to_i16(x: F64, peak: float = 0.7) -> I16:
    """Scale to a peak of `peak` of full scale and quantise to int16."""
    scaled = x / (np.max(np.abs(x)) + 1e-12) * peak
    return np.clip(np.round(scaled * 32767.0), -32768, 32767).astype(np.int16)


def _adsr(n: int, attack: float, decay: float, sustain: float, release: float) -> F64:
    a, d, r = int(attack * SR), int(decay * SR), int(release * SR)
    s = max(n - a - d - r, 0)
    env = np.concatenate(
        [
            np.linspace(0, 1, a, endpoint=False),
            np.linspace(1, sustain, d, endpoint=False),
            np.full(s, sustain),
            np.linspace(sustain, 0, r),
        ]
    )
    return env[:n] if len(env) >= n else np.pad(env, (0, n - len(env)))


def _note(freq: float, dur_s: float, rng: np.random.Generator, detune_cents: float) -> F64:
    """Harmonic tone with vibrato, an ADSR envelope and a small detune (used per channel)."""
    n = int(dur_s * SR)
    t = np.arange(n) / SR
    f = freq * 2 ** (detune_cents / 1200.0)
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * t + rng.uniform(0, 2 * np.pi))
    phase = 2 * np.pi * np.cumsum(f * vib) / SR
    tone = np.zeros(n)
    for h in range(1, 13):
        if f * h < 19000:
            tone += np.sin(h * phase + rng.uniform(0, 0.5)) / h**1.15
    return tone * _adsr(n, 0.01, 0.15, 0.6, 0.25)


def _noise_burst(dur_s: float, rng: np.random.Generator, hp_hz: float, decay_s: float) -> F64:
    n = int(dur_s * SR)
    noise = rng.standard_normal(n)
    sos = sps.butter(4, hp_hz, btype="highpass", fs=SR, output="sos")
    return sps.sosfilt(sos, noise) * np.exp(-np.arange(n) / (decay_s * SR))


def _add(dst: F64, src: F64, start: int, gain: float) -> None:
    end = min(len(dst), start + len(src))
    if end > start:
        dst[start:end] += src[: end - start] * gain


def make_music_stereo(seconds: float = 30.0, seed: int = 1) -> I16:
    """Chords + bass + hi-hat noise bursts + click track + faint cymbal air; decorrelated L/R."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    left, right = np.zeros(n), np.zeros(n)
    chords = [
        (220.0, 261.6, 329.6),
        (174.6, 220.0, 261.6),
        (196.0, 246.9, 293.7),
        (164.8, 207.7, 246.9),
    ]
    bar_s = 3.75
    for bar in range(int(np.ceil(seconds / bar_s))):
        start = int(bar * bar_s * SR)
        chord = chords[bar % len(chords)]
        for i, freq in enumerate(chord):
            for ch_arr, cents in ((left, -6.0), (right, +6.0)):
                pan = 0.55 + 0.15 * i if ch_arr is left else 0.95 - 0.15 * i
                _add(ch_arr, _note(freq, bar_s * 0.95, rng, cents), start, 0.20 * pan)
        bass = _note(chord[0] / 2, bar_s * 0.9, rng, 0.0)
        _add(left, bass, start, 0.35)
        _add(right, bass, start, 0.35)
    step = int(0.25 * SR)
    for k, pos in enumerate(range(0, n - step, step)):
        amp = 0.30 if k % 2 else 0.55
        _add(left, _noise_burst(0.06, rng, 7000, 0.012), pos, amp * 0.5)
        _add(right, _noise_burst(0.06, rng, 7000, 0.012), pos, amp * 0.5)
    t_click = np.arange(int(0.012 * SR)) / SR
    click = np.sin(2 * np.pi * 2300 * t_click) * np.exp(-t_click / 0.003)
    for pos in range(int(0.1 * SR), n, int(0.5 * SR)):
        _add(left, click, pos, 0.7)
        _add(right, click, pos + 7, 0.7)
    air = sps.sosfilt(
        sps.butter(2, 9000, btype="highpass", fs=SR, output="sos"), rng.standard_normal((2, n))
    )
    left += air[0] * 0.01
    right += air[1] * 0.01
    return to_i16(np.stack([left, right], axis=1))


def make_transient_stereo(seconds: float = 30.0, seed: int = 2) -> I16:
    """Castanets/harpsichord-like: Karplus-Strong plucks and resonant noise clicks (F14 extra)."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    out = np.zeros((n, 2))
    for onset in np.cumsum(rng.uniform(0.09, 0.32, int(seconds / 0.12))):
        pos = int(onset * SR)
        if pos >= n - SR // 2:
            break
        pan = rng.uniform(0.2, 0.8)
        if rng.random() < 0.55:  # plucked string
            period = int(SR / rng.choice([196.0, 261.6, 329.6, 392.0, 523.3, 659.3, 784.0]))
            a = np.zeros(period + 2)
            a[0], a[period], a[period + 1] = 1.0, -0.4975, -0.4975
            burst = np.zeros(int(0.45 * SR))
            burst[:period] = rng.uniform(-1, 1, period)
            note = sps.lfilter([1.0], a, burst)
            gain = 0.6
        else:  # castanet click: very short noise through a resonant band
            m = int(0.06 * SR)
            body = rng.standard_normal(m) * np.exp(-np.arange(m) / (0.004 * SR))
            sos = sps.butter(2, [2500, 6500], btype="bandpass", fs=SR, output="sos")
            note = sps.sosfilt(sos, body)
            gain = 1.4
        end = min(n, pos + len(note))
        out[pos:end, 0] += note[: end - pos] * gain * (1 - pan)
        out[pos:end, 1] += note[: end - pos] * gain * pan
    return to_i16(out, peak=0.8)


def make_signals(seconds: float = 30.0) -> list[Signal]:
    stereo = make_music_stereo(seconds)
    mid = np.round(stereo.astype(np.float64).mean(axis=1))
    mid16 = mid.astype(np.int16)[:, None]
    return [
        Signal("music_stereo", stereo, "chords+bass+hi-hat bursts+click track, decorrelated L/R"),
        Signal("music_dualmono", np.repeat(mid16, 2, axis=1), "mid mix copied to both channels"),
        Signal("music_mono", mid16, "mid mix, 1 channel"),
        Signal(
            "transient_stereo",
            make_transient_stereo(seconds),
            "extra: Karplus-Strong plucks + castanet-like clicks (F14 transient material)",
        ),
    ]


def write_wav(path: Path, pcm: I16, sr: int = SR) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(pcm.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.astype("<i2").tobytes())


# --------------------------------------------------------------------------------------
# External tools
# --------------------------------------------------------------------------------------


@dataclass
class Encoded:
    mp3: bytes
    stderr: str
    seconds: float
    argv: list[str] = field(default_factory=list)


def lame_argv(
    mode: tuple[str, ...],
    *,
    channels: int,
    q: int | None = None,
    lowpass_khz: float | None = None,
    noreplaygain: bool = False,
    out: str = "-",
) -> list[str]:
    """Spec 8.4 command. `mode` is e.g. ("-b", "128", "--cbr"), ("-V", "5") or ("--abr", "128")."""
    argv = [
        "lame",
        "-r",
        "-s",
        "44.1",
        "--bitwidth",
        "16",
        "--signed",
        "--little-endian",
        "-m",
        "m" if channels == 1 else "j",
        "--resample",
        "44.1",
        *mode,
    ]
    if q is not None:
        argv += ["-q", str(q)]
    if lowpass_khz is not None:
        argv += ["--lowpass", f"{lowpass_khz:.3f}"]
    if noreplaygain:
        argv.append("--noreplaygain")
    return [*argv, "--nohist", "-", out]


def run_lame(pcm: I16, argv: list[str]) -> Encoded:
    t0 = time.perf_counter()
    res = proc.run(argv, timeout_s=TOOL_TIMEOUT_S, input=pcm.astype("<i2").tobytes())
    dt = time.perf_counter() - t0
    if res.returncode != 0:
        raise RuntimeError(
            f"lame failed ({res.returncode}): {res.stderr.decode(errors='replace')[-500:]}"
        )
    return Encoded(res.stdout, res.stderr.decode("utf-8", errors="replace"), dt, argv)


def run_lame_to_file(pcm: I16, argv: list[str], out: Path) -> Encoded:
    """Same encode, but LAME writes a seekable file (the spec's final-encode path)."""
    full = [*argv[:-1], str(out)]
    t0 = time.perf_counter()
    res = proc.run(full, timeout_s=TOOL_TIMEOUT_S, input=pcm.astype("<i2").tobytes())
    dt = time.perf_counter() - t0
    if res.returncode != 0:
        raise RuntimeError(
            f"lame failed ({res.returncode}): {res.stderr.decode(errors='replace')[-500:]}"
        )
    return Encoded(out.read_bytes(), res.stderr.decode("utf-8", errors="replace"), dt, full)


def ffmpeg_decode_mp3(mp3: bytes, channels: int) -> I16:
    """Spec 8.4 decode_mp3_bytes: mp3 bytes on stdin, s16le PCM on stdout."""
    argv = [
        "ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-f", "mp3", "-i", "pipe:0",
        "-map", "0:a:0", "-c:a", "pcm_s16le", "-ac", str(channels), "-ar", str(SR),
        "-f", "s16le", "pipe:1",
    ]  # fmt: skip
    res = proc.run(argv, timeout_s=TOOL_TIMEOUT_S, input=mp3)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg decode failed: {res.stderr.decode(errors='replace')[-500:]}")
    return np.frombuffer(res.stdout, dtype="<i2").reshape(-1, channels).copy()


def ffmpeg_decode_file(path: Path, channels: int) -> I16:
    argv = [
        "ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-i", str(path),
        "-map", "0:a:0", "-c:a", "pcm_s16le", "-ac", str(channels), "-ar", str(SR),
        "-f", "s16le", "pipe:1",
    ]  # fmt: skip
    res = proc.run(argv, timeout_s=TOOL_TIMEOUT_S)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg decode failed: {res.stderr.decode(errors='replace')[-500:]}")
    return np.frombuffer(res.stdout, dtype="<i2").reshape(-1, channels).copy()


def tool_versions() -> dict[str, str]:
    def first_line(argv: list[str]) -> str:
        res = proc.run(argv, timeout_s=10)
        text = (res.stdout + res.stderr).decode(errors="replace").strip()
        return text.splitlines()[0] if text else ""

    return {
        "lame": first_line(["lame", "--version"]),
        "ffmpeg": first_line(["ffmpeg", "-nostdin", "-hide_banner", "-version"]),
        "mpg123": first_line(["mpg123", "--version"]),
    }


# --------------------------------------------------------------------------------------
# Parsing and measurement
# --------------------------------------------------------------------------------------

_BITRATES_KBPS = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)


@dataclass
class FrameScan:
    id3_size: int = 0
    frames: int = 0
    first_frame_offset: int = 0
    trailing_bytes: int = 0
    total_bytes: int = 0
    channel_mode: int = -1
    xing_kind: str = ""  # "Xing" (VBR) or "Info" (CBR) or ""
    xing_frames: int | None = None
    xing_bytes: int | None = None
    xing_quality: int | None = None
    has_toc: bool = False
    lame_encoder: str = ""
    lame_lowpass_hz: int | None = None
    lame_delay: int | None = None
    lame_padding: int | None = None
    lame_music_len: int | None = None
    problems: list[str] = field(default_factory=list)


def scan_mp3(data: bytes) -> FrameScan:
    """Minimal MPEG-1 Layer III frame walker + Xing/Info/LAME tag reader (spike only)."""
    s = FrameScan(total_bytes=len(data))
    pos = 0
    if data[:3] == b"ID3":
        size = (
            ((data[6] & 0x7F) << 21)
            | ((data[7] & 0x7F) << 14)
            | ((data[8] & 0x7F) << 7)
            | (data[9] & 0x7F)
        )
        s.id3_size = 10 + size
        pos = s.id3_size
    s.first_frame_offset = pos
    first = True
    while pos + 4 <= len(data):
        h = int.from_bytes(data[pos : pos + 4], "big")
        sync, version, layer = (h >> 21) & 0x7FF, (h >> 19) & 3, (h >> 17) & 3
        br_idx, sr_idx, pad = (h >> 12) & 15, (h >> 10) & 3, (h >> 9) & 1
        if sync != 0x7FF or version != 3 or layer != 1 or br_idx in (0, 15) or sr_idx != 0:
            break
        length = 144 * _BITRATES_KBPS[br_idx] * 1000 // SR + pad
        if pos + length > len(data):
            break
        if first:
            mode = (h >> 6) & 3
            s.channel_mode = mode
            side = 17 if mode == 3 else 32
            x = pos + 4 + side
            kind = data[x : x + 4]
            if kind in (b"Xing", b"Info"):
                s.xing_kind = kind.decode()
                flags = struct.unpack(">I", data[x + 4 : x + 8])[0]
                p = x + 8
                if flags & 1:
                    s.xing_frames = struct.unpack(">I", data[p : p + 4])[0]
                    p += 4
                if flags & 2:
                    s.xing_bytes = struct.unpack(">I", data[p : p + 4])[0]
                    p += 4
                if flags & 4:
                    s.has_toc = True
                    p += 100
                if flags & 8:
                    s.xing_quality = struct.unpack(">I", data[p : p + 4])[0]
                    p += 4
                s.lame_encoder = data[p : p + 9].decode("latin-1")
                s.lame_lowpass_hz = data[p + 10] * 100
                dp = data[p + 21 : p + 24]
                s.lame_delay = (dp[0] << 4) | (dp[1] >> 4)
                s.lame_padding = ((dp[1] & 15) << 8) | dp[2]
                s.lame_music_len = struct.unpack(">I", data[p + 28 : p + 32])[0]
            first = False
        s.frames += 1
        pos += length
    s.trailing_bytes = len(data) - pos
    if s.trailing_bytes:
        s.problems.append(f"{s.trailing_bytes} trailing/unparsed bytes at offset {pos}")
    if data[-128:-125] == b"TAG":
        s.problems.append("ID3v1 tag at end")
    return s


def parse_lowpass(stderr: str) -> tuple[int, int] | None:
    """Both edges (Hz) of LAME's 'transition band' line, or None."""
    import re

    m = re.search(r"lowpass filter,? transition band:\s*(\d+)\s*Hz\s*-\s*(\d+)\s*Hz", stderr)
    return (int(m.group(1)), int(m.group(2))) if m else None


def lowpass_lines(stderr: str) -> list[str]:
    return [ln.strip() for ln in stderr.replace("\r", "\n").splitlines() if "filter" in ln.lower()]


def avg_kbps(nbytes: int, duration_s: float) -> float:
    return nbytes * 8.0 / duration_s / 1000.0


def mono_mix(pcm: I16) -> F64:
    return pcm.astype(np.float64).mean(axis=1) / 32768.0


def xcorr_lag(ref: F64, deg: F64, max_lag: int = 2400, seconds: float = 5.0) -> tuple[int, float]:
    """Lag (samples; positive = deg is delayed) and normalised peak of the cross-correlation."""
    n = int(min(len(ref), len(deg), seconds * SR))
    r, d = ref[:n], deg[:n]
    c = sps.correlate(d, r, mode="full", method="fft")
    lags = np.arange(-(n - 1), n)
    sel = np.abs(lags) <= max_lag
    idx = int(np.argmax(c[sel]))
    peak = float(c[sel][idx] / (np.linalg.norm(r) * np.linalg.norm(d) + 1e-12))
    return int(lags[sel][idx]), peak


def align_pcm(ref: I16, deg: I16) -> tuple[I16, int]:
    """Shift `deg` by the measured lag, then pad/trim to len(ref) (spec 8.4)."""
    lag, _ = xcorr_lag(mono_mix(ref), mono_mix(deg))
    shifted = (
        deg[lag:] if lag > 0 else np.concatenate([np.zeros((-lag, deg.shape[1]), np.int16), deg])
    )
    if len(shifted) < len(ref):
        shifted = np.concatenate(
            [shifted, np.zeros((len(ref) - len(shifted), deg.shape[1]), np.int16)]
        )
    return shifted[: len(ref)], lag


# --------------------------------------------------------------------------------------
# ViSQOL (spec 8.5): mono mix -> soxr VHQ to 48 kHz -> VisqolApi(audio) -> moslqo
# --------------------------------------------------------------------------------------

_API: Any = None


def visqol_api() -> Any:
    global _API
    if _API is None:
        from visqol import VisqolApi

        api = VisqolApi()
        api.create(mode="audio")
        _API = api
    return _API


def visqol_prepare(pcm: I16) -> F64:
    import soxr

    return np.asarray(soxr.resample(mono_mix(pcm), SR, 48000, quality="VHQ"), dtype=np.float64)


def visqol_audio(ref: I16, deg: I16) -> float:
    return float(
        visqol_api().measure_from_arrays(visqol_prepare(ref), visqol_prepare(deg), 48000).moslqo
    )


# --------------------------------------------------------------------------------------
# Results files
# --------------------------------------------------------------------------------------


def save_json(name: str, data: Any) -> Path:
    SPIKE_DIR.mkdir(parents=True, exist_ok=True)
    path = SPIKE_DIR / name
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    return path


def load_json(name: str) -> Any | None:
    path = SPIKE_DIR / name
    return json.loads(path.read_text()) if path.exists() else None


def load_real_tracks(corpus: Path | None, seconds: float = 30.0, limit: int = 3) -> list[Signal]:
    """Up to `limit` real tracks from corpus/bench: a 30 s slice from the middle, 44.1 kHz s16."""
    if corpus is None or not corpus.is_dir():
        return []
    exts = {".wav", ".flac", ".mp3", ".m4a", ".aiff", ".ogg", ".opus"}
    files = sorted(
        p for p in corpus.rglob("*") if p.suffix.lower() in exts and not p.name.startswith(".")
    )
    out: list[Signal] = []
    for path in files[:limit]:
        probe = proc.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                str(path),
            ],
            timeout_s=30,
        )
        try:
            dur = float(probe.stdout.decode().strip())
        except ValueError:
            continue
        start = max(0.0, dur / 2 - seconds / 2)
        argv = [
            "ffmpeg", "-nostdin", "-hide_banner", "-v", "error",
            "-ss", f"{start:.3f}", "-i", str(path), "-t", f"{seconds:.3f}",
            "-map", "0:a:0", "-vn", "-ac", "2", "-ar", str(SR),
            "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1",
        ]  # fmt: skip
        try:
            res = proc.run(argv, timeout_s=120)
        except subprocess.SubprocessError:
            continue
        if res.returncode == 0 and res.stdout:
            pcm = np.frombuffer(res.stdout, dtype="<i2").reshape(-1, 2).copy()
            out.append(Signal(f"real_{len(out) + 1}", pcm, "real track (name withheld)"))
    return out
