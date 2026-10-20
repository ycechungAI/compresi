"""T0.4 spike: ViSQOL facts F6 and the quality half of F10.

Measures only; changes no defaults. Re-runnable:

    uv run python scripts/spike_visqol.py [--corpus corpus/bench] [--skip-timing]

Run it after scripts/spike_lame.py: CBR 128 whole-file scores that spike_lame already measured
(docs/spikes/lame.json, F14) are reused instead of recomputed, and one is re-measured as a
cross-check. Writes docs/spikes/visqol.json and docs/spikes/visqol_report.md.
Timing runs happen in child processes because NUMBA_* variables only work before import.
"""

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import spike_common as c

from audioconvert import proc

ROLL_S = 1.0
CORE_S = 9.0  # three disjoint cores fit a 30 s signal with a 1 s roll on each side
CORE_STARTS_S = (1.0, 10.5, 20.0)
REF_MODE = ("-b", "128", "--cbr")


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    def cell(v: Any) -> str:
        return f"{v:.3f}" if isinstance(v, float) else str(v)

    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


# --------------------------------------------------------------------------------------
# Timing worker (child process)
# --------------------------------------------------------------------------------------


def worker(args: argparse.Namespace) -> int:
    for item in args.env:
        key, _, val = item.partition("=")
        os.environ[key] = val
    if args.block_numba:
        sys.modules["numba"] = None  # type: ignore[assignment]  # forces visqol's pure-Python path
    from visqol import VisqolApi

    ref = np.load(args.pair + ".ref.npy")
    deg = np.load(args.pair + ".deg.npy")
    t0 = time.perf_counter()
    api = VisqolApi()
    api.create(mode="audio")
    create_s = time.perf_counter() - t0
    times, scores = [], []
    for _ in range(args.calls):
        t0 = time.perf_counter()
        res = api.measure_from_arrays(ref, deg, 48000)
        times.append(time.perf_counter() - t0)
        scores.append(float(res.moslqo))
        if times[-1] > args.stop_after_s:
            break
    from visqol import numba_accel

    print(
        json.dumps(
            {
                "has_numba": numba_accel.has_numba(),
                "create_s": create_s,
                "call_s": times,
                "moslqo_repr": [repr(x) for x in scores],
                "moslqo": scores,
            }
        )
    )
    return 0


def sec_timing(work: Path) -> dict[str, Any]:
    sig = c.make_signals()[0]
    start = int(5 * c.SR)
    ref = sig.pcm[start : start + 10 * c.SR]
    mp3 = c.run_lame(ref, c.lame_argv(REF_MODE, channels=2)).mp3
    deg, _ = c.align_pcm(ref, c.ffmpeg_decode_mp3(mp3, 2))
    pair = str(work / "timing_pair")
    np.save(pair + ".ref.npy", c.visqol_prepare(ref))
    np.save(pair + ".deg.npy", c.visqol_prepare(deg))
    script = str(Path(__file__).resolve())
    cold_cache = tempfile.mkdtemp(prefix="numba_cold_", dir=work)
    configs: list[tuple[str, list[str], int, float]] = [
        ("accel, warm numba cache, all threads", [], 6, 600),
        (
            "accel, cold numba cache (fresh NUMBA_CACHE_DIR)",
            ["--env", f"NUMBA_CACHE_DIR={cold_cache}"],
            3,
            600,
        ),
        ("accel, NUMBA_NUM_THREADS=1 (worker setting)", ["--env", "NUMBA_NUM_THREADS=1"], 4, 600),
        ("no accel (numba import blocked = extra not installed)", ["--block-numba"], 2, 120),
    ]
    out = []
    for label, extra, calls, stop in configs:
        argv = [
            sys.executable,
            script,
            "--worker",
            "--pair",
            pair,
            "--calls",
            str(calls),
            "--stop-after-s",
            str(stop),
            *extra,
        ]
        t0 = time.perf_counter()
        res = proc.run(argv, timeout_s=3600)
        wall = time.perf_counter() - t0
        if res.returncode != 0:
            out.append({"config": label, "error": res.stderr.decode(errors="replace")[-800:]})
            continue
        row = json.loads(res.stdout.decode().strip().splitlines()[-1])
        row.update({"config": label, "wall_process_s": wall})
        out.append(row)
        print(f"timing: {label}: calls {[round(x, 2) for x in row['call_s']]}", flush=True)
    return {"excerpt": "10 s, 48 kHz mono float64, CBR128-vs-source pair", "rows": out}


# --------------------------------------------------------------------------------------
# Quality measurements
# --------------------------------------------------------------------------------------


def excerpt_eval(
    pcm: c.I16, start_s: float, mode: tuple[str, ...], *, mono_cand: bool = False, **kw: Any
) -> dict[str, Any]:
    """Spec 8.5 for one excerpt: encode (with roll), decode, align, trim to core, ViSQOL.

    mono_cand: the dual-mono path (spec 8.5 step 1): encode round((L+R)/2) with -m m and compare
    the mono decode against the stereo source (ViSQOL mixes to mono anyway).
    """
    a = int((start_s - ROLL_S) * c.SR)
    b = int((start_s + CORE_S + ROLL_S) * c.SR)
    seg = pcm[a:b]
    enc_in = seg
    if mono_cand:
        enc_in = np.round(seg.astype(np.float64).mean(axis=1)).astype(np.int16)[:, None]
    channels = enc_in.shape[1]
    t0 = time.perf_counter()
    e = c.run_lame(enc_in, c.lame_argv(mode, channels=channels, noreplaygain=True, **kw))
    dec = c.ffmpeg_decode_mp3(e.mp3, channels)
    aligned, lag = c.align_pcm(enc_in, dec)
    r0, r1 = int(ROLL_S * c.SR), int((ROLL_S + CORE_S) * c.SR)
    q = c.visqol_audio(seg[r0:r1], aligned[r0:r1])
    return {
        "q": q,
        "bytes": len(e.mp3),
        "lag": lag,
        "eval_s": time.perf_counter() - t0,
        "edges_hz": c.parse_lowpass(e.stderr),
        "encode_s": e.seconds,
    }


def ref_lowpass(s: c.Signal, work: Path) -> dict[str, Any]:
    """Spec 8.7: lowpass parsed from the reference encode of excerpt 0 (upper edge), plus the
    value LAME records in its tag, which is the `--lowpass` argument that reproduces the band."""
    seg = s.pcm[: int((CORE_STARTS_S[0] + CORE_S + ROLL_S) * c.SR)]
    argv = c.lame_argv(REF_MODE, channels=s.channels)
    edges = c.parse_lowpass(c.run_lame(seg, argv).stderr)
    tag = c.scan_mp3(c.run_lame_to_file(seg, argv, work / "pin.mp3").mp3).lame_lowpass_hz
    assert edges is not None and tag is not None
    return {"edges_hz": edges, "upper_edge_hz": edges[1], "tag_hz": tag}


V_ALL = (0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0)
V_NEAR = (4.0, 5.0, 6.0, 7.0, 8.0)


def cand(
    s: c.Signal,
    ref: list[dict[str, Any]],
    v: float,
    q: int,
    lp_khz: float,
    pin_kind: str,
    *,
    mono: bool = False,
) -> dict[str, Any]:
    ev = [
        excerpt_eval(s.pcm, st, ("-V", f"{v:g}"), q=q, lowpass_khz=lp_khz, mono_cand=mono)
        for st in CORE_STARTS_S
    ]
    label = f"V{v:g}" + (" mono cand" if mono else "")
    ref_bytes = sum(r["bytes"] for r in ref)
    return _summ(s.name, label, q, lp_khz, ev, ref, ref_bytes, pin_kind)


def sec_quality(sigs: list[c.Signal], work: Path) -> dict[str, Any]:
    rows = []
    pins = {}
    for s in sigs:
        pin = ref_lowpass(s, work)
        pins[s.name] = pin
        ref = [excerpt_eval(s.pcm, st, REF_MODE) for st in CORE_STARTS_S]
        ref_bytes = sum(r["bytes"] for r in ref)
        rows.append(_summ(s.name, "CBR 128 (reference)", None, None, ref, ref, ref_bytes, ""))

        # A: spec 8.7 literal: --lowpass {upper edge from stderr / 1000}
        for v in V_NEAR:
            rows.append(cand(s, ref, v, 0, pin["upper_edge_hz"] / 1000, "A: upper edge"))
        # B: --lowpass {value LAME stores in its tag}: reproduces the reference's transition band
        for v in V_ALL:
            rows.append(cand(s, ref, v, 0, pin["tag_hz"] / 1000, "B: tag value"))
        rows.append(cand(s, ref, 5.0, 2, pin["tag_hz"] / 1000, "B: tag value"))
        rows.append(cand(s, ref, 5.0, 5, pin["tag_hz"] / 1000, "B: tag value"))
        if s.name == "music_dualmono":  # spec 8.5 step 1: mono candidate vs stereo reference
            for v in V_ALL:
                rows.append(cand(s, ref, v, 0, pin["tag_hz"] / 1000, "B: tag value", mono=True))
        print(f"quality: {s.name} done", flush=True)
    return {"pins": pins, "core_s": CORE_S, "starts_s": CORE_STARTS_S, "rows": rows}


def _summ(
    name: str,
    label: str,
    q: int | None,
    lp: float | None,
    ev: list[dict[str, Any]],
    ref: list[dict[str, Any]],
    ref_bytes: int,
    pin_kind: str,
) -> dict[str, Any]:
    dq = [e["q"] - r["q"] for e, r in zip(ev, ref, strict=True)]
    nbytes = sum(e["bytes"] for e in ev)
    return {
        "signal": name,
        "setting": label,
        "q_arg": q,
        "lowpass_khz": lp,
        "pin_kind": pin_kind,
        "q_each": [e["q"] for e in ev],
        "q_mean": statistics.fmean(e["q"] for e in ev),
        "dq_each": dq,
        "dq_mean": statistics.fmean(dq),
        "dq_min": min(dq),
        "bytes": nbytes,
        "bytes_vs_cbr128_pct": 100.0 * (nbytes / ref_bytes - 1.0),
        "edges_hz": ev[0]["edges_hz"],
        "lag_each": [e["lag"] for e in ev],
        "eval_s_mean": statistics.fmean(e["eval_s"] for e in ev),
    }


def sec_lowpass_pin(sigs: list[c.Signal]) -> dict[str, Any]:
    """What transition band does `--lowpass X` give, versus the reference's band?"""
    rows = []
    for s, args in (
        (sigs[0], (16.538, 17.0, 17.071, 17.5, 18.0)),
        (sigs[2], (20.0, 20.5, 20.627, 21.0)),
    ):
        seg = s.pcm[: 10 * c.SR]
        ref = c.run_lame(seg, c.lame_argv(REF_MODE, channels=s.channels))
        rows.append(
            {"signal": s.name, "arg": "reference (-b 128)", "edges_hz": c.parse_lowpass(ref.stderr)}
        )
        for khz in args:
            e = c.run_lame(seg, c.lame_argv(("-V", "5"), channels=s.channels, lowpass_khz=khz))
            rows.append(
                {
                    "signal": s.name,
                    "arg": f"-V 5 --lowpass {khz:.3f}",
                    "edges_hz": c.parse_lowpass(e.stderr),
                }
            )
    return {"rows": rows}


def sec_lowpass_sensitivity(sigs: list[c.Signal]) -> dict[str, Any]:
    """Does ViSQOL notice the lowpass? (It ignores > 15 kHz; this is why guard G2 exists.)"""
    rows = []
    for s in sigs:
        ref = [excerpt_eval(s.pcm, st, ("-V", "5"), q=0) for st in CORE_STARTS_S]
        for khz in (10.0, 12.0, 14.0, 15.0, 16.0, 17.071, 19.0):
            ev = [
                excerpt_eval(s.pcm, st, ("-V", "5"), q=0, lowpass_khz=khz) for st in CORE_STARTS_S
            ]
            rows.append(
                {
                    "signal": s.name,
                    "lowpass_khz": khz,
                    "dq_mean_vs_default_lowpass": statistics.fmean(
                        e["q"] - r["q"] for e, r in zip(ev, ref, strict=True)
                    ),
                    "bytes_vs_default_pct": 100.0
                    * (sum(e["bytes"] for e in ev) / sum(r["bytes"] for r in ref) - 1.0),
                }
            )
    return {"reference": "-V 5 -q 0, default lowpass", "rows": rows}


def sec_determinism_and_sanity(sigs: list[c.Signal]) -> dict[str, Any]:
    s = sigs[0]
    seg = s.pcm[: 10 * c.SR]
    e = c.run_lame(seg, c.lame_argv(REF_MODE, channels=s.channels))
    deg, _ = c.align_pcm(seg, c.ffmpeg_decode_mp3(e.mp3, s.channels))
    scores = [c.visqol_audio(seg, deg) for _ in range(5)]
    identical = c.visqol_audio(seg, seg)
    rng = np.random.default_rng(0)
    noisy = {}
    for level_db in (-40, -30, -20):
        noise = rng.standard_normal(seg.shape) * 10 ** (level_db / 20) * 32768 * 0.1
        noisy[str(level_db)] = c.visqol_audio(
            seg, np.clip(seg + np.round(noise), -32768, 32767).astype(np.int16)
        )
    mismatch = c.visqol_audio(seg, seg[: 8 * c.SR])  # duration mismatch > 1 s
    return {
        "same_pair_5_calls": scores,
        "max_abs_spread": max(scores) - min(scores),
        "identical_pair": identical,
        "white_noise_added": noisy,
        "duration_mismatch_8s_vs_10s": mismatch,
    }


def reuse_f14(sigs: list[c.Signal]) -> dict[str, Any] | None:
    lame = c.load_json("lame.json")
    if not lame or "f14" not in lame:
        return None
    wanted = {
        ("CBR128", "default"),
        ("VBR-V5", "0"),
        ("VBR-V5", "2"),
        ("VBR-V5", "4"),
        ("VBR-V5", "default"),
    }
    rows = [
        r
        for r in lame["f14"]["rows"]
        if (r["family"], str(r["q_arg"])) in wanted and r["visqol_moslqo"] is not None
    ]
    # Cross-check: recompute one number here (whole 30 s file) and compare with F14's.
    check = []
    for s in sigs:
        old = next((r for r in rows if r["signal"] == s.name and r["family"] == "CBR128"), None)
        if old is None:
            continue
        e = c.run_lame(s.pcm, c.lame_argv(REF_MODE, channels=s.channels))
        aligned, _ = c.align_pcm(s.pcm, c.ffmpeg_decode_mp3(e.mp3, s.channels))
        new = c.visqol_audio(s.pcm, aligned)
        check.append(
            {
                "signal": s.name,
                "f14_value": old["visqol_moslqo"],
                "recomputed": new,
                "abs_diff": abs(new - old["visqol_moslqo"]),
            }
        )
    return {"rows": rows, "recompute_check": check}


# --------------------------------------------------------------------------------------


def report(res: dict[str, Any]) -> str:
    out = [
        f"# T0.4 ViSQOL spike raw tables ({res['date']})",
        "",
        "```",
        *res["env"].values(),
        "```",
        "",
    ]
    if "timing" in res:
        out += ["## F6 timing: `measure_from_arrays`, 10 s 48 kHz mono excerpt", ""]
        rows = []
        for r in res["timing"]["rows"]:
            if "error" in r:
                rows.append([r["config"], "error", "", "", "", r["error"][-200:]])
                continue
            calls = r["call_s"]
            rows.append(
                [
                    r["config"],
                    r["has_numba"],
                    r["create_s"],
                    calls[0],
                    statistics.median(calls[1:]) if len(calls) > 1 else "-",
                    len(calls),
                ]
            )
        out += [
            md_table(
                ["config", "numba active", "create() s", "first call s", "warm median s", "calls"],
                rows,
            ),
            "",
        ]
        scores = [
            (r["config"], r["moslqo_repr"]) for r in res["timing"]["rows"] if "moslqo_repr" in r
        ]
        out += ["Scores per config (repr):", ""]
        out += [f"- {cfg}: {', '.join(reprs)}" for cfg, reprs in scores]
        out.append("")
    if "sanity" in res:
        out += [
            "## Determinism and sanity",
            "",
            "```",
            json.dumps(res["sanity"], indent=1),
            "```",
            "",
        ]
    if "lowpass_pin" in res:
        out += [
            "## Lowpass pinning check (stderr transition band)",
            "",
            md_table(
                ["signal", "argument", "transition band Hz"],
                [[r["signal"], r["arg"], r["edges_hz"]] for r in res["lowpass_pin"]["rows"]],
            ),
            "",
        ]
    if "quality" in res:
        pins = {k: (v["edges_hz"], v["tag_hz"]) for k, v in res["quality"]["pins"].items()}
        out += [
            f"## Quality vs CBR 128 (3 x {CORE_S:g} s cores); "
            f"(reference band, LAME-tag lowpass) per signal: {pins}",
            "",
        ]
        out += [
            md_table(
                [
                    "signal",
                    "setting",
                    "lowpass arg kHz (pin)",
                    "-q",
                    "q mean",
                    "dq mean",
                    "dq min",
                    "bytes vs CBR128 %",
                    "stderr band",
                ],
                [
                    [
                        r["signal"],
                        r["setting"],
                        f"{r['lowpass_khz']} ({r['pin_kind']})" if r["lowpass_khz"] else "-",
                        r["q_arg"] if r["q_arg"] is not None else "-",
                        r["q_mean"],
                        r["dq_mean"],
                        r["dq_min"],
                        r["bytes_vs_cbr128_pct"],
                        r["edges_hz"],
                    ]
                    for r in res["quality"]["rows"]
                ],
            ),
            "",
        ]
    if "lowpass_sensitivity" in res:
        out += [
            "## ViSQOL sensitivity to the lowpass (V5 -q 0, vs default lowpass)",
            "",
            md_table(
                ["signal", "lowpass kHz", "dq mean", "bytes %"],
                [
                    [
                        r["signal"],
                        r["lowpass_khz"],
                        r["dq_mean_vs_default_lowpass"],
                        r["bytes_vs_default_pct"],
                    ]
                    for r in res["lowpass_sensitivity"]["rows"]
                ],
            ),
            "",
        ]
    if res.get("f14_reused"):
        out += ["## Reused from F14 (whole 30 s files, default lowpass; not recomputed)", ""]
        out += [
            md_table(
                ["signal", "family", "-q", "bytes", "MOS-LQO"],
                [
                    [r["signal"], r["family"], r["q_arg"], r["bytes"], r["visqol_moslqo"]]
                    for r in res["f14_reused"]["rows"]
                ],
            ),
            "",
        ]
        out += [
            "Cross-check (CBR 128 recomputed here vs F14):",
            "",
            md_table(
                ["signal", "F14", "recomputed", "abs diff"],
                [
                    [r["signal"], r["f14_value"], r["recomputed"], r["abs_diff"]]
                    for r in res["f14_reused"]["recompute_check"]
                ],
            ),
            "",
        ]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--workdir", type=Path, default=c.DEFAULT_WORKDIR)
    ap.add_argument("--corpus", type=Path, default=c.ROOT / "corpus" / "bench")
    ap.add_argument("--skip-timing", action="store_true")
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--pair", help=argparse.SUPPRESS)
    ap.add_argument("--calls", type=int, default=3, help=argparse.SUPPRESS)
    ap.add_argument("--stop-after-s", type=float, default=600.0, help=argparse.SUPPRESS)
    ap.add_argument("--env", action="append", default=[], help=argparse.SUPPRESS)
    ap.add_argument("--block-numba", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.worker:
        return worker(args)

    work: Path = args.workdir
    work.mkdir(parents=True, exist_ok=True)
    sigs = c.make_signals() + c.load_real_tracks(args.corpus)
    res: dict[str, Any] = {
        "date": date.today().isoformat(),
        "env": {**c.tool_versions(), "python": sys.version.split()[0], "numpy": np.__version__},
        "signals": [s.name for s in sigs],
    }
    if not args.skip_timing:
        res["timing"] = sec_timing(work)
    res["sanity"] = sec_determinism_and_sanity(sigs)
    res["lowpass_pin"] = sec_lowpass_pin(sigs)
    res["quality"] = sec_quality(sigs, work)
    res["lowpass_sensitivity"] = sec_lowpass_sensitivity(sigs)
    res["f14_reused"] = reuse_f14(sigs)
    json_path = c.save_json("visqol.json", res)
    md_path = c.SPIKE_DIR / "visqol_report.md"
    md_path.write_text(report(res) + "\n")
    print(f"wrote {json_path.relative_to(c.ROOT)} and {md_path.relative_to(c.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
