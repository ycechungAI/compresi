"""SQLite state for image and audio pipelines (spec §12, §22.5). Single writer: main process."""

import datetime
import sqlite3
from importlib.metadata import version
from pathlib import Path

from audioconvert.config import Settings, settings_hash
from audioconvert.models import (
    FileResult,
    ImageFileResult,
    PdfFileResult,
    SourceFile,
    VideoFileResult,
)

TOOL_VERSION = f"0.4.2|Pillow-{version('pillow')}"

SCHEMA = """
CREATE TABLE IF NOT EXISTS image_files (
  source_path TEXT PRIMARY KEY,
  source_size INTEGER NOT NULL,
  source_mtime_ns INTEGER NOT NULL,
  tool_version TEXT NOT NULL,
  settings_hash TEXT NOT NULL,
  status TEXT NOT NULL,
  out_path TEXT,
  out_bytes INTEGER,
  ssim REAL,
  ssim_p10 REAL,
  psnr_db REAL,
  fallback TEXT,
  error TEXT,
  elapsed_s REAL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audio_files (
  source_path TEXT PRIMARY KEY,
  source_size INTEGER NOT NULL,
  source_mtime_ns INTEGER NOT NULL,
  tool_version TEXT NOT NULL,
  settings_hash TEXT NOT NULL,
  status TEXT NOT NULL,
  out_path TEXT,
  out_bytes INTEGER,
  error TEXT,
  elapsed_s REAL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pdf_files (
  source_path TEXT PRIMARY KEY,
  source_size INTEGER NOT NULL,
  source_mtime_ns INTEGER NOT NULL,
  tool_version TEXT NOT NULL,
  settings_hash TEXT NOT NULL,
  status TEXT NOT NULL,
  out_path TEXT,
  out_bytes INTEGER,
  pages INTEGER,
  strategy TEXT,
  error TEXT,
  elapsed_s REAL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS video_files (
  source_path TEXT PRIMARY KEY,
  source_size INTEGER NOT NULL,
  source_mtime_ns INTEGER NOT NULL,
  tool_version TEXT NOT NULL,
  settings_hash TEXT NOT NULL,
  status TEXT NOT NULL,
  out_path TEXT,
  out_bytes INTEGER,
  resolution TEXT,
  parts INTEGER,
  error TEXT,
  elapsed_s REAL,
  updated_at TEXT NOT NULL
);
"""


class ImageManifest:
    """SQLite resume state for images and audio: up-to-date checks and upserts (spec §12)."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def up_to_date(self, source: SourceFile, settings: Settings) -> tuple[Path, int] | None:
        """Return (out_path, out_bytes) when a successful image row still matches, else None."""
        row = self.conn.execute(
            "SELECT source_size, source_mtime_ns, tool_version, settings_hash, status, "
            "out_path, out_bytes FROM image_files WHERE source_path = ?",
            (str(source.path),),
        ).fetchone()
        if row is None:
            return None
        size, mtime, tool, hashed, status, out_path, out_bytes = row
        if (size, mtime, tool, hashed) != (
            source.size_bytes,
            source.mtime_ns,
            TOOL_VERSION,
            settings_hash(settings),
        ):
            return None
        if status == "error" or not out_path or out_bytes is None:
            return None
        path = Path(out_path)
        if not path.exists() or path.stat().st_size != out_bytes:
            return None
        return path, out_bytes

    def upsert(self, result: ImageFileResult, settings: Settings) -> None:
        opt = result.optimize
        self.conn.execute(
            """INSERT OR REPLACE INTO image_files (
                 source_path, source_size, source_mtime_ns, tool_version, settings_hash,
                 status, out_path, out_bytes, ssim, ssim_p10, psnr_db, fallback,
                 error, elapsed_s, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(result.source.path),
                result.source.size_bytes,
                result.source.mtime_ns,
                TOOL_VERSION,
                settings_hash(settings),
                result.status.value,
                str(result.out_path) if result.out_path else None,
                result.out_bytes,
                opt.reference.ssim if opt else None,
                opt.reference.ssim_p10 if opt else None,
                opt.reference.psnr_db if opt else None,
                opt.fallback if opt else None,
                result.error,
                result.elapsed_s,
                datetime.datetime.now(datetime.UTC).isoformat(),
            ),
        )
        self.conn.commit()

    def audio_up_to_date(self, source: SourceFile, settings: Settings) -> tuple[Path, int] | None:
        """Return (out_path, out_bytes) when a successful audio row still matches, else None."""
        row = self.conn.execute(
            "SELECT source_size, source_mtime_ns, tool_version, settings_hash, status, "
            "out_path, out_bytes FROM audio_files WHERE source_path = ?",
            (str(source.path),),
        ).fetchone()
        if row is None:
            return None
        size, mtime, tool, hashed, status, out_path, out_bytes = row
        if (size, mtime, tool, hashed) != (
            source.size_bytes,
            source.mtime_ns,
            TOOL_VERSION,
            settings_hash(settings),
        ):
            return None
        if status == "error" or not out_path or out_bytes is None:
            return None
        path = Path(out_path)
        if not path.exists() or path.stat().st_size != out_bytes:
            return None
        return path, out_bytes

    def upsert_audio(self, result: FileResult, settings: Settings) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO audio_files (
                 source_path, source_size, source_mtime_ns, tool_version, settings_hash,
                 status, out_path, out_bytes, error, elapsed_s, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(result.source.path),
                result.source.size_bytes,
                result.source.mtime_ns,
                TOOL_VERSION,
                settings_hash(settings),
                result.status.value,
                str(result.out_path) if result.out_path else None,
                result.out_bytes,
                result.error,
                result.elapsed_s,
                datetime.datetime.now(datetime.UTC).isoformat(),
            ),
        )
        self.conn.commit()

    def pdf_up_to_date(self, source: SourceFile, settings: Settings) -> tuple[Path, int] | None:
        """Return (out_path, out_bytes) when a successful PDF row still matches, else None."""
        row = self.conn.execute(
            "SELECT source_size, source_mtime_ns, tool_version, settings_hash, status, "
            "out_path, out_bytes FROM pdf_files WHERE source_path = ?",
            (str(source.path),),
        ).fetchone()
        if row is None:
            return None
        size, mtime, tool, hashed, status, out_path, out_bytes = row
        if (size, mtime, tool, hashed) != (
            source.size_bytes,
            source.mtime_ns,
            TOOL_VERSION,
            settings_hash(settings),
        ):
            return None
        if status == "error" or not out_path or out_bytes is None:
            return None
        path = Path(out_path)
        if not path.exists() or path.stat().st_size != out_bytes:
            return None
        return path, out_bytes

    def upsert_pdf(self, result: PdfFileResult, settings: Settings) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO pdf_files (
                 source_path, source_size, source_mtime_ns, tool_version, settings_hash,
                 status, out_path, out_bytes, pages, strategy, error, elapsed_s, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(result.source.path),
                result.source.size_bytes,
                result.source.mtime_ns,
                TOOL_VERSION,
                settings_hash(settings),
                result.status.value,
                str(result.out_path) if result.out_path else None,
                result.out_bytes,
                result.pages,
                result.strategy,
                result.error,
                result.elapsed_s,
                datetime.datetime.now(datetime.UTC).isoformat(),
            ),
        )
        self.conn.commit()

    def video_up_to_date(self, source: SourceFile, settings: Settings) -> tuple[Path, int] | None:
        """Return (out_path, out_bytes) when a successful video row still matches, else None."""
        row = self.conn.execute(
            "SELECT source_size, source_mtime_ns, tool_version, settings_hash, status, "
            "out_path, out_bytes, parts FROM video_files WHERE source_path = ?",
            (str(source.path),),
        ).fetchone()
        if row is None:
            return None
        size, mtime, tool, hashed, status, out_path, out_bytes, parts = row
        if (size, mtime, tool, hashed) != (
            source.size_bytes,
            source.mtime_ns,
            TOOL_VERSION,
            settings_hash(settings),
        ):
            return None
        if status == "error" or not out_path or out_bytes is None:
            return None
        path = Path(out_path)
        if not path.exists():
            return None
        if (parts or 1) == 1 and path.stat().st_size != out_bytes:
            return None
        return path, out_bytes

    def upsert_video(self, result: VideoFileResult, settings: Settings) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO video_files (
                 source_path, source_size, source_mtime_ns, tool_version, settings_hash,
                 status, out_path, out_bytes, resolution, parts, error, elapsed_s, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(result.source.path),
                result.source.size_bytes,
                result.source.mtime_ns,
                TOOL_VERSION,
                settings_hash(settings),
                result.status.value,
                str(result.out_path) if result.out_path else None,
                result.out_bytes,
                result.resolution,
                result.parts,
                result.error,
                result.elapsed_s,
                datetime.datetime.now(datetime.UTC).isoformat(),
            ),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
