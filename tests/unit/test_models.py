"""Spec §6 and §17: model shapes, enum values, REFERENCE_PARAMS and the exception hierarchy."""

import dataclasses
import pickle
import typing
from pathlib import Path

import pytest

from audioconvert import errors, models
from audioconvert.models import (
    ABR_KBPS,
    LAME_Q,
    REFERENCE_PARAMS,
    AnalysisResult,
    CandidateEval,
    Classification,
    Decision,
    EncodeParams,
    Excerpt,
    FileResult,
    OptimizeResult,
    ProbeInfo,
    SourceFile,
    Status,
    ValidationReport,
    WindowScore,
)

pytestmark = pytest.mark.unit

# Field names in spec §6 order. A rename or reorder in models.py must be a spec change.
SPEC_FIELDS: dict[type, tuple[str, ...]] = {
    SourceFile: ("path", "rel_path", "size_bytes", "mtime_ns"),
    ProbeInfo: (
        "container",
        "codec_name",
        "duration_s",
        "sample_rate_hz",
        "channels",
        "bit_rate_bps",
        "has_video",
        "is_lossless",
        "tags",
    ),
    WindowScore: ("start_s", "music", "speech", "silent", "top_labels"),
    Classification: (
        "decision",
        "music_ratio",
        "speech_ratio",
        "windows",
        "reasons",
        "backend",
        "label_means",
    ),
    EncodeParams: (
        "mode",
        "vbr_quality",
        "cbr_kbps",
        "channel_mode",
        "lowpass_hz",
        "algo_quality",
        "strict_iso",
        "abr_kbps",
    ),
    AnalysisResult: (
        "duration_s",
        "n_samples",
        "channels",
        "rms_db",
        "flux",
        "hf_ratio",
        "side_db",
        "side_ratio_db",
        "is_dual_mono",
        "peak_dbfs",
        "crest_db",
    ),
    Excerpt: ("core_start_s", "core_dur_s", "roll_s", "reason"),
    CandidateEval: (
        "params",
        "excerpt_bytes",
        "q",
        "dq",
        "hf_lsd_db",
        "stereo_dev_db",
        "passed",
        "fail_reasons",
    ),
    OptimizeResult: (
        "chosen",
        "reference",
        "evaluations",
        "reference_lowpass_hz",
        "fallback",
        "predicted_v",
        "vbr_v",
    ),
    ValidationReport: ("ok", "problems", "frames", "duration_s", "decoded_samples"),
    FileResult: (
        "source",
        "status",
        "probe",
        "classification",
        "out_path",
        "out_bytes",
        "audio_bytes",
        "cbr128_bytes_est",
        "optimize",
        "validation",
        "error",
        "elapsed_s",
    ),
}


def _sample_source() -> SourceFile:
    return SourceFile(Path("/music/a.flac"), Path("a.flac"), 1234, 5678)


def _sample_window() -> WindowScore:
    return WindowScore(0.0, 0.9, 0.01, False, (("Music", 0.9),))


def _sample_eval() -> CandidateEval:
    return CandidateEval(REFERENCE_PARAMS, 100, (4.0,), (0.0,), (None,), (None,), True, ())


@pytest.mark.parametrize(
    ("cls", "names"), SPEC_FIELDS.items(), ids=lambda v: getattr(v, "__name__", "")
)
def test_field_names_and_order_match_spec(cls: type, names: tuple[str, ...]) -> None:
    assert tuple(f.name for f in dataclasses.fields(cls)) == names


@pytest.mark.parametrize("cls", SPEC_FIELDS)
def test_every_model_is_frozen_and_slotted(cls: type) -> None:
    params = cls.__dataclass_params__  # type: ignore[attr-defined]
    assert params.frozen is True
    assert hasattr(cls, "__slots__")


def test_frozen_instances_cannot_be_modified() -> None:
    source = _sample_source()
    with pytest.raises(dataclasses.FrozenInstanceError):
        source.size_bytes = 1  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        REFERENCE_PARAMS.cbr_kbps = 192  # type: ignore[misc]
    with pytest.raises((AttributeError, TypeError)):
        source.extra = 1  # type: ignore[attr-defined]


def test_nested_models_are_frozen_too() -> None:
    result = FileResult(
        source=_sample_source(),
        status=Status.PLANNED,
        probe=None,
        classification=None,
        out_path=None,
        out_bytes=None,
        audio_bytes=None,
        cbr128_bytes_est=None,
        optimize=None,
        validation=None,
        error=None,
        elapsed_s=0.0,
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.source.mtime_ns = 0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.status = Status.ERROR  # type: ignore[misc]


def test_decision_values() -> None:
    assert {d.name: d.value for d in Decision} == {
        "MUSIC": "music",
        "NOT_MUSIC": "not_music",
        "UNCERTAIN": "uncertain",
    }


def test_status_values() -> None:
    assert {s.name: s.value for s in Status} == {
        "CONVERTED": "converted",
        "MP3_OPTIMIZED": "mp3_optimized",
        "MP3_PASSTHROUGH": "mp3_passthrough",
        "SKIPPED_NOT_MUSIC": "skipped_not_music",
        "SKIPPED_UNCERTAIN": "skipped_uncertain",
        "SKIPPED_NOT_AUDIO": "skipped_not_audio",
        "SKIPPED_VIDEO": "skipped_video",
        "SKIPPED_UP_TO_DATE": "skipped_up_to_date",
        "SKIPPED_DUPLICATE_TARGET": "skipped_duplicate_target",
        "PLANNED": "planned",
        "ERROR": "error",
        "IMAGE_COMPRESSED": "image_compressed",
        "IMAGE_OPTIMIZED": "image_optimized",
        "IMAGE_PASSTHROUGH": "image_passthrough",
        "SKIPPED_NOT_IMAGE": "skipped_not_image",
        "SKIPPED_ANIMATED_IMAGE": "skipped_animated_image",
        "PDF_COMPRESSED": "pdf_compressed",
        "PDF_PASSTHROUGH": "pdf_passthrough",
        "SKIPPED_NOT_PDF": "skipped_not_pdf",
        "SKIPPED_ENCRYPTED_PDF": "skipped_encrypted_pdf",
        "VIDEO_COMPRESSED": "video_compressed",
        "SKIPPED_NOT_VIDEO": "skipped_not_video",
    }


def test_enums_behave_as_strings() -> None:
    # The manifest and JSON report store these values directly.
    assert Status.CONVERTED == "converted"
    assert f"{Decision.NOT_MUSIC}" == "not_music"
    assert Status("skipped_video") is Status.SKIPPED_VIDEO


def test_lame_q_is_four() -> None:
    # D-001, D-002: every encode, the reference included, uses -q 4.
    assert LAME_Q == 4
    assert models.LAME_Q == LAME_Q


def test_reference_params_values() -> None:
    expected = EncodeParams(
        mode="cbr",
        vbr_quality=None,
        cbr_kbps=128,
        channel_mode="j",
        lowpass_hz=None,
        algo_quality=LAME_Q,
        strict_iso=False,
    )
    assert expected == REFERENCE_PARAMS
    assert REFERENCE_PARAMS.algo_quality == 4


def test_abr_constant_and_encode_params_fields() -> None:
    # D-011: ABR 128 is the one extra candidate; abr_kbps is set iff mode == "abr".
    assert ABR_KBPS == 128
    assert typing.get_args(typing.get_type_hints(EncodeParams)["mode"]) == ("vbr", "cbr", "abr")
    abr = EncodeParams("abr", None, None, "j", 16538, LAME_Q, abr_kbps=ABR_KBPS)
    assert abr.abr_kbps == 128
    assert REFERENCE_PARAMS.abr_kbps is None
    assert EncodeParams("vbr", 5.0, None, "j", 16538, LAME_Q).abr_kbps is None


def test_excerpt_reasons_include_quiet() -> None:
    # D-012
    reasons = typing.get_args(typing.get_type_hints(Excerpt)["reason"])
    assert reasons == ("hardest", "loudest", "quiet", "spread", "whole", "holdout")


def test_optimize_result_keeps_the_vbr_v_last() -> None:
    # D-011: the predictor still learns the VBR threshold when ABR or the reference ships.
    names = [f.name for f in dataclasses.fields(OptimizeResult)]
    assert names[-2:] == ["predicted_v", "vbr_v"]
    assert OptimizeResult.__dataclass_fields__["vbr_v"].default is dataclasses.MISSING


def test_encode_params_strict_iso_defaults_to_false() -> None:
    params = EncodeParams("vbr", 5.0, None, "j", 16538, LAME_Q)
    assert params.strict_iso is False


def test_models_with_collections_compare_by_value() -> None:
    assert _sample_eval() == _sample_eval()
    assert _sample_window() == _sample_window()


def test_tool_check_is_still_available() -> None:
    row = models.ToolCheck("ffmpeg", True, True, "9.0", "")
    assert row.warn is False
    with pytest.raises(dataclasses.FrozenInstanceError):
        row.found = False  # type: ignore[misc]


# --- errors.py (spec §17) ---


def test_exception_hierarchy() -> None:
    for cls in (
        errors.MissingToolError,
        errors.ToolError,
        errors.ProbeError,
        errors.AlignmentError,
        errors.ValidationError,
        errors.ClassifierError,
    ):
        assert issubclass(cls, errors.AudioconvertError)
    assert issubclass(errors.AudioconvertError, Exception)


def test_tool_error_carries_command_returncode_and_stderr() -> None:
    err = errors.ToolError(["/opt/homebrew/bin/lame", "-b", "128"], 1, "bad input\n")
    assert err.argv == ("/opt/homebrew/bin/lame", "-b", "128")
    assert err.returncode == 1
    assert err.stderr_tail == "bad input\n"
    assert str(err) == "lame exited with 1: bad input"


def test_tool_error_without_returncode_reads_as_failure() -> None:
    err = errors.ToolError(["ffmpeg"], None, "timed out after 5.0 s")
    assert err.returncode is None
    assert str(err) == "ffmpeg failed: timed out after 5.0 s"


def test_tool_error_survives_pickling() -> None:
    # Worker processes hand exceptions back to the pool's parent through pickle.
    err = pickle.loads(pickle.dumps(errors.ToolError(["lame", "-"], 2, "boom")))
    assert isinstance(err, errors.ToolError)
    assert (err.argv, err.returncode, err.stderr_tail) == (("lame", "-"), 2, "boom")


def test_probe_error_carries_reason() -> None:
    err = errors.ProbeError("no_audio_stream", "only a video stream")
    assert err.reason == "no_audio_stream"
    assert str(err) == "no_audio_stream: only a video stream"
    assert str(errors.ProbeError("probe_failed")) == "probe_failed"
    again = pickle.loads(pickle.dumps(err))
    assert (again.reason, again.detail) == ("no_audio_stream", "only a video stream")
