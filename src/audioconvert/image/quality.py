"""Image quality metrics (spec §22.1, D-015). Pure numpy, no I/O.

Tile SSIM uses uniform non-overlapping tiles on RGB float32 pixels in [0,255] with the
canonical 8-bit constants C1=(0.01·255)², C2=(0.03·255)². The Gaussian-window variant
is a spike cross-check only, not a production guard (F17, D-015).
"""

import math

import numpy as np
from numpy.typing import NDArray

F32 = NDArray[np.float32]
DYNAMIC_RANGE = 255.0
C1 = (0.01 * DYNAMIC_RANGE) ** 2
C2 = (0.03 * DYNAMIC_RANGE) ** 2
TILE_PX = 8
MAX_TILE_PX = 16  # max effort also checks this tile size


def pixels(img: object) -> F32:
    """RGB pixels as float32 [h, w, 3] in [0, 255] (an object: keeps Pillow out of the types)."""
    return np.asarray(img.convert("RGB"), dtype=np.float32)  # type: ignore[attr-defined]


def ssim_tiles(ref: F32, deg: F32, tile: int = TILE_PX) -> tuple[float, float, float]:
    """Return (mean, p10, min) uniform-tile SSIM. Min is reported but never a guard (D-015)."""
    h = ref.shape[0] // tile * tile
    w = ref.shape[1] // tile * tile
    nh, nw = h // tile, w // tile

    def blocks(a: F32) -> NDArray[np.float64]:
        shaped = a[:h, :w].reshape(nh, tile, nw, tile, 3)
        flat = shaped.transpose(0, 2, 3, 4, 1).reshape(-1, tile * tile * 3)
        return flat.astype(np.float64)

    x, y = blocks(ref), blocks(deg)
    mx, my = x.mean(axis=1), y.mean(axis=1)
    vx, vy = x.var(axis=1), y.var(axis=1)
    cov = ((x - mx[:, None]) * (y - my[:, None])).mean(axis=1)
    num = (2.0 * mx * my + C1) * (2.0 * cov + C2)
    den = (mx**2 + my**2 + C1) * (vx + vy + C2)
    scores = num / (den + 1e-12)
    return float(scores.mean()), float(np.percentile(scores, 10)), float(scores.min())


def psnr_db(ref: F32, deg: F32) -> float:
    mse = float(np.mean((ref.astype(np.float64) - deg.astype(np.float64)) ** 2))
    return 10.0 * math.log10(DYNAMIC_RANGE**2 / (mse + 1e-12))


def passes(
    ssim: float,
    ssim_p10: float,
    psnr: float,
    *,
    ssim_floor: float,
    ssim_p10_floor: float,
    psnr_min_db: float,
) -> tuple[bool, tuple[str, ...]]:
    """The three guards from D-015; returns (ok, machine-readable fail reasons)."""
    reasons: list[str] = []
    if ssim < ssim_floor:
        reasons.append("ssim_floor")
    if ssim_p10 < ssim_p10_floor:
        reasons.append("ssim_p10_floor")
    if psnr < psnr_min_db:
        reasons.append("psnr_floor")
    return (not reasons), tuple(reasons)
