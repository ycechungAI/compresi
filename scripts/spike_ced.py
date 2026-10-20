"""T0.5 spike: CED-mini facts F7 and F8.

Measures only; changes no defaults. Re-runnable:

    uv run python scripts/spike_ced.py [--revision SHA] [--skip-wheels]

Resolves the current commit of mispeech/ced-mini (or uses --revision), downloads only the
files the model needs from that revision (no model.onnx), loads it with trust_remote_code at
that revision, and writes docs/ced_labels.txt and docs/spikes/ced.json.
Review the downloaded remote code before the first run: it is executed locally.
"""

import argparse
import difflib
import hashlib
import json
import platform
import statistics
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import spike_common as c

from audioconvert import proc

REPO = "mispeech/ced-mini"

# spec 7.6 / 14 (exact strings to be confirmed here)
MUSIC_ANCHORS = ("Music", "Musical instrument")
SPEECH_ANCHORS = (
    "Speech",
    "Narration, monologue",
    "Conversation",
    "Male speech, man speaking",
    "Female speech, woman speaking",
)
PREDICTOR_LABELS = (
    "Classical music",
    "Rock music",
    "Heavy metal",
    "Electronic music",
    "Hip hop music",
    "Jazz",
    "Pop music",
    "Piano",
    "Guitar",
    "Drum kit",
    "Orchestra",
    "Singing",
    "Choir",
    "Ambient music",
    "Techno",
    "Acoustic guitar",
    "Bass guitar",
    "Synthesizer",
    "Folk music",
    "Noise",
)

SPEECH_TEXT = (
    "Welcome back to the show. Today we are talking about how small changes in a daily routine "
    "can add up over a year. First, a short story about a baker who woke up an hour earlier "
    "every morning, and what she learned about patience, flour and the quiet before sunrise."
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode_16k(path: Path) -> np.ndarray:
    """Spec 7.4 decode: mono, 16 kHz, f32le."""
    argv = [
        "ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-i", str(path),
        "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1",
    ]  # fmt: skip
    res = proc.run(argv, timeout_s=120)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.decode(errors="replace"))
    return np.frombuffer(res.stdout, dtype="<f4").copy()


def make_clips(work: Path) -> dict[str, np.ndarray]:
    aiff = work / "say.aiff"
    res = proc.run(["say", "-o", str(aiff), SPEECH_TEXT], timeout_s=120)
    if res.returncode != 0:
        raise RuntimeError(f"say failed: {res.stderr.decode(errors='replace')}")
    clips = {"say_speech": decode_16k(aiff)}
    voices = proc.run(["say", "-v", "?"], timeout_s=30).stdout.decode(errors="replace")
    for voice in ("Samantha", "Daniel", "Alex", "Fred"):
        if not any(line.startswith(voice + " ") for line in voices.splitlines()):
            continue
        path = work / f"say_{voice}.aiff"
        res = proc.run(["say", "-v", voice, "-o", str(path), SPEECH_TEXT], timeout_s=120)
        if res.returncode == 0:
            clips[f"say_{voice}"] = decode_16k(path)
    music = c.make_music_stereo(30.0)
    c.write_wav(work / "music.wav", music)
    clips["synthetic_music"] = decode_16k(work / "music.wav")
    rng = np.random.default_rng(0)
    clips["white_noise"] = (rng.standard_normal(16000 * 12) * 0.1).astype(np.float32)
    t = np.arange(16000 * 12) / 16000
    clips["sine_440"] = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    return clips


def window(clip: np.ndarray, start_s: float = 1.0, dur_s: float = 10.0) -> np.ndarray:
    a = int(start_s * 16000)
    w = clip[a : a + int(dur_s * 16000)]
    return np.pad(w, (0, int(dur_s * 16000) - len(w))).astype(np.float32)


def check_labels(id2label: dict[int, str]) -> dict[str, Any]:
    names = list(id2label.values())
    out: dict[str, Any] = {}
    for group, wanted in (
        ("MUSIC_ANCHORS", MUSIC_ANCHORS),
        ("SPEECH_ANCHORS", SPEECH_ANCHORS),
        ("PREDICTOR_LABELS", PREDICTOR_LABELS),
    ):
        rows = []
        for lab in wanted:
            exact = lab in names
            near = []
            if not exact:
                low = lab.lower()
                near = sorted(
                    set(difflib.get_close_matches(lab, names, n=5, cutoff=0.6))
                    | {n for n in names if low in n.lower() or n.lower() in low}
                )
            rows.append({"label": lab, "exact": exact, "near_matches": near})
        out[group] = rows
    return out


def top_k(probs: np.ndarray, id2label: dict[int, str], k: int = 5) -> list[tuple[str, float]]:
    idx = np.argsort(probs)[::-1][:k]
    return [(id2label.get(int(i), f"<{i}>"), round(float(probs[i]), 4)) for i in idx]


def time_forward(model: Any, x: Any, device: str, reps: int = 5) -> dict[str, float]:
    import torch

    def sync() -> None:
        if device == "mps":
            torch.mps.synchronize()

    xd = x.to(device)
    with torch.inference_mode():
        model(xd)  # warm-up (kernel compile / allocation)
        sync()
        times = []
        for _ in range(reps):
            t0 = time.perf_counter()
            model(xd)
            sync()
            times.append(time.perf_counter() - t0)
    return {"median_ms": 1000 * statistics.median(times), "min_ms": 1000 * min(times)}


def sec_wheels(work: Path) -> dict[str, Any]:
    """Which wheels resolve on 3.13 (installed) and 3.15? Metadata-only: nothing is installed."""
    from importlib import metadata

    out: dict[str, Any] = {"installed_3_13": {}}
    dists = (
        "torch", "torchaudio", "transformers", "numba", "llvmlite", "visqol-python", "soxr",
        "numpy", "scipy", "huggingface-hub", "safetensors", "tokenizers",
    )  # fmt: skip
    for dist in dists:
        try:
            out["installed_3_13"][dist] = metadata.version(dist)
        except metadata.PackageNotFoundError:
            out["installed_3_13"][dist] = None
    try:
        import torchaudio

        out["torchaudio_import_ok"] = torchaudio.__version__
    except Exception as exc:  # report, do not crash
        out["torchaudio_import_ok"] = f"FAILED: {type(exc).__name__}: {exc}"
    reqs = work / "wheels.in"
    reqs.write_text(
        "\n".join(
            [
                "torch>=2.5",
                "torchaudio>=2.5",
                "transformers>=4.46",
                "numba",
                "llvmlite",
                "visqol-python[accel]>=3.7",
                "soxr>=0.5",
                "numpy>=2.0",
                "scipy>=1.13",
                "mutagen>=1.47",
                "pillow>=11",
                "scikit-learn>=1.5",
                "joblib>=1.4",
            ]  # fmt: skip
        )
        + "\n"
    )
    no_torch = work / "wheels_no_torch.in"
    no_torch.write_text(
        "\n".join(
            line
            for line in reqs.read_text().splitlines()
            if not line.startswith(("torch", "transformers"))
        )
        + "\n"
    )
    tracked = {
        "torch", "torchaudio", "transformers", "numba", "llvmlite", "visqol-python", "soxr",
        "numpy", "scipy", "mutagen", "pillow", "scikit-learn", "joblib", "libsvm-official",
    }  # fmt: skip
    for label, py, req, extra in (
        ("py3.13", "3.13", reqs, []),
        ("py3.15", "3.15", reqs, []),
        ("py3.15_without_torch_transformers", "3.15", no_torch, []),
        # libsvm-official (visqol-python dependency) may need a source build on a new Python
        ("py3.15_without_torch_transformers_libsvm_from_source", "3.15", no_torch,
         ["--no-binary", "libsvm-official"]),
    ):  # fmt: skip
        # Host platform on purpose: `--python-platform aarch64-apple-darwin` assumes an older
        # macOS than this machine and hides the macosx_15 wheels.
        argv = [
            "uv", "pip", "compile", str(req), "--python-version", py,
            "--only-binary", ":all:", *extra, "--no-header", "--no-annotate", "-q",
        ]  # fmt: skip
        res = proc.run(argv, timeout_s=300)
        out[f"resolve_{label}"] = {
            "ok": res.returncode == 0,
            "packages": [
                ln for ln in res.stdout.decode().splitlines() if ln.split("==")[0] in tracked
            ],
            "stderr_tail": res.stderr.decode(errors="replace")[-600:],
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--workdir", type=Path, default=c.DEFAULT_WORKDIR)
    ap.add_argument("--revision", help="pin instead of resolving the current commit")
    ap.add_argument("--skip-wheels", action="store_true")
    args = ap.parse_args()
    work: Path = args.workdir
    work.mkdir(parents=True, exist_ok=True)

    import torch
    import transformers
    from huggingface_hub import HfApi, snapshot_download

    res: dict[str, Any] = {
        "date": date.today().isoformat(),
        "env": {
            "python": sys.version.split()[0],
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "platform": platform.platform(),
            "mps_available": bool(torch.backends.mps.is_available()),
            "torch_threads": torch.get_num_threads(),
        },
    }
    t0 = time.perf_counter()
    sha = args.revision or HfApi().model_info(REPO).sha
    res["revision"] = sha
    res["resolve_s"] = time.perf_counter() - t0
    print(f"revision {sha}", flush=True)

    t0 = time.perf_counter()
    local = Path(
        snapshot_download(
            REPO,
            revision=sha,
            allow_patterns=["*.json", "*.py", "*.safetensors", "README.md"],  # not model.onnx
        )
    )
    res["download_s"] = time.perf_counter() - t0
    res["files"] = {
        p.name: {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
        for p in sorted(local.iterdir())
    }

    from transformers import AutoFeatureExtractor, AutoModelForAudioClassification

    t0 = time.perf_counter()
    try:
        extractor = AutoFeatureExtractor.from_pretrained(REPO, revision=sha, trust_remote_code=True)
        model = AutoModelForAudioClassification.from_pretrained(
            REPO, revision=sha, trust_remote_code=True
        )
    except Exception as exc:
        res["load_error"] = f"{type(exc).__name__}: {exc}"[:1500]
        c.save_json("ced.json", res)
        print("LOAD FAILED:", res["load_error"])
        return 1
    model.eval()
    res["load_s"] = time.perf_counter() - t0
    cfg = model.config
    res["config"] = {
        "pooling": cfg.pooling,
        "outputdim": cfg.outputdim,
        "n_mels": cfg.n_mels,
        "target_length": cfg.target_length,
        "params_M": sum(p.numel() for p in model.parameters()) / 1e6,
    }

    # Labels: loaded config (what code would use) vs the pinned config.json.
    id2label = {int(k): v for k, v in cfg.id2label.items()}
    raw_cfg = json.loads((local / "config.json").read_text())
    raw_id2label = {int(k): v for k, v in raw_cfg["id2label"].items()}
    res["labels"] = {
        "loaded_count": len(id2label),
        "loaded_max_index": max(id2label),
        "loaded_missing_indices": sorted(set(range(527)) - set(id2label)),
        "pinned_config_json_count": len(raw_id2label),
        "loaded_equals_pinned_config_json": id2label == raw_id2label,
        "differences": {
            str(i): [raw_id2label.get(i), id2label.get(i)]
            for i in sorted(set(raw_id2label) | set(id2label))
            if raw_id2label.get(i) != id2label.get(i)
        }
        if id2label != raw_id2label
        else {},
        "duplicate_names_in_pinned": sorted(
            {v for v in raw_id2label.values() if list(raw_id2label.values()).count(v) > 1}
        ),
        "checks": check_labels(id2label),
        "checks_vs_pinned_config_json": check_labels(raw_id2label),
    }
    (c.ROOT / "docs" / "ced_labels.txt").write_text(
        f"# mispeech/ced-mini @ {sha}\n"
        "# index<TAB>label, from model.config.id2label after loading\n"
        + "".join(f"{i}\t{id2label[i]}\n" for i in sorted(id2label))
    )

    topel = sorted(
        (Path.home() / ".cache/huggingface/hub/models--topel--ConvNeXt-Tiny-AT/snapshots").glob(
            "*/class_labels_indices.csv"
        )
    )
    res["label_csv_source"] = {
        "repo": "topel/ConvNeXt-Tiny-AT (fetched by configuration_ced.py, NOT pinned)",
        "snapshot": topel[0].parent.name if topel else None,
        "sha256": sha256_file(topel[0].resolve()) if topel else None,
    }

    clips = make_clips(work)
    wins = {name: window(clip) for name, clip in clips.items()}

    # Outputs: logits or probabilities? Top-5 labels per clip.
    outputs = {}
    with torch.inference_mode():
        for name, w in wins.items():
            feats = extractor(w, sampling_rate=16000, return_tensors="pt")["input_values"]
            out = model(feats).logits[0].numpy()
            outputs[name] = {
                "feature_shape": list(feats.shape),
                "min": float(out.min()),
                "max": float(out.max()),
                "sum": float(out.sum()),
                "top5": top_k(out, id2label),
                "music_anchor_max": float(
                    max(out[k] for k, v in id2label.items() if v in MUSIC_ANCHORS)
                ),
                "speech_anchor_max": float(
                    max(out[k] for k, v in id2label.items() if v in SPEECH_ANCHORS)
                ),
                "sigmoid_applied_again_min_max": [
                    float((1 / (1 + np.exp(-out))).min()),
                    float((1 / (1 + np.exp(-out))).max()),
                ],
            }
    res["outputs"] = outputs

    # Timing: batch of 16 x 10 s windows (distinct offsets of the synthetic music clip).
    music = clips["synthetic_music"]
    batch = [window(music, start_s=float(i) * 1.2, dur_s=10.0) for i in range(16)]
    t0 = time.perf_counter()
    x = extractor(batch, sampling_rate=16000, return_tensors="pt")["input_values"]
    res["feature_extraction_16x10s_ms"] = 1000 * (time.perf_counter() - t0)
    res["batch_input_shape"] = list(x.shape)
    timing: dict[str, Any] = {"cpu": time_forward(model, x, "cpu")}
    with torch.inference_mode():
        cpu_out = model(x).logits
        singles = torch.cat([model(x[i : i + 1]).logits for i in range(4)])
    res["batch_vs_single_max_abs_diff_cpu"] = float((cpu_out[:4] - singles).abs().max())
    if torch.backends.mps.is_available():
        model_mps = model.to("mps")
        try:
            timing["mps"] = time_forward(model_mps, x, "mps")
            with torch.inference_mode():
                mps_out = model_mps(x.to("mps")).logits.cpu()
            res["cpu_vs_mps_max_abs_diff"] = float((cpu_out - mps_out).abs().max())
        except Exception as exc:
            timing["mps"] = {"error": f"{type(exc).__name__}: {exc}"[:400]}
        model.to("cpu")
    res["timing_16x10s"] = timing

    if not args.skip_wheels:
        res["wheels"] = sec_wheels(work)
    path = c.save_json("ced.json", res)
    print(f"wrote {path.relative_to(c.ROOT)} and docs/ced_labels.txt")
    print(json.dumps({k: res[k] for k in ("revision", "timing_16x10s", "labels")}, indent=1)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
