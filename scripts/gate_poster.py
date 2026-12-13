"""Deterministic Static Poster & Layered Mother-Pack Gate (`gate_poster.py`).

Schema: POSTER_CRAFT_GATE.v2 (Pure Pillow + NumPy, zero external dependencies)

Enforces universal, style-agnostic craft & borrowing baselines for `/designer --mode poster`:
  - `POSTER_LOW_RESOLUTION`: final poster long edge must be >= 2400px (configurable)
  - `POSTER_BLANK_OR_SOLID`: per-channel spatial variance guard (catches pure red/blue/white blank renders & RGBA hidden noise)
  - `POSTER_RAW_ASSET_LOW_RES`: raw AI assets must be >= 1024px long edge (kills low-res thumbnail crops)
  - `POSTER_REFERENCE_PIXEL_COPY`: paired dHash + structural correlation guard against reusing reference pixels
  - `POSTER_PACK_MISSING_FILES` / `POSTER_PACK_TOKENS_INVALID`: validates `poster_pack/` & `tokens.json`
    (supports `reference_mode: original|reference_based`, `text_mode: complementary|wordless|typographic_subject|factual_caption`,
    and pure-vector `route_s` via `geometry_overlay.svg`)
  - `POSTER_UNMOTIVATED_CARRYOVER_ELEMENT` / `POSTER_LITERAL_TITLE_ECHO`: universal anti-cargo-cult & anti-tautology checks
  - `POSTER_STAGE_LEAK_BG_TOUCHED_FG`: single-layer `CP-P2B` foreground freeze guard (while `CP-P2F` cross-boundary reach is logged as pure telemetry without global `%` caps)
  - `composition_readout`: style-agnostic composition telemetry (`edge_bleed_sides`, `centroid_offset_norm`, `polarity_jump_rate`) reported side-by-side with `--reference`
  - `intent_contract`, `spatial_energy_contract`, `if_removed_cost` ablation, and `visual_verdict` (`TIMID` / `OVERLOADED` rejection)
  - `POSTER_PAINTERLY_FLAT_VECTOR_SLOP`: flags dead-flat zero-grain vector fills when painterly/paper medium is declared
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

SCHEMA_VERSION = "POSTER_CRAFT_GATE.v2"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
SVG_PRIMITIVE_RE = re.compile(r"<(path|rect|circle|ellipse|line|polygon|polyline|text|g)\b", re.IGNORECASE)

PAINTERLY_ASCII_WORDS = ("gouache", "watercolor", "ink", "mineral", "risograph", "xuan", "cotton", "paper")
PAINTERLY_CJK_WORDS = ("厚涂", "水粉", "水墨", "岩彩", "宣纸", "孔版", "粗棉纸", "版画")

FULL_BLEED_EXACT_ROUTES = frozenset({"route_b_clean", "b-clean", "route_r", "r", "full_bleed", "融景", "同框"})
VECTOR_ONLY_ROUTES = frozenset({"route_s", "s", "swiss_vector", "pure_vector"})
BANNED_ELEMENT_SOURCES = frozenset({"reference_carryover", "style_habit", "unmotivated", "copy_from_ref"})
ALLOWED_ELEMENT_SOURCES = frozenset({
    "host_derived",
    "narrative_required",
    "medium_required",
    "grid_structural",
    "translated_structural_method",
    "proactive_same_language_extension",
    "taste_pack_fusion",
})
VALID_TARGET_LAYERS = frozenset({"background", "foreground", "typography", "base"})
VALID_TEXT_MODES = frozenset({"complementary", "wordless", "typographic_subject", "factual_caption"})
VALID_CONTAINMENT_POLICIES = frozenset({"bleed", "contained"})
VALID_VISUAL_VERDICTS = frozenset({"STRONG", "ADEQUATE", "TIMID", "OVERLOADED"})
REJECTED_VISUAL_VERDICTS = frozenset({"TIMID", "OVERLOADED"})


def _compute_dhash(img: Image.Image, hash_size: int = 8) -> np.ndarray:
    gray = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.int16)
    return (arr[:, 1:] > arr[:, :-1]).reshape(-1)


def _compute_struct_corr(img_a: Image.Image, img_b: Image.Image, size: int = 24) -> float:
    a = np.asarray(img_a.convert("L").resize((size, size), Image.Resampling.LANCZOS), dtype=np.float64).reshape(-1)
    b = np.asarray(img_b.convert("L").resize((size, size), Image.Resampling.LANCZOS), dtype=np.float64).reshape(-1)
    a_std = float(np.std(a))
    b_std = float(np.std(b))
    if a_std < 1e-6 or b_std < 1e-6:
        return 0.0
    corr = float(np.corrcoef(a, b)[0, 1])
    return 0.0 if np.isnan(corr) else corr


def _composite_visible_rgb(im_raw: Image.Image) -> Image.Image:
    """Composite any transparent image onto neutral white before pixel statistics so hidden Alpha=0 RGB noise is ignored."""
    if im_raw.mode in ("RGBA", "LA") or (im_raw.mode == "P" and "transparency" in im_raw.info):
        rgba = im_raw.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(bg, rgba).convert("RGB")
    return im_raw.convert("RGB")


def _measure_flat_patch_ratio(rgb_arr: np.ndarray) -> tuple[float, float]:
    h, w = rgb_arr.shape[:2]
    scale = max(h, w) / 768.0
    if scale > 1.0:
        img = Image.fromarray(rgb_arr).resize((max(16, int(w / scale)), max(16, int(h / scale))), Image.Resampling.BILINEAR)
        gray = np.asarray(img.convert("L"), dtype=np.float32)
    else:
        gray = np.asarray(Image.fromarray(rgb_arr).convert("L"), dtype=np.float32)

    dx = np.abs(gray[:, 1:] - gray[:, :-1])
    dy = np.abs(gray[1:, :] - gray[:-1, :])
    grad = 0.5 * (dx[:-1, :] + dy[:, :-1])
    dead_flat_ratio = float(np.mean(grad < 0.6))
    mean_grad = float(np.mean(grad))
    return round(dead_flat_ratio, 4), round(mean_grad, 4)


def _measure_composition_readout(rgb_arr: np.ndarray) -> dict[str, Any]:
    """Pure style-agnostic composition telemetry (ZERO hardcoded global thresholds).

    Reports:
      - `edge_bleed_sides`: canvas edges carrying active structural contrast/activity reaching the border
      - `centroid_offset_norm`: normalized `[dx, dy]` offset of visual energy centroid from canvas center `[-1, 1]`
      - `polarity_jump_rate`: fraction of local scan transitions with strong light/dark polarity jumps (`|dL| > 75`)
    """
    h, w = rgb_arr.shape[:2]
    scale = max(h, w) / 384.0
    if scale > 1.0:
        im = Image.fromarray(rgb_arr).resize((max(24, int(w / scale)), max(24, int(h / scale))), Image.Resampling.BILINEAR)
        arr = np.asarray(im, dtype=np.float32)
    else:
        arr = rgb_arr.astype(np.float32)

    sh, sw = arr.shape[:2]
    gray = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]

    # Estimate ambient border/canvas color via outer-ring median
    ring = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]], axis=0)
    ambient = np.median(ring, axis=0)
    color_dev = np.sqrt(np.mean((arr - ambient[None, None, :]) ** 2, axis=-1))

    # Edge bleed detection: strong structural variation or high-contrast mass touching the 3% outer rim
    band_y = max(3, int(round(sh * 0.03)))
    band_x = max(3, int(round(sw * 0.03)))
    strips = {
        "top": (gray[:band_y, :], color_dev[:band_y, :]),
        "bottom": (gray[-band_y:, :], color_dev[-band_y:, :]),
        "left": (gray[:, :band_x], color_dev[:, :band_x]),
        "right": (gray[:, -band_x:], color_dev[:, -band_x:]),
    }
    edge_bleed_sides: list[str] = []
    for side, (g_strip, dev_strip) in strips.items():
        s_std = float(np.std(g_strip))
        active_share = float(np.mean(dev_strip > 28.0))
        if s_std >= 18.0 or active_share >= 0.12:
            edge_bleed_sides.append(side)

    # Visual energy centroid offset (gradient + ambient deviation)
    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    energy = 0.5 * (gx + gy) + 0.35 * color_dev
    total_e = float(np.sum(energy))
    if total_e > 1e-6:
        yy_grid, xx_grid = np.mgrid[0:sh, 0:sw]
        cx = float(np.sum(energy * xx_grid) / total_e) / max(sw - 1, 1)
        cy = float(np.sum(energy * yy_grid) / total_e) / max(sh - 1, 1)
        dx_norm = (cx - 0.5) * 2.0
        dy_norm = (cy - 0.5) * 2.0
    else:
        dx_norm, dy_norm = 0.0, 0.0
    offset_mag = float(np.hypot(dx_norm, dy_norm))

    # Strong polarity jump rate (stepped stride=3 transitions with |delta_luma| > 75)
    step = 3
    if sh > step and sw > step:
        jump_h = np.abs(gray[:, step:] - gray[:, :-step]) > 75.0
        jump_v = np.abs(gray[step:, :] - gray[:-step, :]) > 75.0
        polarity_jump_rate = 0.5 * (float(np.mean(jump_h)) + float(np.mean(jump_v)))
    else:
        polarity_jump_rate = 0.0

    return {
        "edge_bleed_sides": edge_bleed_sides,
        "edge_bleed_count": len(edge_bleed_sides),
        "centroid_offset_norm": [round(dx_norm, 4), round(dy_norm, 4)],
        "centroid_offset_mag": round(offset_mag, 4),
        "polarity_jump_rate": round(polarity_jump_rate, 4),
    }


def _is_painterly_medium(medium_value: Any) -> bool:
    if not medium_value:
        return False
    text = str(medium_value).lower()
    if any(k in text for k in PAINTERLY_CJK_WORDS):
        return True
    return any(re.search(rf"\b{re.escape(w)}\b", text) is not None for w in PAINTERLY_ASCII_WORDS)


def _normalize_route_token(route_value: Any) -> str:
    if not route_value:
        return ""
    return str(route_value).strip().lower().replace(" ", "_")


def _is_full_bleed_route(route_value: Any) -> bool:
    tok = _normalize_route_token(route_value)
    if not tok or "not_full_bleed" in tok:
        return False
    if tok in FULL_BLEED_EXACT_ROUTES:
        return True
    return any(tok.startswith(prefix) for prefix in ("route_b_clean", "route_r", "b-clean"))


def _is_vector_only_route(route_value: Any) -> bool:
    tok = _normalize_route_token(route_value)
    return tok in VECTOR_ONLY_ROUTES or tok.startswith("route_s")


def _decode_mask_gray(m_im: Image.Image, target_size: tuple[int, int]) -> np.ndarray:
    """Decode foreground mask safely: only use Alpha channel if Alpha is genuinely non-uniform; else read luminance."""
    resized = m_im.resize(target_size, Image.Resampling.NEAREST)
    if resized.mode in ("RGBA", "LA"):
        a_arr = np.asarray(resized.getchannel("A"), dtype=np.float32)
        zero_share = float(np.mean(a_arr < 16.0))
        if 0.005 < zero_share < 0.995:
            return a_arr
    return np.asarray(resized.convert("L"), dtype=np.float32)


def _noun_matches_title(noun: str, title: str) -> bool:
    n = noun.strip()
    if not n:
        return False
    # ASCII / Latin word: enforce word boundaries and len >= 2 so "car" never false-positives on "scarcity"
    if all(ord(c) < 128 for c in n):
        if len(n) < 2:
            return False
        return re.search(rf"\b{re.escape(n)}\b", title, re.IGNORECASE) is not None
    # CJK / mixed concrete noun: require >= 2 chars so single generic char ("海", "人", "山") doesn't hit idioms ("上海", "人间")
    if len(n) < 2:
        return False
    return n.lower() in title.lower()


def run_poster_gate(
    poster_path: Path,
    poster_pack_dir: Path | None = None,
    raw_assets_dir: Path | None = None,
    reference_path: Path | None = None,
    min_long_edge: int = 2400,
    min_raw_long_edge: int = 1024,
    allow_high_sim: bool = False,
    base_stage_path: Path | None = None,
    bg_only_stage_path: Path | None = None,
    fg_added_stage_path: Path | None = None,
    fg_mask_path: Path | None = None,
    blind_review_json_path: Path | None = None,
) -> dict[str, Any]:
    violations: list[dict[str, Any]] = []
    advisories: list[dict[str, Any]] = []
    telemetry: dict[str, Any] = {
        "poster_path": str(poster_path),
        "min_long_edge": min_long_edge,
        "min_raw_long_edge": min_raw_long_edge,
    }

    if not poster_path.is_file():
        violations.append(
            {
                "code": "POSTER_MISSING_OR_UNREADABLE",
                "message": f"Poster file not found: {poster_path}",
            }
        )
        return {
            "schema": SCHEMA_VERSION,
            "pass": False,
            "violation_count": len(violations),
            "violations": violations,
            "advisories": advisories,
            "telemetry": telemetry,
        }

    try:
        with Image.open(poster_path) as im_raw:
            im_raw.load()
            w, h = im_raw.size
            poster_rgb = _composite_visible_rgb(im_raw)
            rgb_arr = np.asarray(poster_rgb, dtype=np.uint8)
    except Exception as exc:
        violations.append(
            {
                "code": "POSTER_MISSING_OR_UNREADABLE",
                "message": f"Failed to decode poster image {poster_path}: {exc}",
            }
        )
        return {
            "schema": SCHEMA_VERSION,
            "pass": False,
            "violation_count": len(violations),
            "violations": violations,
            "advisories": advisories,
            "telemetry": telemetry,
        }

    poster_sha256 = hashlib.sha256(poster_path.read_bytes()).hexdigest()
    long_edge = max(w, h)
    # Per-channel spatial standard deviation (catches solid pure-red/pure-blue canvases that cross-channel std missed)
    per_ch_std = [float(np.std(rgb_arr[..., c])) for c in range(3)]
    max_spatial_std = max(per_ch_std)
    dead_flat_ratio, mean_grad = _measure_flat_patch_ratio(rgb_arr)
    telemetry["poster"] = {
        "width": w,
        "height": h,
        "long_edge": long_edge,
        "sha256": poster_sha256,
        "std_rgb": round(max_spatial_std, 3),
        "dead_flat_ratio": dead_flat_ratio,
        "mean_local_grad": mean_grad,
    }
    telemetry["composition_readout"] = _measure_composition_readout(rgb_arr)

    if long_edge < min_long_edge:
        violations.append(
            {
                "code": "POSTER_LOW_RESOLUTION",
                "message": f"Poster long edge {long_edge}px ({w}x{h}) is below hard floor {min_long_edge}px.",
            }
        )

    if max_spatial_std < 2.5:
        violations.append(
            {
                "code": "POSTER_BLANK_OR_SOLID",
                "message": f"Poster max per-channel spatial std is {max_spatial_std:.2f} (<2.5); image appears blank or solid color.",
            }
        )

    # Raw AI asset resolution & full decode check
    if raw_assets_dir is not None:
        raw_stats: list[dict[str, Any]] = []
        if not raw_assets_dir.is_dir():
            violations.append(
                {
                    "code": "POSTER_RAW_ASSETS_DIR_MISSING",
                    "message": f"Specified --raw-assets-dir does not exist: {raw_assets_dir}",
                }
            )
        else:
            raw_files = sorted(
                p for p in raw_assets_dir.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
            )
            if not raw_files:
                advisories.append(
                    {
                        "code": "POSTER_RAW_ASSETS_EMPTY",
                        "message": f"No raster images found inside {raw_assets_dir}.",
                    }
                )
            for rf in raw_files:
                try:
                    with Image.open(rf) as rim:
                        rim.load()
                        rw, rh = rim.size
                except Exception as exc:
                    violations.append(
                        {
                            "code": "POSTER_RAW_ASSET_UNREADABLE",
                            "message": f"Raw asset unreadable ({rf.name}): {exc}",
                        }
                    )
                    continue
                rlong = max(rw, rh)
                raw_stats.append({"file": rf.name, "width": rw, "height": rh, "long_edge": rlong})
                if rlong < min_raw_long_edge:
                    violations.append(
                        {
                            "code": "POSTER_RAW_ASSET_LOW_RES",
                            "message": (
                                f"Raw asset {rf.name} is {rw}x{rh} (long edge {rlong}px < {min_raw_long_edge}px); "
                                f"cropping or upscaling low-res reference thumbnails is forbidden."
                            ),
                        }
                    )
        telemetry["raw_assets"] = raw_stats

    # Reference pixel-reuse / near-identical copy guard (paired per-orientation comparison + safe decode)
    if reference_path is not None:
        if not reference_path.is_file():
            violations.append(
                {
                    "code": "POSTER_REFERENCE_MISSING",
                    "message": f"Reference image not found: {reference_path}",
                }
            )
        else:
            try:
                with Image.open(reference_path) as ref_im:
                    ref_im.load()
                    ref_rgb = _composite_visible_rgb(ref_im)
                    ref_flip = ref_rgb.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                    p_hash = _compute_dhash(poster_rgb)
                    r_hash = _compute_dhash(ref_rgb)
                    rf_hash = _compute_dhash(ref_flip)
                    dist_direct = int(np.sum(p_hash != r_hash))
                    dist_flip = int(np.sum(p_hash != rf_hash))
                    corr_direct = _compute_struct_corr(poster_rgb, ref_rgb)
                    corr_flip = _compute_struct_corr(poster_rgb, ref_flip)
            except Exception as exc:
                violations.append(
                    {
                        "code": "POSTER_REFERENCE_UNREADABLE",
                        "message": f"Failed to decode reference image {reference_path}: {exc}",
                    }
                )
            else:
                min_dist = min(dist_direct, dist_flip)
                max_corr = max(corr_direct, corr_flip)
                telemetry["reference_similarity"] = {
                    "reference_path": str(reference_path),
                    "dhash_dist": dist_direct,
                    "dhash_dist_flipped": dist_flip,
                    "min_dhash_dist": min_dist,
                    "max_struct_corr": round(max_corr, 4),
                }
                telemetry["reference_composition_readout"] = _measure_composition_readout(np.asarray(ref_rgb, dtype=np.uint8))
                # Paired orientation check prevents mixing direct dHash with flipped correlation
                near_direct = (dist_direct <= 6) or (dist_direct <= 10 and corr_direct >= 0.88)
                near_flip = (dist_flip <= 6) or (dist_flip <= 10 and corr_flip >= 0.88)
                if near_direct or near_flip:
                    finding = {
                        "code": "POSTER_REFERENCE_PIXEL_COPY",
                        "message": (
                            f"Final poster is structurally near-identical to reference (dHash dist={min_dist}/64, "
                            f"corr={max_corr:.3f}); direct pixel reuse or literal composition cloning is banned."
                        ),
                    }
                    if allow_high_sim:
                        advisories.append(finding)
                    else:
                        violations.append(finding)

    # Layered mother-pack (`poster_pack/`) contract & Alpha/SVG integrity verification
    declared_medium: Any = None
    declared_route: Any = None
    tokens_declared_verdict: str | None = None
    if poster_pack_dir is not None:
        pack_info: dict[str, Any] = {"dir": str(poster_pack_dir), "layers": []}
        if not poster_pack_dir.is_dir():
            violations.append(
                {
                    "code": "POSTER_PACK_MISSING_FILES",
                    "message": f"poster_pack directory does not exist: {poster_pack_dir}",
                }
            )
        else:
            bg_file = poster_pack_dir / "bg_surface.png"
            tokens_file = poster_pack_dir / "tokens.json"
            svg_overlay = poster_pack_dir / "geometry_overlay.svg"
            hero_layers = sorted(poster_pack_dir.glob("hero_layer_*.png"))

            tokens: dict[str, Any] | None = None
            if tokens_file.is_file():
                try:
                    parsed = json.loads(tokens_file.read_text(encoding="utf-8"))
                    if not isinstance(parsed, dict):
                        raise ValueError("tokens.json root must be a JSON object")
                    tokens = parsed
                except Exception as exc:
                    violations.append(
                        {
                            "code": "POSTER_PACK_TOKENS_INVALID",
                            "message": f"tokens.json parse error: {exc}",
                        }
                    )

            if isinstance(tokens, dict) and isinstance(tokens.get("craft_split"), dict):
                declared_route = tokens["craft_split"].get("route")
            is_vector_route = _is_vector_only_route(declared_route)

            has_valid_svg = False
            if svg_overlay.is_file():
                try:
                    svg_txt = svg_overlay.read_text(encoding="utf-8", errors="replace")
                    has_valid_svg = ("<svg" in svg_txt.lower()) and (SVG_PRIMITIVE_RE.search(svg_txt) is not None)
                except Exception:
                    has_valid_svg = False

            missing: list[str] = []
            if not bg_file.is_file():
                missing.append("bg_surface.png")
            else:
                try:
                    with Image.open(bg_file) as bg_im:
                        bg_im.load()
                except Exception as exc:
                    violations.append(
                        {
                            "code": "POSTER_PACK_LAYER_UNREADABLE",
                            "message": f"Failed to decode bg_surface.png: {exc}",
                        }
                    )
            if not tokens_file.is_file():
                missing.append("tokens.json")
            if not hero_layers and not (is_vector_route and has_valid_svg):
                missing.append("hero_layer_*.png (or valid geometry_overlay.svg for route_s)")
            if missing:
                violations.append(
                    {
                        "code": "POSTER_PACK_MISSING_FILES",
                        "message": f"poster_pack missing required file(s): {', '.join(missing)}",
                    }
                )

            if isinstance(tokens, dict):
                declared_medium = tokens.get("medium")
                roi_measured = tokens.get("reference_roi_measured")
                palette = tokens.get("palette_hex")
                color_ratios = tokens.get("color_ratios")
                visual_magic = tokens.get("visual_magic")
                craft_split = tokens.get("craft_split")
                token_errors: list[str] = []

                ref_mode = str(tokens.get("reference_mode") or "").strip().lower()
                if not ref_mode:
                    ref_mode = (
                        "original"
                        if (str(roi_measured).lower() == "not_applicable" and reference_path is None)
                        else "reference_based"
                    )
                if ref_mode not in ("original", "reference_based"):
                    token_errors.append("reference_mode must be 'original' or 'reference_based'")
                if reference_path is not None and str(roi_measured).lower() == "not_applicable":
                    token_errors.append("reference_roi_measured cannot be 'not_applicable' when --reference is provided")
                elif roi_measured is not True and str(roi_measured).lower() != "not_applicable":
                    token_errors.append("reference_roi_measured must be true or 'not_applicable'")

                if not isinstance(palette, list) or len(palette) < 2 or not all(
                    isinstance(c, str) and HEX_RE.match(c.strip()) for c in palette
                ):
                    token_errors.append("palette_hex must be a list of >=2 #RRGGBB hex codes")
                if isinstance(color_ratios, dict):
                    valid_cr = len(color_ratios) >= 2 and all(isinstance(v, (int, float)) and v >= 0 for v in color_ratios.values())
                elif isinstance(color_ratios, list):
                    valid_cr = len(color_ratios) >= 2
                else:
                    valid_cr = False
                if not valid_cr:
                    token_errors.append("color_ratios must record >=2 numeric color area shares")
                if not isinstance(visual_magic, str) or len(visual_magic.strip()) < 6:
                    token_errors.append("visual_magic must be a concrete description (>=6 chars)")

                if not isinstance(craft_split, dict):
                    token_errors.append("craft_split must be an object specifying route, ai_layers, and code_layers")
                else:
                    declared_route = craft_split.get("route")
                    ai_layers = craft_split.get("ai_layers")
                    code_layers = craft_split.get("code_layers")
                    if not isinstance(declared_route, str) or not declared_route.strip():
                        token_errors.append("craft_split.route must be non-empty")
                    if not isinstance(ai_layers, list) or not isinstance(code_layers, list):
                        token_errors.append("craft_split.ai_layers and craft_split.code_layers must be lists")
                    elif not ai_layers and not code_layers:
                        token_errors.append("craft_split must declare at least one ai_layer or code_layer")

                # Universal Borrowing & Layer-Order Contract (`borrowing_contract`)
                borrowing = tokens.get("borrowing_contract")
                if not isinstance(borrowing, dict):
                    token_errors.append(
                        "borrowing_contract must be an object specifying layer_build_order, borrowed_tone_and_effects, "
                        "dropped_host_bound_shapes, proportion_adaptation, and element_host_links"
                    )
                else:
                    l_order = borrowing.get("layer_build_order")
                    b_effects = borrowing.get("borrowed_tone_and_effects")
                    d_shapes = borrowing.get("dropped_host_bound_shapes")
                    t_methods = borrowing.get("translated_structural_methods")
                    p_extensions = borrowing.get("proactive_same_language_extensions")
                    shapes_audited = bool(borrowing.get("host_bound_shapes_audited", False))
                    p_adapt = borrowing.get("proportion_adaptation")
                    e_links = borrowing.get("element_host_links")

                    if t_methods is not None and (
                        not isinstance(t_methods, list) or not all(isinstance(x, str) and x.strip() for x in t_methods)
                    ):
                        token_errors.append("borrowing_contract.translated_structural_methods must be a list of non-empty strings when provided")
                    elif ref_mode == "reference_based" and isinstance(d_shapes, list) and len(d_shapes) > 0 and not t_methods:
                        advisories.append(
                            {
                                "code": "POSTER_ADVISORY_MISSING_TRANSLATED_METHODS",
                                "message": (
                                    "dropped_host_bound_shapes is non-empty but translated_structural_methods is empty; "
                                    "verify whether underlying reference structural techniques should be translated to new host/base/environment."
                                ),
                            }
                        )

                    if p_extensions is not None and (
                        not isinstance(p_extensions, list) or not all(isinstance(x, str) and x.strip() for x in p_extensions)
                    ):
                        token_errors.append("borrowing_contract.proactive_same_language_extensions must be a list of non-empty strings when provided")

                    min_layers = 1 if (is_vector_route or _is_full_bleed_route(declared_route)) else 2
                    if (
                        not isinstance(l_order, list)
                        or len(l_order) < min_layers
                        or not all(isinstance(x, str) and x.strip() for x in l_order)
                        or len({x.strip() for x in l_order}) < len(l_order)
                    ):
                        token_errors.append(f"borrowing_contract.layer_build_order must list >={min_layers} distinct build steps")

                    if not isinstance(b_effects, list) or not all(isinstance(x, str) and x.strip() for x in b_effects):
                        token_errors.append("borrowing_contract.borrowed_tone_and_effects must be a list of non-empty strings")
                    elif ref_mode == "reference_based" and len(b_effects) < 1:
                        token_errors.append("borrowing_contract.borrowed_tone_and_effects must list >=1 borrowed tone/effect for reference_based works")

                    if not isinstance(d_shapes, list) or not all(isinstance(x, str) and x.strip() for x in d_shapes):
                        token_errors.append("borrowing_contract.dropped_host_bound_shapes must be a list of non-empty strings")
                    elif ref_mode == "reference_based" and reference_path is not None and len(d_shapes) < 1 and not shapes_audited:
                        token_errors.append(
                            "borrowing_contract.dropped_host_bound_shapes must be non-empty when --reference is used "
                            "(or set host_bound_shapes_audited=true for pure atmosphere/texture references)"
                        )

                    if ref_mode == "original":
                        if not isinstance(p_adapt, str) or not p_adapt.strip():
                            token_errors.append("borrowing_contract.proportion_adaptation must be non-empty (may be 'not_applicable' for original works)")
                    else:
                        if not isinstance(p_adapt, str) or len(p_adapt.strip()) < 6:
                            token_errors.append("borrowing_contract.proportion_adaptation must state foreground/background ratio adaptation (>=6 chars)")

                    if not isinstance(e_links, list):
                        token_errors.append("borrowing_contract.element_host_links must be a list of element-to-host linkage records")
                    else:
                        unmotivated_items: list[str] = []
                        for idx, item in enumerate(e_links):
                            if not isinstance(item, dict):
                                token_errors.append(f"element_host_links[{idx}] must be an object")
                                continue
                            el_name = str(item.get("element") or f"item_{idx}").strip()
                            tgt_layer = str(item.get("target_layer") or "").strip().lower()
                            raw_link = item.get("design_language_link")
                            link_desc = raw_link.strip() if isinstance(raw_link, str) else ""
                            raw_src = item.get("source")
                            src_tag = raw_src.strip().lower() if isinstance(raw_src, str) and raw_src.strip() else "host_derived"
                            has_ablation = "if_removed_cost" in item
                            raw_cost = item.get("if_removed_cost")
                            cost_desc = raw_cost.strip() if isinstance(raw_cost, str) else ""
                            bad_ablation = has_ablation and (
                                len(cost_desc) < 2 or cost_desc.lower() in ("none", "n/a", "无", "没有", "毫无损失")
                            )
                            if tgt_layer not in VALID_TARGET_LAYERS:
                                token_errors.append(
                                    f"element_host_links[{idx}] ({el_name}) target_layer must be one of {sorted(VALID_TARGET_LAYERS)}"
                                )
                            if (
                                src_tag in BANNED_ELEMENT_SOURCES
                                or src_tag not in ALLOWED_ELEMENT_SOURCES
                                or len(link_desc) < 2
                                or link_desc.lower() in ("none", "n/a", "无", "毫无关联")
                                or bad_ablation
                            ):
                                reason_suffix = f", if_removed_cost={cost_desc!r}" if bad_ablation else ""
                                unmotivated_items.append(f"{el_name} (source={src_tag!r}, link={link_desc!r}{reason_suffix})")
                        if unmotivated_items:
                            violations.append(
                                {
                                    "code": "POSTER_UNMOTIVATED_CARRYOVER_ELEMENT",
                                    "message": (
                                        "Elements lack valid host design-language linkage or use banned/unknown source: "
                                        + ", ".join(unmotivated_items)
                                    ),
                                }
                            )

                # Universal Anti-Tautology & Causal Typography Contract (`semantic_contract`)
                sem = tokens.get("semantic_contract")
                if not isinstance(sem, dict):
                    token_errors.append(
                        "semantic_contract must be an object specifying visual_shows and (unless text_mode='wordless') "
                        "text_adds + causal_interaction"
                    )
                else:
                    text_mode = str(sem.get("text_mode") or "complementary").strip().lower()
                    if text_mode not in VALID_TEXT_MODES:
                        token_errors.append(f"semantic_contract.text_mode must be one of {sorted(VALID_TEXT_MODES)}")
                    v_shows = str(sem.get("visual_shows") or "").strip()
                    t_adds = str(sem.get("text_adds") or "").strip()
                    c_inter = str(sem.get("causal_interaction") or "").strip()
                    if len(v_shows) < 4:
                        token_errors.append("semantic_contract.visual_shows must be >=4 chars")
                    if text_mode != "wordless":
                        if len(t_adds) < 4:
                            token_errors.append("semantic_contract.text_adds must be >=4 chars (or set text_mode='wordless')")
                        if len(c_inter) < 4:
                            token_errors.append("semantic_contract.causal_interaction must be >=4 chars (or set text_mode='wordless')")

                    title_text = str(sem.get("title_text") or tokens.get("title") or "").strip()
                    drawn_nouns = sem.get("drawn_nouns")
                    if text_mode in ("complementary", "typographic_subject") and title_text and isinstance(drawn_nouns, list):
                        echoed = [
                            str(n).strip()
                            for n in drawn_nouns
                            if isinstance(n, str) and _noun_matches_title(n, title_text)
                        ]
                        if echoed:
                            violations.append(
                                {
                                    "code": "POSTER_LITERAL_TITLE_ECHO",
                                    "message": (
                                        f"Title {title_text!r} literally repeats drawn concrete noun(s) {echoed}; "
                                        "image-title semantic tautology is banned in complementary mode."
                                    ),
                                }
                            )

                # Optional Anti-Oscillation Intent, Spatial Energy, and Visual Verdict Contracts
                intent_c = tokens.get("intent_contract")
                if intent_c is not None:
                    if not isinstance(intent_c, dict):
                        token_errors.append("intent_contract must be an object when provided")
                    else:
                        d_exp = str(intent_c.get("desired_experience") or "").strip()
                        if len(d_exp) < 4:
                            token_errors.append("intent_contract.desired_experience must be >=4 chars")
                        s_cues = intent_c.get("success_cues")
                        if s_cues is not None and (
                            not isinstance(s_cues, list)
                            or not all(isinstance(x, str) and x.strip() for x in s_cues)
                        ):
                            token_errors.append("intent_contract.success_cues must be a list of non-empty strings")

                energy_c = tokens.get("spatial_energy_contract")
                if energy_c is not None:
                    if not isinstance(energy_c, dict):
                        token_errors.append("spatial_energy_contract must be an object when provided")
                    else:
                        d_vec = str(energy_c.get("dominant_vector") or "").strip()
                        d_move = str(energy_c.get("decisive_move") or "").strip()
                        raw_cp = energy_c.get("containment_policy")
                        if isinstance(raw_cp, dict):
                            cp_val = str(raw_cp.get("choice") or "").strip().lower()
                        else:
                            cp_val = str(raw_cp or "").strip().lower()
                        if len(d_vec) < 4:
                            token_errors.append("spatial_energy_contract.dominant_vector must be >=4 chars")
                        if len(d_move) < 4:
                            token_errors.append("spatial_energy_contract.decisive_move must be >=4 chars")
                        if cp_val not in VALID_CONTAINMENT_POLICIES:
                            token_errors.append(
                                f"spatial_energy_contract.containment_policy must be one of {sorted(VALID_CONTAINMENT_POLICIES)}"
                            )

                raw_verdict = tokens.get("visual_verdict")
                if raw_verdict is not None:
                    verdict_str = str(raw_verdict).strip().upper()
                    tokens_declared_verdict = verdict_str
                    if verdict_str not in VALID_VISUAL_VERDICTS:
                        token_errors.append(f"visual_verdict must be one of {sorted(VALID_VISUAL_VERDICTS)}")
                    elif verdict_str in REJECTED_VISUAL_VERDICTS:
                        violations.append(
                            {
                                "code": "POSTER_VISUAL_VERDICT_REJECTED",
                                "message": (
                                    f"Independent blind review returned visual_verdict={verdict_str!r}; "
                                    "TIMID requires spatial re-architecture and OVERLOADED requires ablation pruning."
                                ),
                            }
                        )

                if token_errors:
                    violations.append(
                        {
                            "code": "POSTER_PACK_TOKENS_INVALID",
                            "message": "tokens.json contract incomplete: " + "; ".join(token_errors),
                        }
                    )
                pack_info["tokens_schema_valid"] = not bool(token_errors)
                pack_info["tokens_valid"] = (not bool(token_errors)) and not any(
                    v["code"]
                    in (
                        "POSTER_UNMOTIVATED_CARRYOVER_ELEMENT",
                        "POSTER_LITERAL_TITLE_ECHO",
                        "POSTER_VISUAL_VERDICT_REJECTED",
                    )
                    for v in violations
                )
                pack_info["declared_medium"] = declared_medium
                pack_info["declared_route"] = declared_route
                pack_info["has_valid_svg_overlay"] = has_valid_svg

            allow_opaque_full_bleed = _is_full_bleed_route(declared_route)
            for hl in hero_layers:
                try:
                    with Image.open(hl) as him:
                        him.load()
                        has_transparent_info = ("A" in him.getbands()) or (him.mode == "P" and "transparency" in him.info)
                        hw, hh = him.size
                        if has_transparent_info:
                            rgba_h = him.convert("RGBA")
                            alpha_arr = np.asarray(rgba_h.getchannel("A"), dtype=np.uint8)
                            trans_ratio = float(np.mean(alpha_arr < 16))
                            visible_support = float(np.mean(alpha_arr > 24))
                            opaque_ratio = float(np.mean(alpha_arr > 200))
                        else:
                            trans_ratio = 0.0
                            visible_support = 1.0
                            opaque_ratio = 1.0
                except Exception as exc:
                    violations.append(
                        {
                            "code": "POSTER_PACK_LAYER_UNREADABLE",
                            "message": f"Failed to decode {hl.name}: {exc}",
                        }
                    )
                    continue

                pack_info["layers"].append(
                    {
                        "file": hl.name,
                        "width": hw,
                        "height": hh,
                        "has_alpha": has_transparent_info,
                        "transparent_ratio": round(trans_ratio, 4),
                        "visible_support_ratio": round(visible_support, 4),
                        "opaque_ratio": round(opaque_ratio, 4),
                    }
                )
                if not has_transparent_info and not allow_opaque_full_bleed:
                    violations.append(
                        {
                            "code": "POSTER_PACK_FAKE_ALPHA",
                            "message": f"{hl.name} lacks transparency; layered cutout plate must be transparent PNG.",
                        }
                    )
                elif has_transparent_info and trans_ratio < 0.01 and not allow_opaque_full_bleed:
                    violations.append(
                        {
                            "code": "POSTER_PACK_FAKE_ALPHA",
                            "message": (
                                f"{hl.name} is {100.0 * (1.0 - trans_ratio):.1f}% opaque solid rectangle "
                                f"(transparent_ratio={trans_ratio:.4f} < 0.01); cutout failed or background not removed."
                            ),
                        }
                    )
                # Use visible_support (alpha > 24) alongside opaque_ratio so delicate mist/glass/ink layers are not misflagged
                if has_transparent_info and visible_support < 0.004 and opaque_ratio < 0.002:
                    violations.append(
                        {
                            "code": "POSTER_PACK_EMPTY_LAYER",
                            "message": f"{hl.name} has almost no visible pixels (visible_support={visible_support:.4f} < 0.004).",
                        }
                    )
        telemetry["poster_pack"] = pack_info

    # Painterly / tactile paper medium flat-vector-slop guard
    if _is_painterly_medium(declared_medium) and dead_flat_ratio > 0.90:
        violations.append(
            {
                "code": "POSTER_PAINTERLY_FLAT_VECTOR_SLOP",
                "message": (
                    f"Declared painterly/tactile medium {declared_medium!r} exhibits {dead_flat_ratio * 100:.1f}% "
                    f"dead-flat zero-grain pixels (>90%); do not fake gouache/ink/paper textures with flat vector fills."
                ),
            }
        )

    # Single-attention stage-freeze differential guard (CP-P1 -> CP-P2B foreground lock, and optional CP-P2B -> CP-P2F background lock)
    stage_args_present = [p is not None for p in (base_stage_path, bg_only_stage_path, fg_mask_path)]
    if any(stage_args_present) and not all(stage_args_present):
        violations.append(
            {
                "code": "POSTER_STAGE_DIFF_INPUT_INCOMPLETE",
                "message": "Stage-freeze check requires --base-stage, --bg-only-stage, and --fg-mask together.",
            }
        )
    elif all(stage_args_present):
        assert base_stage_path is not None and bg_only_stage_path is not None and fg_mask_path is not None
        req_files = [base_stage_path, bg_only_stage_path, fg_mask_path]
        if fg_added_stage_path is not None:
            req_files.append(fg_added_stage_path)
        missing_stage = [str(p) for p in req_files if not p.is_file()]
        if missing_stage:
            violations.append(
                {
                    "code": "POSTER_STAGE_DIFF_INPUT_MISSING",
                    "message": f"Stage-freeze diff file(s) not found: {', '.join(missing_stage)}",
                }
            )
        else:
            try:
                with Image.open(base_stage_path) as b_im, Image.open(bg_only_stage_path) as bg_im, Image.open(fg_mask_path) as m_im:
                    b_im.load()
                    bg_im.load()
                    m_im.load()
                    b_arr = np.asarray(_composite_visible_rgb(b_im), dtype=np.float32)
                    bg_arr = np.asarray(_composite_visible_rgb(bg_im).resize(b_im.size, Image.Resampling.BILINEAR), dtype=np.float32)
                    m_gray = _decode_mask_gray(m_im, b_im.size)
                    fg_stage_arr = None
                    if fg_added_stage_path is not None:
                        with Image.open(fg_added_stage_path) as fg_s_im:
                            fg_s_im.load()
                            fg_stage_arr = np.asarray(
                                _composite_visible_rgb(fg_s_im).resize(b_im.size, Image.Resampling.BILINEAR),
                                dtype=np.float32,
                            )
            except Exception as exc:
                violations.append(
                    {
                        "code": "POSTER_STAGE_DIFF_UNREADABLE",
                        "message": f"Failed to decode stage-freeze image(s): {exc}",
                    }
                )
            else:
                fg_core = m_gray > 180.0
                fg_px_count = int(np.sum(fg_core))
                if fg_px_count == 0:
                    violations.append(
                        {
                            "code": "POSTER_STAGE_MASK_EMPTY",
                            "message": f"Foreground mask {fg_mask_path.name} contains 0 foreground pixels (>180).",
                        }
                    )
                else:
                    max_ch_diff = np.max(np.abs(bg_arr - b_arr), axis=-1)
                    leaked_ratio = float(np.mean(max_ch_diff[fg_core] > 10.0))
                    diff_report: dict[str, Any] = {
                        "fg_core_pixels": fg_px_count,
                        "bg_step_fg_mutation_ratio": round(leaked_ratio, 4),
                    }
                    if leaked_ratio > 0.02:
                        violations.append(
                            {
                                "code": "POSTER_STAGE_LEAK_BG_TOUCHED_FG",
                                "message": (
                                    f"Background-only stage (CP-P2B) mutated {leaked_ratio * 100:.1f}% (>2.0%) of frozen foreground "
                                    "subject pixels; preserve strict single-layer isolation before foreground step (CP-P2F)."
                                ),
                            }
                        )
                    if fg_stage_arr is not None:
                        # Measure CP-P2F cross-boundary reach strictly as pure telemetry (ZERO hardcoded global % cap!
                        # Bold cross-boundary foreground slashes/bleeds are valid when foreground Z-depth remains clean.)
                        dil_mask = np.asarray(
                            Image.fromarray((m_gray > 64.0).astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(15)),
                            dtype=np.uint8,
                        )
                        bg_core = dil_mask == 0
                        bg_px_count = int(np.sum(bg_core))
                        if bg_px_count > 0:
                            bg_diff = np.max(np.abs(fg_stage_arr - bg_arr), axis=-1)
                            cross_reach = float(np.mean(bg_diff[bg_core] > 10.0))
                            diff_report["fg_step_cross_boundary_reach_ratio"] = round(cross_reach, 4)
                            diff_report["fg_step_bg_mutation_ratio"] = round(cross_reach, 4)
                    telemetry["stage_freeze_diff"] = diff_report

    # Independent blind-review JSON binding (`--blind-review-json`, prevents manual self-reporting of STRONG)
    if blind_review_json_path is not None:
        if not blind_review_json_path.is_file():
            violations.append(
                {
                    "code": "POSTER_BLIND_REVIEW_MISSING",
                    "message": f"Blind review JSON not found: {blind_review_json_path}",
                }
            )
        else:
            try:
                br_data = json.loads(blind_review_json_path.read_text(encoding="utf-8"))
                if not isinstance(br_data, dict):
                    raise ValueError("blind review JSON must be an object")
            except Exception as exc:
                violations.append(
                    {
                        "code": "POSTER_BLIND_REVIEW_INVALID",
                        "message": f"Failed to parse blind review JSON {blind_review_json_path}: {exc}",
                    }
                )
            else:
                br_verdict = str(br_data.get("verdict") or br_data.get("visual_verdict") or "").strip().upper()
                br_img_sha = str(br_data.get("reviewed_image_sha256") or "").strip().lower()
                telemetry["blind_review"] = {
                    "path": str(blind_review_json_path),
                    "verdict": br_verdict,
                    "reviewer_id": br_data.get("reviewer_id"),
                    "reviewed_image_sha256": br_img_sha or None,
                    "image_sha256_matched": (br_img_sha == poster_sha256) if br_img_sha else None,
                }
                if br_img_sha and br_img_sha != poster_sha256:
                    violations.append(
                        {
                            "code": "POSTER_BLIND_REVIEW_STALE_IMAGE",
                            "message": (
                                f"Blind review JSON reviewed_image_sha256 ({br_img_sha[:12]}...) does not match "
                                f"current --poster bytes ({poster_sha256[:12]}...); re-run blind review on the latest render."
                            ),
                        }
                    )
                elif not br_img_sha:
                    advisories.append(
                        {
                            "code": "POSTER_BLIND_REVIEW_UNBOUND_SHA256",
                            "message": "Blind review JSON omits reviewed_image_sha256; include SHA-256 of the reviewed PNG to prevent stale-review reuse.",
                        }
                    )
                if br_verdict not in VALID_VISUAL_VERDICTS:
                    violations.append(
                        {
                            "code": "POSTER_BLIND_REVIEW_INVALID",
                            "message": f"Blind review verdict must be one of {sorted(VALID_VISUAL_VERDICTS)}, got {br_verdict!r}",
                        }
                    )
                elif br_verdict in REJECTED_VISUAL_VERDICTS:
                    violations.append(
                        {
                            "code": "POSTER_VISUAL_VERDICT_REJECTED",
                            "message": (
                                f"Independent blind review file returned verdict={br_verdict!r}; "
                                "TIMID requires spatial re-architecture and OVERLOADED requires ablation pruning."
                            ),
                        }
                    )
                if (
                    tokens_declared_verdict in VALID_VISUAL_VERDICTS
                    and br_verdict in VALID_VISUAL_VERDICTS
                    and tokens_declared_verdict == "STRONG"
                    and br_verdict != "STRONG"
                ):
                    violations.append(
                        {
                            "code": "POSTER_BLIND_REVIEW_VERDICT_MISMATCH",
                            "message": (
                                f"tokens.json claims visual_verdict='STRONG' but independent blind review "
                                f"returned {br_verdict!r}; do not self-promote verdict above blind review."
                            ),
                        }
                    )

    return {
        "schema": SCHEMA_VERSION,
        "pass": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "advisories": advisories,
        "telemetry": telemetry,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Deterministic poster & poster_pack craft gate ({SCHEMA_VERSION})")
    parser.add_argument("--poster", required=True, help="Path to final rendered poster image")
    parser.add_argument("--poster-pack", default="", help="Optional path to poster_pack/ layered mother directory")
    parser.add_argument("--raw-assets-dir", default="", help="Optional directory containing raw AI generated plates")
    parser.add_argument("--reference", default="", help="Optional reference image/ROI to verify zero pixel reuse")
    parser.add_argument("--min-long-edge", type=int, default=2400, help="Minimum final poster long-edge px (default 2400)")
    parser.add_argument("--min-raw-long-edge", type=int, default=1024, help="Minimum raw asset long-edge px (default 1024)")
    parser.add_argument(
        "--allow-high-sim",
        action="store_true",
        help="Downgrade reference high similarity from hard FAIL to advisory (for legitimate restoration only)",
    )
    parser.add_argument("--base-stage", default="", help="Optional CP-P1 clean base image to verify stage-freeze isolation")
    parser.add_argument("--bg-only-stage", default="", help="Optional CP-P2B background-only stage image to check zero FG leak")
    parser.add_argument("--fg-added-stage", default="", help="Optional CP-P2F foreground-response image to check zero BG leak")
    parser.add_argument("--fg-mask", default="", help="Optional foreground subject mask (L or RGBA) for stage-freeze diff check")
    parser.add_argument("--blind-review-json", default="", help="Optional independent blind-review JSON binding (`verdict` field)")
    parser.add_argument("--out", default="", help="Optional path to save JSON report")
    args = parser.parse_args(argv)

    result = run_poster_gate(
        poster_path=Path(args.poster),
        poster_pack_dir=Path(args.poster_pack) if args.poster_pack.strip() else None,
        raw_assets_dir=Path(args.raw_assets_dir) if args.raw_assets_dir.strip() else None,
        reference_path=Path(args.reference) if args.reference.strip() else None,
        min_long_edge=args.min_long_edge,
        min_raw_long_edge=args.min_raw_long_edge,
        allow_high_sim=args.allow_high_sim,
        base_stage_path=Path(args.base_stage) if args.base_stage.strip() else None,
        bg_only_stage_path=Path(args.bg_only_stage) if args.bg_only_stage.strip() else None,
        fg_added_stage_path=Path(args.fg_added_stage) if args.fg_added_stage.strip() else None,
        fg_mask_path=Path(args.fg_mask) if args.fg_mask.strip() else None,
        blind_review_json_path=Path(args.blind_review_json) if args.blind_review_json.strip() else None,
    )
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out.strip():
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(text, encoding="utf-8")
    print(text)
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
