"""The canonical chain against real ffmpeg and LAME on generated files (spec §8.1, §8.4)."""

import math
import shutil
from pathlib import Path

import numpy as np
import pytest
from signals import noise, sine, write_wav

from audioconvert import audio_io, proc, tools
from audioconvert.audio_io import (
    decode_mp3_bytes,
    decode_pcm,
    stream_pcm,
    to_mono,
    to_s16le_bytes,
)
from audioconvert.errors import ToolError

pytestmark = [
    pytest.mark.tools,
    pytest.mark.skipif(
        shutil.which("ffmpeg") is None or shutil.which("lame") is None,
        reason="ffmpeg and lame are not installed",
    ),
]

RATE = 44100


def peak_hz(x: np.ndarray, rate: int) -> float:
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.argmax(spectrum) * rate / len(x))


def lag_of(decoded: np.ndarray, reference: np.ndarray, max_lag: int = 2400) -> int:
    """Samples by which `decoded` is late (positive) versus `reference`: FFT cross-correlation."""
    n = min(len(decoded), len(reference), 5 * RATE)
    size = 1 << (2 * n).bit_length()
    corr = np.fft.irfft(
        np.fft.rfft(decoded[:n], size) * np.conj(np.fft.rfft(reference[:n], size)), size
    )
    lags = np.arange(-max_lag, max_lag + 1)
    return int(lags[np.argmax(corr[lags % size])])


# --- the chain itself ---


def test_resampler_choice_follows_the_installed_ffmpeg() -> None:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None
    cmd = audio_io.decode_cmd(Path("x.wav"), channels_out=2)
    audio_filter = cmd[cmd.index("-af") + 1]

    # Homebrew's ffmpeg has no libsoxr (F9), so this normally exercises the swr branch.
    if tools.ffmpeg_has_soxr(ffmpeg):
        assert "resampler=soxr:precision=28" in audio_filter
    else:
        assert "resampler=swr:filter_size=64:phase_shift=10:cutoff=0.97" in audio_filter


def test_48k_24_bit_wav_becomes_44k1_s16_with_the_expected_length(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "hi.wav", sine(440, 2.0, 48000, channels=2), 48000, bits=24)

    pcm = decode_pcm(wav, channels_out=2)

    assert pcm.dtype == np.float32
    assert pcm.shape[1] == 2
    assert abs(len(pcm) - 2 * RATE) <= 1
    assert peak_hz(pcm[:, 0], RATE) == pytest.approx(440.0, abs=1.0)
    assert 0.45 < float(np.max(np.abs(pcm))) < 0.55
    # whole int16 values, so it can go straight to LAME
    ints = pcm * 32768.0
    assert np.array_equal(ints, np.rint(ints))


def test_24_bit_downconversion_is_deterministic(tmp_path: Path) -> None:
    # The triangular dither must not make two decodes of one file differ (analysis vs encode).
    wav = write_wav(tmp_path / "hi.wav", noise(1.0, 48000, channels=2, seed=1), 48000, bits=24)

    assert np.array_equal(decode_pcm(wav, channels_out=2), decode_pcm(wav, channels_out=2))


def test_16_bit_44k1_stereo_decodes_bit_exact(tmp_path: Path) -> None:
    ints = np.random.default_rng(7).integers(-32768, 32768, size=(RATE, 2), dtype=np.int16)
    wav = write_wav(tmp_path / "exact.wav", ints / 32768.0, RATE)

    pcm = decode_pcm(wav, channels_out=2)

    assert pcm.shape == (RATE, 2)
    assert to_s16le_bytes(pcm) == ints.astype("<i2").tobytes()


def test_5_1_source_is_downmixed_to_stereo(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "surround.wav", sine(440, 1.0, RATE, channels=6), RATE)

    pcm = decode_pcm(wav, channels_out=2)

    assert pcm.shape[1] == 2
    assert abs(len(pcm) - RATE) <= 1
    assert float(np.max(np.abs(pcm))) > 0.1


def test_mono_source_stays_mono(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "mono.wav", sine(1000, 1.0, RATE), RATE)

    pcm = decode_pcm(wav, channels_out=1)

    assert pcm.shape == (RATE, 1)
    assert peak_hz(pcm[:, 0], RATE) == pytest.approx(1000.0, abs=1.0)


def test_dual_mono_stereo_source_decodes_to_the_same_mono_signal(tmp_path: Path) -> None:
    tone = sine(500, 1.0, RATE, channels=1)
    wav = write_wav(tmp_path / "dual.wav", np.repeat(tone, 2, axis=1), RATE)
    reference = decode_pcm(write_wav(tmp_path / "mono.wav", tone, RATE), channels_out=1)

    mono = decode_pcm(wav, channels_out=1, mono_from_stereo=True)

    assert mono.shape == reference.shape == (RATE, 1)
    assert np.max(np.abs(mono - reference)) <= 1 / 32768  # at most one LSB


def test_mono_from_stereo_is_the_channel_mean(tmp_path: Path) -> None:
    left_only = np.zeros((RATE, 2))
    left_only[:, 0] = 0.5
    wav = write_wav(tmp_path / "left.wav", left_only, RATE)

    mono = decode_pcm(wav, channels_out=1, mono_from_stereo=True)

    assert np.allclose(mono, 0.25, atol=1 / 32768)


def test_window_decode_matches_the_same_part_of_the_full_decode(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "long.wav", noise(3.0, RATE, channels=2, seed=3), RATE)
    full = decode_pcm(wav, channels_out=2)

    part = decode_pcm(wav, start_s=1.0, dur_s=0.5, channels_out=2)

    assert abs(len(part) - RATE // 2) <= 1
    assert lag_of(part[:, 0], full[RATE : RATE + RATE // 2, 0], max_lag=50) == 0
    assert np.max(np.abs(part[: RATE // 2 - 1] - full[RATE : RATE + RATE // 2 - 1])) <= 1 / 32768


def test_decode_failure_is_a_tool_error(tmp_path: Path) -> None:
    junk = tmp_path / "junk.wav"
    junk.write_bytes(b"not audio at all" * 100)

    with pytest.raises(ToolError):
        decode_pcm(junk, channels_out=2)
    with pytest.raises(ToolError):
        decode_pcm(tmp_path / "missing.wav", channels_out=2)


# --- stream_pcm ---


@pytest.mark.parametrize("seconds", [0.5, 1.0, 3.0, 3.4, 5.9])
def test_stream_block_count_is_ceil_of_the_duration(tmp_path: Path, seconds: float) -> None:
    wav = write_wav(tmp_path / "s.wav", sine(440, seconds, RATE, channels=2), RATE)

    blocks = list(stream_pcm(wav, channels_out=2, timeout_s=60))

    assert len(blocks) == math.ceil(seconds)
    assert all(b.shape == (RATE, 2) for b in blocks[:-1])
    assert 0 < len(blocks[-1]) <= RATE
    assert sum(len(b) for b in blocks) == round(seconds * RATE)


def test_stream_blocks_join_into_the_full_decode(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "s.wav", noise(2.5, 48000, channels=2, seed=5), 48000, bits=24)

    streamed = np.concatenate(list(stream_pcm(wav, channels_out=2, timeout_s=60)))

    assert np.array_equal(streamed, decode_pcm(wav, channels_out=2))
    assert streamed.dtype == np.float32


def test_stream_in_mono_from_stereo(tmp_path: Path) -> None:
    both = np.repeat(sine(300, 2.2, RATE), 2, axis=1)
    wav = write_wav(tmp_path / "d.wav", both, RATE)

    blocks = list(stream_pcm(wav, channels_out=1, mono_from_stereo=True, timeout_s=60))

    assert [b.shape[1] for b in blocks] == [1, 1, 1]
    assert sum(len(b) for b in blocks) == round(2.2 * RATE)


def test_stream_can_be_abandoned_early(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "s.wav", sine(440, 4.0, RATE), RATE)
    stream = stream_pcm(wav, channels_out=1, timeout_s=60)

    assert next(stream).shape == (RATE, 1)
    stream.close()  # kills ffmpeg; must return promptly


def test_stream_of_a_bad_file_raises_a_tool_error(tmp_path: Path) -> None:
    junk = tmp_path / "junk.wav"
    junk.write_bytes(b"x" * 500)

    with pytest.raises(ToolError):
        list(stream_pcm(junk, channels_out=2, timeout_s=60))


# --- decode_mp3_bytes ---


def lame_to_stdout(pcm: np.ndarray, channels: int) -> bytes:
    """An excerpt-style encode: raw PCM in, MP3 on stdout, so no Xing/LAME tag (F5)."""
    cmd = [
        "lame", "-r", "-s", "44.1", "--bitwidth", "16", "--signed", "--little-endian",
        "-m", "m" if channels == 1 else "j", "--resample", "44.1", "-V", "5", "-q", "4",
        "--noreplaygain", "--nohist", "-", "-",
    ]  # fmt: skip
    return proc.run(cmd, input=to_s16le_bytes(pcm), timeout_s=60).stdout


@pytest.mark.parametrize("channels", [1, 2])
def test_mp3_bytes_decode_comes_back_1105_samples_late(channels: int) -> None:
    source = noise(4.0, RATE, channels=channels, amplitude=0.3, seed=11)
    source = source.astype(np.float32)
    mp3 = lame_to_stdout(source, channels)

    decoded = decode_mp3_bytes(mp3, channels_out=channels)

    assert decoded.dtype == np.float32
    assert decoded.shape[1] == channels
    # F5: no gapless trimming without a tag, so we get delay in front and padding behind.
    assert lag_of(to_mono(decoded), to_mono(source)) == 1105
    assert len(decoded) > len(source) + 1105


def test_mp3_bytes_decode_can_force_mono_from_a_stereo_stream() -> None:
    source = noise(3.0, RATE, channels=2, amplitude=0.3, seed=12).astype(np.float32)
    mp3 = lame_to_stdout(source, 2)

    assert decode_mp3_bytes(mp3, channels_out=1).shape[1] == 1


def test_garbage_mp3_bytes_raise_a_tool_error() -> None:
    with pytest.raises(ToolError):
        decode_mp3_bytes(b"this is not an mp3 stream" * 400, channels_out=2)
