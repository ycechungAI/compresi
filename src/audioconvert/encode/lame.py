"""LAME wrapper (spec §8.4, §8.9; F1/F4/F13, D-001–D-005, D-011)."""

import re
from pathlib import Path

from audioconvert import audio_io, proc
from audioconvert.models import EncodeParams

_LOWPASS_RE = re.compile(
    r"lowpass filter,? transition band:\s*(\d+)\s*Hz\s*-\s*(\d+)\s*Hz", re.IGNORECASE
)
_ENCODE_TIMEOUT_S = 300.0


def lame_cmd(
    params: EncodeParams, *, channels: int, excerpt: bool = False, out: str = "-"
) -> list[str]:
    if params.algo_quality is not None and params.algo_quality < 3:
        raise ValueError("LAME -q below 3 triggers the CBR/ABR regression (F14, D-002)")
    if params.mode == "abr" and params.abr_kbps is None:
        raise ValueError("ABR mode needs abr_kbps")
    if params.mode != "abr" and params.abr_kbps is not None:
        raise ValueError("abr_kbps is only valid for ABR mode")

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
    ]
    if params.mode == "vbr":
        if params.vbr_quality is None:
            raise ValueError("VBR mode needs vbr_quality")
        argv += ["-V", f"{params.vbr_quality:.2f}"]
    elif params.mode == "cbr":
        if params.cbr_kbps is None:
            raise ValueError("CBR mode needs cbr_kbps")
        argv += ["-b", str(params.cbr_kbps), "--cbr"]
    else:
        argv += ["--abr", str(params.abr_kbps)]
    if params.algo_quality is not None:
        argv += ["-q", str(params.algo_quality)]
    if params.lowpass_hz is not None:
        argv += ["--lowpass", f"{params.lowpass_hz / 1000:.3f}"]
    if excerpt:
        argv.append("--noreplaygain")
    if params.strict_iso:
        argv.append("--strictly-enforce-ISO")
    return [*argv, "--nohist", "-", out]


def encode_pcm(pcm_s16le: bytes, params: EncodeParams, channels: int) -> tuple[bytes, str]:
    result = proc.run(
        lame_cmd(params, channels=channels, excerpt=True),
        input=pcm_s16le,
        timeout_s=_ENCODE_TIMEOUT_S,
    )
    return result.stdout, result.stderr_text


def parse_lowpass_hz(stderr: str) -> int | None:
    match = _LOWPASS_RE.search(stderr)
    return int(match.group(1)) if match else None


def cbr128_bytes_est(n_samples: int) -> int:
    frames = -(-n_samples // 1152) + 1
    return -(-(frames * 18_432_000) // 44_100) + 417


def encode_file(
    src: Path,
    out_path: Path,
    params: EncodeParams,
    *,
    channels_out: int,
    mono_from_stereo: bool = False,
    duration_s: float = 0.0,
) -> int:
    decode = audio_io.decode_cmd(src, channels_out=channels_out, mono_from_stereo=mono_from_stereo)
    proc.pipe_chain(
        decode,
        lame_cmd(params, channels=channels_out, out=str(out_path)),
        timeout_s=audio_io.full_timeout_s(duration_s),
    )
    return out_path.stat().st_size
