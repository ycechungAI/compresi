"""Spec §7.1: what gets walked, what is skipped, and in which order."""

import os
import stat
from pathlib import Path

import pytest

from audioconvert.discovery import AUDIO_EXTS, VIDEO_EXTS, DiscoveryStats, discover
from audioconvert.models import SourceFile

pytestmark = pytest.mark.unit


def make(path: Path, size: int = 16) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def found(
    root: Path,
    *,
    recursive: bool = True,
    follow_symlinks: bool = False,
    probe_all: bool = False,
    exclude: tuple[Path, ...] = (),
    include_video: bool = False,
    stats: DiscoveryStats | None = None,
) -> list[SourceFile]:
    return list(
        discover(
            root,
            recursive=recursive,
            follow_symlinks=follow_symlinks,
            probe_all=probe_all,
            exclude=exclude,
            include_video=include_video,
            stats=stats,
        )
    )


def rels(files: list[SourceFile]) -> list[str]:
    return [f.rel_path.as_posix() for f in files]


# --- extension tables ---


def test_extension_tables_match_spec() -> None:
    audio = {
        "mp3", "flac", "wav", "wave", "aif", "aiff", "aifc", "m4a", "m4b", "mp4", "aac", "alac",
        "caf", "ogg", "oga", "opus", "wma", "wv", "ape", "tta", "mka", "dsf", "dff", "mpc", "ac3",
        "amr", "au", "snd", "w64", "rf64",
    }  # fmt: skip
    video = {"mkv", "mov", "webm", "avi", "m4v", "wmv", "flv", "ts", "mts"}
    assert set(AUDIO_EXTS) == audio
    assert set(VIDEO_EXTS) == video
    assert AUDIO_EXTS.isdisjoint(VIDEO_EXTS)


# --- what is skipped ---


def test_hidden_files_and_appledouble_are_skipped(tmp_path: Path) -> None:
    make(tmp_path / "song.flac")
    make(tmp_path / ".DS_Store")
    make(tmp_path / ".hidden.flac")
    make(tmp_path / "._song.flac")  # macOS AppleDouble sidecar on an external drive

    assert rels(found(tmp_path)) == ["song.flac"]


def test_hidden_folders_are_not_entered(tmp_path: Path) -> None:
    make(tmp_path / ".trash" / "gone.flac")
    make(tmp_path / "album" / "ok.flac")

    assert rels(found(tmp_path)) == ["album/ok.flac"]


def test_audioconvert_work_folder_is_skipped_at_any_depth(tmp_path: Path) -> None:
    make(tmp_path / ".audioconvert" / "tmp" / "half.mp3")
    make(tmp_path / "album" / ".audioconvert" / "tmp" / "half.mp3")
    make(tmp_path / "album" / "ok.mp3")

    assert rels(found(tmp_path)) == ["album/ok.mp3"]


def test_hidden_input_folder_itself_is_walked(tmp_path: Path) -> None:
    # The leading-dot rule is for entries found inside the input, not the input the user named.
    root = tmp_path / ".music"
    make(root / "a.flac")

    assert rels(found(root)) == ["a.flac"]


def test_output_folder_nested_in_input_is_excluded(tmp_path: Path) -> None:
    out = tmp_path / "converted"
    make(tmp_path / "a.flac")
    make(out / "a.mp3")
    make(out / "sub" / "b.mp3")

    assert rels(found(tmp_path, exclude=(out,))) == ["a.flac"]


def test_exclude_may_name_a_folder_that_does_not_exist_yet(tmp_path: Path) -> None:
    make(tmp_path / "a.flac")

    assert rels(found(tmp_path, exclude=(tmp_path / "not_created_yet",))) == ["a.flac"]


def test_exclude_resolves_relative_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make(tmp_path / "keep.flac")
    make(tmp_path / "out" / "skip.mp3")
    monkeypatch.chdir(tmp_path)

    assert rels(found(Path("."), exclude=(Path("out"),))) == ["keep.flac"]


def test_two_exclude_roots(tmp_path: Path) -> None:
    make(tmp_path / "a" / "x.mp3")
    make(tmp_path / "b" / "y.mp3")
    make(tmp_path / "c" / "z.mp3")

    files = found(tmp_path, exclude=(tmp_path / "a", tmp_path / "b"))
    assert rels(files) == ["c/z.mp3"]


def test_zero_byte_files_are_skipped(tmp_path: Path) -> None:
    make(tmp_path / "empty.flac", size=0)
    make(tmp_path / "full.flac", size=1)

    assert rels(found(tmp_path)) == ["full.flac"]


def test_sockets_fifos_and_broken_symlinks_are_skipped(tmp_path: Path) -> None:
    make(tmp_path / "real.flac")
    os.mkfifo(tmp_path / "pipe.flac")
    (tmp_path / "dangling.flac").symlink_to(tmp_path / "nowhere.flac")

    assert rels(found(tmp_path, follow_symlinks=True)) == ["real.flac"]


def test_unreadable_folder_is_skipped_not_fatal(tmp_path: Path) -> None:
    make(tmp_path / "a.flac")
    locked = tmp_path / "locked"
    make(locked / "b.flac")
    make(tmp_path / "z" / "c.flac")
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("running as a user that ignores directory permissions")
        assert rels(found(tmp_path)) == ["a.flac", "z/c.flac"]
    finally:
        locked.chmod(stat.S_IRWXU)


# --- extension filter ---


def test_extension_filter_is_case_insensitive(tmp_path: Path) -> None:
    for name in ("a.FLAC", "b.Mp3", "c.WaV", "d.M4a"):
        make(tmp_path / name)

    assert rels(found(tmp_path)) == ["a.FLAC", "b.Mp3", "c.WaV", "d.M4a"]


def test_unknown_extensions_are_ignored_and_counted(tmp_path: Path) -> None:
    make(tmp_path / "a.flac")
    make(tmp_path / "cover.jpg")
    make(tmp_path / "notes.txt")
    make(tmp_path / "README")
    make(tmp_path / "x.flac.bak")
    stats = DiscoveryStats()

    assert rels(found(tmp_path, stats=stats)) == ["a.flac"]
    assert stats.ignored_by_extension == 4


def test_skipped_hidden_and_empty_files_are_not_counted_as_ignored(tmp_path: Path) -> None:
    make(tmp_path / ".DS_Store")
    make(tmp_path / "empty.flac", size=0)
    stats = DiscoveryStats()

    assert found(tmp_path, stats=stats) == []
    assert stats.ignored_by_extension == 0


def test_video_extensions_need_include_video(tmp_path: Path) -> None:
    make(tmp_path / "clip.mkv")
    make(tmp_path / "movie.MOV")
    make(tmp_path / "song.mp3")
    stats = DiscoveryStats()

    assert rels(found(tmp_path, stats=stats)) == ["song.mp3"]
    assert stats.ignored_by_extension == 2
    assert rels(found(tmp_path, include_video=True)) == ["clip.mkv", "movie.MOV", "song.mp3"]


def test_mp4_is_yielded_without_include_video(tmp_path: Path) -> None:
    # mp4 is on the audio list; the probe decides whether it holds video.
    make(tmp_path / "maybe_video.mp4")

    assert rels(found(tmp_path)) == ["maybe_video.mp4"]


def test_probe_all_yields_every_extension(tmp_path: Path) -> None:
    for name in ("a.flac", "b.txt", "c", "d.mkv", "e.weird"):
        make(tmp_path / name)
    stats = DiscoveryStats()

    assert rels(found(tmp_path, probe_all=True, stats=stats)) == [
        "a.flac",
        "b.txt",
        "c",
        "d.mkv",
        "e.weird",
    ]
    assert stats.ignored_by_extension == 0


def test_probe_all_still_skips_hidden_and_empty(tmp_path: Path) -> None:
    make(tmp_path / ".hidden")
    make(tmp_path / "empty.txt", size=0)
    make(tmp_path / "ok.txt")

    assert rels(found(tmp_path, probe_all=True)) == ["ok.txt"]


# --- recursion and order ---


def test_non_recursive_only_lists_the_top_folder(tmp_path: Path) -> None:
    make(tmp_path / "top.flac")
    make(tmp_path / "album" / "deep.flac")

    assert rels(found(tmp_path, recursive=False)) == ["top.flac"]
    assert rels(found(tmp_path, recursive=True)) == ["album/deep.flac", "top.flac"]


def test_order_is_sorted_by_name_and_independent_of_creation_order(tmp_path: Path) -> None:
    for name in ("b/2.flac", "a.flac", "b/1.flac", "c.flac", "B.flac", "a/z.flac"):
        make(tmp_path / name)

    first = rels(found(tmp_path))
    assert first == ["B.flac", "a/z.flac", "a.flac", "b/1.flac", "b/2.flac", "c.flac"]
    assert rels(found(tmp_path)) == first


def test_source_file_fields(tmp_path: Path) -> None:
    song = make(tmp_path / "album" / "song.flac", size=123)
    os.utime(song, ns=(1_000_000_000, 1_700_000_000_123_456_789))

    (source,) = found(tmp_path)

    assert source.path == song.resolve()
    assert source.path.is_absolute()
    assert source.rel_path == Path("album/song.flac")
    assert source.size_bytes == 123
    assert source.mtime_ns == 1_700_000_000_123_456_789


def test_relative_input_is_resolved_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make(tmp_path / "lib" / "a.flac")
    monkeypatch.chdir(tmp_path)

    (source,) = found(Path("lib"))

    assert source.path == (tmp_path / "lib" / "a.flac").resolve()
    assert source.rel_path == Path("a.flac")


def test_discovery_does_not_modify_the_tree(tmp_path: Path) -> None:
    song = make(tmp_path / "a.flac")
    before = (song.stat().st_mtime_ns, sorted(p.name for p in tmp_path.iterdir()))

    found(tmp_path)

    assert (song.stat().st_mtime_ns, sorted(p.name for p in tmp_path.iterdir())) == before


# --- symlinks ---


def test_symlinks_are_skipped_by_default(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    make(lib / "real.flac")
    make(tmp_path / "elsewhere" / "target.flac")
    (lib / "link.flac").symlink_to(tmp_path / "elsewhere" / "target.flac")
    (lib / "linkdir").symlink_to(tmp_path / "elsewhere", target_is_directory=True)

    assert rels(found(lib)) == ["real.flac"]


def test_followed_symlinks_are_resolved_but_keep_their_walk_name(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    make(lib / "real.flac")
    target = make(tmp_path / "elsewhere" / "target.flac", size=77)
    (lib / "link.flac").symlink_to(target)

    files = found(lib, follow_symlinks=True)

    assert rels(files) == ["link.flac", "real.flac"]
    assert files[0].path == target.resolve()
    assert files[0].size_bytes == 77


def test_followed_symlinked_folder_is_walked(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    make(lib / "real.flac")
    make(tmp_path / "other" / "inner.flac")
    (lib / "linked").symlink_to(tmp_path / "other", target_is_directory=True)

    assert rels(found(lib, follow_symlinks=True)) == ["linked/inner.flac", "real.flac"]


def test_symlink_loop_terminates_with_follow_symlinks(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    make(lib / "a.flac")
    make(lib / "sub" / "b.flac")
    (lib / "sub" / "back_to_lib").symlink_to(lib, target_is_directory=True)
    (lib / "self").symlink_to(lib, target_is_directory=True)

    assert rels(found(lib, follow_symlinks=True)) == ["a.flac", "sub/b.flac"]


def test_two_way_symlink_loop_terminates(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    (lib / "a").mkdir(parents=True)
    (lib / "b").mkdir()
    make(lib / "a" / "one.flac")
    (lib / "a" / "to_b").symlink_to(lib / "b", target_is_directory=True)
    (lib / "b" / "to_a").symlink_to(lib / "a", target_is_directory=True)

    assert rels(found(lib, follow_symlinks=True)) == ["a/one.flac"]


def test_followed_symlink_into_excluded_output_is_skipped(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    out = lib / "out"
    make(lib / "a.flac")
    made = make(out / "a.mp3")
    (lib / "link.mp3").symlink_to(made)

    assert rels(found(lib, follow_symlinks=True, exclude=(out,))) == ["a.flac"]


# --- single-file input ---


def test_file_input_with_unknown_extension_is_yielded(tmp_path: Path) -> None:
    song = make(tmp_path / "recording.weird")

    (source,) = found(song)

    assert source.path == song.resolve()
    assert source.rel_path == Path("recording.weird")
    assert source.size_bytes == 16


def test_file_input_ignores_name_filters_but_not_the_file_type(tmp_path: Path) -> None:
    hidden = make(tmp_path / ".named_explicitly.flac")
    assert rels(found(hidden)) == [".named_explicitly.flac"]

    fifo = tmp_path / "pipe.flac"
    os.mkfifo(fifo)
    assert found(fifo) == []


def test_file_input_is_not_counted_or_filtered_by_probe_all(tmp_path: Path) -> None:
    song = make(tmp_path / "a.txt")
    stats = DiscoveryStats()

    assert rels(found(song, probe_all=False, stats=stats)) == ["a.txt"]
    assert stats.ignored_by_extension == 0


def test_file_input_rel_path_is_the_name_even_through_a_symlink(tmp_path: Path) -> None:
    target = make(tmp_path / "target.flac")
    link = tmp_path / "link.flac"
    link.symlink_to(target)

    (source,) = found(link)

    assert source.rel_path == Path("link.flac")
    assert source.path == target.resolve()


def test_missing_input_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        found(tmp_path / "nope")
