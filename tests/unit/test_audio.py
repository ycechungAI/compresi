"""Audio building blocks: LAME argv, error hierarchy, gate rule (spec §8.4, §7.6)."""

import pytest

from audioconvert.classify.gate import decide
from audioconvert.classify.labels import AUDIOSET_LABELS, MUSIC_ANCHORS, SPEECH_ANCHORS
from audioconvert.config import Settings
from audioconvert.encode.lame import cbr128_bytes_est, lame_cmd, parse_lowpass_hz
from audioconvert.models import EncodeParams, ProbeInfo, WindowScore

pytestmark = pytest.mark.unit


def _probe(**kw: object) -> ProbeInfo:
    base = dict(
        container="wav",
        codec_name="pcm_s16le",
        duration_s=60.0,
        sample_rate_hz=44100,
        channels=2,
        bit_rate_bps=None,
        has_video=False,
        is_lossless=True,
        tags={},
    )
    base.update(kw)
    return ProbeInfo(**base)  # type: ignore[arg-type]


def _win(music: float, speech: float, silent: bool = False) -> WindowScore:
    return WindowScore(0.0, music, speech, silent, ())


def test_labels_are_vendored_and_anchors_exist() -> None:
    assert len(AUDIOSET_LABELS) == 527
    assert len(set(AUDIOSET_LABELS)) == 527
    assert all(label in AUDIOSET_LABELS for label in (*MUSIC_ANCHORS, *SPEECH_ANCHORS))


@pytest.mark.parametrize(
    ("windows", "expected"),
    [
        ((_win(0.9, 0.0),), "music"),
        ((_win(0.1, 0.9),), "not_music"),
        ((_win(0.9, 0.0), _win(0.4, 0.0)), "uncertain"),
    ],
)
def test_decision_rule(windows: tuple[WindowScore, ...], expected: str) -> None:
    result = decide(_probe(), windows, Settings(), False, "ced-mini")
    assert result.decision.value == expected


def test_all_silent_is_not_music() -> None:
    result = decide(_probe(), (_win(0.0, 0.0, silent=True),), Settings(), False, "ced-mini")
    assert result.reasons == ("silent",)


def test_spoken_prior_raises_the_threshold() -> None:
    windows = (_win(0.9, 0.0), _win(0.9, 0.0), _win(0.2, 0.0))  # music_ratio 0.667
    assert decide(_probe(), windows, Settings(), False, "ced-mini").decision.value == "music"
    result = decide(_probe(), windows, Settings(), True, "ced-mini")
    assert result.decision.value == "uncertain"
    assert "spoken_prior" in result.reasons


def test_lame_argv_vbr_cbr_abr() -> None:
    vbr = EncodeParams("vbr", 5.5, None, "j", 16538, 4)
    assert lame_cmd(vbr, channels=2, excerpt=True) == [
        "lame",
        "-r",
        "-s",
        "44.1",
        "--bitwidth",
        "16",
        "--signed",
        "--little-endian",
        "-m",
        "j",
        "--resample",
        "44.1",
        "-V",
        "5.50",
        "-q",
        "4",
        "--lowpass",
        "16.538",
        "--noreplaygain",
        "--nohist",
        "-",
        "-",
    ]
    cbr = EncodeParams("cbr", None, 128, "m", None, 4)
    argv = lame_cmd(cbr, channels=1)
    assert "-b" in argv and "128" in argv and "--cbr" in argv and "-m" in argv
    abr = EncodeParams("abr", None, None, "j", 16538, 4, abr_kbps=128)
    assert "--abr" in lame_cmd(abr, channels=2)


def test_lame_rejects_regressed_quality_and_bad_abr() -> None:
    with pytest.raises(ValueError):
        lame_cmd(EncodeParams("vbr", 5.0, None, "j", None, 2), channels=2)
    with pytest.raises(ValueError):
        lame_cmd(EncodeParams("abr", None, None, "j", None, 4), channels=2)
    with pytest.raises(ValueError):
        lame_cmd(EncodeParams("vbr", 5.0, None, "j", None, 4, abr_kbps=128), channels=2)


def test_lowpass_parser_uses_the_lower_edge() -> None:
    stderr = "Using polyphase lowpass filter, transition band: 16538 Hz - 17071 Hz"
    assert parse_lowpass_hz(stderr) == 16538
    assert parse_lowpass_hz("nothing") is None


def test_cbr128_estimate_matches_f13() -> None:
    assert cbr128_bytes_est(1_323_000) == 481_071


def test_align_recovers_positive_lame_lag_and_handles_silent_intro() -> None:
    import numpy as np

    from audioconvert.quality.align import DEFAULT_LAME_LAG, align

    rng = np.random.default_rng(42)
    ref = np.zeros((44_100 * 8, 2), dtype=np.float32)
    ref[44_100 * 5 + 22_050 :] = rng.normal(0.0, 0.2, (44_100 * 2 + 22_050, 2)).astype(np.float32)
    deg = np.concatenate(
        [
            np.zeros((DEFAULT_LAME_LAG, 2), dtype=np.float32),
            ref,
            np.zeros((695, 2), dtype=np.float32),
        ]
    )
    aligned = align(deg, ref)
    assert aligned.shape == ref.shape
    assert np.allclose(aligned, ref, atol=1e-6)


def test_align_handles_1d_mono_and_silent_excerpt() -> None:
    import numpy as np

    from audioconvert.quality.align import DEFAULT_LAME_LAG, align

    rng = np.random.default_rng(7)
    mono = rng.normal(0.0, 0.1, 44_100 * 2).astype(np.float32)
    delayed = np.concatenate([np.zeros(DEFAULT_LAME_LAG, dtype=np.float32), mono])
    assert np.allclose(align(delayed, mono), mono, atol=1e-6)

    silent = np.zeros((44_100, 2), dtype=np.float32)
    silent_deg = np.zeros((44_100 + DEFAULT_LAME_LAG, 2), dtype=np.float32)
    assert align(silent_deg, silent).shape == silent.shape
