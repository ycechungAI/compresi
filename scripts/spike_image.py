"""T11.1 spike: image facts F16–F19. Measures only; changes no defaults.

Re-runnable:

    uv run python scripts/spike_image.py [--corpus /path/to/images] [--limit 6]
                                         [--gaussian-limit 3] [--only f16,f17,f18,f19]

Writes docs/spikes/image.json and docs/spikes/image_report.md. The corpus is local and
never committed. Every metric is computed with Pillow + numpy (+ scipy for the optional
Gaussian-window SSIM reference); no external image tool and no subprocess is used.

The primary SSIM is a uniform-window, non-overlapping-tile SSIM on float32 RGB pixels
in [0, 255] with C1=(0.01)^2, C2=(0.03)^2, reported for 8x8 and 16x16 tiles. This is the
metric family spec §22.4 names ("tile sizes"). `ssim_gaussian` is the Wang 2004
11x11 Gaussian-window formulation, computed on a few candidates as a cross-check so the
[OPUS] threshold gate (T11.2) can see whether the tile approximation is biased.
"""

import argparse
import io
import math
import statistics
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import spike_common as c
from PIL import Image, ImageCms
from scipy.ndimage import gaussian_filter

TARGET_BYTES = 1_000_000
MIN_SIDE = 1024
DYNAMIC_RANGE = 255.0
# Wang 2004 constants for 8-bit pixels in [0, 255]: (K1*L)^2 and (K2*L)^2.
C1 = (0.01 * DYNAMIC_RANGE) ** 2
C2 = (0.03 * DYNAMIC_RANGE) ** 2
SSIM_FLOOR = 0.98  # PROVISIONAL from spec §16; used only to REPORT a threshold, never set it
QUALITY_GRID = (95, 85, 75, 65, 55, 45)
SUBSAMPLING = (0, 1, 2)  # Pillow: 4:4:4, 4:2:2, 4:2:0
SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.25, 0.2, 0.15)
DEFAULT_CORPUS = Path("/Users/ycechung/Pictures/MID img/compress img")
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif"}


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    def cell(v: Any) -> str:
        if isinstance(v, float):
            return f"{v:.4f}"
        return str(v)

    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


# --------------------------------------------------------------------------------------
# Metrics (float32 pixels, float64 accumulators; log10 guarded per agents.md §5)
# --------------------------------------------------------------------------------------


def pixels(img: Image.Image) -> np.ndarray:
    """RGB pixels as float32 [h, w, 3] in [0, 255]."""
    return np.asarray(img.convert("RGB"), dtype=np.float32)


def ssim_tiles(ref: np.ndarray, deg: np.ndarray, tile: int) -> tuple[float, float, float]:
    """Uniform-window tile SSIM; returns (mean, p10, min). Min is often ~0 on real photos."""
    h = ref.shape[0] // tile * tile
    w = ref.shape[1] // tile * tile
    nh, nw = h // tile, w // tile

    def blocks(a: np.ndarray) -> np.ndarray:
        shaped = a[:h, :w].reshape(nh, tile, nw, tile, 3)
        return shaped.transpose(0, 2, 3, 4, 1).reshape(-1, tile * tile * 3)

    x, y = blocks(ref), blocks(deg)
    mx, my = x.mean(axis=1), y.mean(axis=1)
    vx, vy = x.var(axis=1), y.var(axis=1)
    cov = ((x - mx[:, None]) * (y - my[:, None])).mean(axis=1)
    num = (2.0 * mx.astype(np.float64) * my.astype(np.float64) + C1) * (
        2.0 * cov.astype(np.float64) + C2
    )
    den = (mx.astype(np.float64) ** 2 + my.astype(np.float64) ** 2 + C1) * (
        vx.astype(np.float64) + vy.astype(np.float64) + C2
    )
    scores = num / (den + 1e-12)
    return float(scores.mean()), float(np.percentile(scores, 10)), float(scores.min())


def ssim_gaussian(ref: np.ndarray, deg: np.ndarray, sigma: float = 1.5) -> float:
    """Wang 2004 SSIM with an 11x11-equivalent Gaussian window, averaged over channels."""
    out = []
    for ch in range(ref.shape[2]):
        x, y = ref[:, :, ch], deg[:, :, ch]
        mx = gaussian_filter(x, sigma, mode="reflect")
        my = gaussian_filter(y, sigma, mode="reflect")
        vx = gaussian_filter(x * x, sigma, mode="reflect") - mx * mx
        vy = gaussian_filter(y * y, sigma, mode="reflect") - my * my
        cov = gaussian_filter(x * y, sigma, mode="reflect") - mx * my
        num = (2.0 * mx.astype(np.float64) * my + C1) * (2.0 * cov.astype(np.float64) + C2)
        den = (mx.astype(np.float64) ** 2 + my**2 + C1) * (vx.astype(np.float64) + vy + C2)
        out.append(float((num / (den + 1e-12)).mean()))
    return float(statistics.fmean(out))


def psnr_db(ref: np.ndarray, deg: np.ndarray) -> float:
    mse = float(np.mean((ref.astype(np.float64) - deg.astype(np.float64)) ** 2))
    return 10.0 * math.log10(255.0**2 / (mse + 1e-12))


# --------------------------------------------------------------------------------------
# Encode / decode (Pillow only)
# --------------------------------------------------------------------------------------


def encode(
    img: Image.Image, fmt: str, quality: int, sub: int, optimize: bool, icc: bytes | None = None
) -> bytes:
    buf = io.BytesIO()
    kwargs: dict[str, Any] = {"format": fmt.upper(), "optimize": optimize}
    if fmt != "png":
        kwargs["quality"] = quality
    if fmt == "jpeg":
        kwargs["subsampling"] = sub
        if icc:
            kwargs["icc_profile"] = icc
    if fmt == "webp" and icc:
        kwargs["icc_profile"] = icc
    img.save(buf, **kwargs)
    return buf.getvalue()


def reference_pixels(img: Image.Image, fmt: str = "jpeg") -> np.ndarray:
    """Spec §22.1: the q95 / subsampling 0 / optimize=False encode, decoded."""
    data = encode(img, fmt, 95, 0, False)
    with Image.open(io.BytesIO(data)) as decoded:
        decoded.load()
        return pixels(decoded)


def measure(
    ref_px: np.ndarray,
    img: Image.Image,
    fmt: str,
    quality: int,
    sub: int,
    optimize: bool,
    icc: bytes | None,
    with_gaussian: bool,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    fallback = False
    try:
        data = encode(img, fmt, quality, sub, optimize, icc)
    except OSError:
        # Pillow 13 on this machine fails JPEG optimize=True above ~200 px (F18).
        # Record the fallback rather than silently hiding the environment fact.
        fallback = True
        data = encode(img, fmt, quality, sub, False, icc)
    enc_s = time.perf_counter() - t0
    with Image.open(io.BytesIO(data)) as decoded:
        decoded.load()
        deg_px = pixels(decoded)
    s8, s8p10, s8min = ssim_tiles(ref_px, deg_px, 8)
    s16, s16p10, s16min = ssim_tiles(ref_px, deg_px, 16)
    row: dict[str, Any] = {
        "format": fmt,
        "quality": quality,
        "subsampling": sub,
        "optimize": optimize,
        "optimize_fallback": fallback,
        "bytes": len(data),
        "ssim8": round(s8, 6),
        "ssim8_p10": round(s8p10, 6),
        "ssim8_min": round(s8min, 6),
        "ssim16": round(s16, 6),
        "ssim16_p10": round(s16p10, 6),
        "ssim16_min": round(s16min, 6),
        "psnr_db": round(psnr_db(ref_px, deg_px), 3),
        "encode_s": round(enc_s, 3),
    }
    if with_gaussian:
        row["ssim_gaussian"] = round(ssim_gaussian(ref_px, deg_px), 6)
    return row


def best_at_scale(
    ref_px: np.ndarray, img: Image.Image, fmt: str, floor: float, gaussian_budget: int
) -> dict[str, Any] | None:
    """Largest passing candidate at one scale, or None. Tries 4:4:4 before 4:2:0."""
    best: dict[str, Any] | None = None
    for q in QUALITY_GRID:
        for sub in SUBSAMPLING:
            row = measure(ref_px, img, fmt, q, sub, True, None, False)
            if row["bytes"] <= TARGET_BYTES and row["ssim8"] >= floor:
                if best is None or row["bytes"] > best["bytes"]:
                    best = row
                break  # a higher-subsampling encode at this q is smaller, not closer to the cap
    if best is not None and gaussian_budget > 0:
        # One extra encode so the chosen candidate always has the Gaussian cross-check.
        exact = measure(ref_px, img, fmt, best["quality"], best["subsampling"], True, None, True)
        best["ssim_gaussian"] = exact["ssim_gaussian"]
    return best


# --------------------------------------------------------------------------------------
# Facts
# --------------------------------------------------------------------------------------


def load_corpus(path: Path, limit: int) -> list[Path]:
    if not path.is_dir():
        return []
    files = sorted(
        p
        for p in path.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXTS
    )
    if limit and len(files) > limit:
        step = len(files) / limit
        files = [files[min(len(files) - 1, int(i * step))] for i in range(limit)]
    return files


def fact_16_17_19(paths: list[Path], floor: float, gaussian_limit: int) -> dict[str, Any]:
    curve: list[dict[str, Any]] = []
    fits: list[dict[str, Any]] = []
    for path in paths:
        with Image.open(path) as src:
            src.load()
            src_size = (src.width, src.height)
            src_bytes = path.stat().st_size
            icc = src.info.get("icc_profile")
            ref_px = reference_pixels(src)
            name = path.name
            # F16/F17: quality/bytes curve at original size, subsampling 4:2:0.
            original = [measure(ref_px, src, "jpeg", q, 2, True, icc, False) for q in QUALITY_GRID]
            under_cap = [r for r in original if r["bytes"] <= TARGET_BYTES]
            first_fit = under_cap[0] if under_cap else None
            if first_fit and gaussian_limit > 0:
                exact = measure(ref_px, src, "jpeg", first_fit["quality"], 2, True, icc, True)
                first_fit["ssim_gaussian"] = exact["ssim_gaussian"]
            # F19: first scale where the cap and the SSIM floor can both be met.
            chosen: dict[str, Any] | None = None
            last_scale = SCALES[-1]
            for scale in SCALES:
                w = max(1, round(src_size[0] * scale))
                h = max(1, round(src_size[1] * scale))
                last_scale = scale
                if max(w, h) < MIN_SIDE:
                    break
                scaled = src.resize((w, h), Image.Resampling.LANCZOS)
                scaled_ref = reference_pixels(scaled)
                best = best_at_scale(scaled_ref, scaled, "jpeg", floor, gaussian_limit)
                if best is not None:
                    chosen = {
                        "scale": scale,
                        "width": w,
                        "height": h,
                        "longest_side": max(w, h),
                        "longest_side_ok": max(w, h) >= MIN_SIDE,
                        "aspect_ratio_delta": round(abs(w / h - src_size[0] / src_size[1]), 6),
                        **best,
                    }
                    break
        curve.append(
            {
                "file": name,
                "pixels": f"{src_size[0]}x{src_size[1]}",
                "source_bytes": src_bytes,
                "icc": bool(icc),
                "original_size_curve": original,
                "first_fit_original_size": first_fit,
            }
        )
        fits.append(
            {
                "file": name,
                "source_bytes": src_bytes,
                "chosen": chosen,
                "shortfall_reason": None
                if chosen
                else (
                    "min_side"
                    if max(round(src_size[0] * last_scale), round(src_size[1] * last_scale))
                    < MIN_SIDE
                    else "quality_floor"
                ),
                "smallest_scale_tried": last_scale,
            }
        )
        print(
            f"  {name}: first<=1MB at original size q="
            f"{first_fit['quality'] if first_fit else 'none'}, "
            f"chosen scale={chosen['scale'] if chosen else 'none'}"
        )
    return {"curve": curve, "fits": fits}


def fact_18() -> dict[str, Any]:
    rng = np.random.default_rng(7)
    h, w = 300, 400
    base = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    rgba = Image.fromarray(base, "RGB").convert("RGBA")
    alpha = np.linspace(0, 255, w, dtype=np.uint8)[None, :].repeat(h, axis=0)
    rgba.putalpha(Image.fromarray(alpha, "L"))
    paletted = rgba.convert("RGB").convert("P", palette=Image.Palette.ADAPTIVE, colors=16)
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    photo = Image.fromarray(base, "RGB")
    cases: list[dict[str, Any]] = []
    for label, src, is_paletted in (
        ("rgba_png", rgba, False),
        ("palette_png", paletted, True),
        ("photographic_with_icc", photo, False),
    ):
        for fmt in ("jpeg", "png", "webp"):
            for optimize in (False, True):
                row: dict[str, Any] = {"case": label, "format": fmt, "optimize": optimize}
                try:
                    if fmt == "png" and is_paletted:
                        data = encode(src.convert("P"), fmt, 90, 0, optimize)
                    else:
                        data = encode(src, fmt, 90, 0, optimize, srgb)
                    with Image.open(io.BytesIO(data)) as out:
                        out.load()
                        row.update(
                            {
                                "bytes": len(data),
                                "mode": out.mode,
                                "format": out.format,
                                "alpha": "A" in out.getbands() or "transparency" in out.info,
                                "icc": bool(out.info.get("icc_profile")),
                                "colors": len(out.getcolors(1 << 20) or []),
                            }
                        )
                except Exception as exc:  # spike: record, never crash the whole run
                    row["error"] = f"{type(exc).__name__}: {exc}"[:200]
                cases.append(row)
    # Optimize flag on a photographic JPEG at one quality (bytes difference).
    opt_cmp: dict[str, Any] = {}
    for key, flag in (("jpeg_q85_optimize_false", False), ("jpeg_q85_optimize_true", True)):
        try:
            opt_cmp[key] = len(encode(photo, "jpeg", 85, 0, flag))
        except OSError as exc:
            opt_cmp[key] = f"FAIL: {exc}"
    return {"cases": cases, "optimize_bytes": opt_cmp}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    ap.add_argument("--limit", type=int, default=6, help="0 = all images")
    ap.add_argument("--only", default="f16,f17,f18,f19")
    ap.add_argument("--floor", type=float, default=SSIM_FLOOR)
    ap.add_argument(
        "--gaussian-limit",
        type=int,
        default=3,
        help="Gaussian-window SSIM cross-checks per image (0 to skip)",
    )
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",")}

    paths = load_corpus(args.corpus, args.limit)
    print(f"corpus: {args.corpus} ({len(paths)} images, limit={args.limit})")
    result: dict[str, Any] = {
        "date": date.today().isoformat(),
        "command": " ".join(["uv run python scripts/spike_image.py"] + sys.argv[1:]),
        "environment": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "pillow": Image.__version__,
            "target_bytes": TARGET_BYTES,
            "min_side": MIN_SIDE,
            "ssim_floor_reported": args.floor,
            "C1": C1,
            "C2": C2,
            "tile_sizes": [8, 16],
            "quality_grid": list(QUALITY_GRID),
            "subsampling": list(SUBSAMPLING),
            "scales": list(SCALES),
        },
        "corpus_dir": str(args.corpus),
        "n_images": len(paths),
    }
    if only & {"f16", "f17", "f19"}:
        print("measuring F16/F17/F19 (quality x subsampling x scale) ...")
        data = fact_16_17_19(paths, args.floor, args.gaussian_limit)
        result["f16_17_19"] = data
    if "f18" in only:
        print("measuring F18 (alpha / palette / ICC) ...")
        result["f18"] = fact_18()

    out_json = c.save_json("image.json", result)
    report = _render(result)
    report_path = c.SPIKE_DIR / "image_report.md"
    c.SPIKE_DIR.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report)
    print(f"wrote {out_json} and {report_path}")


def _render(result: dict[str, Any]) -> str:
    env = result["environment"]
    lines = [
        "# F16–F19 · Image compression spike (T11.1)",
        "",
        f"Date: {result['date']} · command: `{result['command']}`",
        "",
        "Measures only; no default or threshold was changed (agents.md §2.1 rule 6).",
        f"Corpus: `{result['corpus_dir']}` ({result['n_images']} images sampled).",
        "",
        "## Environment and method",
        "",
        f"- Pillow {env['pillow']}, numpy {env['numpy']}, Python {env['python']}.",
        f"- Hard budget {env['target_bytes']:,} bytes; minimum longest side {env['min_side']} px.",
        "- SSIM: uniform non-overlapping tiles, RGB float32 [0,255], "
        f"C1={env['C1']:.8f}, C2={env['C2']:.8f}, tile sizes {env['tile_sizes']}.",
        f"- Reported floor (not set here): {env['ssim_floor_reported']}.",
        f"- Quality grid {env['quality_grid']}; subsampling {env['subsampling']}.",
        f"- Scales {env['scales']}.",
        "- A few candidates also carry a Gaussian-window (11x11-equivalent) SSIM cross-check.",
        "",
    ]

    def fit(row: dict[str, Any], key: str) -> Any:
        first = row["first_fit_original_size"]
        return first[key] if first else "none"

    data = result.get("f16_17_19")
    if data:
        headers = [
            "file",
            "pixels",
            "source B",
            "first q <= 1 MB",
            "bytes",
            "SSIM8",
            "SSIM16",
            "PSNR dB",
            "Gaussian SSIM",
        ]
        rows = [
            [
                r["file"],
                r["pixels"],
                r["source_bytes"],
                fit(r, "quality"),
                fit(r, "bytes"),
                fit(r, "ssim8"),
                fit(r, "ssim16"),
                fit(r, "psnr_db"),
                fit(r, "ssim_gaussian"),
            ]
            for r in data["curve"]
        ]
        lines += [
            "## F16 · 1 MB feasibility at original size",
            "",
            md_table(headers, rows),
            "",
            "## F17 · quality/bytes curve (original size, subsampling 4:2:0)",
            "",
        ]
        for r in data["curve"]:
            lines += [f"### {r['file']} ({r['pixels']}, {r['source_bytes']:,} B)", ""]
            lines += [
                md_table(
                    [
                        "q",
                        "bytes",
                        "SSIM8",
                        "SSIM8 p10",
                        "SSIM8 min",
                        "SSIM16",
                        "PSNR dB",
                        "Gaussian SSIM",
                        "opt fallback",
                        "encode s",
                    ],
                    [
                        [
                            x["quality"],
                            x["bytes"],
                            x["ssim8"],
                            x["ssim8_p10"],
                            x["ssim8_min"],
                            x["ssim16"],
                            x["psnr_db"],
                            x.get("ssim_gaussian", "-"),
                            x["optimize_fallback"],
                            x["encode_s"],
                        ]
                        for x in r["original_size_curve"]
                    ],
                ),
                "",
            ]
        fit_headers = [
            "file",
            "source B",
            "scale",
            "output WxH",
            "longest",
            ">= 1024",
            "aspect delta",
            "q",
            "sub",
            "bytes",
            "SSIM8",
            "PSNR dB",
            "Gaussian SSIM",
            "reason",
        ]
        fit_rows = []
        for f in data["fits"]:
            chosen = f["chosen"]
            if not chosen:
                fit_rows.append(
                    [f["file"], f["source_bytes"]] + ["-"] * 11 + [f["shortfall_reason"]]
                )
                continue
            fit_rows.append(
                [
                    f["file"],
                    f["source_bytes"],
                    chosen["scale"],
                    f"{chosen['width']}x{chosen['height']}",
                    chosen["longest_side"],
                    chosen["longest_side_ok"],
                    chosen["aspect_ratio_delta"],
                    chosen["quality"],
                    chosen["subsampling"],
                    chosen["bytes"],
                    chosen["ssim8"],
                    chosen["psnr_db"],
                    chosen.get("ssim_gaussian", "-"),
                    "-",
                ]
            )
        lines += [
            "## F19 · downscale needed to meet 1 MB at the reported floor",
            "",
            md_table(fit_headers, fit_rows),
            "",
        ]
    f18 = result.get("f18")
    if f18:
        opt = f18["optimize_bytes"]
        before = (
            f"{opt['jpeg_q85_optimize_false']:,}"
            if isinstance(opt["jpeg_q85_optimize_false"], int)
            else str(opt["jpeg_q85_optimize_false"])
        )
        after = (
            f"{opt['jpeg_q85_optimize_true']:,}"
            if isinstance(opt["jpeg_q85_optimize_true"], int)
            else str(opt["jpeg_q85_optimize_true"])
        )
        lines += [
            "## F18 · alpha / palette / ICC preservation",
            "",
            md_table(
                [
                    "source",
                    "format",
                    "optimize",
                    "bytes",
                    "mode",
                    "alpha",
                    "ICC",
                    "colors",
                    "error",
                ],
                [
                    [
                        r["case"],
                        r["format"],
                        r["optimize"],
                        r.get("bytes", "-"),
                        r.get("mode", "-"),
                        r.get("alpha", "-"),
                        r.get("icc", "-"),
                        r.get("colors", "-"),
                        r.get("error", "-"),
                    ]
                    for r in f18["cases"]
                ],
            ),
            "",
            f"Photographic JPEG q85 bytes: optimize=False {before}, optimize=True {after}.",
            "",
        ]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
