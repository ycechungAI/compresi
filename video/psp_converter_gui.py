#!/usr/bin/env python3
"""
PSP Video Converter GUI

Lean, cross-platform (Windows, macOS, Linux) graphical interface built with
Python's standard-library Tkinter/ttk — zero external Python dependencies.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional, Tuple


def _find_brew() -> Optional[str]:
    brew = shutil.which("brew")
    if brew:
        return brew
    for candidate in (
        Path.home() / "homebrew" / "bin" / "brew",
        Path("/opt/homebrew/bin/brew"),
        Path("/usr/local/bin/brew"),
    ):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _ensure_tkinter_available() -> None:
    """Ensure tkinter is importable; auto-install python-tk or fallback on macOS."""
    try:
        import tkinter  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    if sys.platform == "darwin":
        brew = _find_brew()
        ver = f"{sys.version_info.major}.{sys.version_info.minor}"
        if brew and os.environ.get("PSP_GUI_TRIED_TK") != "1":
            print(f"tkinter not found for Python {ver}; installing python-tk@{ver} via Homebrew...", flush=True)
            res = subprocess.run([brew, "install", f"python-tk@{ver}"], check=False)
            if res.returncode == 0:
                env = os.environ.copy()
                env["PSP_GUI_TRIED_TK"] = "1"
                os.execve(sys.executable, [sys.executable, *sys.argv], env)

        # Fallback to macOS system python3 if available and has tkinter
        sys_py = "/usr/bin/python3"
        if Path(sys_py).is_file() and os.path.realpath(sys.executable) != os.path.realpath(sys_py):
            chk = subprocess.run([sys_py, "-c", "import tkinter"], capture_output=True, check=False)
            if chk.returncode == 0:
                print(f"Relaunching GUI with {sys_py} (includes built-in tkinter)...", flush=True)
                os.execv(sys_py, [sys_py, *sys.argv])

    print(
        "Error: Python's built-in tkinter module is missing.\n"
        "  macOS (Homebrew): brew install python-tk\n"
        "  Ubuntu/Debian:    sudo apt install python3-tk\n"
        "  Fedora:           sudo dnf install python3-tkinter\n"
        "  Windows:          Re-run Python installer with 'tcl/tk and IDLE' checked.",
        file=sys.stderr,
    )
    raise SystemExit(1)


_ensure_tkinter_available()

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

import psp_converter as core


def ensure_ffmpeg_installed(log_fn=None) -> Tuple[bool, str]:
    """Ensure FFmpeg (and libass on macOS) is available, auto-installing when possible."""
    def _emit(msg: str, err: bool = False) -> None:
        if log_fn:
            log_fn(msg, err)
        else:
            print(msg, file=sys.stderr if err else sys.stdout, flush=True)

    try:
        ffmpeg_bin = core.find_binary("ffmpeg")
        core.find_binary("ffprobe")
        if core.supports_subtitles_filter(ffmpeg_bin):
            return True, f"FFmpeg OK (libass subtitles ready)"
        if sys.platform != "darwin":
            return True, "FFmpeg OK"
        _emit("FFmpeg found without libass subtitle support; attempting 'brew install ffmpeg-full'...")
    except FileNotFoundError:
        _emit("FFmpeg not found; attempting automatic installation...")

    cmd: Optional[List[str]] = None
    if sys.platform == "darwin":
        brew = _find_brew()
        if brew:
            cmd = [brew, "install", "ffmpeg-full"]
    elif sys.platform == "win32":
        winget = shutil.which("winget")
        if winget:
            cmd = [
                winget,
                "install",
                "-e",
                "--id",
                "Gyan.FFmpeg",
                "--accept-package-agreements",
                "--accept-source-agreements",
            ]

    if not cmd:
        return (
            False,
            "FFmpeg missing — install via brew install ffmpeg-full (macOS), "
            "winget install Gyan.FFmpeg (Windows), or your Linux package manager.",
        )

    _emit(f"Running: {' '.join(cmd)}")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    core._SUBTITLES_FILTER_CACHE.clear()
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:]
        hint = tail[0] if tail else f"exit code {proc.returncode}"
        return False, f"Auto-install failed ({hint})"

    try:
        ffmpeg_bin = core.find_binary("ffmpeg")
        has_subs = core.supports_subtitles_filter(ffmpeg_bin)
        return True, "FFmpeg OK (libass subtitles ready)" if has_subs else "FFmpeg OK"
    except FileNotFoundError:
        return False, "FFmpeg installed — restart app to detect it on PATH."


def open_in_file_manager(path: Path) -> None:
    """Open a directory in the OS file manager (macOS Finder, Windows Explorer, Linux)."""
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    elif sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)])


RESOLUTION_LABELS = {
    "PSP (480x272)": "psp",
    "480p": "480p",
    "720p": "720p",
}
ASPECT_OPTIONS_BY_RES = {
    "psp": {"Fixed (480x272)": "psp"},
    "480p": {
        "Widescreen 16:9 (854x480)": "480pw",
        "Standard 4:3 (640x480)": "480p",
        "NTSC DVD (720x480)": "480pd",
    },
    "720p": {
        "Widescreen 16:9 (1280x720)": "720pw",
        "Standard 4:3 (960x720)": "720p",
    },
}


class PSPConverterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PSP Video Converter (MP4)")
        self.root.minsize(720, 650)

        self.log_queue: queue.Queue[Tuple[str, bool]] = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker_thread: Optional[threading.Thread] = None
        self.selected_files: List[Path] = []
        self.running = False

        # Core settings variables (lean defaults matching psp_converter.py)
        self.input_dir_var = tk.StringVar(value=str(core.DEFAULT_INPUT_DIR))
        self.output_dir_var = tk.StringVar(value=str(core.DEFAULT_OUTPUT_DIR))
        self.resolution_var = tk.StringVar(value="PSP (480x272)")
        self.aspect_ratio_var = tk.StringVar(value="Fixed (480x272)")
        self.final_resolution_var = tk.StringVar(value="")
        self.preset_var = tk.StringVar(value="slow")
        self.crf_var = tk.StringVar(value="24")
        self.audio_bitrate_var = tk.StringVar(value="128k")
        self.cpus_var = tk.StringVar(value=str(core.detect_default_cpus()))
        self.workers_var = tk.StringVar(value=str(core.DEFAULT_WORKERS))
        self.max_part_var = tk.StringVar(value=str(int(core.DEFAULT_MAX_PART_MINUTES)))
        self.scale_mode_var = tk.StringVar(value="pad")
        self.profile_var = tk.StringVar(value="main")

        self.keep_original_var = tk.BooleanVar(value=False)
        self.burn_subtitles_var = tk.BooleanVar(value=True)
        self.recursive_var = tk.BooleanVar(value=True)
        self.include_psp_var = tk.BooleanVar(value=False)
        self.overwrite_var = tk.BooleanVar(value=False)

        self.status_var = tk.StringVar(value="Ready.")
        self.ffmpeg_status_var = tk.StringVar(value="Checking FFmpeg...")
        self.progress_var = tk.DoubleVar(value=0.0)
        self.selected_files_var = tk.StringVar(value="Using input folder (no individual files selected)")

        self._build_ui()
        self._update_final_resolution_display()
        self._check_ffmpeg_status()
        self._poll_log_queue()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names() and sys.platform != "darwin":
            style.theme_use("clam")

        container = ttk.Frame(self.root, padding=12)
        container.pack(fill=tk.BOTH, expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(4, weight=1)

        # --- Folders & Files ---
        io_frame = ttk.LabelFrame(container, text="Input & Output", padding=10)
        io_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        io_frame.columnconfigure(1, weight=1)

        ttk.Label(io_frame, text="Input Folder:").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(io_frame, textvariable=self.input_dir_var).grid(row=0, column=1, sticky="ew", pady=3)
        ttk.Button(io_frame, text="Browse...", command=self._browse_input_dir).grid(
            row=0, column=2, padx=(6, 0), pady=3
        )
        ttk.Button(io_frame, text="Pick Files...", command=self._pick_files).grid(
            row=0, column=3, padx=(6, 0), pady=3
        )

        ttk.Label(io_frame, text="Output Folder:").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(io_frame, textvariable=self.output_dir_var).grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Button(io_frame, text="Browse...", command=self._browse_output_dir).grid(
            row=1, column=2, padx=(6, 0), pady=3
        )
        ttk.Button(io_frame, text="Open Done", command=self._open_output_dir).grid(
            row=1, column=3, padx=(6, 0), pady=3
        )

        files_row = ttk.Frame(io_frame)
        files_row.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(4, 0))
        files_row.columnconfigure(0, weight=1)
        ttk.Label(files_row, textvariable=self.selected_files_var).grid(row=0, column=0, sticky="w")
        self.clear_files_btn = ttk.Button(
            files_row, text="Use Folder Instead", command=self._clear_selected_files, state=tk.DISABLED
        )
        self.clear_files_btn.grid(row=0, column=1, sticky="e")

        # --- Encoding & Performance Settings ---
        settings_frame = ttk.LabelFrame(container, text="Conversion Settings", padding=10)
        settings_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        for col in (1, 3):
            settings_frame.columnconfigure(col, weight=1)

        presets = (
            "ultrafast",
            "superfast",
            "veryfast",
            "faster",
            "fast",
            "medium",
            "slow",
            "slower",
            "veryslow",
        )
        ttk.Label(settings_frame, text="Speed Preset:").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Combobox(
            settings_frame, textvariable=self.preset_var, values=presets, state="readonly", width=14
        ).grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=3)

        ttk.Label(settings_frame, text="Quality (CRF):").grid(row=0, column=2, sticky="w", padx=(0, 8), pady=3)
        ttk.Spinbox(settings_frame, from_=16, to=32, textvariable=self.crf_var, width=10).grid(
            row=0, column=3, sticky="ew", pady=3
        )

        ttk.Label(settings_frame, text="CPUs (2/4/8):").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Combobox(
            settings_frame, textvariable=self.cpus_var, values=("2", "4", "8"), state="readonly", width=14
        ).grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=3)

        ttk.Label(settings_frame, text="Parallel Videos:").grid(row=1, column=2, sticky="w", padx=(0, 8), pady=3)
        ttk.Spinbox(settings_frame, from_=1, to=4, textvariable=self.workers_var, width=10).grid(
            row=1, column=3, sticky="ew", pady=3
        )

        ttk.Label(settings_frame, text="Audio Bitrate:").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Combobox(
            settings_frame,
            textvariable=self.audio_bitrate_var,
            values=("96k", "128k", "160k", "192k"),
            state="readonly",
            width=14,
        ).grid(row=2, column=1, sticky="ew", padx=(0, 16), pady=3)

        ttk.Label(settings_frame, text="Auto-Split (min, 0=off):").grid(
            row=2, column=2, sticky="w", padx=(0, 8), pady=3
        )
        ttk.Spinbox(settings_frame, from_=0, to=240, increment=15, textvariable=self.max_part_var, width=10).grid(
            row=2, column=3, sticky="ew", pady=3
        )

        ttk.Label(settings_frame, text="Scale Mode:").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Combobox(
            settings_frame,
            textvariable=self.scale_mode_var,
            values=("pad", "crop", "stretch"),
            state="readonly",
            width=14,
        ).grid(row=3, column=1, sticky="ew", padx=(0, 16), pady=3)

        ttk.Label(settings_frame, text="H.264 Profile:").grid(row=3, column=2, sticky="w", padx=(0, 8), pady=3)
        ttk.Combobox(
            settings_frame,
            textvariable=self.profile_var,
            values=("main", "baseline"),
            state="readonly",
            width=10,
        ).grid(row=3, column=3, sticky="ew", pady=3)

        ttk.Label(settings_frame, text="Resolution:").grid(row=4, column=0, sticky="w", padx=(0, 8), pady=3)
        self.resolution_combo = ttk.Combobox(
            settings_frame,
            textvariable=self.resolution_var,
            values=tuple(RESOLUTION_LABELS.keys()),
            state="readonly",
            width=14,
        )
        self.resolution_combo.grid(row=4, column=1, sticky="ew", padx=(0, 16), pady=3)
        self.resolution_combo.bind("<<ComboboxSelected>>", self._on_resolution_changed)

        ttk.Label(settings_frame, text="Aspect Ratio:").grid(row=4, column=2, sticky="w", padx=(0, 8), pady=3)
        self.aspect_ratio_combo = ttk.Combobox(
            settings_frame,
            textvariable=self.aspect_ratio_var,
            values=tuple(ASPECT_OPTIONS_BY_RES["psp"].keys()),
            state="disabled",
            width=22,
        )
        self.aspect_ratio_combo.grid(row=4, column=3, sticky="ew", pady=3)
        self.aspect_ratio_combo.bind("<<ComboboxSelected>>", self._update_final_resolution_display)

        ttk.Label(settings_frame, text="Final Resolution:").grid(
            row=5, column=0, sticky="w", padx=(0, 8), pady=(6, 2)
        )
        ttk.Label(
            settings_frame,
            textvariable=self.final_resolution_var,
            font=("TkDefaultFont", 10, "bold"),
        ).grid(row=5, column=1, columnspan=3, sticky="w", pady=(6, 2))

        # --- Checkboxes ---
        toggles = ttk.LabelFrame(container, text="Options", padding=10)
        toggles.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        for col in (0, 1, 2):
            toggles.columnconfigure(col, weight=1)

        ttk.Checkbutton(
            toggles, text="Keep original files (do not delete)", variable=self.keep_original_var
        ).grid(row=0, column=0, sticky="w", pady=2)
        ttk.Checkbutton(
            toggles, text="Burn English subtitles", variable=self.burn_subtitles_var
        ).grid(row=0, column=1, sticky="w", pady=2)
        ttk.Checkbutton(
            toggles, text="Include subfolders", variable=self.recursive_var
        ).grid(row=0, column=2, sticky="w", pady=2)

        ttk.Checkbutton(
            toggles, text="Include already converted files", variable=self.include_psp_var
        ).grid(row=1, column=0, sticky="w", pady=2)
        ttk.Checkbutton(
            toggles, text="Overwrite existing files", variable=self.overwrite_var
        ).grid(row=1, column=1, sticky="w", pady=2)

        # --- Controls & Progress ---
        controls = ttk.Frame(container)
        controls.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        controls.columnconfigure(3, weight=1)

        self.start_btn = ttk.Button(controls, text="Start Converting", command=self._start_conversion)
        self.start_btn.grid(row=0, column=0, padx=(0, 6))

        self.stop_btn = ttk.Button(controls, text="Stop", command=self._stop_conversion, state=tk.DISABLED)
        self.stop_btn.grid(row=0, column=1, padx=(0, 6))

        ttk.Button(controls, text="Clear Log", command=self._clear_log).grid(row=0, column=2, padx=(0, 12))
        ttk.Label(controls, textvariable=self.ffmpeg_status_var).grid(row=0, column=3, sticky="e")

        self.progress_bar = ttk.Progressbar(controls, variable=self.progress_var, maximum=100.0)
        self.progress_bar.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(8, 2))
        ttk.Label(controls, textvariable=self.status_var).grid(row=2, column=0, columnspan=4, sticky="w")

        # --- Live Log ---
        log_frame = ttk.LabelFrame(container, text="Conversion Log", padding=6)
        log_frame.grid(row=4, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=14, state=tk.DISABLED, wrap=tk.WORD, font=("Courier", 10)
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")
        self.log_text.tag_configure("error", foreground="#c62828")

    def _check_ffmpeg_status(self) -> None:
        def _worker() -> None:
            ok, msg = ensure_ffmpeg_installed(log_fn=self._enqueue_log)
            self.root.after(0, lambda m=msg: self.ffmpeg_status_var.set(m))
            if not ok:
                self._enqueue_log(msg, error=True)

        threading.Thread(target=_worker, daemon=True).start()

    def _browse_input_dir(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.input_dir_var.get() or str(core.BASE_DIR))
        if chosen:
            self.input_dir_var.set(chosen)
            self._clear_selected_files()

    def _browse_output_dir(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.output_dir_var.get() or str(core.BASE_DIR))
        if chosen:
            self.output_dir_var.set(chosen)

    def _pick_files(self) -> None:
        ext_pattern = " ".join(f"*{ext}" for ext in sorted(core.SUPPORTED_EXTENSIONS))
        chosen = filedialog.askopenfilenames(
            title="Select Video Files",
            initialdir=self.input_dir_var.get() or str(core.BASE_DIR),
            filetypes=[("Supported Videos", ext_pattern), ("All Files", "*.*")],
        )
        if chosen:
            self.selected_files = [Path(p) for p in chosen]
            self.selected_files_var.set(f"Selected {len(self.selected_files)} file(s)")
            self.clear_files_btn.configure(state=tk.NORMAL)

    def _clear_selected_files(self) -> None:
        self.selected_files = []
        self.selected_files_var.set("Using input folder (no individual files selected)")
        self.clear_files_btn.configure(state=tk.DISABLED)

    def _open_output_dir(self) -> None:
        out_dir = Path(self.output_dir_var.get().strip() or str(core.DEFAULT_OUTPUT_DIR)).expanduser()
        try:
            open_in_file_manager(out_dir)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Open Folder Failed", str(exc))

    def _clear_log(self) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _enqueue_log(self, message: str, error: bool = False) -> None:
        self.log_queue.put((message, error))

    def _poll_log_queue(self) -> None:
        while True:
            try:
                message, is_error = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self.log_text.configure(state=tk.NORMAL)
            if is_error:
                self.log_text.insert(tk.END, message + "\n", "error")
            else:
                self.log_text.insert(tk.END, message + "\n")
            self.log_text.see(tk.END)
            self.log_text.configure(state=tk.DISABLED)
        self.root.after(100, self._poll_log_queue)

    def _set_running_state(self, running: bool) -> None:
        self.running = running
        self.start_btn.configure(state=tk.DISABLED if running else tk.NORMAL)
        self.stop_btn.configure(state=tk.NORMAL if running else tk.DISABLED)

    def _start_conversion(self) -> None:
        if self.running:
            return

        try:
            crf = int(self.crf_var.get())
            cpus = int(self.cpus_var.get())
            workers = max(1, int(self.workers_var.get()))
            max_part_minutes = float(self.max_part_var.get())
        except ValueError:
            messagebox.showerror("Invalid Setting", "CRF, CPUs, Parallel Videos, and Auto-Split must be numbers.")
            return

        output_dir = Path(self.output_dir_var.get().strip() or str(core.DEFAULT_OUTPUT_DIR)).expanduser()
        if self.selected_files:
            input_paths = list(self.selected_files)
        else:
            in_dir = Path(self.input_dir_var.get().strip() or str(core.DEFAULT_INPUT_DIR)).expanduser()
            in_dir.mkdir(parents=True, exist_ok=True)
            input_paths = [in_dir]

        try:
            ffmpeg_bin = core.find_binary("ffmpeg")
            ffprobe_bin = core.find_binary("ffprobe")
            files = core.collect_input_files(
                input_paths,
                recursive=self.recursive_var.get(),
                include_psp=self.include_psp_var.get(),
            )
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Cannot Start", str(exc))
            return

        if not files:
            messagebox.showinfo("No Videos Found", "No supported video files were found in the selected input.")
            return

        self.cancel_event.clear()
        self.progress_var.set(0.0)
        self._set_running_state(True)
        self.status_var.set(f"Starting {len(files)} video(s)...")

        resolution = self._get_selected_resolution()
        config = {
            "files": files,
            "output_dir": output_dir,
            "resolution": resolution,
            "cpus": cpus,
            "workers": workers,
            "crf": crf,
            "preset": self.preset_var.get(),
            "audio_bitrate": self.audio_bitrate_var.get(),
            "max_part_minutes": max_part_minutes,
            "scale_mode": self.scale_mode_var.get(),
            "profile": self.profile_var.get(),
            "delete_original": not self.keep_original_var.get(),
            "burn_subtitles": self.burn_subtitles_var.get(),
            "overwrite": self.overwrite_var.get(),
            "ffmpeg_bin": ffmpeg_bin,
            "ffprobe_bin": ffprobe_bin,
        }

        self.worker_thread = threading.Thread(target=self._run_batch, args=(config,), daemon=True)
        self.worker_thread.start()

    def _on_resolution_changed(self, _event=None) -> None:
        base_res = RESOLUTION_LABELS.get(self.resolution_var.get(), "psp")
        options = ASPECT_OPTIONS_BY_RES[base_res]
        labels = tuple(options.keys())
        self.aspect_ratio_combo.configure(values=labels)
        if base_res == "psp":
            self.aspect_ratio_var.set(labels[0])
            self.aspect_ratio_combo.configure(state="disabled")
            self._update_final_resolution_display()
            return

        self.aspect_ratio_combo.configure(state="readonly")
        current = self.aspect_ratio_var.get()
        if current not in options:
            matched = None
            if "4:3" in current:
                for label in labels:
                    if "4:3" in label:
                        matched = label
                        break
            self.aspect_ratio_var.set(matched or labels[0])
        self._update_final_resolution_display()

    def _get_selected_resolution(self) -> str:
        base_res = RESOLUTION_LABELS.get(self.resolution_var.get(), "psp")
        options = ASPECT_OPTIONS_BY_RES[base_res]
        return options.get(self.aspect_ratio_var.get(), next(iter(options.values())))

    def _update_final_resolution_display(self, _event=None) -> None:
        res_key = self._get_selected_resolution()
        width, height = core.get_resolution_dimensions(res_key)
        self.final_resolution_var.set(
            f"{width} x {height} px   (preset: {res_key}  |  output: *_{res_key}.mp4)"
        )
        self.root.title(f"PSP Video Converter ({width}x{height} MP4)")

    def _stop_conversion(self) -> None:
        if self.running and not self.cancel_event.is_set():
            self.cancel_event.set()
            self.status_var.set("Stopping active conversions (originals will be preserved)...")
            self._enqueue_log("Stop requested — terminating active FFmpeg jobs...", error=True)

    def _run_batch(self, cfg: dict) -> None:
        files: List[Tuple[Path, Optional[Path]]] = cfg["files"]
        total = len(files)
        host_cpus = os.cpu_count() or 2
        effective_cpus, worker_count, threads_per_worker = core.compute_resource_plan(
            cfg["cpus"], cfg["workers"], total
        )

        core.set_log_callback(self._enqueue_log)
        batch_start = time.monotonic()
        completed = 0
        failures = 0
        cancelled = 0

        res_w, res_h = core.get_resolution_dimensions(cfg["resolution"])
        split_note = f" | auto-split > {int(cfg['max_part_minutes'])}m" if cfg["max_part_minutes"] > 0 else ""
        sub_note = " | burn eng subs" if cfg["burn_subtitles"] else ""
        orig_note = " | keep originals" if not cfg["delete_original"] else " | delete originals"
        self._enqueue_log(
            f"Queued {total} video(s) | res={cfg['resolution']} ({res_w}x{res_h}) | "
            f"CPUs: {effective_cpus}/{host_cpus} "
            f"({worker_count} worker(s) x {threads_per_worker} thread(s)) | "
            f"preset={cfg['preset']} crf={cfg['crf']} audio={cfg['audio_bitrate']}"
            f"{split_note}{sub_note}{orig_note} -> {cfg['output_dir'].resolve()}"
        )

        def _run_one(idx: int, input_file: Path, rel_subdir: Optional[Path]) -> List[Path]:
            if self.cancel_event.is_set():
                raise core.ConversionCancelled("Cancelled before start")
            display_name = str(rel_subdir / input_file.name) if rel_subdir else input_file.name
            label = f"[{idx}/{total}] {display_name}"
            self._enqueue_log(f"{label} | Starting...")
            job_start = time.monotonic()
            outputs = core.convert_video(
                input_file,
                output_dir=cfg["output_dir"],
                relative_subdir=rel_subdir,
                resolution=cfg["resolution"],
                scale_mode=cfg["scale_mode"],
                profile=cfg["profile"],
                crf=cfg["crf"],
                audio_bitrate=cfg["audio_bitrate"],
                preset=cfg["preset"],
                threads=threads_per_worker,
                max_part_minutes=cfg["max_part_minutes"],
                burn_subtitles=cfg["burn_subtitles"],
                overwrite=cfg["overwrite"],
                delete_original=cfg["delete_original"],
                progress_label=label,
                ffmpeg_bin=cfg["ffmpeg_bin"],
                ffprobe_bin=cfg["ffprobe_bin"],
                cancel_event=self.cancel_event,
            )
            elapsed = time.monotonic() - job_start
            action = "moved to done & deleted original" if cfg["delete_original"] else "moved to done"
            names = ", ".join(p.name for p in outputs)
            self._enqueue_log(f"{label} | 100.0% Done in {core.format_duration(elapsed)} ({action}) -> {names}")
            return outputs

        try:
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                future_map = {
                    executor.submit(_run_one, idx, fpath, rel_sub): (idx, fpath)
                    for idx, (fpath, rel_sub) in enumerate(files, start=1)
                }
                for future in as_completed(future_map):
                    idx, fpath = future_map[future]
                    try:
                        future.result()
                    except core.ConversionCancelled:
                        cancelled += 1
                    except Exception as exc:  # noqa: BLE001
                        failures += 1
                        self._enqueue_log(f"[{idx}/{total}] Failed ({fpath.name}): {exc}", error=True)
                    finally:
                        completed += 1
                        pct = (completed / total) * 100.0
                        self.root.after(
                            0,
                            lambda p=pct, c=completed: (
                                self.progress_var.set(p),
                                self.status_var.set(f"Processed {c}/{total} video(s)..."),
                            ),
                        )
        finally:
            core.set_log_callback(None)

        total_elapsed = core.format_duration(time.monotonic() - batch_start)
        if self.cancel_event.is_set():
            summary = f"Stopped after {total_elapsed} ({completed - failures - cancelled} done, {cancelled} cancelled)."
            self._enqueue_log(summary, error=True)
        elif failures:
            summary = f"Finished with {failures} failure(s) out of {total} in {total_elapsed}."
            self._enqueue_log(summary, error=True)
        else:
            summary = f"All done! Converted {total} video(s) in {total_elapsed}."
            self._enqueue_log(summary)

        self.root.after(0, lambda s=summary: (self.status_var.set(s), self._set_running_state(False)))

    def _on_close(self) -> None:
        if self.running:
            if not messagebox.askyesno(
                "Conversion Running",
                "Conversions are still running. Stop active jobs and close?",
            ):
                return
            self.cancel_event.set()
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    PSPConverterApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
