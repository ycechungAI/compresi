"""Pure-Python MPEG-1 Layer III frame scanner (spec §11 V2, V3; F13)."""

from dataclasses import dataclass, field
from pathlib import Path

_BITRATES = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)


@dataclass(slots=True)
class FrameScan:
    frames: int = 0
    id3_size: int = 0
    has_xing: bool = False
    has_lame: bool = False
    xing_frames: int | None = None
    xing_bytes: int | None = None
    problems: list[str] = field(default_factory=list)


def scan(path_or_bytes: Path | bytes) -> FrameScan:
    data = path_or_bytes.read_bytes() if isinstance(path_or_bytes, Path) else path_or_bytes
    s = FrameScan()
    pos = 0
    if data[:3] == b"ID3":
        if data[3] != 3:
            s.problems.append("id3_version")
        size = (
            ((data[6] & 0x7F) << 21)
            | ((data[7] & 0x7F) << 14)
            | ((data[8] & 0x7F) << 7)
            | (data[9] & 0x7F)
        )
        s.id3_size = 10 + size
        pos = s.id3_size
    first = True
    while pos + 4 <= len(data):
        h = int.from_bytes(data[pos : pos + 4], "big")
        sync, version, layer = (h >> 21) & 0x7FF, (h >> 19) & 3, (h >> 17) & 3
        protection, br_idx, sr_idx, pad = (h >> 16) & 1, (h >> 12) & 15, (h >> 10) & 3, (h >> 9) & 1
        if (
            sync != 0x7FF
            or version != 3
            or layer != 1
            or protection != 1
            or br_idx in (0, 15)
            or sr_idx != 0
            or (h & 3) != 0
        ):
            break
        length = 144 * _BITRATES[br_idx] * 1000 // 44_100 + pad
        if pos + length > len(data):
            break
        if first:
            side = 17 if ((h >> 6) & 3) == 3 else 32
            x = pos + 4 + side
            kind = data[x : x + 4]
            if kind in (b"Xing", b"Info"):
                s.has_xing = True
                flags = int.from_bytes(data[x + 4 : x + 8], "big")
                p = x + 8
                if flags & 1:
                    s.xing_frames = int.from_bytes(data[p : p + 4], "big")
                    p += 4
                if flags & 2:
                    s.xing_bytes = int.from_bytes(data[p : p + 4], "big")
            s.has_lame = data[x + 120 : x + 124] == b"LAME"
            first = False
        s.frames += 1
        pos += length
    if pos != len(data):
        s.problems.append(f"{len(data) - pos} trailing/unparsed bytes")
    if data[-128:-125] == b"TAG":
        s.problems.append("id3v1_tail")
    if s.has_xing:
        if s.xing_frames != s.frames - 1:
            s.problems.append("xing_frames")
        if s.xing_bytes != len(data) - s.id3_size:
            s.problems.append("xing_bytes")
    return s
