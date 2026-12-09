"""Walk the input and decide which files get probed (spec §7.1).

Read-only: this module only lists directories and stats files (AGENTS §3 invariant 1).
"""

import logging
import os
import stat
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from audioconvert.models import SourceFile

log = logging.getLogger(__name__)

AUDIO_EXTS = frozenset(
    {
        "mp3", "flac", "wav", "wave", "aif", "aiff", "aifc", "m4a", "m4b", "mp4", "aac", "alac",
        "caf", "ogg", "oga", "opus", "wma", "wv", "ape", "tta", "mka", "dsf", "dff", "mpc", "ac3",
        "amr", "au", "snd", "w64", "rf64",
    }
)  # fmt: skip
# Video containers are probed only with --include-video. `mp4` is in AUDIO_EXTS because it is a
# common audio container; probing decides whether a given mp4 is video.
VIDEO_EXTS = frozenset({"mkv", "mov", "webm", "avi", "m4v", "wmv", "flv", "ts", "mts"})
# Full video container list supported by the convertpsp video pipeline (--media video / auto).
VIDEO_CONVERT_EXTS = VIDEO_EXTS | frozenset({"mp4", "mpeg", "mpg", "m2ts", "3gp", "ogv", "vob"})
# v0.2 image allowlist (spec §22.2). HEIC/AVIF are absent: no new dependency (invariant 11).
IMAGE_EXTS = frozenset({"jpg", "jpeg", "png", "webp", "tif", "tiff", "bmp", "gif"})
PDF_EXTS = frozenset({"pdf"})

# Always skipped by name (spec §7.1). The leading-dot rule already covers it; kept for clarity.
_WORK_DIR_NAME = ".audioconvert"


@dataclass(slots=True)
class DiscoveryStats:
    """Counters filled while `discover` runs; complete once the iterator is exhausted."""

    ignored_by_extension: int = 0  # spec §7.1, reported in §15 `totals`


def _real(path: str | os.PathLike[str]) -> Path:
    return Path(os.path.realpath(path))


def _is_under(path: Path, roots: tuple[Path, ...]) -> bool:
    return any(path == root or root in path.parents for root in roots)


def _extension(name: str) -> str:
    return Path(name).suffix.lower().lstrip(".")


def discover(
    input_path: Path,
    *,
    recursive: bool,
    follow_symlinks: bool,
    probe_all: bool,
    exclude: Iterable[Path] = (),
    include_video: bool = False,
    stats: DiscoveryStats | None = None,
    media: str = "audio",
) -> Iterator[SourceFile]:
    """Yield every file to probe, in a deterministic order.

    A file input yields that one file whatever its name, extension or size: the user named it, and
    a zero-byte file then gets a visible `SKIPPED_NOT_AUDIO` from the probe instead of silence.
    A folder input is walked in name order (a directory's contents appear where it sorts).

    `include_video` and `stats` are not in the spec's signature but its prose needs both: video
    extensions are yielded "only with --include-video", and the ignored count goes in the report.

    Raises `FileNotFoundError` when `input_path` does not exist (the generator raises on the
    first `next()`); callers validate usage errors before they start iterating.
    """
    counters = stats if stats is not None else DiscoveryStats()
    root = _real(input_path)
    excluded = tuple(_real(p) for p in exclude)

    if not root.is_dir():
        info = os.stat(root)  # raises FileNotFoundError for a missing input
        if stat.S_ISREG(info.st_mode):  # a FIFO or device would hang the probe
            yield SourceFile(root, Path(input_path.name), info.st_size, info.st_mtime_ns)
        return

    visited: set[tuple[int, int]] = set()
    yield from _walk(
        root,
        Path(),
        recursive=recursive,
        follow_symlinks=follow_symlinks,
        probe_all=probe_all,
        include_video=include_video,
        excluded=excluded,
        visited=visited,
        counters=counters,
        media=media,
    )


def _walk(
    directory: Path,
    rel_dir: Path,
    *,
    recursive: bool,
    follow_symlinks: bool,
    probe_all: bool,
    include_video: bool,
    excluded: tuple[Path, ...],
    visited: set[tuple[int, int]],
    counters: DiscoveryStats,
    media: str,
) -> Iterator[SourceFile]:
    """`directory` is already resolved; `rel_dir` is its path relative to the input root."""
    if _is_under(directory, excluded):
        return
    try:
        dir_stat = os.stat(directory)
        with os.scandir(directory) as it:
            entries = sorted(it, key=lambda e: e.name)
    except OSError as exc:  # unreadable folder: say so, keep walking the rest of the library
        log.warning("skipping unreadable folder %s: %s", directory, exc)
        return
    # (device, inode) of every directory entered: breaks symlink loops, and a directory reached
    # by two paths is walked once, under the first path in sort order.
    key = (dir_stat.st_dev, dir_stat.st_ino)
    if key in visited:
        return
    visited.add(key)

    for entry in entries:
        name = entry.name
        if name.startswith(".") or name == _WORK_DIR_NAME:
            continue  # .DS_Store, macOS ._* AppleDouble files, our own work folders
        if entry.is_symlink() and not follow_symlinks:
            continue

        if entry.is_dir(follow_symlinks=follow_symlinks):
            if recursive:
                yield from _walk(
                    _real(entry.path),
                    rel_dir / name,
                    recursive=recursive,
                    follow_symlinks=follow_symlinks,
                    probe_all=probe_all,
                    include_video=include_video,
                    excluded=excluded,
                    visited=visited,
                    counters=counters,
                    media=media,
                )
            continue
        if not entry.is_file(follow_symlinks=follow_symlinks):
            continue  # sockets, FIFOs, devices, broken symlinks

        if not probe_all:
            ext = _extension(name)
            if media == "images":
                allowed = IMAGE_EXTS
            elif media == "pdf":
                allowed = PDF_EXTS
            elif media == "video":
                allowed = VIDEO_CONVERT_EXTS
            elif media == "auto":
                allowed = AUDIO_EXTS | IMAGE_EXTS | PDF_EXTS | VIDEO_CONVERT_EXTS
            else:
                allowed = AUDIO_EXTS | (VIDEO_EXTS if include_video else frozenset())
            if ext not in allowed:
                counters.ignored_by_extension += 1
                continue

        try:
            info = entry.stat(follow_symlinks=follow_symlinks)
        except OSError as exc:  # removed while we were walking
            log.warning("skipping %s: %s", entry.path, exc)
            continue
        if info.st_size == 0:
            continue
        path = _real(entry.path) if entry.is_symlink() else directory / name
        if entry.is_symlink() and _is_under(path, excluded):
            continue
        yield SourceFile(path, rel_dir / name, info.st_size, info.st_mtime_ns)
