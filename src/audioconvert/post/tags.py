"""ID3v2.3 tag reading and writing (spec §10.1; zero padding)."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mutagen.id3 import (
    APIC,
    ID3,
    TALB,
    TCOM,
    TCON,
    TIT2,
    TPE1,
    TPE2,
    TPOS,
    TRCK,
    TXXX,
    TYER,
)

from audioconvert.models import ProbeInfo


@dataclass(frozen=True, slots=True)
class TagSet:
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    album_artist: str | None = None
    track: str | None = None
    track_total: str | None = None
    disc: str | None = None
    disc_total: str | None = None
    year: str | None = None
    genre: str | None = None
    composer: str | None = None
    compilation: bool = False
    replaygain: dict[str, str] = field(default_factory=dict)
    extra: dict[str, str] = field(default_factory=dict)


def read_tags(path: Path, probe: ProbeInfo) -> TagSet:
    try:
        easy = {}
        try:
            from mutagen import File

            audio = File(path, easy=True)
            if audio is not None and audio.tags is not None:
                easy = {k.lower(): v for k, v in audio.tags.items()}
        except Exception:
            pass

        def first(key: str) -> str | None:
            value = easy.get(key) or probe.tags.get(key)
            if isinstance(value, (list, tuple)):
                value = value[0] if value else None
            return str(value) if value else None

        track = first("tracknumber") or first("track")
        total = None
        if track and "/" in track:
            track, total = track.split("/", 1)
        return TagSet(
            title=first("title"),
            artist=first("artist"),
            album=first("album"),
            album_artist=first("albumartist"),
            track=track,
            track_total=total,
            disc=first("discnumber"),
            year=first("date") or first("year"),
            genre=first("genre"),
            composer=first("composer"),
            compilation=(first("compilation") or "0") == "1",
        )
    except Exception:
        return TagSet()


def _encoding(text: str) -> object:
    from mutagen.id3 import Encoding

    try:
        text.encode("latin-1")
        return Encoding.LATIN1
    except UnicodeEncodeError:
        return Encoding.UTF16


def write_tags(mp3_path: Path, tags: TagSet, art: bytes | None, policy: str) -> None:
    """Write ID3v2.3 with zero padding (spec §10.1)."""
    if policy == "none":
        return
    id3 = ID3()

    def text(frame: Callable[..., object], value: str | None) -> None:
        if value:
            id3.add(frame(encoding=_encoding(value), text=[value]))

    text(TIT2, tags.title)
    text(TPE1, tags.artist)
    text(TALB, tags.album)
    text(TPE2, tags.album_artist)
    text(TRCK, "/".join(x for x in (tags.track, tags.track_total) if x) or None)
    text(TPOS, tags.disc)
    text(TYER, (tags.year or "")[:4] or None)
    text(TCON, tags.genre)
    text(TCOM, tags.composer)
    if tags.compilation:
        id3.add(TXXX(encoding=_encoding("1"), desc="TCMP", text=["1"]))
    for key, value in tags.replaygain.items():
        id3.add(TXXX(encoding=_encoding(value), desc=key, text=[value]))
    if policy == "all":
        for key, value in tags.extra.items():
            id3.add(TXXX(encoding=_encoding(value), desc=key, text=[value]))
    if art:
        id3.add(APIC(encoding=0, mime="image/jpeg", type=3, desc="", data=art))
    id3.update_to_v23()
    id3.save(mp3_path, v2_version=3, v1=0, padding=lambda info: 0)
