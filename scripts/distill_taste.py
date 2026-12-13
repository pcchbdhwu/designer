"""Zero-Shot 5-Dimensional Aesthetic Distiller & Persona Pack Delta Merger (`distill_taste.py`).

Schema: TASTE_ATOM.v1

Two orthogonal workflows:
1. Ephemeral 5D Taste Distillation (zero mutation to kernel or persona pack):
   `python distill_taste.py --inputs <img_or_video_1> [<img_2> ...] [--label "..."] [--vlm-notes <json>] --out <taste_atom.json>`
   Deterministically computes via local Pillow + NumPy (+ FFmpeg keyframe extraction for videos):
     1) OKLCH Palette & Polarity Ladder (`bg_oklch`, `surface_oklch`, `ink_oklch`, `accent_oklch`,
        polarity in `dark-obsidian` | `high-key-paper` | `bold-chromatic`)
     2) Spatial Whitespace Ratio & Gradient Mass Centroid Eccentricity (Sobel magnitude/angle ->
        recommended layout in `asymmetric-left-artwork` | `oblique-right-artwork` |
        `frameless-crystal-centerpiece` | `editorial-serif-spine`)
     3) Materiality & Edge Sharpness Telemetry (high-frequency edge ratio vs smooth gradient ratio,
        micro-grain Laplacian score -> suggested craft primitives)
     4) Typography Tension Recommendation (scale polarity, display style, tracking, CJK cap)
     5) Motion Damping Tier Recommendation (`precision-vernier` | `calm-orbital` | `kinetic-flock`)
   Optional `--vlm-notes <json>` merges structured qualitative observations without losing raw metrics.

2. Owner Persona Pack Delta Promotion (strict verdict gating):
   `python distill_taste.py --apply-delta <owner_taste_delta.json> --promote-to-pack owner`
   - `verdict == "promote_5star"` -> merges into `confirmed_5star_modules[]`
   - `verdict == "veto"`          -> merges into `owner_veto_patterns[]`
   - Any other verdict            -> strictly ignored (never contaminates confirmed modules)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent


IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"})
VIDEO_EXTS = frozenset({".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"})

CANONICAL_POLARITIES = ("dark-obsidian", "high-key-paper", "bold-chromatic")
CANONICAL_LAYOUTS = (
    "asymmetric-left-artwork",
    "oblique-right-artwork",
    "frameless-crystal-centerpiece",
    "editorial-serif-spine",
)
CANONICAL_MOTIONS = ("precision-vernier", "calm-orbital", "kinetic-flock")


def resolve_ffmpeg(explicit_ffmpeg: str = "") -> Path:
    """Locate ffmpeg executable from explicit arg, default toolchain path, or PATH."""
    if explicit_ffmpeg.strip():
        p = Path(explicit_ffmpeg.strip())
        if p.is_file():
            return p
        raise FileNotFoundError(f"Explicit ffmpeg executable not found: {p}")
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    raise FileNotFoundError(
        "Pass --ffmpeg or put ffmpeg on PATH."
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Color Math: Exact Björn Ottosson (2020) sRGB <-> OKLab / OKLCH
# ---------------------------------------------------------------------------


def srgb_array_to_oklch(rgb_u8: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized sRGB uint8 (..., 3) -> (L, C, H_deg) float64 arrays."""
    x = np.asarray(rgb_u8, dtype=np.float64) / 255.0
    lin = np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]

    l_ = np.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_ = np.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_ = np.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)

    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b_ok = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_

    C = np.hypot(a, b_ok)
    H = (np.degrees(np.arctan2(b_ok, a)) + 360.0) % 360.0
    return L, C, H


def srgb_to_oklch(r8: float, g8: float, b8: float) -> list[float]:
    arr = np.array([[r8, g8, b8]], dtype=np.float64)
    L, C, H = srgb_array_to_oklch(arr)
    return [round(float(L[0]), 4), round(float(C[0]), 4), round(float(H[0]), 1)]


def oklch_to_srgb_tuple(L: float, C: float, H_deg: float) -> tuple[int, int, int]:
    """Convert OKLCH (L in [0,1], C >= 0, H in degrees) -> clamped sRGB uint8 tuple."""
    h_rad = math.radians(H_deg)
    a = C * math.cos(h_rad)
    b = C * math.sin(h_rad)

    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b

    l3 = l_ * l_ * l_
    m3 = m_ * m_ * m_
    s3 = s_ * s_ * s_

    r_lin = +4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3
    g_lin = -1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3
    b_lin = -0.0041960863 * l3 - 0.7034186147 * m3 + 1.7076147010 * s3

    def to_srgb(v: float) -> int:
        vc = min(1.0, max(0.0, v))
        enc = 12.92 * vc if vc <= 0.0031308 else 1.055 * (vc ** (1.0 / 2.4)) - 0.055
        return int(round(min(1.0, max(0.0, enc)) * 255.0))

    return (to_srgb(r_lin), to_srgb(g_lin), to_srgb(b_lin))


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def _oklch_css(oklch: list[float]) -> str:
    return f"oklch({oklch[0]:.4f} {oklch[1]:.4f} {oklch[2]:.1f})"


# ---------------------------------------------------------------------------
# Frame Loading (Images + Video Keyframe Extraction via FFmpeg)
# ---------------------------------------------------------------------------


def _probe_video_duration_seconds(video_path: Path, ffmpeg_exe: Path) -> float:
    proc = subprocess.run(
        [str(ffmpeg_exe), "-hide_banner", "-i", str(video_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if not m:
        return 0.0
    return int(m.group(1)) * 3600.0 + int(m.group(2)) * 60.0 + float(m.group(3))


def extract_video_keyframes(
    video_path: Path,
    tmp_dir: Path,
    ffmpeg_exe: Path,
    max_frames: int = 3,
) -> list[Path]:
    """Extract evenly spaced keyframes from a video file into tmp_dir."""
    duration = _probe_video_duration_seconds(video_path, ffmpeg_exe)
    out_paths: list[Path] = []
    if duration > 0.25 and max_frames > 1:
        # Sample at 10%, 50%, 85% of duration so black intros/outros are averaged out
        fracs = [0.10, 0.50, 0.85][:max_frames]
        timestamps = [max(0.0, round(duration * f, 3)) for f in fracs]
    else:
        timestamps = [0.0]

    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", video_path.stem)[:32] or "clip"
    for idx, ts in enumerate(timestamps):
        out_png = tmp_dir / f"{stem}_kf_{idx}.png"
        cmd = [
            str(ffmpeg_exe),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(out_png),
        ]
        subprocess.run(cmd, capture_output=True, check=False)
        if out_png.is_file() and out_png.stat().st_size > 0:
            out_paths.append(out_png)

    # Fallback: grab very first frame without -ss if seeking produced nothing
    if not out_paths:
        out_png = tmp_dir / f"{stem}_kf_fallback.png"
        subprocess.run(
            [
                str(ffmpeg_exe),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                str(out_png),
            ],
            capture_output=True,
            check=True,
        )
        if out_png.is_file() and out_png.stat().st_size > 0:
            out_paths.append(out_png)

    if not out_paths:
        raise RuntimeError(f"Failed to extract any video keyframes from {video_path}")
    return out_paths


def load_rgb_frame(image_path: Path, max_side: int = 512) -> np.ndarray:
    with Image.open(image_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            nw = max(16, int(round(w * scale)))
            nh = max(16, int(round(h * scale)))
            rgb = rgb.resize((nw, nh), Image.Resampling.BILINEAR)
        return np.asarray(rgb, dtype=np.uint8)


# ---------------------------------------------------------------------------
# Deterministic 5-Dimensional Feature Extraction
# ---------------------------------------------------------------------------


def _sobel_gradients(luma: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute normalized 3x3 Sobel Gx, Gy, and magnitude on float64 luma in [0, 1]."""
    pad = np.pad(luma, 1, mode="edge")
    gx = (
        -1.0 * pad[:-2, :-2]
        + 1.0 * pad[:-2, 2:]
        - 2.0 * pad[1:-1, :-2]
        + 2.0 * pad[1:-1, 2:]
        - 1.0 * pad[2:, :-2]
        + 1.0 * pad[2:, 2:]
    ) / 4.0
    gy = (
        -1.0 * pad[:-2, :-2]
        - 2.0 * pad[:-2, 1:-1]
        - 1.0 * pad[:-2, 2:]
        + 1.0 * pad[2:, :-2]
        + 2.0 * pad[2:, 1:-1]
        + 1.0 * pad[2:, 2:]
    ) / 4.0
    mag = np.hypot(gx, gy)
    return gx, gy, mag


def _laplacian_abs(luma: np.ndarray) -> np.ndarray:
    pad = np.pad(luma, 1, mode="edge")
    lap = (
        pad[:-2, 1:-1]
        + pad[2:, 1:-1]
        + pad[1:-1, :-2]
        + pad[1:-1, 2:]
        - 4.0 * pad[1:-1, 1:-1]
    )
    return np.abs(lap)


def _quantized_dominant_rgb(pixels_u8: np.ndarray) -> tuple[int, int, int]:
    """Deterministic dominant RGB via 5-bit quantized histogram mode + in-bin median."""
    flat = pixels_u8.reshape(-1, 3)
    if flat.shape[0] == 0:
        return (12, 14, 20)
    q = (flat >> 3).astype(np.int32)
    keys = (q[:, 0] << 10) | (q[:, 1] << 5) | q[:, 2]
    uniq, counts = np.unique(keys, return_counts=True)
    top_key = uniq[int(np.argmax(counts))]
    members = flat[keys == top_key]
    med = np.median(members, axis=0)
    return (int(round(med[0])), int(round(med[1])), int(round(med[2])))


def _auto_crop_ui_chrome_or_matte(rgb_u8: np.ndarray) -> np.ndarray:
    """Strip dark/uniform screenshot toolbars, app chrome, or showcase mattes surrounding a bright/distinct artwork core."""
    h, w, _ = rgb_u8.shape
    if h < 64 or w < 64:
        return rgb_u8
    luma = 0.2126 * (rgb_u8[..., 0] / 255.0) + 0.7152 * (rgb_u8[..., 1] / 255.0) + 0.0722 * (rgb_u8[..., 2] / 255.0)
    core = luma[int(h * 0.24) : int(h * 0.76), int(w * 0.24) : int(w * 0.76)]
    if core.size == 0:
        return rgb_u8
    core_med = float(np.median(core))
    # Scan inward up to 24% from each side when outer rim is a dark/matte frame around a noticeably brighter/saturated canvas
    top, bot, left, right = 0, h, 0, w
    max_y, max_x = int(h * 0.24), int(w * 0.24)
    for y in range(max_y):
        row = luma[y, int(w * 0.15) : int(w * 0.85)]
        if float(np.std(row)) < 0.09 and abs(float(np.median(row)) - core_med) >= 0.20:
            top = y + 1
        else:
            break
    for y in range(h - 1, h - 1 - max_y, -1):
        row = luma[y, int(w * 0.15) : int(w * 0.85)]
        if float(np.std(row)) < 0.11 and abs(float(np.median(row)) - core_med) >= 0.20:
            bot = y
        else:
            break
    for x in range(max_x):
        col = luma[top:bot, x]
        if col.size and float(np.std(col)) < 0.10 and abs(float(np.median(col)) - core_med) >= 0.20:
            left = x + 1
        else:
            break
    for x in range(w - 1, w - 1 - max_x, -1):
        col = luma[top:bot, x]
        if col.size and float(np.std(col)) < 0.10 and abs(float(np.median(col)) - core_med) >= 0.20:
            right = x
        else:
            break
    if (bot - top) >= int(h * 0.45) and (right - left) >= int(w * 0.45) and (top > 0 or bot < h or left > 0 or right < w):
        return rgb_u8[top:bot, left:right]
    return rgb_u8


def analyze_single_frame(rgb_u8: np.ndarray) -> dict[str, Any]:
    rgb_u8 = _auto_crop_ui_chrome_or_matte(rgb_u8)
    h, w, _ = rgb_u8.shape
    L, C, H = srgb_array_to_oklch(rgb_u8)
    luma = 0.2126 * (rgb_u8[..., 0] / 255.0) + 0.7152 * (rgb_u8[..., 1] / 255.0) + 0.0722 * (rgb_u8[..., 2] / 255.0)

    gx, gy, mag = _sobel_gradients(luma)
    lap = _laplacian_abs(luma)

    # Border rim (8% on each edge) + low-gradient pixels -> background estimate
    ry = max(1, int(round(h * 0.08)))
    rx = max(1, int(round(w * 0.08)))
    border_mask = np.zeros((h, w), dtype=bool)
    border_mask[:ry, :] = True
    border_mask[-ry:, :] = True
    border_mask[:, :rx] = True
    border_mask[:, -rx:] = True

    smooth_border = border_mask & (mag < 0.08)
    bg_pixels = rgb_u8[smooth_border] if int(np.sum(smooth_border)) >= 32 else rgb_u8[border_mask]
    bg_rgb = _quantized_dominant_rgb(bg_pixels)
    bg_oklch = srgb_to_oklch(*bg_rgb)

    # High-chroma foreground accent sampling (exclude pixels virtually identical to bg)
    bg_arr = np.array(bg_rgb, dtype=np.float64)
    rgb_dist = np.linalg.norm(rgb_u8.astype(np.float64) - bg_arr, axis=-1)
    distinct_mask = rgb_dist >= 24.0
    chroma_candidates_mask = distinct_mask & (C >= 0.06) & (L >= 0.18) & (L <= 0.92)
    if int(np.sum(chroma_candidates_mask)) >= 16:
        cand_C = C[chroma_candidates_mask]
        c_thresh = float(np.percentile(cand_C, 80))
        top_mask = chroma_candidates_mask & (C >= c_thresh)
        accent_rgb = _quantized_dominant_rgb(rgb_u8[top_mask])
        accent_oklch = srgb_to_oklch(*accent_rgb)
    elif int(np.sum(distinct_mask)) >= 16:
        # Monochrome / achromatic source: derive high-contrast accent from distinct pixels
        accent_rgb = _quantized_dominant_rgb(rgb_u8[distinct_mask])
        accent_oklch = srgb_to_oklch(*accent_rgb)
    else:
        # Uniform field fallback: high-contrast decisive cobalt or cyan signal
        accent_oklch = [0.76, 0.14, 215.0] if bg_oklch[0] < 0.5 else [0.46, 0.21, 264.0]
        accent_rgb = oklch_to_srgb_tuple(*accent_oklch)

    high_chroma_area_ratio = float(np.mean(C >= 0.11))

    # Dimension 2: Spatial whitespace ratio & Sobel gradient energy centroid
    whitespace_ratio = float(np.mean(mag < 0.06))
    color_dev = np.clip(rgb_dist / 255.0, 0.0, 1.0)
    mass = np.maximum(mag - 0.03, 0.0) * 0.75 + np.maximum(color_dev - 0.12, 0.0) * 0.25
    mass_sum = float(np.sum(mass))
    if mass_sum > 1e-6:
        xs = np.linspace(0.0, 1.0, w, dtype=np.float64)[None, :]
        ys = np.linspace(0.0, 1.0, h, dtype=np.float64)[:, None]
        cx = float(np.sum(mass * xs) / mass_sum)
        cy = float(np.sum(mass * ys) / mass_sum)
    else:
        cx, cy = 0.5, 0.5

    strong_edge_mask = mag >= 0.16
    if int(np.sum(strong_edge_mask)) >= 20:
        angles = (np.degrees(np.arctan2(gy[strong_edge_mask], gx[strong_edge_mask])) + 180.0) % 180.0
        oblique_mask = ((angles >= 20.0) & (angles <= 70.0)) | ((angles >= 110.0) & (angles <= 160.0))
        oblique_edge_ratio = float(np.mean(oblique_mask))
    else:
        oblique_edge_ratio = 0.0

    # Dimension 3: Materiality & edge sharpness features
    high_freq_edge_ratio = float(np.mean(mag >= 0.16))
    smooth_gradient_ratio = float(np.mean((mag >= 0.012) & (mag < 0.10)))
    flat_field_ratio = float(np.mean(mag < 0.012))
    low_edge_mask = mag < 0.06
    micro_grain_score = float(np.mean(lap[low_edge_mask])) if np.any(low_edge_mask) else float(np.mean(lap))

    return {
        "width": w,
        "height": h,
        "bg_rgb": list(bg_rgb),
        "bg_oklch": bg_oklch,
        "accent_rgb": list(accent_rgb),
        "accent_oklch": accent_oklch,
        "high_chroma_area_ratio": round(high_chroma_area_ratio, 4),
        "whitespace_ratio": round(whitespace_ratio, 4),
        "centroid_x": round(cx, 4),
        "centroid_y": round(cy, 4),
        "oblique_edge_ratio": round(oblique_edge_ratio, 4),
        "high_freq_edge_ratio": round(high_freq_edge_ratio, 4),
        "smooth_gradient_ratio": round(smooth_gradient_ratio, 4),
        "flat_field_ratio": round(flat_field_ratio, 4),
        "micro_grain_score": round(micro_grain_score, 5),
    }


def _circular_mean_deg(angles_deg: list[float], weights: list[float] | None = None) -> float:
    if not angles_deg:
        return 0.0
    w_arr = np.ones(len(angles_deg), dtype=np.float64) if weights is None else np.asarray(weights, dtype=np.float64)
    rads = np.radians(angles_deg)
    sin_s = float(np.sum(w_arr * np.sin(rads)))
    cos_s = float(np.sum(w_arr * np.cos(rads)))
    if abs(sin_s) < 1e-9 and abs(cos_s) < 1e-9:
        return round(angles_deg[0] % 360.0, 1)
    return round((math.degrees(math.atan2(sin_s, cos_s)) + 360.0) % 360.0, 1)


def _classify_polarity(bg_oklch: list[float], high_chroma_ratio: float) -> str:
    bg_L, bg_C, _ = bg_oklch
    if bg_C >= 0.10 or (high_chroma_ratio >= 0.42 and 0.22 <= bg_L <= 0.80):
        return "bold-chromatic"
    if bg_L < 0.45:
        return "dark-obsidian"
    return "high-key-paper"


def _build_oklch_ladder(
    bg_oklch: list[float],
    accent_oklch: list[float],
    polarity: str,
) -> dict[str, Any]:
    """Build contrast-safe OKLCH 4-step ladder (bg, surface, ink, accent) + anti-slop guard."""
    bg_L, bg_C, bg_H = bg_oklch
    acc_L, acc_C, acc_H = accent_oklch
    slop_flags: list[str] = []

    # Detect empirical AI-slop color bands on the raw sample (without silently hiding them)
    if 0.14 <= bg_L <= 0.28 and 0.032 <= bg_C <= 0.098 and 245.0 <= bg_H <= 280.0:
        slop_flags.append("RAW_BG_IN_MURKY_NAVY_BAND")
    if 0.90 <= bg_L <= 0.985 and 0.007 <= bg_C <= 0.045 and 55.0 <= bg_H <= 108.0:
        slop_flags.append("RAW_BG_IN_PUTTY_BEIGE_BAND")

    if polarity == "dark-obsidian":
        clean_bg = [round(min(max(bg_L, 0.11), 0.20), 4), round(min(bg_C, 0.016), 4), bg_H]
        surface_oklch = [round(min(clean_bg[0] + 0.045, 0.26), 4), round(min(clean_bg[1] + 0.004, 0.022), 4), bg_H]
        ink_oklch = [0.962, 0.004, bg_H]
        clean_acc = [
            round(max(acc_L, 0.62), 4),
            round(max(acc_C, 0.11), 4),
            acc_H if acc_C >= 0.04 else 212.0,
        ]
        canonical_palette_polarity = "cobalt-obsidian"
    elif polarity == "bold-chromatic":
        clean_bg = [round(bg_L, 4), round(bg_C, 4), bg_H]
        delta_l = 0.055 if bg_L < 0.55 else -0.045
        surface_oklch = [round(min(0.95, max(0.12, bg_L + delta_l)), 4), round(bg_C * 0.85, 4), bg_H]
        ink_oklch = [0.975, 0.005, bg_H] if bg_L < 0.58 else [0.145, 0.010, bg_H]
        clean_acc = [
            round(acc_L if abs(acc_L - bg_L) >= 0.20 else (0.94 if bg_L < 0.55 else 0.22), 4),
            round(max(acc_C, 0.12), 4),
            acc_H,
        ]
        canonical_palette_polarity = "cobalt-obsidian" if bg_L < 0.55 else "vermilion-ivory"
    else:
        # high-key-paper: bleach unconscious muddy putty (low-chroma dull gray-yellow with dull accent),
        # while preserving intentional warm botanical ivory / xuan paper (0.015 <= bg_C <= 0.042)!
        is_unconscious_putty = 55.0 <= bg_H <= 108.0 and 0.007 <= bg_C < 0.016 and acc_C < 0.08
        clean_c = round(0.004 if is_unconscious_putty else min(bg_C, 0.032), 4)
        clean_bg = [round(max(bg_L, 0.935 if clean_c >= 0.014 else 0.955), 4), clean_c, bg_H]
        surface_oklch = [round(min(clean_bg[0] + 0.022, 0.992), 4), round(clean_c * 0.6, 4), bg_H]
        ink_oklch = [0.165, 0.008, bg_H]
        clean_acc = [
            round(min(max(acc_L, 0.34), 0.54), 4),
            round(max(acc_C, 0.12), 4),
            acc_H if acc_C >= 0.04 else 258.0,
        ]
        canonical_palette_polarity = "alabaster-crimson" if clean_bg[0] >= 0.97 else "vermilion-ivory"

    bg_hex = rgb_to_hex(oklch_to_srgb_tuple(*clean_bg))
    surface_hex = rgb_to_hex(oklch_to_srgb_tuple(*surface_oklch))
    ink_hex = rgb_to_hex(oklch_to_srgb_tuple(*ink_oklch))
    accent_hex = rgb_to_hex(oklch_to_srgb_tuple(*clean_acc))

    return {
        "polarity": polarity,
        "canonical_palette_polarity": canonical_palette_polarity,
        "raw_bg_oklch": bg_oklch,
        "raw_accent_oklch": accent_oklch,
        "bg_oklch": clean_bg,
        "surface_oklch": surface_oklch,
        "ink_oklch": ink_oklch,
        "accent_oklch": clean_acc,
        "bg_hex": bg_hex,
        "surface_hex": surface_hex,
        "ink_hex": ink_hex,
        "accent_hex": accent_hex,
        "css_vars": {
            "--taste-bg": _oklch_css(clean_bg),
            "--taste-surface": _oklch_css(surface_oklch),
            "--taste-ink": _oklch_css(ink_oklch),
            "--taste-accent": _oklch_css(clean_acc),
        },
        "slop_color_guard_flags": slop_flags,
    }


def _recommend_layout(
    whitespace_ratio: float,
    eccentricity_x: float,
    eccentricity_y: float,
    oblique_edge_ratio: float,
) -> str:
    radial_ecc = math.hypot(eccentricity_x, eccentricity_y)
    if whitespace_ratio >= 0.62 and radial_ecc <= 0.095 and oblique_edge_ratio < 0.48:
        return "frameless-crystal-centerpiece"
    if eccentricity_x >= 0.055 or (oblique_edge_ratio >= 0.45 and eccentricity_x >= -0.02):
        return "oblique-right-artwork"
    if eccentricity_x <= -0.055:
        return "asymmetric-left-artwork"
    return "editorial-serif-spine"


def _classify_materiality(
    high_freq_edge_ratio: float,
    smooth_gradient_ratio: float,
    flat_field_ratio: float,
    micro_grain_score: float,
    polarity: str,
) -> dict[str, Any]:
    sharpness_ratio = round(high_freq_edge_ratio / max(smooth_gradient_ratio, 0.015), 3)
    if high_freq_edge_ratio >= 0.14 and sharpness_ratio >= 0.65:
        regime = "crisp-architectural-vector"
        primitives = [
            "hairline_architectural_rule",
            "precision_vernier_ticks",
            "chamfered_geometric_silhouette",
        ]
    elif smooth_gradient_ratio >= 0.18 and high_freq_edge_ratio < 0.14:
        regime = "optical-refraction-gradient" if polarity != "dark-obsidian" else "darkroom-specular-optics"
        primitives = [
            "smoothstep_optical_scrim",
            "specular_refraction_surface",
            "atmospheric_depth_fog",
        ]
    elif micro_grain_score >= 0.008 and polarity == "high-key-paper":
        regime = "tactile-editorial-paper"
        primitives = [
            "mineral_paper_grain_surface",
            "variable_pressure_ink_rule",
            "editorial_column_interlock",
        ]
    elif polarity == "dark-obsidian":
        regime = "darkroom-specular-optics"
        primitives = [
            "obsidian_rim_light_plane",
            "optical_halation_display",
            "peripheral_corner_telemetry",
        ]
    else:
        regime = "minimal-matte-monolith"
        primitives = [
            "proportional_tonal_elevation",
            "clean_asymmetric_breathing_field",
            "restrained_signal_accent",
        ]

    return {
        "high_freq_edge_ratio": round(high_freq_edge_ratio, 4),
        "smooth_gradient_ratio": round(smooth_gradient_ratio, 4),
        "flat_field_ratio": round(flat_field_ratio, 4),
        "edge_to_gradient_ratio": sharpness_ratio,
        "micro_grain_score": round(micro_grain_score, 5),
        "material_regime": regime,
        "suggested_craft_primitives": primitives,
    }


def _recommend_typography(
    polarity: str,
    whitespace_ratio: float,
    edge_ratio: float,
    layout: str,
) -> dict[str, Any]:
    if polarity == "bold-chromatic" or layout == "oblique-right-artwork":
        display_family = "condensed-grotesque-monolith"
        scale_polarity = 3.8 if whitespace_ratio >= 0.50 else 3.4
        tracking_em = -0.025
    elif layout == "editorial-serif-spine" or polarity == "high-key-paper":
        display_family = "high-contrast-editorial-serif"
        scale_polarity = 3.4 if whitespace_ratio >= 0.55 else 3.1
        tracking_em = -0.015
    elif layout == "frameless-crystal-centerpiece":
        display_family = "clean-geometric-sans"
        scale_polarity = 3.6
        tracking_em = -0.018
    else:
        display_family = "architectural-mincho-grotesque"
        scale_polarity = 3.5 if edge_ratio >= 0.10 else 3.2
        tracking_em = -0.020

    max_hero_cjk = 24 if whitespace_ratio >= 0.65 else (32 if whitespace_ratio >= 0.45 else 36)
    return {
        "recommended_scale_polarity": scale_polarity,
        "display_style": display_family,
        "display_tracking_em": tracking_em,
        "body_min_px": 16,
        "tabular_nums": True,
        "max_hero_cjk": max_hero_cjk,
    }


def _recommend_motion(
    polarity: str,
    layout: str,
    sharpness_ratio: float,
    oblique_edge_ratio: float,
) -> dict[str, Any]:
    if polarity == "bold-chromatic" or layout == "oblique-right-artwork" or oblique_edge_ratio >= 0.48:
        return {
            "motion_profile": "kinetic-flock",
            "damping_tier": "snappy-hardcut",
            "ui_transition_ms": 160,
            "stage_transition_ms": 520,
            "spring_stiffness": 380,
            "spring_damping": 30,
            "easing": "cubic-bezier(0.16, 1, 0.3, 1)",
            "reduced_motion_fallback": "instant-opacity-crossfade",
        }
    if sharpness_ratio >= 0.65 or layout == "asymmetric-left-artwork":
        return {
            "motion_profile": "precision-vernier",
            "damping_tier": "vernier-damped",
            "ui_transition_ms": 180,
            "stage_transition_ms": 620,
            "spring_stiffness": 280,
            "spring_damping": 28,
            "easing": "cubic-bezier(0.2, 0.8, 0.2, 1)",
            "reduced_motion_fallback": "static-state-switch",
        }
    return {
        "motion_profile": "calm-orbital",
        "damping_tier": "viscous-optical",
        "ui_transition_ms": 210,
        "stage_transition_ms": 780,
        "spring_stiffness": 180,
        "spring_damping": 24,
        "easing": "cubic-bezier(0.22, 1, 0.36, 1)",
        "reduced_motion_fallback": "opacity-fade-only",
    }


def _load_vlm_notes(raw_arg: str) -> dict[str, Any] | None:
    if not raw_arg or not raw_arg.strip():
        return None
    cand = Path(raw_arg.strip())
    if cand.is_file():
        data = json.loads(cand.read_text(encoding="utf-8-sig"))
    else:
        data = json.loads(raw_arg)
    if not isinstance(data, dict):
        raise ValueError(f"--vlm-notes must decode to a JSON object, got {type(data).__name__}")
    return data


def distill_taste_atom(
    inputs: list[Path],
    label: str = "",
    vlm_notes: dict[str, Any] | None = None,
    ffmpeg_exe: Path | None = None,
) -> dict[str, Any]:
    """Compute a deterministic TASTE_ATOM.v1 JSON object from 1+ images or videos."""
    if not inputs:
        raise ValueError("At least one input image or video path is required.")

    source_records: list[dict[str, Any]] = []
    frame_metrics: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="distill_taste_kf_") as tmp:
        tmp_dir = Path(tmp)
        for inp in inputs:
            p = inp.resolve()
            if not p.is_file():
                raise FileNotFoundError(f"Input media not found: {p}")
            ext = p.suffix.lower()
            digest = sha256_file(p)
            if ext in IMAGE_EXTS:
                arr = load_rgb_frame(p)
                m = analyze_single_frame(arr)
                frame_metrics.append(m)
                source_records.append(
                    {
                        "path": str(p),
                        "kind": "image",
                        "sha256": digest,
                        "frames_sampled": 1,
                    }
                )
            elif ext in VIDEO_EXTS:
                ff = ffmpeg_exe or resolve_ffmpeg()
                kfs = extract_video_keyframes(p, tmp_dir, ff, max_frames=3)
                for kf in kfs:
                    frame_metrics.append(analyze_single_frame(load_rgb_frame(kf)))
                source_records.append(
                    {
                        "path": str(p),
                        "kind": "video",
                        "sha256": digest,
                        "frames_sampled": len(kfs),
                    }
                )
            else:
                raise ValueError(f"Unsupported media extension {ext!r} for {p}")

    if not frame_metrics:
        raise RuntimeError("No readable image or video frames were extracted.")

    # Aggregate deterministic metrics across all sampled frames
    mean_bg_L = round(float(np.mean([m["bg_oklch"][0] for m in frame_metrics])), 4)
    mean_bg_C = round(float(np.mean([m["bg_oklch"][1] for m in frame_metrics])), 4)
    mean_bg_H = _circular_mean_deg(
        [m["bg_oklch"][2] for m in frame_metrics],
        [max(m["bg_oklch"][1], 0.001) for m in frame_metrics],
    )
    agg_bg_oklch = [mean_bg_L, mean_bg_C, mean_bg_H]

    # Pick accent from the highest-chroma frame weighted by chroma
    best_acc_frame = max(frame_metrics, key=lambda m: m["accent_oklch"][1])
    agg_acc_oklch = list(best_acc_frame["accent_oklch"])

    mean_hi_chroma = float(np.mean([m["high_chroma_area_ratio"] for m in frame_metrics]))
    mean_whitespace = round(float(np.mean([m["whitespace_ratio"] for m in frame_metrics])), 4)
    mean_cx = round(float(np.mean([m["centroid_x"] for m in frame_metrics])), 4)
    mean_cy = round(float(np.mean([m["centroid_y"] for m in frame_metrics])), 4)
    ecc_x = round(mean_cx - 0.5, 4)
    ecc_y = round(mean_cy - 0.5, 4)
    radial_ecc = round(math.hypot(ecc_x, ecc_y), 4)
    mean_oblique = round(float(np.mean([m["oblique_edge_ratio"] for m in frame_metrics])), 4)
    mean_hf_edge = round(float(np.mean([m["high_freq_edge_ratio"] for m in frame_metrics])), 4)
    mean_smooth_grad = round(float(np.mean([m["smooth_gradient_ratio"] for m in frame_metrics])), 4)
    mean_flat = round(float(np.mean([m["flat_field_ratio"] for m in frame_metrics])), 4)
    mean_grain = round(float(np.mean([m["micro_grain_score"] for m in frame_metrics])), 5)

    polarity = _classify_polarity(agg_bg_oklch, mean_hi_chroma)
    palette_dim = _build_oklch_ladder(agg_bg_oklch, agg_acc_oklch, polarity)
    recommended_layout = _recommend_layout(mean_whitespace, ecc_x, ecc_y, mean_oblique)
    spatial_dim = {
        "whitespace_ratio": mean_whitespace,
        "centroid_xy": [mean_cx, mean_cy],
        "eccentricity_xy": [ecc_x, ecc_y],
        "radial_eccentricity": radial_ecc,
        "oblique_edge_ratio": mean_oblique,
        "recommended_layout": recommended_layout,
    }
    material_dim = _classify_materiality(
        high_freq_edge_ratio=mean_hf_edge,
        smooth_gradient_ratio=mean_smooth_grad,
        flat_field_ratio=mean_flat,
        micro_grain_score=mean_grain,
        polarity=polarity,
    )
    typography_dim = _recommend_typography(
        polarity=polarity,
        whitespace_ratio=mean_whitespace,
        edge_ratio=mean_hf_edge,
        layout=recommended_layout,
    )
    motion_dim = _recommend_motion(
        polarity=polarity,
        layout=recommended_layout,
        sharpness_ratio=material_dim["edge_to_gradient_ratio"],
        oblique_edge_ratio=mean_oblique,
    )

    # Optional VLM qualitative note fusion (explicitly tagged; never erases deterministic metrics)
    vlm_fusion: dict[str, Any] = {
        "attached": False,
        "notes": None,
        "applied_overrides": [],
    }
    if vlm_notes is not None:
        vlm_fusion["attached"] = True
        vlm_fusion["notes"] = vlm_notes
        layout_hint = str(vlm_notes.get("layout_hint") or "").strip()
        if layout_hint in CANONICAL_LAYOUTS and layout_hint != spatial_dim["recommended_layout"]:
            spatial_dim["recommended_layout"] = layout_hint
            vlm_fusion["applied_overrides"].append(f"layout_hint->{layout_hint}")
        motion_hint = str(vlm_notes.get("motion_hint") or "").strip()
        if motion_hint in CANONICAL_MOTIONS and motion_hint != motion_dim["motion_profile"]:
            motion_dim["motion_profile"] = motion_hint
            vlm_fusion["applied_overrides"].append(f"motion_hint->{motion_hint}")
        extra_prims = vlm_notes.get("material_primitives") or vlm_notes.get("material_tags")
        if isinstance(extra_prims, list):
            for tag in extra_prims:
                s = str(tag).strip()
                if s and s not in material_dim["suggested_craft_primitives"]:
                    material_dim["suggested_craft_primitives"].append(s)
            if extra_prims:
                vlm_fusion["applied_overrides"].append("material_primitives_merged")

    atom_label = label.strip() or inputs[0].stem
    return {
        "schema": "TASTE_ATOM.v1",
        "usage_scope_guard": (
            "AUXILIARY_PALETTE_AND_GRAIN_TELEMETRY_ONLY: global whole-image color ratios MUST NOT be used as flat area "
            "quotas; always perform creator layer-order deconstruction (base -> background vs foreground) and proportional "
            "adaptation first."
        ),
        "ephemeral": True,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "label": atom_label,
        "sources": source_records,
        "frames_analyzed": len(frame_metrics),
        "dimensions": {
            "palette_ladder": palette_dim,
            "spatial_composition": spatial_dim,
            "material_optics": material_dim,
            "typography_tension": typography_dim,
            "motion_damping": motion_dim,
        },
        # Convenience top-level summary consumed by select_recipe.py --taste-atom
        "render_slot_overrides": {
            "palette_polarity": palette_dim["canonical_palette_polarity"],
            "taste_polarity_class": palette_dim["polarity"],
            "layout_variant": spatial_dim["recommended_layout"],
            "motion_profile": motion_dim["motion_profile"],
            "material_primitives": list(material_dim["suggested_craft_primitives"]),
            "oklch_tokens": {
                "bg_oklch": palette_dim["bg_oklch"],
                "surface_oklch": palette_dim["surface_oklch"],
                "ink_oklch": palette_dim["ink_oklch"],
                "accent_oklch": palette_dim["accent_oklch"],
                "bg_hex": palette_dim["bg_hex"],
                "surface_hex": palette_dim["surface_hex"],
                "ink_hex": palette_dim["ink_hex"],
                "accent_hex": palette_dim["accent_hex"],
            },
            "typography_tension": typography_dim,
            "motion_damping": motion_dim,
        },
        "vlm_notes": vlm_fusion,
    }


# ---------------------------------------------------------------------------
# Owner Persona Pack Delta Merger (--apply-delta + --promote-to-pack)
# ---------------------------------------------------------------------------


def resolve_persona_pack_path(pack_name: str, explicit_pack_path: str = "") -> Path:
    if explicit_pack_path.strip():
        return Path(explicit_pack_path.strip()).resolve()
    norm = pack_name.strip().lower()
    folder = "owner_taste_pack" if norm in ("owner", "default", "owner_taste_pack") else pack_name.strip()
    return (SKILL_ROOT / "profiles" / folder / "AESTHETIC_PERSONA_PACK.json").resolve()


def _extract_delta_entries(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, dict):
        for key in ("entries", "items", "deltas", "records"):
            val = raw.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
        if "verdict" in raw:
            return [raw]
    raise ValueError("Delta JSON must be an array of entry objects or an object containing 'entries'/'items'/'deltas'.")


def _slug_id(prefix: str, text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").upper()
    if not cleaned:
        cleaned = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8].upper()
    return f"{prefix}_{cleaned[:40]}"


def apply_taste_delta_to_pack(
    delta_path: Path,
    pack_path: Path,
) -> dict[str, Any]:
    """Merge owner_taste_delta.json into AESTHETIC_PERSONA_PACK.json under strict verdict gating.

    - verdict == "promote_5star" -> confirmed_5star_modules[]
    - verdict == "veto"          -> owner_veto_patterns[]
    - all other verdicts         -> strictly ignored
    """
    if not delta_path.is_file():
        raise FileNotFoundError(f"Delta JSON not found: {delta_path}")
    if not pack_path.is_file():
        raise FileNotFoundError(f"Persona pack JSON not found: {pack_path}")

    delta_raw = json.loads(delta_path.read_text(encoding="utf-8-sig"))
    entries = _extract_delta_entries(delta_raw)
    pack_data = json.loads(pack_path.read_text(encoding="utf-8-sig"))

    # Ensure canonical arrays exist without erasing legacy keys
    confirmed = pack_data.get("confirmed_5star_modules")
    if not isinstance(confirmed, list):
        confirmed = list(pack_data.get("style_modules") or [])
        pack_data["confirmed_5star_modules"] = confirmed

    veto_patterns = pack_data.get("owner_veto_patterns")
    if not isinstance(veto_patterns, list):
        veto_patterns = []
        pack_data["owner_veto_patterns"] = veto_patterns

    now_utc = datetime.now(timezone.utc).isoformat()
    promoted_ids: list[str] = []
    vetoed_ids: list[str] = []
    ignored_entries: list[dict[str, str]] = []

    for idx, entry in enumerate(entries):
        verdict = str(entry.get("verdict") or "").strip().lower()
        if verdict == "promote_5star":
            mod_name = str(entry.get("name") or entry.get("label") or f"Promoted Module {idx + 1}").strip()
            mod_id = str(entry.get("module_id") or entry.get("id") or _slug_id("MOD_OWNER", mod_name)).strip()
            # Optionally lift tokens from embedded taste_atom if provided
            tokens = dict(entry.get("tokens") or {})
            if not tokens and isinstance(entry.get("taste_atom"), dict):
                ov = entry["taste_atom"].get("render_slot_overrides") or {}
                if isinstance(ov.get("oklch_tokens"), dict):
                    tokens = dict(ov["oklch_tokens"])
            new_mod = {
                "module_id": mod_id,
                "name": mod_name,
                "confirmation_status": "owner_confirmed_5star",
                "confirmed_by": "owner",
                "confirmed_at_utc": str(entry.get("confirmed_at_utc") or now_utc),
                "applicable_modes": list(entry.get("applicable_modes") or ["web-stage"]),
                "keywords": list(entry.get("keywords") or []),
                "verified_5star_anchors": list(entry.get("verified_5star_anchors") or entry.get("anchors") or []),
                "tokens": tokens,
                "spatial_grammar": str(entry.get("spatial_grammar") or entry.get("rationale") or "").strip(),
            }
            existing_idx = next(
                (i for i, m in enumerate(confirmed) if isinstance(m, dict) and m.get("module_id") == mod_id),
                None,
            )
            if existing_idx is not None:
                confirmed[existing_idx] = new_mod
            else:
                confirmed.append(new_mod)
            promoted_ids.append(mod_id)

        elif verdict == "veto":
            pat_name = str(entry.get("name") or entry.get("label") or entry.get("pattern") or f"Veto Pattern {idx + 1}").strip()
            pat_id = str(entry.get("pattern_id") or entry.get("id") or _slug_id("VETO_OWNER", pat_name)).strip()
            new_veto = {
                "pattern_id": pat_id,
                "name": pat_name,
                "severity": "owner_veto",
                "applicable_modes": list(entry.get("applicable_modes") or ["web-stage", "app-ui", "deck", "wechat"]),
                "description": str(entry.get("description") or entry.get("reason") or entry.get("rationale") or pat_name).strip(),
                "trigger_signals": list(entry.get("trigger_signals") or entry.get("keywords") or []),
                "recorded_at_utc": str(entry.get("recorded_at_utc") or now_utc),
            }
            existing_idx = next(
                (i for i, v in enumerate(veto_patterns) if isinstance(v, dict) and v.get("pattern_id") == pat_id),
                None,
            )
            if existing_idx is not None:
                veto_patterns[existing_idx] = new_veto
            else:
                veto_patterns.append(new_veto)
            vetoed_ids.append(pat_id)

        else:
            ignored_entries.append(
                {
                    "id": str(entry.get("module_id") or entry.get("pattern_id") or entry.get("id") or f"entry_{idx}"),
                    "verdict": verdict or "<empty>",
                }
            )

    # Keep style_modules synchronized if the legacy mirror key is present
    if "style_modules" in pack_data:
        pack_data["style_modules"] = list(confirmed)
    pack_data["last_delta_applied_utc"] = now_utc

    pack_path.write_text(json.dumps(pack_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "schema": "TASTE_DELTA_MERGE_RESULT.v1",
        "pack_path": str(pack_path),
        "delta_path": str(delta_path),
        "promoted_5star_count": len(promoted_ids),
        "promoted_5star_ids": promoted_ids,
        "veto_added_count": len(vetoed_ids),
        "veto_added_ids": vetoed_ids,
        "ignored_count": len(ignored_entries),
        "ignored_entries": ignored_entries,
        "total_confirmed_5star_modules": len(confirmed),
        "total_owner_veto_patterns": len(veto_patterns),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Zero-shot 5-dimensional aesthetic distiller (TASTE_ATOM.v1) & owner persona pack delta merger."
    )
    parser.add_argument(
        "--inputs",
        nargs="+",
        default=[],
        help="One or more image (.png/.jpg/.webp) or video (.mp4/.webm/.mov) files to distill.",
    )
    parser.add_argument("--label", default="", help="Optional human label for the ephemeral taste atom.")
    parser.add_argument(
        "--vlm-notes",
        default="",
        help="Optional JSON file path or raw JSON object string of VLM qualitative observations to merge.",
    )
    parser.add_argument("--ffmpeg", default="", help="Optional explicit path to ffmpeg executable.")
    parser.add_argument("--out", default="", help="Optional output path for TASTE_ATOM.v1 or delta merge JSON.")
    parser.add_argument(
        "--apply-delta",
        default="",
        help="Path to owner_taste_delta.json to selectively merge (verdict=='promote_5star' or 'veto').",
    )
    parser.add_argument(
        "--promote-to-pack",
        default="",
        help="Target persona pack name when using --apply-delta (e.g., 'owner').",
    )
    parser.add_argument(
        "--pack-path",
        default="",
        help="Optional explicit path override for AESTHETIC_PERSONA_PACK.json (useful for isolated tests).",
    )
    args = parser.parse_args(argv)

    if args.apply_delta:
        if not args.promote_to_pack and not args.pack_path:
            parser.error("--apply-delta requires --promote-to-pack <pack_name> (e.g., 'owner') or --pack-path <path>.")
        pack_path = resolve_persona_pack_path(args.promote_to_pack or "owner", args.pack_path)
        result = apply_taste_delta_to_pack(Path(args.apply_delta), pack_path)
    elif args.inputs:
        ff = resolve_ffmpeg(args.ffmpeg) if args.ffmpeg else None
        vlm = _load_vlm_notes(args.vlm_notes) if args.vlm_notes else None
        result = distill_taste_atom(
            inputs=[Path(x) for x in args.inputs],
            label=args.label,
            vlm_notes=vlm,
            ffmpeg_exe=ff,
        )
    else:
        parser.error("Provide either --inputs <media...> for 5D distillation or --apply-delta <delta.json> --promote-to-pack owner.")

    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered, encoding="utf-8")
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
