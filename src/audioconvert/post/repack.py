"""Optional lossless MP3 repack (spec §9.3; F11: mp3packer unavailable here)."""

import shutil
from pathlib import Path

from audioconvert import proc


def repack(path: Path, work_dir: Path) -> bool:
    """Replace `path` with a smaller, decoded-PCM-identical repack. Returns True if changed."""
    if shutil.which("mp3packer") is None:
        return False
    out = work_dir / (path.stem + ".repacked.mp3")
    proc.run(["mp3packer", "-z", str(path), str(out)], timeout_s=60.0)
    if not out.exists() or out.stat().st_size >= path.stat().st_size:
        out.unlink(missing_ok=True)
        return False
    # The identical-PCM keep-rule (spec §9.3): any doubt means keep the original.
    import hashlib

    def pcm_sha(p: Path) -> str:
        from audioconvert import audio_io

        data = audio_io.decode_pcm(p, channels_out=2, timeout_s=audio_io.full_timeout_s(0.0))
        return hashlib.sha256(data.tobytes()).hexdigest()

    if pcm_sha(out) != pcm_sha(path):
        out.unlink(missing_ok=True)
        return False
    out.replace(path)
    return True
