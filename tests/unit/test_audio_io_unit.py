"""Spec §8.1/§8.4 without running any tool: argv builders and sample conversions."""

from pathlib import Path

import numpy as np
import pytest

from audioconvert import audio_io
from audioconvert.audio_io import (
    decode_cmd,
    full_timeout_s,
    resample,
    to_mono,
    to_s16le_bytes,
)

pytestmark = pytest.mark.unit

SRC = Path("/music/My Album/01 Song.flac")
SWR = (
    "aresample=44100:resampler=swr:filter_size=64:phase_shift=10:cutoff=0.97"
    ":dither_method=triangular"
)
SOXR = "aresample=44100:resampler=soxr:precision=28:dither_method=triangular"
PAN = "pan=mono|c0=0.5*c0+0.5*c1,"


@pytest.fixture(autouse=True)
def swr_chain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Homebrew's ffmpeg has no libsoxr (F9), so swr is the default branch under test."""
    monkeypatch.setattr(audio_io, "_ffmpeg_has_soxr", lambda: False)


def expected(
    af: str, *, ac: str | None, before: list[str] = (), after: list[str] = ()
) -> list[str]:
    argv = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", *before, "-i", str(SRC), *after]
    argv += ["-map", "0:a:0", "-vn", "-sn", "-dn", "-af", af]
    if ac is not None:
        argv += ["-ac", ac]
    return argv + ["-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"]


# --- decode_cmd: the four downmix cases of spec §8.1 ---


def test_stereo_or_multichannel_source_to_stereo() -> None:
    # decode_cmd cannot see the source: a 5.1 source and a stereo one get the same command,
    # and `-ac 2` is FFmpeg's standard downmix for the former and a no-op for the latter.
    assert decode_cmd(SRC, channels_out=2) == expected(SWR, ac="2")


def test_dual_mono_source_to_mono_uses_the_pan_filter() -> None:
    cmd = decode_cmd(SRC, channels_out=1, mono_from_stereo=True)
    assert cmd == expected(PAN + SWR, ac=None)


def test_mono_source_to_mono() -> None:
    assert decode_cmd(SRC, channels_out=1) == expected(SWR, ac="1")


def test_soxr_branch_when_ffmpeg_has_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audio_io, "_ffmpeg_has_soxr", lambda: True)

    assert decode_cmd(SRC, channels_out=2) == expected(SOXR, ac="2")
    assert decode_cmd(SRC, channels_out=1, mono_from_stereo=True) == expected(PAN + SOXR, ac=None)


def test_window_options_surround_the_input() -> None:
    cmd = decode_cmd(SRC, start_s=12.5, dur_s=10.0, channels_out=2)

    assert cmd == expected(SWR, ac="2", before=["-ss", "12.500000"], after=["-t", "10.000000"])
    assert cmd.index("-ss") < cmd.index("-i") < cmd.index("-t")


def test_window_values_have_six_decimals() -> None:
    cmd = decode_cmd(SRC, start_s=1 / 3, dur_s=2, channels_out=2)

    assert cmd[cmd.index("-ss") + 1] == "0.333333"
    assert cmd[cmd.index("-t") + 1] == "2.000000"


def test_start_without_duration_and_back() -> None:
    assert "-t" not in decode_cmd(SRC, start_s=5.0, channels_out=2)
    assert "-ss" not in decode_cmd(SRC, dur_s=5.0, channels_out=2)
    assert "-ss" in decode_cmd(SRC, start_s=0.0, channels_out=2)  # 0 is a value, not "absent"


def test_every_command_has_the_safety_flags() -> None:
    for kwargs in (
        {"channels_out": 2},
        {"channels_out": 1},
        {"channels_out": 1, "mono_from_stereo": True},
    ):
        cmd = decode_cmd(SRC, **kwargs)  # type: ignore[arg-type]
        assert cmd[:5] == ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error"]
        assert cmd[-1] == "pipe:1"
        assert cmd[cmd.index("-f") + 1] == "s16le"
        assert cmd[cmd.index("-c:a") + 1] == "pcm_s16le"
        assert str(SRC) in cmd  # one argv element, spaces and all: there is no shell


@pytest.mark.parametrize("channels_out", [0, 3, 6])
def test_bad_channel_counts_are_rejected(channels_out: int) -> None:
    with pytest.raises(ValueError, match="channels_out"):
        decode_cmd(SRC, channels_out=channels_out)


def test_mono_from_stereo_needs_mono_output() -> None:
    with pytest.raises(ValueError, match="mono_from_stereo"):
        decode_cmd(SRC, channels_out=2, mono_from_stereo=True)


def test_mp3_decode_cmd_matches_spec_8_4() -> None:
    assert audio_io._mp3_decode_cmd(2) == [
        "ffmpeg", "-nostdin", "-v", "error", "-f", "mp3", "-i", "pipe:0", "-map", "0:a:0",
        "-c:a", "pcm_s16le", "-ac", "2", "-ar", "44100", "-f", "s16le", "pipe:1",
    ]  # fmt: skip
    assert audio_io._mp3_decode_cmd(1)[audio_io._mp3_decode_cmd(1).index("-ac") + 1] == "1"
    with pytest.raises(ValueError, match="channels_out"):
        audio_io._mp3_decode_cmd(3)


def test_full_timeout_follows_spec_13() -> None:
    assert full_timeout_s(10) == 120
    assert full_timeout_s(40) == 120
    assert full_timeout_s(100) == 300
    assert audio_io.EXCERPT_TIMEOUT_S == 60


# --- to_s16le_bytes ---


def test_round_trip_is_bit_exact_for_every_int16_value() -> None:
    ints = np.arange(-32768, 32768, dtype="<i2")
    as_float = ints.astype(np.float32) / np.float32(32768.0)

    assert to_s16le_bytes(as_float) == ints.tobytes()
    assert to_s16le_bytes(as_float.astype(np.float64)) == ints.tobytes()


def test_decoded_scaling_is_int16_over_32768() -> None:
    raw = np.array([-32768, -1, 0, 1, 32767], dtype="<i2").tobytes()
    pcm = audio_io._to_float32(raw, 1)

    assert pcm.dtype == np.float32
    assert pcm.shape == (5, 1)
    assert pcm[:, 0].tolist() == [-1.0, -1 / 32768, 0.0, 1 / 32768, 32767 / 32768]
    assert to_s16le_bytes(pcm) == raw


def test_to_s16le_bytes_is_little_endian_and_interleaved() -> None:
    stereo = np.array([[1 / 32768, -2 / 32768], [3 / 32768, 4 / 32768]], dtype=np.float32)

    assert to_s16le_bytes(stereo) == b"\x01\x00\xfe\xff\x03\x00\x04\x00"


def test_to_s16le_bytes_clips_instead_of_wrapping() -> None:
    x = np.array([1.0, 2.0, -1.0, -2.0, 1e9, -1e9], dtype=np.float32)

    ints = np.frombuffer(to_s16le_bytes(x), dtype="<i2")

    assert ints.tolist() == [32767, 32767, -32768, -32768, 32767, -32768]


def test_to_s16le_bytes_rounds_to_nearest() -> None:
    x = np.array([0.4, 0.6, -0.4, -0.6, 1.5, 2.5], dtype=np.float64) / 32768.0

    ints = np.frombuffer(to_s16le_bytes(x), dtype="<i2")

    assert ints.tolist() == [0, 1, 0, -1, 2, 2]  # halves go to even


def test_partial_trailing_frame_is_dropped() -> None:
    raw = np.arange(7, dtype="<i2").tobytes() + b"\x01"  # 3 stereo frames + 3 stray bytes

    assert audio_io._to_float32(raw, 2).shape == (3, 2)
    assert audio_io._to_float32(b"", 2).shape == (0, 2)


# --- to_mono ---


def test_to_mono_averages_channels() -> None:
    x = np.array([[1.0, -1.0], [0.5, 0.25], [0.0, 1.0]], dtype=np.float32)

    mono = to_mono(x)

    assert mono.dtype == np.float32
    assert mono.shape == (3,)
    assert mono.tolist() == [0.0, 0.375, 0.5]


def test_to_mono_of_one_channel_and_of_1d() -> None:
    column = np.array([[0.1], [0.2]], dtype=np.float32)
    flat = np.array([0.1, 0.2], dtype=np.float32)

    assert to_mono(column).tolist() == flat.tolist()
    assert to_mono(flat).tolist() == flat.tolist()
    assert to_mono(flat).shape == (2,)


def test_to_mono_does_not_modify_its_input() -> None:
    x = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)
    before = x.copy()

    to_mono(x)

    assert np.array_equal(x, before)


# --- resample ---


def _tone(freq_hz: float, seconds: float, rate: int, dtype: type[np.floating]) -> np.ndarray:
    t = np.arange(round(seconds * rate)) / rate
    return (0.5 * np.sin(2 * np.pi * freq_hz * t)).astype(dtype)


def _peak_hz(x: np.ndarray, rate: int) -> float:
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.argmax(spectrum) * rate / len(x))


@pytest.mark.parametrize(("from_hz", "to_hz"), [(48000, 44100), (44100, 48000), (96000, 44100)])
def test_resample_length_and_pitch(from_hz: int, to_hz: int) -> None:
    x = _tone(1000.0, 2.0, from_hz, np.float32)

    y = resample(x, from_hz, to_hz)

    assert abs(len(y) - 2 * to_hz) <= 2
    assert _peak_hz(y, to_hz) == pytest.approx(1000.0, abs=1.0)
    assert 0.45 < float(np.max(np.abs(y))) < 0.55


def test_resample_keeps_shape_and_dtype() -> None:
    stereo = np.stack([_tone(440.0, 1.0, 48000, np.float32)] * 2, axis=1)

    out = resample(stereo, 48000, 44100)

    assert out.dtype == np.float32
    assert out.shape[1] == 2
    assert abs(out.shape[0] - 44100) <= 1
    assert np.allclose(out[:, 0], out[:, 1])
    assert resample(stereo.astype(np.float64), 48000, 44100).dtype == np.float64


def test_resample_to_the_same_rate_is_the_identity() -> None:
    x = _tone(440.0, 0.1, 44100, np.float32)

    assert resample(x, 44100, 44100) is x
