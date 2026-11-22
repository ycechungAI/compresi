"""Media-mode discovery and routing (spec §4.2, §5.1, §7.1, §22.2)."""

from pathlib import Path

import pytest

from audioconvert import runner
from audioconvert.config import Settings
from audioconvert.discovery import DiscoveryStats, discover
from audioconvert.models import ImageFileResult, SourceFile, Status

pytestmark = pytest.mark.unit


def _tree(tmp_path: Path) -> Path:
    folder = tmp_path / "library"
    folder.mkdir()
    for name in ("song.flac", "photo.JPG", "notes.txt", "clip.mp4"):
        (folder / name).write_bytes(b"x" * 10)
    nested = folder / "sub"
    nested.mkdir()
    (nested / "art.png").write_bytes(b"y" * 10)
    return folder


def _names(folder: Path, media: str, recursive: bool = False) -> set[str]:
    stats = DiscoveryStats()
    found = list(
        discover(
            folder,
            recursive=recursive,
            follow_symlinks=False,
            probe_all=False,
            stats=stats,
            media=media,
        )
    )
    return {f.rel_path.as_posix() for f in found}


def test_images_mode_only_yields_images(tmp_path: Path) -> None:
    assert _names(_tree(tmp_path), "images", recursive=True) == {"photo.JPG", "sub/art.png"}


def test_audio_mode_only_yields_audio(tmp_path: Path) -> None:
    assert _names(_tree(tmp_path), "audio", recursive=True) == {"song.flac", "clip.mp4"}


def test_auto_mode_yields_both(tmp_path: Path) -> None:
    assert _names(_tree(tmp_path), "auto", recursive=True) == {
        "photo.JPG",
        "sub/art.png",
        "song.flac",
        "clip.mp4",
    }


def test_ignored_by_extension_counts_the_other_media(tmp_path: Path) -> None:
    stats = DiscoveryStats()
    list(
        discover(
            _tree(tmp_path),
            recursive=False,
            follow_symlinks=False,
            probe_all=False,
            stats=stats,
            media="images",
        )
    )
    assert stats.ignored_by_extension == 3  # song.flac, clip.mp4, notes.txt


def test_runner_images_mode_processes_only_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _tree(tmp_path)
    out = tmp_path / "out"
    seen: list[Path] = []

    def fake_process(
        source: SourceFile, out_path: Path, settings: object, work_dir: Path
    ) -> ImageFileResult:
        seen.append(source.path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"x" * 100)
        return ImageFileResult(
            source, Status.IMAGE_COMPRESSED, None, None, None, out_path, 100, None, 0.0
        )

    monkeypatch.setattr(runner, "process_image", fake_process)
    summary = runner.run_convert(folder, out, Settings(media="images", recursive=True, jobs=1))
    assert {p.name for p in seen} == {"photo.JPG", "art.png"}
    assert len(summary.images) == 2
    assert [r.source.rel_path.as_posix() for r in summary.images] == ["photo.JPG", "sub/art.png"]

    seen.clear()
    again = runner.run_convert(folder, out, Settings(media="images", recursive=True, jobs=1))
    assert seen == []
    assert {r.status for r in again.images} == {Status.SKIPPED_UP_TO_DATE}


def test_runner_audio_mode_probes_and_skips_undecodable(tmp_path: Path) -> None:
    folder = tmp_path / "audio_only"
    folder.mkdir()
    (folder / "song.flac").write_bytes(b"x" * 10)
    summary = runner.run_convert(
        folder,
        tmp_path / "out",
        Settings(media="auto", jobs=1, classifier="heuristic"),
    )
    assert len(summary.audio) == 1
    assert summary.audio[0].status is Status.SKIPPED_NOT_AUDIO


def test_runner_excludes_output_folder_inside_input(tmp_path: Path) -> None:
    folder = _tree(tmp_path)
    out = folder / "out"
    out.mkdir()
    (out / "already.jpg").write_bytes(b"x" * 10)
    summary = runner.run_convert(folder, out, Settings(media="images", jobs=1))
    assert {r.source.rel_path.as_posix() for r in summary.images} == {"photo.JPG"}
