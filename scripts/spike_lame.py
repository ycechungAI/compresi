"""T0.3 spike: LAME + FFmpeg facts F1-F5, F9, F10 (bytes/time), F13 and F14.

Measures only; changes no defaults (AGENTS section 2.1 rule 6). Re-runnable and deterministic
apart from encode timings:

    uv run python scripts/spike_lame.py [--corpus corpus/bench] [--skip-visqol] [--sections f1,f2]

Writes docs/spikes/lame.json (raw numbers) and docs/spikes/lame_report.md (all tables).
Temp files go to --workdir (default .spike_work/, git-ignored), never next to a source file.
"""

import argparse
import hashlib
import platform
import re
import statistics
import sys
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import spike_common as c
from scipy import signal as sps

from audioconvert import proc

REF_MODE = ("-b", "128", "--cbr")  # spec 8.1 REFERENCE_PARAMS: CBR 128, joint stereo, default -q
Q_LABEL = {None: "default"}


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    def cell(v: Any) -> str:
        if isinstance(v, float):
            return f"{v:.3f}"
        return str(v)

    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def ffprobe_stream(mp3: bytes) -> dict[str, str]:
    argv = [
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,sample_rate,channels:format=format_name", "-of", "default=nw=1",
        "-i", "pipe:0",
    ]  # fmt: skip
    res = proc.run(argv, timeout_s=60, input=mp3)
    out = {}
    for line in res.stdout.decode().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k] = v
    return out


def qval(stderr: str) -> int | None:
    m = re.search(r"qval=(\d+)", stderr)
    return int(m.group(1)) if m else None


def enc(s: c.Signal, mode: tuple[str, ...], **kw: Any) -> c.Encoded:
    return c.run_lame(s.pcm, c.lame_argv(mode, channels=s.channels, **kw))


# --------------------------------------------------------------------------------------
# F1, F2
# --------------------------------------------------------------------------------------


def sec_f1(sigs: list[c.Signal], work: Path) -> dict[str, Any]:
    rows = []
    for s in sigs:
        argv = c.lame_argv(REF_MODE, channels=s.channels)
        e = c.run_lame(s.pcm, argv)
        ef = c.run_lame_to_file(s.pcm, argv, work / f"{s.name}.ref.mp3")
        plain = c.run_lame(s.pcm, c.lame_argv(("-b", "128"), channels=s.channels))
        sc = c.scan_mp3(ef.mp3)
        edges = c.parse_lowpass(e.stderr)
        rows.append(
            {
                "signal": s.name,
                "argv": " ".join(argv),
                "stderr_lowpass_lines": c.lowpass_lines(e.stderr),
                "edges_hz": edges,
                "upper_edge_hz": edges[1] if edges else None,
                "lame_tag_lowpass_hz": sc.lame_lowpass_hz,
                "qval_reported": qval(e.stderr),
                "cbr_flag_is_noop": plain.mp3 == e.mp3,
                "stderr_full": e.stderr,
            }
        )
    return {"rows": rows}


def sec_f2(sigs: list[c.Signal], _work: Path) -> dict[str, Any]:
    rows = []
    vs = [i * 0.5 for i in range(19)]
    for s in sigs:
        for lp in (None, 17.0):
            for v in vs:
                e = enc(s, ("-V", f"{v:g}"), lowpass_khz=lp)
                edges = c.parse_lowpass(e.stderr)
                rows.append(
                    {
                        "signal": s.name,
                        "lowpass_arg_khz": lp,
                        "V": v,
                        "bytes": len(e.mp3),
                        "kbps": c.avg_kbps(len(e.mp3), s.duration_s),
                        "edges_hz": edges,
                        "qval_reported": qval(e.stderr),
                    }
                )
    return {"rows": rows}


# --------------------------------------------------------------------------------------
# F3, F4
# --------------------------------------------------------------------------------------


def sec_f3_f4(sigs: list[c.Signal], work: Path) -> dict[str, Any]:
    f3 = []
    for s in sigs:
        for mode in (REF_MODE, ("-V", "5")):
            ef = c.run_lame_to_file(s.pcm, c.lame_argv(mode, channels=s.channels), work / "f3.mp3")
            es = enc(s, mode)
            for where, e in (("file", ef), ("stdout", es)):
                sc = c.scan_mp3(e.mp3)
                f3.append(
                    {
                        "signal": s.name,
                        "mode": " ".join(mode),
                        "output": where,
                        "starts_with_ID3": e.mp3[:3] == b"ID3",
                        "ends_with_TAG_v1": e.mp3[-128:-125] == b"TAG",
                        "id3_size": sc.id3_size,
                        "xing_kind": sc.xing_kind,
                    }
                )
    f4 = []
    by_name = {s.name: s for s in sigs}
    cases = [
        ("stereo raw, -m j, --resample 44.1", by_name["music_stereo"], ("-V", "5"), {}),
        ("mono raw, -m m, --resample 44.1", by_name["music_mono"], ("-V", "5"), {}),
    ]
    for label, s, mode, kw in cases:
        e = enc(s, mode, **kw)
        info = ffprobe_stream(e.mp3)
        f4.append(
            {"case": label, "ffprobe": info, "stderr_last_line": e.stderr.strip().splitlines()[-1]}
        )
    # mono PCM but no '-m m' (what happens if we forget it?)
    mono = by_name["music_mono"]
    argv = [a for a in c.lame_argv(("-V", "5"), channels=1) if a not in ("-m", "m")]
    e = c.run_lame(mono.pcm, argv)
    f4.append(
        {
            "case": "mono raw WITHOUT -m m",
            "ffprobe": ffprobe_stream(e.mp3),
            "stderr_last_line": e.stderr.strip().splitlines()[-1],
        }
    )
    # What if --resample is left out? (LAME may pick another rate at low bitrates.)
    stereo = by_name["music_stereo"]
    for mode in (("-b", "32", "--cbr"), ("-b", "64", "--cbr"), ("-V", "9"), ("-b", "128", "--cbr")):
        for with_resample in (False, True):
            argv = c.lame_argv(mode, channels=2)
            if not with_resample:
                i = argv.index("--resample")
                del argv[i : i + 2]
            e = c.run_lame(stereo.pcm, argv)
            f4.append(
                {
                    "case": f"{' '.join(mode)} {'with' if with_resample else 'WITHOUT'} --resample",
                    "ffprobe": ffprobe_stream(e.mp3),
                    "stderr_last_line": e.stderr.strip().splitlines()[-1],
                }
            )
    return {"f3": f3, "f4": f4}


# --------------------------------------------------------------------------------------
# F5 (gapless decode via pipe), F13 (Xing counts)
# --------------------------------------------------------------------------------------


def mpg123_decode(path: Path, channels: int) -> c.I16:
    res = proc.run(
        ["mpg123", "-q", "--encoding", "s16", "-r", "44100", "-s", str(path)], timeout_s=120
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.decode(errors="replace"))
    return np.frombuffer(res.stdout, dtype="<i2").reshape(-1, channels).copy()


def sec_f5(sigs: list[c.Signal], work: Path) -> dict[str, Any]:
    rows = []
    for s in sigs:
        for label, lo_s, hi_s in (("full", 0.0, s.duration_s), ("10s excerpt", 5.0, 15.0)):
            src = s.pcm[int(lo_s * c.SR) : int(hi_s * c.SR)]
            ref_mono = c.mono_mix(src)
            for mode_name, mode, kw in (
                ("VBR -V5 -q0 --lowpass 17", ("-V", "5"), {"q": 0, "lowpass_khz": 17.0}),
                ("CBR 128 (reference)", REF_MODE, {}),
            ):
                argv = c.lame_argv(mode, channels=s.channels, noreplaygain=True, **kw)
                outputs = {
                    "stdout": c.run_lame(src, argv),
                    "file": c.run_lame_to_file(src, argv, work / "f5.mp3"),
                }
                for out_kind, e in outputs.items():
                    path = work / f"f5_{out_kind}.mp3"
                    path.write_bytes(e.mp3)
                    sc = c.scan_mp3(e.mp3)
                    decoders: dict[str, Callable[[], c.I16]] = {
                        "ffmpeg pipe (-f mp3 -i pipe:0)": lambda e=e, ch=s.channels: (
                            c.ffmpeg_decode_mp3(e.mp3, ch)
                        ),
                        "ffmpeg file path": lambda path=path, ch=s.channels: c.ffmpeg_decode_file(
                            path, ch
                        ),
                        "mpg123": lambda path=path, ch=s.channels: mpg123_decode(path, ch),
                    }
                    for dec_name, fn in decoders.items():
                        dec = fn()
                        lag, peak = c.xcorr_lag(ref_mono, c.mono_mix(dec))
                        rows.append(
                            {
                                "signal": s.name,
                                "length": label,
                                "encode": mode_name,
                                "lame_output": out_kind,
                                "decoder": dec_name,
                                "src_samples": len(src),
                                "decoded_samples": len(dec),
                                "diff_samples": len(dec) - len(src),
                                "lag_samples": lag,
                                "peak_corr": peak,
                                "has_xing_frame": bool(sc.xing_kind),
                                "tag_delay": sc.lame_delay,
                                "tag_padding": sc.lame_padding,
                            }
                        )
    return {"rows": rows}


def sec_f13(sigs: list[c.Signal], work: Path) -> dict[str, Any]:
    rows = []
    for s in sigs:
        for mode_name, mode in (
            ("CBR128", REF_MODE),
            ("V5", ("-V", "5")),
            ("V0", ("-V", "0")),
            ("V9", ("-V", "9")),
        ):
            e = c.run_lame_to_file(s.pcm, c.lame_argv(mode, channels=s.channels), work / "f13.mp3")
            sc = c.scan_mp3(e.mp3)
            h = int.from_bytes(e.mp3[sc.id3_size : sc.id3_size + 4], "big")
            first_len = 144 * c._BITRATES_KBPS[(h >> 12) & 15] * 1000 // c.SR + ((h >> 9) & 1)
            rows.append(
                {
                    "signal": s.name,
                    "mode": mode_name,
                    "kind": sc.xing_kind,
                    "scanned_frames_total": sc.frames,
                    "xing_frames": sc.xing_frames,
                    "xing_frames_eq_scanned_minus_1": sc.xing_frames == sc.frames - 1,
                    "xing_bytes": sc.xing_bytes,
                    "file_bytes": len(e.mp3),
                    "xing_bytes_eq_file_bytes": sc.xing_bytes == len(e.mp3),
                    "lame_music_len": sc.lame_music_len,
                    "music_len_eq_file_bytes": sc.lame_music_len == len(e.mp3),
                    "first_frame_bytes": first_len,
                    "delay": sc.lame_delay,
                    "padding": sc.lame_padding,
                    "trailing_bytes": sc.trailing_bytes,
                    "has_toc": sc.has_toc,
                    "encoder_string": sc.lame_encoder,
                    "lame_tag_lowpass_hz": sc.lame_lowpass_hz,
                    "id3_size": sc.id3_size,
                }
            )
    return {"rows": rows}


# --------------------------------------------------------------------------------------
# F10 (bytes + time), F14 (regression check)
# --------------------------------------------------------------------------------------


F10_MODES: list[tuple[str, tuple[str, ...]]] = [
    ("VBR -V2", ("-V", "2")),
    ("VBR -V5", ("-V", "5")),
    ("VBR -V7", ("-V", "7")),
    ("CBR 128", REF_MODE),
]


def sec_f10(sigs: list[c.Signal], _work: Path) -> dict[str, Any]:
    """Bytes and encode time per -q, for VBR (V2/V5/V7) and CBR 128 (default lowpass, stdout)."""
    rows = []
    for s in sigs:
        for mode_name, mode in F10_MODES:
            prev: bytes | None = None
            for q in (0, 1, 2, 3, 4, 5):
                times, e = [], None
                for _ in range(3):
                    e = enc(s, mode, q=q, noreplaygain=True)
                    times.append(e.seconds)
                assert e is not None
                rows.append(
                    {
                        "signal": s.name,
                        "mode": mode_name,
                        "q": q,
                        "bytes": len(e.mp3),
                        "kbps": c.avg_kbps(len(e.mp3), s.duration_s),
                        "encode_s_median": statistics.median(times),
                        "realtime_x": s.duration_s / statistics.median(times),
                        "stream_identical_to_previous_q": prev == e.mp3,
                    }
                )
                prev = e.mp3
        e = enc(s, ("-V", "5"), q=0)  # ReplayGain analysis ON, as the final encode runs it
        rows.append(
            {
                "signal": s.name,
                "mode": "VBR -V5",
                "q": "0 +replaygain",
                "bytes": len(e.mp3),
                "kbps": c.avg_kbps(len(e.mp3), s.duration_s),
                "encode_s_median": e.seconds,
                "realtime_x": s.duration_s / e.seconds,
                "stream_identical_to_previous_q": None,
            }
        )
    return {"rows": rows}


def snr_db(ref: c.F64, deg: c.F64) -> float:
    n = min(len(ref), len(deg))
    err = ref[:n] - deg[:n]
    return float(10 * np.log10((ref[:n] ** 2).sum() / ((err**2).sum() + 1e-20) + 1e-20))


def hf_lsd_db(ref: c.F64, deg: c.F64, lo_hz: float = 12000.0, hi_hz: float = 16300.0) -> float:
    """Extra metric (spike definition, similar in spirit to spec G2): band log-spectral distance."""
    n = min(len(ref), len(deg))
    f, _, zr = sps.stft(ref[:n], c.SR, window="hann", nperseg=2048, noverlap=1024, boundary=None)
    _, _, zd = sps.stft(deg[:n], c.SR, window="hann", nperseg=2048, noverlap=1024, boundary=None)
    band = (f >= lo_hz) & (f <= hi_hz)
    pr, pd = np.abs(zr[band]) ** 2, np.abs(zd[band]) ** 2
    src_db = 10 * np.log10(pr.mean(axis=0) + 1e-12)
    keep = src_db > -70.0
    if keep.sum() < 0.1 * keep.size:
        return float("nan")
    d = 10 * np.log10(pd + 1e-12) - 10 * np.log10(pr + 1e-12)
    return float(np.sqrt((d**2).mean(axis=0))[keep].mean())


F14_ITEMS: list[tuple[str, tuple[str, ...], int | None]] = [
    *[("CBR128", REF_MODE, q) for q in (None, 0, 2, 3, 4, 5)],
    *[("ABR128", ("--abr", "128"), q) for q in (None, 0, 2, 3, 4)],
    *[("VBR-V5", ("-V", "5"), q) for q in (None, 0, 2, 4)],
]


def sec_f14(sigs: list[c.Signal], _work: Path, skip_visqol: bool) -> dict[str, Any]:
    ident = []
    rows = []
    for s in sigs:
        # Step 1: which -q is the default? Compare streams for CBR 128 across q = default, 0..9.
        streams = {q: enc(s, REF_MODE, q=q) for q in [None, *range(10)]}
        groups: dict[str, list[str]] = {}
        for q, e in streams.items():
            groups.setdefault(sha(e.mp3), []).append("default" if q is None else f"q{q}")
        dec_default = sha(c.ffmpeg_decode_mp3(streams[None].mp3, s.channels).tobytes())
        dec_q3 = sha(c.ffmpeg_decode_mp3(streams[3].mp3, s.channels).tobytes())
        ident.append(
            {
                "signal": s.name,
                "identical_stream_groups": list(groups.values()),
                "default_stderr_qval": qval(streams[None].stderr),
                "decoded_pcm_default_eq_q3": dec_default == dec_q3,
                "stream_default_eq_q3": streams[None].mp3 == streams[3].mp3,
            }
        )
        # Steps 2-5: encode, decode, align, score.
        for family, mode, q in F14_ITEMS:
            e = streams[q] if family == "CBR128" else enc(s, mode, q=q)
            dec = c.ffmpeg_decode_mp3(e.mp3, s.channels)
            aligned, lag = c.align_pcm(s.pcm, dec)
            q_visqol = None if skip_visqol else c.visqol_audio(s.pcm, aligned)
            ref_m, deg_m = c.mono_mix(s.pcm), c.mono_mix(aligned)
            rows.append(
                {
                    "signal": s.name,
                    "family": family,
                    "q_arg": Q_LABEL.get(q, q),
                    "bytes": len(e.mp3),
                    "kbps": c.avg_kbps(len(e.mp3), s.duration_s),
                    "visqol_moslqo": q_visqol,
                    "snr_db": snr_db(ref_m, deg_m),
                    "hf_lsd_db_12_16k": hf_lsd_db(ref_m, deg_m),
                    "lag_removed_samples": lag,
                    "qval_reported": qval(e.stderr),
                }
            )
    return {"identity": ident, "rows": rows, "verdict": f14_verdict(rows)}


def f14_verdict(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mechanical reading of the todo's regression signature; the human verdict is in facts.md."""
    out: dict[str, Any] = {}
    sigs = sorted({r["signal"] for r in rows})
    for family in ("CBR128", "ABR128", "VBR-V5"):
        deltas: dict[str, dict[str, float]] = {}
        for sname in sigs:
            sel = {
                str(r["q_arg"]): r for r in rows if r["signal"] == sname and r["family"] == family
            }
            if "4" not in sel or sel["4"]["visqol_moslqo"] is None:
                continue
            base = sel["4"]["visqol_moslqo"]
            deltas[sname] = {k: v["visqol_moslqo"] - base for k, v in sel.items() if k != "4"}
        flagged = [
            (sname, k, d)
            for sname, dd in deltas.items()
            for k, d in dd.items()
            if k in ("default", "3", "2") and d < -0.05
        ]
        worse_than_q4 = {
            k: sum(1 for dd in deltas.values() if dd.get(k, 0) < 0)
            for k in ("default", "3", "2", "0", "5")
        }
        out[family] = {
            "delta_vs_q4": deltas,
            "flagged_gt_0.05": flagged,
            "items_below_q4_per_setting": worse_than_q4,
            "n_items": len(deltas),
        }
    return out


# --------------------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------------------


def report(res: dict[str, Any]) -> str:
    out = [
        f"# T0.3 LAME spike raw tables ({res['date']})",
        "",
        "```",
        *res["env"].values(),
        "```",
        "",
    ]
    out += [
        "Signals: " + ", ".join(f"{k} (pcm sha {v['pcm_sha']})" for k, v in res["signals"].items()),
        "",
    ]
    if "f1" in res:
        out += ["## F1 reference lowpass", ""]
        out.append(
            md_table(
                [
                    "signal",
                    "stderr transition band",
                    "upper edge Hz",
                    "LAME-tag lowpass Hz",
                    "qval",
                    "--cbr no-op",
                ],
                [
                    [
                        r["signal"],
                        r["edges_hz"],
                        r["upper_edge_hz"],
                        r["lame_tag_lowpass_hz"],
                        r["qval_reported"],
                        r["cbr_flag_is_noop"],
                    ]
                    for r in res["f1"]["rows"]
                ],
            )
        )
        out += ["", "```", res["f1"]["rows"][0]["stderr_full"].rstrip(), "```", ""]
    if "f2" in res:
        out += ["## F2 V sweep (average kbps / upper lowpass edge Hz)", ""]
        sig_names = sorted({r["signal"] for r in res["f2"]["rows"]})
        for lp in (None, 17.0):
            out += [f"### {'default lowpass' if lp is None else '--lowpass 17'}", ""]
            vs = sorted({r["V"] for r in res["f2"]["rows"]})
            rows = []
            for v in vs:
                row: list[Any] = [f"{v:g}"]
                for sname in sig_names:
                    r = next(
                        x
                        for x in res["f2"]["rows"]
                        if x["signal"] == sname and x["V"] == v and x["lowpass_arg_khz"] == lp
                    )
                    row.append(f"{r['kbps']:.1f} / {r['edges_hz'][1] if r['edges_hz'] else '-'}")
                rows.append(row)
            out += [md_table(["V", *sig_names], rows), ""]
    if "f3_f4" in res:
        out += [
            "## F3 ID3 by default",
            "",
            md_table(
                ["signal", "mode", "output", "ID3v2 header", "ID3v1 tail", "Xing/Info"],
                [
                    [
                        r["signal"],
                        r["mode"],
                        r["output"],
                        r["starts_with_ID3"],
                        r["ends_with_TAG_v1"],
                        r["xing_kind"] or "none",
                    ]
                    for r in res["f3_f4"]["f3"]
                ],
            ),
            "",
        ]
        out += [
            "## F4 raw input / resample",
            "",
            md_table(
                ["case", "ffprobe", "last stderr line"],
                [[r["case"], r["ffprobe"], r["stderr_last_line"]] for r in res["f3_f4"]["f4"]],
            ),
            "",
        ]
    if "f5" in res:
        out += [
            "## F5 decode alignment",
            "",
            md_table(
                [
                    "signal",
                    "len",
                    "encode",
                    "LAME out",
                    "decoder",
                    "src",
                    "decoded",
                    "diff",
                    "lag",
                    "peak corr",
                    "Xing frame",
                ],
                [
                    [
                        r["signal"],
                        r["length"],
                        r["encode"],
                        r["lame_output"],
                        r["decoder"],
                        r["src_samples"],
                        r["decoded_samples"],
                        r["diff_samples"],
                        r["lag_samples"],
                        r["peak_corr"],
                        r["has_xing_frame"],
                    ]
                    for r in res["f5"]["rows"]
                ],
            ),
            "",
        ]
    if "f13" in res:
        out += [
            "## F13 Xing/Info counts (file output)",
            "",
            md_table(
                [
                    "signal",
                    "mode",
                    "tag",
                    "scanned frames",
                    "xing frames",
                    "== scanned-1",
                    "xing bytes",
                    "file bytes",
                    "== file",
                    "LAME music_len",
                    "delay",
                    "padding",
                ],
                [
                    [
                        r["signal"],
                        r["mode"],
                        r["kind"],
                        r["scanned_frames_total"],
                        r["xing_frames"],
                        r["xing_frames_eq_scanned_minus_1"],
                        r["xing_bytes"],
                        r["file_bytes"],
                        r["xing_bytes_eq_file_bytes"],
                        r["lame_music_len"],
                        r["delay"],
                        r["padding"],
                    ]
                    for r in res["f13"]["rows"]
                ],
            ),
            "",
        ]
    if "f10" in res:
        out += [
            "## F10 -q vs bytes/time (default lowpass, stdout, --noreplaygain)",
            "",
            md_table(
                [
                    "signal",
                    "mode",
                    "-q",
                    "bytes",
                    "kbps",
                    "encode s (median of 3)",
                    "x realtime",
                    "same stream as previous -q",
                ],
                [
                    [
                        r["signal"],
                        r["mode"],
                        r["q"],
                        r["bytes"],
                        r["kbps"],
                        r["encode_s_median"],
                        r["realtime_x"],
                        r["stream_identical_to_previous_q"],
                    ]
                    for r in res["f10"]["rows"]
                ],
            ),
            "",
        ]
    if "f14" in res:
        out += ["## F14 step 1: which -q is the default for -b 128?", ""]
        for r in res["f14"]["identity"]:
            out.append(
                f"- {r['signal']}: stderr qval={r['default_stderr_qval']}; "
                f"identical-stream groups: {r['identical_stream_groups']}; "
                f"default==q3 stream: {r['stream_default_eq_q3']}, "
                f"decoded PCM: {r['decoded_pcm_default_eq_q3']}"
            )
        out += [
            "",
            "## F14 q/bytes table",
            "",
            md_table(
                [
                    "signal",
                    "family",
                    "-q",
                    "bytes",
                    "kbps",
                    "ViSQOL MOS-LQO",
                    "SNR dB",
                    "HF LSD dB (12-16.3k)",
                ],
                [
                    [
                        r["signal"],
                        r["family"],
                        r["q_arg"],
                        r["bytes"],
                        r["kbps"],
                        r["visqol_moslqo"] if r["visqol_moslqo"] is not None else "-",
                        r["snr_db"],
                        r["hf_lsd_db_12_16k"],
                    ]
                    for r in res["f14"]["rows"]
                ],
            ),
            "",
        ]
        out += ["## F14 mechanical reading (delta MOS vs -q 4, same family)", ""]
        for fam, v in res["f14"]["verdict"].items():
            out.append(
                f"- {fam}: n={v['n_items']}; default/q3/q2 below q4 by >0.05: "
                f"{v['flagged_gt_0.05'] or 'none'}; "
                f"items below q4 per setting: {v['items_below_q4_per_setting']}"
            )
        out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--workdir", type=Path, default=c.DEFAULT_WORKDIR)
    ap.add_argument("--corpus", type=Path, default=c.ROOT / "corpus" / "bench")
    ap.add_argument("--seconds", type=float, default=30.0, help="length of the synthetic signals")
    ap.add_argument("--skip-visqol", action="store_true")
    ap.add_argument("--sections", default="f1,f2,f3_f4,f5,f10,f13,f14")
    ap.add_argument("--out", default="lame")
    args = ap.parse_args()
    work: Path = args.workdir
    work.mkdir(parents=True, exist_ok=True)

    sigs = c.make_signals(args.seconds)
    real = c.load_real_tracks(args.corpus)
    sigs += real
    for s in sigs:
        c.write_wav(work / f"{s.name}.wav", s.pcm)

    res: dict[str, Any] = {
        "date": date.today().isoformat(),
        "env": {
            **c.tool_versions(),
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "platform": platform.platform(),
        },
        "signals": {
            s.name: {"pcm_sha": sha(s.pcm.tobytes()), "note": s.note, "channels": s.channels}
            for s in sigs
        },
        "real_tracks_used": len(real),
    }
    wanted = set(args.sections.split(","))
    steps: dict[str, Callable[[], dict[str, Any]]] = {
        "f1": lambda: sec_f1(sigs, work),
        "f2": lambda: sec_f2(sigs, work),
        "f3_f4": lambda: sec_f3_f4(sigs, work),
        "f5": lambda: sec_f5(sigs, work),
        "f13": lambda: sec_f13(sigs, work),
        "f10": lambda: sec_f10(sigs, work),
        "f14": lambda: sec_f14(sigs, work, args.skip_visqol),
    }
    for name, fn in steps.items():
        if name in wanted:
            t0 = time.perf_counter()
            res[name] = fn()
            print(f"{name}: done in {time.perf_counter() - t0:.1f}s", flush=True)

    json_path = c.save_json(f"{args.out}.json", res)
    md_path = c.SPIKE_DIR / f"{args.out}_report.md"
    md_path.write_text(report(res) + "\n")
    print(f"wrote {json_path.relative_to(c.ROOT)} and {md_path.relative_to(c.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
