"""Spec §7.2: parsing ffprobe JSON (captures in tests/fixtures/ffprobe) and probe() plumbing."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from audioconvert import probe as probe_module
from audioconvert import proc
from audioconvert.errors import MissingToolError, ProbeError, ToolError
from audioconvert.probe import LOSSLESS_CODECS, parse_ffprobe_json, probe

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).parent.parent / "fixtures" / "ffprobe"


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text())
    return data


def reason_of(data: dict[str, Any]) -> str:
    with pytest.raises(ProbeError) as info:
        parse_ffprobe_json(data)
    return info.value.reason


# --- the eight spec cases ---


def test_flac() -> None:
    info = parse_ffprobe_json(load("flac"))

    assert info.container == "flac"
    assert info.codec_name == "flac"
    assert info.duration_s == 2.0
    assert (info.sample_rate_hz, info.channels) == (44100, 2)
    assert info.bit_rate_bps == 157440  # FLAC has no stream bit_rate: the format's is used
    assert info.has_video is False
    assert info.is_lossless is True
    assert info.tags["title"] == "Test Song"
    assert info.tags["track"] == "3/12"


def test_mp3_vbr_uses_the_stream_bit_rate() -> None:
    info = parse_ffprobe_json(load("mp3_vbr"))

    assert (info.container, info.codec_name) == ("mp3", "mp3")
    assert info.bit_rate_bps == 35945  # the stream's, not the format's 36960
    assert info.is_lossless is False
    assert info.has_video is False


def test_m4a_with_cover_art_is_not_video() -> None:
    data = load("m4a_cover")
    assert [s["codec_type"] for s in data["streams"]] == ["audio", "video"]
    assert data["streams"][1]["disposition"]["attached_pic"] == 1

    info = parse_ffprobe_json(data)

    assert info.has_video is False
    assert info.codec_name == "aac"
    assert info.container == "mov,mp4,m4a,3gp,3g2,mj2"
    assert info.tags["genre"] == "Podcast"
    assert info.is_lossless is False


def test_mp4_with_real_video_is_video() -> None:
    data = load("mp4_video")
    assert data["streams"][0]["codec_type"] == "video"  # the audio stream is not first

    info = parse_ffprobe_json(data)

    assert info.has_video is True
    assert (info.codec_name, info.sample_rate_hz, info.channels) == ("aac", 44100, 1)
    assert info.bit_rate_bps == 69734  # the audio stream's, not the video's 30980


def test_opus() -> None:
    info = parse_ffprobe_json(load("opus"))

    assert (info.codec_name, info.sample_rate_hz, info.channels) == ("opus", 48000, 2)
    assert info.duration_s == pytest.approx(2.0065)
    assert info.bit_rate_bps == 73943
    assert info.is_lossless is False


def test_5_1_wav_is_pcm_and_lossless() -> None:
    info = parse_ffprobe_json(load("wav_51"))

    assert (info.container, info.codec_name, info.channels) == ("wav", "pcm_s16le", 6)
    assert info.is_lossless is True
    assert info.bit_rate_bps == 4233600


def test_file_without_audio_is_rejected() -> None:
    data = load("mp4_no_audio")
    assert [s["codec_type"] for s in data["streams"]] == ["video"]

    assert reason_of(data) == "no_audio_stream"


def test_missing_duration_is_rejected() -> None:
    data = load("flac_no_duration")
    assert "duration" not in data["format"]
    assert "duration" not in data["streams"][0]

    assert reason_of(data) == "no_duration"


# --- duration rules ---


def test_stream_duration_wins_over_format_duration() -> None:
    data = load("flac")
    data["format"]["duration"] = "99.000000"

    assert parse_ffprobe_json(data).duration_s == 2.0


def test_format_duration_is_used_when_the_stream_has_none() -> None:
    data = load("flac")
    del data["streams"][0]["duration"]
    data["format"]["duration"] = "3.500000"

    assert parse_ffprobe_json(data).duration_s == 3.5


@pytest.mark.parametrize("value", ["0.000000", "-1.0", "N/A", "", "nan", "inf", None, "abc"])
def test_unusable_durations_are_no_duration(value: Any) -> None:
    data = load("flac")
    data["streams"][0]["duration"] = value
    data["format"]["duration"] = value

    assert reason_of(data) == "no_duration"


# --- stream selection, tags, bit rate ---


def test_first_audio_stream_is_used() -> None:
    data = load("flac")
    second = copy.deepcopy(data["streams"][0])
    second.update(index=1, codec_name="mp3", channels=1, sample_rate="22050")
    data["streams"].append(second)

    info = parse_ffprobe_json(data)

    assert (info.codec_name, info.channels, info.sample_rate_hz) == ("flac", 2, 44100)


def test_stream_tags_override_format_tags_and_keys_are_lower_cased() -> None:
    data = load("flac")
    data["format"]["tags"] = {"TITLE": "From Format", "ARTIST": "Format Artist"}
    data["streams"][0]["tags"] = {"Title": "From Stream", "REPLAYGAIN_TRACK_GAIN": "-6.5 dB"}

    tags = parse_ffprobe_json(data).tags

    assert tags == {
        "title": "From Stream",
        "artist": "Format Artist",
        "replaygain_track_gain": "-6.5 dB",
    }


def test_video_stream_tags_are_not_merged() -> None:
    info = parse_ffprobe_json(load("mp4_video"))

    assert "handler_name" in info.tags  # from the audio stream: SoundHandler
    assert info.tags["handler_name"] == "SoundHandler"
    assert "mpeg4" not in info.tags.get("encoder", "")


def test_no_tags_gives_an_empty_dict() -> None:
    data = load("wav_51")
    data["format"].pop("tags", None)
    data["streams"][0].pop("tags", None)

    assert parse_ffprobe_json(data).tags == {}


def test_bit_rate_is_none_when_neither_level_has_one() -> None:
    data = load("flac")
    data["format"].pop("bit_rate")

    assert parse_ffprobe_json(data).bit_rate_bps is None


@pytest.mark.parametrize("value", ["N/A", "0", "", None])
def test_unusable_stream_bit_rate_falls_back_to_the_format(value: Any) -> None:
    data = load("mp3_vbr")
    data["streams"][0]["bit_rate"] = value

    assert parse_ffprobe_json(data).bit_rate_bps == 36960


def test_attached_pic_without_disposition_counts_as_video() -> None:
    # Spec: video unless disposition.attached_pic == 1.
    data = load("m4a_cover")
    del data["streams"][1]["disposition"]

    assert parse_ffprobe_json(data).has_video is True


def test_empty_and_streamless_documents() -> None:
    assert reason_of({}) == "no_audio_stream"
    assert reason_of({"streams": [], "format": {}}) == "no_audio_stream"


@pytest.mark.parametrize("key", ["sample_rate", "channels"])
def test_audio_stream_without_rate_or_channels_is_probe_failed(key: str) -> None:
    data = load("flac")
    del data["streams"][0][key]

    assert reason_of(data) == "probe_failed"


def test_junk_with_an_audio_extension_is_probe_failed_not_no_duration() -> None:
    # Real ffprobe output for a text file named x.flac: a flac stream with rate 0, channels 0.
    data = load("flac_no_duration")
    data["streams"][0]["sample_rate"] = "0"
    data["streams"][0]["channels"] = 0

    assert reason_of(data) == "probe_failed"


def test_encrypted_audio_is_undecodable() -> None:
    data = load("m4a_cover")
    data["streams"][0]["codec_tag_string"] = "drms"

    assert reason_of(data) == "undecodable"


# --- lossless table ---


@pytest.mark.parametrize(
    "codec",
    [
        "flac",
        "alac",
        "ape",
        "wavpack",
        "tta",
        "mlp",
        "truehd",
        "dsd_lsbf",
        "dsd_msbf",
        "dsd_lsbf_planar",
        "dsd_msbf_planar",
        "pcm_s16le",
        "pcm_s24be",
        "pcm_f32le",
        "pcm_u8",
    ],
)
def test_lossless_codecs(codec: str) -> None:
    data = load("flac")
    data["streams"][0]["codec_name"] = codec

    assert parse_ffprobe_json(data).is_lossless is True


@pytest.mark.parametrize(
    "codec", ["mp3", "aac", "opus", "vorbis", "wmav2", "mp2", "ac3", "musepack8"]
)
def test_lossy_codecs(codec: str) -> None:
    data = load("flac")
    data["streams"][0]["codec_name"] = codec

    assert parse_ffprobe_json(data).is_lossless is False


def test_lossless_set_matches_spec() -> None:
    assert set(LOSSLESS_CODECS) == {
        "flac",
        "alac",
        "ape",
        "wavpack",
        "tta",
        "mlp",
        "truehd",
        "dsd_lsbf",
        "dsd_msbf",
        "dsd_lsbf_planar",
        "dsd_msbf_planar",
    }


# --- probe(): process plumbing with a stubbed proc.run ---


class StubRun:
    def __init__(self, result: proc.ProcResult | Exception) -> None:
        self.result = result
        self.calls: list[tuple[list[str], float]] = []

    def __call__(
        self, args: Any, *, input: bytes | None = None, timeout_s: float, check: bool = True
    ) -> proc.ProcResult:
        self.calls.append((list(args), timeout_s))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def ffprobe_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe_module.shutil, "which", lambda name: f"/fake/bin/{name}")


def ok(stdout: bytes) -> proc.ProcResult:
    return proc.ProcResult(("ffprobe",), 0, stdout, b"")


def test_probe_runs_the_spec_command_with_a_30_second_limit(
    ffprobe_on_path: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub = StubRun(ok(json.dumps(load("flac")).encode()))
    monkeypatch.setattr(proc, "run", stub)

    info = probe(Path("/music/a.flac"))

    assert info.codec_name == "flac"
    assert stub.calls == [
        (
            [
                "ffprobe",
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                "/music/a.flac",
            ],
            30.0,
        )
    ]


def test_probe_turns_an_ffprobe_failure_into_probe_failed(
    ffprobe_on_path: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    error = ToolError(["ffprobe"], 1, "x.flac: Invalid data found when processing input")
    monkeypatch.setattr(proc, "run", StubRun(error))

    with pytest.raises(ProbeError) as info:
        probe(Path("x.flac"))

    assert info.value.reason == "probe_failed"
    assert "Invalid data" in info.value.detail


@pytest.mark.parametrize("stdout", [b"", b"not json", b"[1, 2]", b'"text"'])
def test_probe_rejects_output_that_is_not_a_json_object(
    stdout: bytes, ffprobe_on_path: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proc, "run", StubRun(ok(stdout)))

    with pytest.raises(ProbeError) as info:
        probe(Path("x.flac"))

    assert info.value.reason == "probe_failed"


def test_probe_reports_parse_reasons(
    ffprobe_on_path: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proc, "run", StubRun(ok(json.dumps(load("mp4_no_audio")).encode())))

    with pytest.raises(ProbeError) as info:
        probe(Path("silent.mp4"))

    assert info.value.reason == "no_audio_stream"


@pytest.mark.parametrize("name", ["song.m4p", "SONG.M4P"])
def test_probe_rejects_m4p_without_running_ffprobe(
    name: str, ffprobe_on_path: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub = StubRun(ok(b"{}"))
    monkeypatch.setattr(proc, "run", stub)

    with pytest.raises(ProbeError) as info:
        probe(Path(name))

    assert info.value.reason == "undecodable"
    assert stub.calls == []


def test_probe_without_ffprobe_is_a_missing_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe_module.shutil, "which", lambda name: None)
    stub = StubRun(ok(b"{}"))
    monkeypatch.setattr(proc, "run", stub)

    with pytest.raises(MissingToolError):
        probe(Path("a.flac"))

    assert stub.calls == []
