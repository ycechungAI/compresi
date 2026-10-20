"""T0.3 step 6 spike: LAME 3.100 vs LAME 4.0 (F14, D-001). Not part of the product.

Measures only; changes no defaults (AGENTS section 2.1 rule 6). The 3.100 binary is a scratch
build that is never on PATH and never used by the project; pass it by absolute path:

    uv run python scripts/spike_lame_310.py --lame-310 /abs/path/to/lame-3.100/frontend/lame \
        [--lame-40 /opt/homebrew/bin/lame] [--corpus corpus/bench] [--skip-visqol]

Part A: for each signal, the reference encode (`-b 128 --cbr`, default -q) with both binaries:
stream bytes, decoded PCM (bit-identical or not), and the same for an explicit -q 3.
Part B: CBR 128 and ABR 128 at -q 0, 2, 3, 4 with both binaries: bytes, ViSQOL (spec 8.5), SNR.

Writes docs/spikes/lame_310.json and docs/spikes/lame_310_report.md.
"""

import argparse
import platform
import shutil
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import spike_common as c
from spike_lame import REF_MODE, hf_lsd_db, md_table, qval, sha, snr_db

from audioconvert import proc

Q_VALUES = (0, 2, 3, 4)
FAMILIES: list[tuple[str, tuple[str, ...]]] = [
    ("CBR128", REF_MODE),
    ("ABR128", ("--abr", "128")),
]


def version_line(binary: Path) -> str:
    res = proc.run([str(binary), "--version"], timeout_s=10)
    text = (res.stdout + res.stderr).decode(errors="replace").strip()
    return text.splitlines()[0] if text else ""


def argv_for(binary: Path, mode: tuple[str, ...], channels: int, q: int | None) -> list[str]:
    argv = c.lame_argv(mode, channels=channels, q=q)
    return [str(binary), *argv[1:]]


def pcm_diff(a: c.I16, b: c.I16) -> dict[str, Any]:
    n = min(len(a), len(b))
    d = a[:n].astype(np.int32) - b[:n].astype(np.int32)
    nz = np.flatnonzero(np.any(d != 0, axis=1))
    return {
        "identical": bool(len(a) == len(b) and nz.size == 0),
        "len_a": int(len(a)),
        "len_b": int(len(b)),
        "differing_frames": int(nz.size),
        "max_abs_diff": int(np.abs(d).max()) if d.size else 0,
        "first_diff_frame": int(nz[0]) if nz.size else None,
        "snr_between_db": snr_db(c.mono_mix(a), c.mono_mix(b)) if nz.size else None,
    }


def first_diff_byte(a: bytes, b: bytes) -> int | None:
    for i, (x, y) in enumerate(zip(a, b, strict=False)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def pcm_label(d: dict[str, Any]) -> str:
    if d["identical"]:
        return "bit-identical"
    return f"DIFFERENT ({d['differing_frames']} samples, max {d['max_abs_diff']})"


def count_diff_bytes(a: bytes, b: bytes) -> int:
    return sum(1 for x, y in zip(a, b, strict=False) if x != y) + abs(len(a) - len(b))


def part_a(sigs: list[c.Signal], bins: dict[str, Path], work: Path) -> list[dict[str, Any]]:
    rows = []
    for s in sigs:
        for q in (None, 3):
            enc = {
                name: c.run_lame(s.pcm, argv_for(b, REF_MODE, s.channels, q))
                for name, b in bins.items()
            }
            dec = {name: c.ffmpeg_decode_mp3(e.mp3, s.channels) for name, e in enc.items()}
            # File output too: the spec's final-encode path writes a seekable file with an Info tag.
            files = {
                name: c.run_lame_to_file(
                    s.pcm, argv_for(b, REF_MODE, s.channels, q), work / f"{s.name}.{name}.q{q}.mp3"
                )
                for name, b in bins.items()
            }
            fdec = {
                name: c.ffmpeg_decode_file(work / f"{s.name}.{name}.q{q}.mp3", s.channels)
                for name in bins
            }
            rows.append(
                {
                    "signal": s.name,
                    "q_arg": "default" if q is None else q,
                    "qval_3100": qval(enc["3.100"].stderr),
                    "qval_40": qval(enc["4.0"].stderr),
                    "bytes_3100": len(enc["3.100"].mp3),
                    "bytes_40": len(enc["4.0"].mp3),
                    "stream_identical": enc["3.100"].mp3 == enc["4.0"].mp3,
                    "stream_first_diff_byte": first_diff_byte(enc["3.100"].mp3, enc["4.0"].mp3),
                    "stream_diff_bytes": count_diff_bytes(enc["3.100"].mp3, enc["4.0"].mp3),
                    "pcm": pcm_diff(dec["3.100"], dec["4.0"]),
                    "file_pcm": pcm_diff(fdec["3.100"], fdec["4.0"]),
                    "file_bytes_3100": len(files["3.100"].mp3),
                    "file_bytes_40": len(files["4.0"].mp3),
                    "lowpass_lines_3100": c.lowpass_lines(enc["3.100"].stderr),
                    "lowpass_lines_40": c.lowpass_lines(enc["4.0"].stderr),
                    "stream_sha_3100": sha(enc["3.100"].mp3),
                    "stream_sha_40": sha(enc["4.0"].mp3),
                }
            )
    return rows


def part_b(sigs: list[c.Signal], bins: dict[str, Path], skip_visqol: bool) -> list[dict[str, Any]]:
    rows = []
    for s in sigs:
        ref_m = c.mono_mix(s.pcm)
        for family, mode in FAMILIES:
            for q in Q_VALUES:
                row: dict[str, Any] = {"signal": s.name, "family": family, "q_arg": q}
                streams: dict[str, bytes] = {}
                decoded: dict[str, c.I16] = {}
                for name, b in bins.items():
                    e = c.run_lame(s.pcm, argv_for(b, mode, s.channels, q))
                    dec = c.ffmpeg_decode_mp3(e.mp3, s.channels)
                    aligned, lag = c.align_pcm(s.pcm, dec)
                    deg_m = c.mono_mix(aligned)
                    streams[name] = e.mp3
                    decoded[name] = dec
                    tag = name.replace(".", "")
                    row[f"bytes_{tag}"] = len(e.mp3)
                    row[f"kbps_{tag}"] = c.avg_kbps(len(e.mp3), s.duration_s)
                    row[f"visqol_{tag}"] = None if skip_visqol else c.visqol_audio(s.pcm, aligned)
                    row[f"snr_db_{tag}"] = snr_db(ref_m, deg_m)
                    row[f"hf_lsd_db_{tag}"] = hf_lsd_db(ref_m, deg_m)
                    row[f"seconds_{tag}"] = e.seconds
                    row[f"lag_{tag}"] = lag
                row["stream_identical"] = streams["3.100"] == streams["4.0"]
                row["stream_diff_bytes"] = count_diff_bytes(streams["3.100"], streams["4.0"])
                row["pcm"] = pcm_diff(decoded["3.100"], decoded["4.0"])
                rows.append(row)
                print(
                    f"  {s.name} {family} q{q}: bytes {row['bytes_3100']} / {row['bytes_40']}"
                    f" identical={row['stream_identical']}",
                    flush=True,
                )
    return rows


def deltas_vs_q4(rows: list[dict[str, Any]], tag: str) -> dict[str, dict[str, dict[str, float]]]:
    out: dict[str, dict[str, dict[str, float]]] = {}
    for family, _ in FAMILIES:
        for sname in sorted({r["signal"] for r in rows}):
            sel = {r["q_arg"]: r for r in rows if r["signal"] == sname and r["family"] == family}
            if 4 not in sel or sel[4][f"visqol_{tag}"] is None:
                continue
            base = sel[4][f"visqol_{tag}"]
            out.setdefault(family, {})[sname] = {
                str(k): v[f"visqol_{tag}"] - base for k, v in sel.items() if k != 4
            }
    return out


def report(res: dict[str, Any]) -> str:
    out = [f"# T0.3 step 6: LAME 3.100 vs 4.0 ({res['date']})", "", "```"]
    out += [f"3.100: {res['env']['lame_3100']}", f"4.0:   {res['env']['lame_40']}", "```", ""]
    out += [
        "Signals: " + ", ".join(f"{k} (pcm sha {v['pcm_sha']})" for k, v in res["signals"].items()),
        f"Real tracks used: {res['real_tracks_used']}",
        "",
        "## Part A: reference encode, 3.100 vs 4.0",
        "",
    ]
    out.append(
        md_table(
            [
                "signal",
                "-q",
                "qval 3.100/4.0",
                "bytes 3.100",
                "bytes 4.0",
                "stream identical",
                "decoded PCM (pipe)",
                "decoded PCM (file)",
                "stream diff bytes",
            ],
            [
                [
                    r["signal"],
                    r["q_arg"],
                    f"{r['qval_3100']}/{r['qval_40']}",
                    r["bytes_3100"],
                    r["bytes_40"],
                    r["stream_identical"],
                    "bit-identical" if r["pcm"]["identical"] else "DIFFERENT",
                    "bit-identical" if r["file_pcm"]["identical"] else "DIFFERENT",
                    r["stream_diff_bytes"],
                ]
                for r in res["part_a"]
            ],
        )
    )
    out += ["", "## Part B: CBR 128 / ABR 128 at -q 0, 2, 3, 4", ""]
    out.append(
        md_table(
            [
                "signal",
                "family",
                "-q",
                "bytes 3.100",
                "bytes 4.0",
                "stream diff bytes",
                "decoded PCM",
                "MOS 3.100",
                "MOS 4.0",
                "MOS 3.100 - 4.0",
                "SNR 3.100",
                "SNR 4.0",
                "s 3.100",
                "s 4.0",
            ],
            [
                [
                    r["signal"],
                    r["family"],
                    r["q_arg"],
                    r["bytes_3100"],
                    r["bytes_40"],
                    r["stream_diff_bytes"],
                    pcm_label(r["pcm"]),
                    r["visqol_3100"],
                    r["visqol_40"],
                    None
                    if r["visqol_3100"] is None
                    else round(r["visqol_3100"] - r["visqol_40"], 3),
                    r["snr_db_3100"],
                    r["snr_db_40"],
                    r["seconds_3100"],
                    r["seconds_40"],
                ]
                for r in res["part_b"]
            ],
        )
    )
    out += ["", "## Part B: MOS-LQO minus the same binary's -q 4 value", ""]
    for tag, label in (("3100", "3.100"), ("40", "4.0")):
        out += [f"### {label}", ""]
        d = res["part_b_deltas"][tag]
        rows = [
            [family, sname, *(round(v.get(k, float("nan")), 3) for k in ("0", "2", "3"))]
            for family, per in d.items()
            for sname, v in per.items()
        ]
        out += [md_table(["family", "signal", "-q 0", "-q 2", "-q 3"], rows), ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--lame-310", type=Path, required=True, help="absolute path to LAME 3.100")
    ap.add_argument("--lame-40", type=Path, default=None, help="default: lame on PATH, resolved")
    ap.add_argument("--workdir", type=Path, default=c.DEFAULT_WORKDIR / "lame310")
    ap.add_argument("--corpus", type=Path, default=c.ROOT / "corpus" / "bench")
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--skip-visqol", action="store_true")
    ap.add_argument("--out", default="lame_310")
    args = ap.parse_args()

    lame310: Path = args.lame_310.resolve()
    lame40 = args.lame_40 or Path(shutil.which("lame") or "")
    if not lame310.is_absolute() or not lame310.is_file():
        print(f"--lame-310 must be an existing file, got {lame310}", file=sys.stderr)
        return 2
    lame40 = lame40.resolve()
    v310, v40 = version_line(lame310), version_line(lame40)
    if "3.100" not in v310 or "4.0" not in v40:
        print(f"unexpected versions: 3.100 -> {v310!r}, 4.0 -> {v40!r}", file=sys.stderr)
        return 2
    bins = {"3.100": lame310, "4.0": lame40}

    work: Path = args.workdir
    work.mkdir(parents=True, exist_ok=True)
    sigs = c.make_signals(args.seconds)
    real = c.load_real_tracks(args.corpus)
    sigs += real

    res: dict[str, Any] = {
        "date": date.today().isoformat(),
        "env": {
            "lame_3100": v310,
            "lame_40": v40,
            "ffmpeg": c.tool_versions()["ffmpeg"],
            "python": sys.version.split()[0],
            "platform": platform.platform(),
        },
        "signals": {
            s.name: {"pcm_sha": sha(s.pcm.tobytes()), "note": s.note, "channels": s.channels}
            for s in sigs
        },
        "real_tracks_used": len(real),
    }
    t0 = time.perf_counter()
    res["part_a"] = part_a(sigs, bins, work)
    print(f"part A done in {time.perf_counter() - t0:.1f}s", flush=True)
    t0 = time.perf_counter()
    res["part_b"] = part_b(sigs, bins, args.skip_visqol)
    print(f"part B done in {time.perf_counter() - t0:.1f}s", flush=True)
    res["part_b_deltas"] = {tag: deltas_vs_q4(res["part_b"], tag) for tag in ("3100", "40")}

    json_path = c.save_json(f"{args.out}.json", res)
    md_path = c.SPIKE_DIR / f"{args.out}_report.md"
    md_path.write_text(report(res) + "\n")
    print(f"wrote {json_path.relative_to(c.ROOT)} and {md_path.relative_to(c.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
