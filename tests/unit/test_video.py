"""Video discovery, convertpsp pipeline, manifest caching, and runner routing tests."""

from pathlib import Path

import pytest
from rich.console import Console

from audioconvert import report, runner
from audioconvert.config import Settings, settings_hash
from audioconvert.discovery import DiscoveryStats, discover
from audioconvert.errors import ProbeError
from audioconvert.models import SourceFile, Status, VideoFileResult
from audioconvert.video import pipeline as video_pipeline

pytestmark = pytest.mark.unit


def _tree(tmp_path: Path) -> Path:
    folder = tmp_path / "library"
    folder.mkdir()
    (folder / "movie.mkv").write_bytes(b"vid" * 100)
    (folder / "clip.mp4").write_bytes(b"mp4" * 100)
    (folder / "doc.pdf").write_bytes(b"%PDF-1.4\n" + b"x" * 50)
    (folder / "photo.jpg").write_bytes(b"img" * 10)
    (folder / "song.flac").write_bytes(b"aud" * 10)
    (folder / "notes.txt").write_bytes(b"txt" * 10)
    nested = folder / "sub"
    nested.mkdir()
    (nested / "anime.AVI").write_bytes(b"avi" * 100)
    return folder


def _names(folder: Path, media: str, recursive: bool = False) -> set[str]:
    found = list(
        discover(
            folder,
            recursive=recursive,
            follow_symlinks=False,
            probe_all=False,
            stats=DiscoveryStats(),
            media=media,
        )
    )
    return {f.rel_path.as_posix() for f in found}


def test_video_mode_only_yields_videos(tmp_path: Path) -> None:
    assert _names(_tree(tmp_path), "video", recursive=True) == {
        "movie.mkv",
        "clip.mp4",
        "sub/anime.AVI",
    }


def test_auto_mode_yields_images_pdfs_audio_and_videos(tmp_path: Path) -> None:
    assert _names(_tree(tmp_path), "auto", recursive=True) == {
        "movie.mkv",
        "clip.mp4",
        "sub/anime.AVI",
        "doc.pdf",
        "photo.jpg",
        "song.flac",
    }


def test_video_settings_affect_hash() -> None:
    base = Settings(media="video")
    assert settings_hash(base) != settings_hash(Settings(media="video", video_resolution="720pw"))
    assert settings_hash(base) != settings_hash(Settings(media="video", video_burn_subtitles=False))
    assert settings_hash(base) != settings_hash(Settings(media="video", video_crf=20))


def test_video_profile_respects_effort_and_overrides() -> None:
    assert video_pipeline.video_profile(Settings(effort="fast")) == ("fast", 26)
    assert video_pipeline.video_profile(Settings(effort="normal")) == ("slow", 24)
    assert video_pipeline.video_profile(Settings(effort="max")) == ("slower", 26)
    assert video_pipeline.video_profile(
        Settings(effort="normal", video_preset="medium", video_crf=21)
    ) == ("medium", 21)


def test_resolution_presets_match_convertpsp() -> None:
    assert video_pipeline.RESOLUTION_PRESETS["psp"][:2] == (480, 272)
    assert video_pipeline.RESOLUTION_PRESETS["480pw"][:2] == (854, 480)
    assert video_pipeline.RESOLUTION_PRESETS["480p"][:2] == (640, 480)
    assert video_pipeline.RESOLUTION_PRESETS["480pd"][:2] == (720, 480)
    assert video_pipeline.RESOLUTION_PRESETS["720p"][:2] == (960, 720)
    assert video_pipeline.RESOLUTION_PRESETS["720pw"][:2] == (1280, 720)


def test_compute_parts_splitting() -> None:
    assert video_pipeline.compute_parts(3600.0, 120.0) == [(0.0, None)]
    assert video_pipeline.compute_parts(10000.0, 0.0) == [(0.0, None)]
    parts = video_pipeline.compute_parts(10800.0, 120.0)
    assert len(parts) == 2
    assert parts[0] == (0.0, 5400.0)
    assert parts[1] == (5400.0, 5400.0)


def test_effective_max_part_minutes_by_resolution() -> None:
    assert video_pipeline.effective_max_part_minutes(Settings(video_resolution="psp")) == 120.0
    for res in ("480p", "480pw", "480pd", "720p", "720pw"):
        assert video_pipeline.effective_max_part_minutes(Settings(video_resolution=res)) == 0.0
    assert (
        video_pipeline.effective_max_part_minutes(
            Settings(video_resolution="720pw", video_max_part_minutes=60.0)
        )
        == 60.0
    )
    assert (
        video_pipeline.effective_max_part_minutes(
            Settings(video_resolution="psp", video_max_part_minutes=0.0)
        )
        == 0.0
    )


def test_resolve_h264_profile_auto_and_explicit() -> None:
    baseline_probe = video_pipeline.VideoProbe(
        duration_s=10.0,
        has_audio=True,
        subtitles=(),
        video_codec="h264",
        video_profile="Constrained Baseline",
    )
    high_probe = video_pipeline.VideoProbe(
        duration_s=10.0,
        has_audio=True,
        subtitles=(),
        video_codec="h264",
        video_profile="High",
    )
    hevc_probe = video_pipeline.VideoProbe(
        duration_s=10.0,
        has_audio=True,
        subtitles=(),
        video_codec="hevc",
        video_profile="Main 10",
    )
    assert video_pipeline.resolve_h264_profile("auto", baseline_probe) == "baseline"
    assert video_pipeline.resolve_h264_profile("auto", high_probe) == "main"
    assert video_pipeline.resolve_h264_profile("auto", hevc_probe) == "main"
    assert video_pipeline.resolve_h264_profile("main", baseline_probe) == "main"
    assert video_pipeline.resolve_h264_profile("baseline", high_probe) == "baseline"


def test_select_subtitle_prefers_external_then_english_embedded(tmp_path: Path) -> None:
    vid = tmp_path / "ep01.mkv"
    vid.write_bytes(b"x" * 10)
    sub = tmp_path / "ep01.ass"
    sub.write_text("[Script Info]\n")

    choice = video_pipeline.select_subtitle(vid, ())
    assert choice is not None
    assert choice.kind == "external"
    assert choice.path == sub

    sub.unlink()
    embedded = (
        {"index": 2, "codec_name": "ass", "tags": {"language": "jpn"}, "disposition": {}},
        {"index": 3, "codec_name": "subrip", "tags": {"language": "eng"}, "disposition": {}},
    )
    emb_choice = video_pipeline.select_subtitle(vid, embedded)
    assert emb_choice is not None
    assert emb_choice.kind == "embedded_text"
    assert emb_choice.stream_index == 3
    assert emb_choice.subtitle_pos == 1

    # Untagged ('und') tracks (e.g. donghua fansubs 'Below'/'Above') fall back to default track.
    und_only = (
        {
            "index": 4,
            "codec_name": "ass",
            "tags": {"language": "und", "title": "Below"},
            "disposition": {"default": 1, "forced": 1},
        },
        {
            "index": 5,
            "codec_name": "ass",
            "tags": {"language": "und", "title": "Above"},
            "disposition": {"default": 0, "forced": 0},
        },
    )
    und_choice = video_pipeline.select_subtitle(vid, und_only)
    assert und_choice is not None
    assert und_choice.kind == "embedded_text"
    assert und_choice.stream_index == 4
    assert und_choice.subtitle_pos == 0

    # Explicitly non-English tracks with no English/und tracks must not be burned.
    non_en = (
        {
            "index": 2,
            "codec_name": "ass",
            "tags": {"language": "chi"},
            "disposition": {"default": 1},
        },
    )
    assert video_pipeline.select_subtitle(vid, non_en) is None


def test_build_ffmpeg_command_uses_psp_h264_aac_flags(tmp_path: Path) -> None:
    src = tmp_path / "in.mkv"
    out = tmp_path / "out.mp4"
    cmd = video_pipeline.build_ffmpeg_command(
        src,
        out,
        ffmpeg_bin="/opt/homebrew/bin/ffmpeg",
        width=480,
        height=272,
        scale_mode="pad",
        profile="main",
        crf=24,
        preset="slow",
        audio_bitrate="128k",
        has_audio=True,
        subtitle=None,
        has_libass=True,
        threads=4,
        progress_pipe=True,
    )
    assert "-c:v" in cmd and "libx264" in cmd
    assert "-level:v" in cmd and "3.0" in cmd
    assert "-c:a" in cmd and "aac" in cmd
    assert "-profile:a" in cmd and "aac_low" in cmd
    assert "-colorspace" in cmd and "bt709" in cmd
    assert "-video_track_timescale" in cmd and "30000" in cmd
    assert "-maxrate" in cmd and "1500k" in cmd
    assert "-x264-params" in cmd
    assert "-threads" in cmd and "4" in cmd
    assert "-progress" in cmd and "pipe:1" in cmd
    assert "-movflags" in cmd and "+faststart" in cmd
    assert str(out) == cmd[-1]


def test_build_ffmpeg_command_subtitle_order_and_silent_audio(tmp_path: Path) -> None:
    src = tmp_path / "Beyond Time's Gaze S01E52.mkv"
    out = tmp_path / "out.mp4"
    ass_sub = tmp_path / "sub.ass"
    srt_sub = tmp_path / "sub.srt"
    ass_choice = video_pipeline.SubtitleChoice(
        kind="embedded_text", stream_index=2, subtitle_pos=0, codec="ass"
    )
    cmd_ass = video_pipeline.build_ffmpeg_command(
        src,
        out,
        ffmpeg_bin="/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg",
        width=480,
        height=272,
        scale_mode="pad",
        profile="main",
        crf=24,
        preset="slow",
        audio_bitrate="128k",
        has_audio=False,
        subtitle=ass_choice,
        has_libass=True,
        extracted_subtitle=ass_sub,
    )
    vf_ass = cmd_ass[cmd_ass.index("-vf") + 1]
    assert vf_ass.startswith("subtitles='")
    assert "fps=30000/1001" in vf_ass
    assert vf_ass.index("subtitles='") < vf_ass.index("scale=480:272")
    assert "anullsrc=channel_layout=stereo:sample_rate=48000" in cmd_ass

    srt_choice = video_pipeline.SubtitleChoice(
        kind="embedded_text", stream_index=2, subtitle_pos=0, codec="subrip"
    )
    cmd_srt = video_pipeline.build_ffmpeg_command(
        src,
        out,
        ffmpeg_bin="/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg",
        width=480,
        height=272,
        scale_mode="pad",
        profile="main",
        crf=24,
        preset="slow",
        audio_bitrate="128k",
        has_audio=True,
        subtitle=srt_choice,
        has_libass=True,
        extracted_subtitle=srt_sub,
    )
    vf_srt = cmd_srt[cmd_srt.index("-vf") + 1]
    assert vf_srt.index("scale=480:272") < vf_srt.index("subtitles='")
    assert "force_style=" in vf_srt


def test_process_video_fails_when_english_subs_need_libass_and_extracts_clean_temp_sub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_path = tmp_path / "Beyond Time's Gaze S01E52.mkv"
    src_path.write_bytes(b"fake-mkv-data" * 50)
    stat = src_path.stat()
    source = SourceFile(src_path, Path(src_path.name), stat.st_size, stat.st_mtime_ns)
    out_path = tmp_path / "out" / src_path.name
    work_dir = tmp_path / "out" / ".audioconvert" / "tmp"

    monkeypatch.setattr(video_pipeline, "find_ffmpeg", lambda: "/opt/homebrew/bin/ffmpeg")
    monkeypatch.setattr(video_pipeline, "find_ffprobe", lambda: "/opt/homebrew/bin/ffprobe")
    monkeypatch.setattr(
        video_pipeline,
        "probe_video",
        lambda path, ffprobe: video_pipeline.VideoProbe(
            duration_s=120.0,
            has_audio=True,
            subtitles=(
                {
                    "index": 2,
                    "codec_name": "ass",
                    "tags": {"language": "eng"},
                    "disposition": {"default": 1},
                },
            ),
        ),
    )

    # Missing libass must fail loudly instead of silently producing a subtitle-less video.
    monkeypatch.setattr(video_pipeline, "ffmpeg_has_libass", lambda _bin: False)
    res_fail = video_pipeline.process_video(source, out_path, Settings(media="video"), work_dir)
    assert res_fail.status is Status.ERROR
    assert res_fail.error is not None and "ffmpeg-full" in res_fail.error

    # With libass present, subtitles are extracted to a clean temp sub.ass and burned before scale.
    monkeypatch.setattr(video_pipeline, "ffmpeg_has_libass", lambda _bin: True)
    seen_vf: list[str] = []

    def fake_extract(
        input_path: Path,
        ffmpeg_bin: str,
        subtitle: video_pipeline.SubtitleChoice,
        sub_work_dir: Path,
        *,
        start_s: float = 0.0,
        part_duration_s: float | None = None,
    ) -> Path:
        sub_file = sub_work_dir / "sub.ass"
        sub_file.write_text("[Script Info]\n")
        return sub_file

    def fake_run_ffmpeg(cmd: list[str], *, duration_s: float = 0.0, label: str = "") -> None:
        seen_vf.append(cmd[cmd.index("-vf") + 1])
        Path(cmd[-1]).write_bytes(b"mp4-with-subs")

    monkeypatch.setattr(video_pipeline, "extract_subtitle_for_segment", fake_extract)
    monkeypatch.setattr(video_pipeline, "run_ffmpeg", fake_run_ffmpeg)
    res_ok = video_pipeline.process_video(source, out_path, Settings(media="video"), work_dir)
    assert res_ok.status is Status.VIDEO_COMPRESSED
    assert len(seen_vf) == 1
    assert seen_vf[0].startswith("subtitles='")
    assert "sub.ass" in seen_vf[0]
    assert "Beyond Time" not in seen_vf[0]


def test_process_video_converts_and_preserves_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_path = tmp_path / "movie.mkv"
    src_bytes = b"fake-video-content" * 50
    src_path.write_bytes(src_bytes)
    stat = src_path.stat()
    source = SourceFile(src_path, Path("movie.mkv"), stat.st_size, stat.st_mtime_ns)
    out_path = tmp_path / "out" / "movie.mkv"
    work_dir = tmp_path / "out" / ".audioconvert" / "tmp"

    monkeypatch.setattr(video_pipeline, "find_ffmpeg", lambda: "/usr/bin/ffmpeg")
    monkeypatch.setattr(video_pipeline, "find_ffprobe", lambda: "/usr/bin/ffprobe")
    monkeypatch.setattr(
        video_pipeline,
        "probe_video",
        lambda path, ffprobe: video_pipeline.VideoProbe(
            duration_s=120.0, has_audio=True, subtitles=()
        ),
    )

    def fake_run_ffmpeg(cmd: list[str], *, duration_s: float = 0.0, label: str = "") -> None:
        Path(cmd[-1]).write_bytes(b"mp4-encoded-bytes")

    monkeypatch.setattr(video_pipeline, "run_ffmpeg", fake_run_ffmpeg)
    res = video_pipeline.process_video(source, out_path, Settings(media="video"), work_dir)
    assert res.status is Status.VIDEO_COMPRESSED
    assert res.resolution == "psp"
    assert res.parts == 1
    assert res.out_path == tmp_path / "out" / "movie_psp.mp4"
    assert res.out_bytes == len(b"mp4-encoded-bytes")
    assert src_path.read_bytes() == src_bytes


@pytest.mark.parametrize(
    ("resolution", "expected_name"),
    [
        ("psp", "movie_psp.mp4"),
        ("480pw", "movie_480pw.mp4"),
        ("480p", "movie_480p.mp4"),
        ("480pd", "movie_480pd.mp4"),
        ("720p", "movie_720p.mp4"),
        ("720pw", "movie_720pw.mp4"),
    ],
)
def test_video_output_path_appends_resolution_suffix(
    tmp_path: Path, resolution: str, expected_name: str
) -> None:
    out = tmp_path / "out" / "movie.mkv"
    assert video_pipeline.video_output_path(out, resolution) == tmp_path / "out" / expected_name
    already = tmp_path / "out" / f"movie_{resolution}.mp4"
    assert video_pipeline.video_output_path(already, resolution) == tmp_path / "out" / expected_name
    part = video_pipeline.video_output_path(out, resolution, part_index=2)
    assert part == tmp_path / "out" / f"movie_Part2_{resolution}.mp4"


def test_find_ffmpeg_falls_back_to_user_homebrew_when_path_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_home = tmp_path / "home"
    ff_full = fake_home / "homebrew" / "opt" / "ffmpeg-full" / "bin" / "ffmpeg"
    ff_full.parent.mkdir(parents=True)
    ff_full.write_text("#!/bin/sh\n")
    ff_full.chmod(0o755)

    monkeypatch.setattr(video_pipeline.Path, "home", classmethod(lambda cls: fake_home))
    monkeypatch.setattr(video_pipeline.shutil, "which", lambda _name: None)
    assert video_pipeline.find_ffmpeg() == str(ff_full)

    # Without ffmpeg-full, falls back to ~/homebrew/bin/ffmpeg even when PATH is empty.
    ff_full.unlink()
    ff_brew = fake_home / "homebrew" / "bin" / "ffmpeg"
    ff_brew.parent.mkdir(parents=True)
    ff_brew.write_text("#!/bin/sh\n")
    ff_brew.chmod(0o755)
    assert video_pipeline.find_ffmpeg() == str(ff_brew)


def test_run_ffmpeg_emits_progress_percentage_to_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    class FakeProc:
        stdout = io.StringIO(
            "out_time_us=50000000\nspeed=2.0x\nprogress=continue\n"
            "out_time_us=100000000\nspeed=2.0x\nprogress=end\n"
        )
        stderr = io.StringIO("")

        def wait(self) -> int:
            return 0

    monkeypatch.setattr(video_pipeline.subprocess, "Popen", lambda *a, **kw: FakeProc())
    video_pipeline.run_ffmpeg(
        ["ffmpeg", "-progress", "pipe:1", "out.mp4"],
        duration_s=100.0,
        label="movie.mkv",
    )
    err = capsys.readouterr().err
    assert "[progress] movie.mkv — 50.0% (2.0x)" in err
    assert "[progress] movie.mkv — 100.0% (2.0x)" in err


def test_process_video_skips_non_video(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src_path = tmp_path / "audio_only.mp4"
    src_path.write_bytes(b"m4a-bytes")
    stat = src_path.stat()
    source = SourceFile(src_path, Path("audio_only.mp4"), stat.st_size, stat.st_mtime_ns)
    work_dir = tmp_path / "out" / ".audioconvert" / "tmp"

    monkeypatch.setattr(video_pipeline, "find_ffmpeg", lambda: "/usr/bin/ffmpeg")
    monkeypatch.setattr(video_pipeline, "find_ffprobe", lambda: "/usr/bin/ffprobe")

    def raise_not_video(path: Path, ffprobe: str) -> video_pipeline.VideoProbe:
        raise ProbeError("not_video")

    monkeypatch.setattr(video_pipeline, "probe_video", raise_not_video)
    res = video_pipeline.process_video(
        source, tmp_path / "out" / "audio_only.mp4", Settings(media="video"), work_dir
    )
    assert res.status is Status.SKIPPED_NOT_VIDEO


def test_runner_video_mode_routes_and_caches_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _tree(tmp_path)
    out = tmp_path / "out"
    seen: list[Path] = []

    def fake_process_video(
        source: SourceFile,
        out_path: Path,
        settings: Settings,
        work_dir: Path,
    ) -> VideoFileResult:
        seen.append(source.path)
        mp4 = video_pipeline.video_output_path(out_path, settings.video_resolution)
        mp4.parent.mkdir(parents=True, exist_ok=True)
        mp4.write_bytes(b"mp4-ok")
        return VideoFileResult(
            source, Status.VIDEO_COMPRESSED, settings.video_resolution, 1, mp4, 6, None, 0.1
        )

    monkeypatch.setattr(runner, "process_video", fake_process_video)
    summary = runner.run_convert(folder, out, Settings(media="video", recursive=True, jobs=1))
    assert {p.name for p in seen} == {"movie.mkv", "clip.mp4", "anime.AVI"}
    assert len(summary.videos) == 3
    assert summary.images == ()
    assert summary.pdfs == ()
    assert summary.audio == ()

    # Second run hits SQLite video_files cache
    seen.clear()
    again = runner.run_convert(folder, out, Settings(media="video", recursive=True, jobs=1))
    assert seen == []
    assert {r.status for r in again.videos} == {Status.SKIPPED_UP_TO_DATE}

    # Report renders and writes cleanly
    report.render_convert(summary, Console(record=True))
    rep_path = tmp_path / "report.json"
    report.write_report(summary, Settings(media="video"), folder, out, rep_path)
    assert '"media": "video"' in rep_path.read_text()
