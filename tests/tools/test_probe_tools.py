"""probe() against the real ffprobe on generated files (spec §7.2)."""

import shutil
from pathlib import Path

import pytest
from signals import noise, sine, write_wav

from audioconvert.errors import ProbeError
from audioconvert.probe import probe

pytestmark = [
    pytest.mark.tools,
    pytest.mark.skipif(shutil.which("ffprobe") is None, reason="ffprobe not installed"),
]


def test_probe_a_generated_stereo_wav(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "tone.wav", sine(440, 1.5, 44100, channels=2), 44100)

    info = probe(wav)

    assert info.container == "wav"
    assert info.codec_name == "pcm_s16le"
    assert info.duration_s == pytest.approx(1.5, abs=0.01)
    assert (info.sample_rate_hz, info.channels) == (44100, 2)
    assert info.bit_rate_bps == 44100 * 2 * 16
    assert info.has_video is False
    assert info.is_lossless is True


def test_probe_a_mono_24_bit_48k_wav(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "mono.wav", noise(1.0, 48000), 48000, bits=24)

    info = probe(wav)

    assert (info.codec_name, info.sample_rate_hz, info.channels) == ("pcm_s24le", 48000, 1)
    assert info.duration_s == pytest.approx(1.0, abs=0.01)


def test_probe_a_text_file_is_probe_failed(tmp_path: Path) -> None:
    text = tmp_path / "notes.flac"
    text.write_text("this is not audio\n" * 100)

    with pytest.raises(ProbeError) as info:
        probe(text)

    assert info.value.reason == "probe_failed"


def test_probe_an_empty_audio_file_is_probe_failed(tmp_path: Path) -> None:
    # ffprobe trusts the extension and reports a flac stream with rate 0, channels 0, no duration.
    empty = tmp_path / "empty.flac"
    empty.write_bytes(b"")

    with pytest.raises(ProbeError) as info:
        probe(empty)

    assert info.value.reason == "probe_failed"


def test_probe_junk_with_an_unknown_extension_is_rejected(tmp_path: Path) -> None:
    junk = tmp_path / "data.bin"
    junk.write_bytes(bytes(range(256)) * 40)

    with pytest.raises(ProbeError) as info:
        probe(junk)

    # Depending on the ffprobe build, junk either fails outright or sniffs as a non-audio format.
    assert info.value.reason in {"probe_failed", "no_audio_stream"}


def test_probe_a_missing_file_is_probe_failed(tmp_path: Path) -> None:
    with pytest.raises(ProbeError) as info:
        probe(tmp_path / "gone.flac")

    assert info.value.reason == "probe_failed"


def test_probe_a_truncated_wav_still_reports_what_it_can(tmp_path: Path) -> None:
    wav = write_wav(tmp_path / "cut.wav", sine(440, 2.0, 44100), 44100)
    wav.write_bytes(wav.read_bytes()[: 44 + 4410])  # header plus 0.05 s of samples

    info = probe(wav)

    assert info.sample_rate_hz == 44100
    assert 0 < info.duration_s < 2.0
