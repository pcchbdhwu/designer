"""Multi-Stage Procedural ArtPipeline Compiler (`craft/art_pipeline.py`, Schema S3).

Manufactures zero-AI-slop, zero-CDN, medium-authentic standalone HTML specimens
for all 4 `/designer` modes (`web-stage`, `app-ui`, `deck`, `wechat`) by consuming:
  - `brief["craft_genome"]` (author/toolchain craft directives from GENOME_GRAPH.v3)
  - `brief["subject_contract"]` (claim_or_task, focal_subject, composition_axis, authored_asset_or_data)
  - `brief["render_slots"]` (primary_anchor, primary_anchor_sha256, kept_directives, layout_variant, palette_polarity, motion_profile)

Guarantees:
  - `verdict == "reject"` references (and their paths/hashes) NEVER appear on the positive stage.
  - Curated overrides require an explicit positive `verdict in {"prefer", "keep_part"}`.
  - `<img>` slots bind strictly to verified image extensions (`IMAGE_EXTS`) with non-empty SHA-256 digests.
  - Mutating `kept_aspects`, `hero_frame`, `layout_variant`, `craft_genome`, or ANY field of
    `subject_contract` (`claim_or_task`, `focal_subject`, `composition_axis`, `authored_asset_or_data`)
    deterministically mutates the compiled output across all 4 modes.
  - All 5 `app-ui` packs (`UI_REC_01..05`) compile distinct defining interactive surfaces and all 8 states.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

CRAFT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = CRAFT_DIR.parent
KERNEL_CSS_PATH = SKILL_ROOT / "kernel" / "surface_and_cjk_recipes.css"
TACTILE_CSS_PATH = CRAFT_DIR / "tactile_craft_primitives.css"

POSITIVE_VERDICTS = frozenset({"prefer", "keep_part"})
IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif"})
HEX64_RE = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)

CANONICAL_PALETTES = frozenset(
    {"cobalt-obsidian", "vermilion-ivory", "alabaster-crimson", "eva-darkroom"}
)
CANONICAL_LAYOUTS = frozenset(
    {
        "frameless-crystal-centerpiece",
        "eva-optical-darkroom",
        "oblique-right-artwork",
        "asymmetric-left-artwork",
        "editorial-serif-spine",
        "centered-astrolabe-axis",
    }
)
CANONICAL_MOTIONS = frozenset({"kinetic-flock", "precision-vernier", "calm-orbital"})

META_TASK_STRIP_RE = re.compile(
    r"(?:首轮(?:直出|打样|标本|样本|测试|共采打样|共采改判复跑|工作台打样)|"
    r"基于本次共采留存样本的|测试首轮共采改判复跑|测试首轮共采打样|"
    r"共采改判复跑|跨轮复用打样|旧外部路径修复核验|字段与断链回退核验|视频四别名跨轮复用)",
)


def encode_rel_asset_url(raw_path: str) -> str:
    """Return file:/// URI for absolute paths or percent-encoded POSIX relative path for relative assets."""
    cleaned = str(raw_path).strip()
    if not cleaned:
        return ""
    if re.match(r"^(data|file):", cleaned, re.IGNORECASE):
        return cleaned
    if re.match(r"^https?://", cleaned, re.IGNORECASE):
        return ""
    cand_path = Path(cleaned)
    if cand_path.is_absolute():
        return cand_path.resolve().as_uri()
    normalized = cleaned.replace("\\", "/")
    return "/".join(quote(seg, safe="") for seg in normalized.split("/"))


def _count_cjk(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text or ""))


def _clean_display_subject(raw_text: str, fallback: str, max_chars: int = 18) -> str:
    """Produce concise, natural Chinese subject copy free of meta-prompt scaffolding."""
    cleaned = META_TASK_STRIP_RE.sub("", str(raw_text or "")).strip(" —·-：:，,")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) < 2:
        return fallback
    if len(cleaned) > max_chars:
        return cleaned[:max_chars].rstrip(" —·-：:，,（(")
    return cleaned


def _stable_seed(text: str) -> int:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _extract_positive_refs(
    brief: dict[str, Any],
    references: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Return ONLY references with an EXPLICIT positive verdict (`prefer` or `keep_part`) ([A4])."""
    source = references if references is not None else brief.get("curated_session_references")
    if not isinstance(source, list):
        return []
    positive: list[dict[str, Any]] = []
    for item in source:
        if not isinstance(item, dict):
            continue
        verdict = str(item.get("verdict") or "").strip().lower()
        if verdict in POSITIVE_VERDICTS:
            positive.append(item)
    return positive


def _collect_candidate_base_dirs(
    brief: dict[str, Any],
    references: list[dict[str, Any]] | None,
) -> list[Path]:
    """Gather candidate base directories (including round roots inferred from absolute paths) ([A1/A4])."""
    dirs: list[Path] = []
    seen: set[Path] = set()

    def _add_dir(cand_dir: Path) -> None:
        resolved = cand_dir.resolve()
        if resolved not in seen and resolved.is_dir():
            seen.add(resolved)
            dirs.append(resolved)

    def _harvest_from_path_str(raw_s: str) -> None:
        s = str(raw_s or "").strip()
        if not s or s.lower().startswith(("http://", "https://")):
            return
        p = Path(s)
        if p.is_absolute():
            cur = p.parent if p.suffix else p
            for _ in range(5):
                if cur.is_dir():
                    _add_dir(cur)
                if cur.parent == cur:
                    break
                cur = cur.parent

    for key in ("base_dir", "round_dir"):
        if isinstance(brief.get(key), str) and brief[key].strip():
            _harvest_from_path_str(brief[key])

    slots = brief.get("render_slots")
    if isinstance(slots, dict):
        for sk in ("primary_anchor", "secondary_anchor"):
            if isinstance(slots.get(sk), str):
                _harvest_from_path_str(slots[sk])

    all_ref_lists: list[list[Any]] = []
    if isinstance(references, list):
        all_ref_lists.append(references)
    if isinstance(brief.get("curated_session_references"), list):
        all_ref_lists.append(brief["curated_session_references"])
    rev = brief.get("review_material")
    if isinstance(rev, dict) and isinstance(rev.get("rejected_references"), list):
        all_ref_lists.append(rev["rejected_references"])

    for rlist in all_ref_lists:
        for item in rlist:
            if not isinstance(item, dict):
                continue
            for bd_k in ("base_dir", "round_dir"):
                if isinstance(item.get(bd_k), str) and item[bd_k].strip():
                    _harvest_from_path_str(item[bd_k])
            for k in ("hero_frame", "local_path", "preview_path", "path", "file"):
                if isinstance(item.get(k), str):
                    _harvest_from_path_str(item[k])
            if isinstance(item.get("local_images"), list):
                for li in item["local_images"]:
                    if isinstance(li, str):
                        _harvest_from_path_str(li)

    return dirs


def _collect_rejected_guards(
    brief: dict[str, Any],
    references: list[dict[str, Any]] | None,
    base_dirs: list[Path],
) -> tuple[set[str], set[str]]:
    """Resolve both absolute and relative rejected records against base_dirs and hash their bytes ([A1])."""
    rej_paths: set[str] = set()
    rej_shas: set[str] = set()
    sources: list[dict[str, Any]] = []
    rev = brief.get("review_material")
    if isinstance(rev, dict) and isinstance(rev.get("rejected_references"), list):
        sources.extend(x for x in rev["rejected_references"] if isinstance(x, dict))
    if isinstance(brief.get("curated_session_references"), list):
        sources.extend(
            x
            for x in brief["curated_session_references"]
            if isinstance(x, dict)
            and not x.get("superseded_by")
            and str(x.get("verdict") or "").strip().lower() == "reject"
        )
    if isinstance(references, list):
        sources.extend(
            x for x in references if isinstance(x, dict) and str(x.get("verdict") or "").strip().lower() == "reject"
        )

    for item in sources:
        item_bases: list[Path] = []
        for bd_k in ("base_dir", "round_dir"):
            raw_bd = str(item.get(bd_k) or "").strip()
            if raw_bd:
                bd_p = Path(raw_bd)
                if bd_p.is_dir() and bd_p.resolve() not in item_bases:
                    item_bases.append(bd_p.resolve())
        for bd in base_dirs:
            if bd not in item_bases:
                item_bases.append(bd)

        cand_vals: list[str] = []
        for k in ("hero_frame", "local_path", "preview_path", "path", "file"):
            v = item.get(k)
            if isinstance(v, str) and v.strip():
                cand_vals.append(v.strip())
        loc_list = item.get("local_images")
        if isinstance(loc_list, list):
            cand_vals.extend(str(x).strip() for x in loc_list if isinstance(x, str) and str(x).strip())

        for s in cand_vals:
            rej_paths.add(s)
            rej_paths.add(s.lower())
            rej_paths.add(s.replace("\\", "/"))
            rej_paths.add(s.replace("\\", "/").lower())
            p = Path(s)
            probe_files: list[Path] = [p] if p.is_absolute() else [bd / p for bd in item_bases]
            for pf in probe_files:
                if pf.is_file() and pf.stat().st_size > 0:
                    rp = str(pf.resolve())
                    rej_paths.add(rp)
                    rej_paths.add(rp.lower())
                    rej_shas.add(hashlib.sha256(pf.read_bytes()).hexdigest().lower())

        # [A1]: Share all rejection hash field names with select_recipe.py
        for hkey in ("hero_sha256", "sha256", "hero_frame_sha256", "content_sha256"):
            sha_v = str(item.get(hkey) or "").strip().lower()
            if HEX64_RE.match(sha_v):
                rej_shas.add(sha_v)
    return rej_paths, rej_shas


def _resolve_verified_image_slot(
    raw_cand: str,
    ref_base_dir: str,
    brief_anchor: str,
    base_dirs: list[Path],
    rejected_paths: set[str],
    rejected_shas: set[str],
) -> tuple[str, str]:
    """Resolve strictly to an existing nonempty IMAGE_EXTS file on disk and hash its actual bytes ([A1/A4])."""
    cand = str(raw_cand or "").strip()
    if not cand or cand.lower().startswith(("http://", "https://")):
        return "", ""
    cand_p = Path(cand)
    if cand_p.suffix.lower() not in IMAGE_EXTS:
        return "", ""
    if (
        cand in rejected_paths
        or cand.lower() in rejected_paths
        or cand.replace("\\", "/") in rejected_paths
        or cand.replace("\\", "/").lower() in rejected_paths
    ):
        return "", ""

    disk_candidates: list[Path] = []
    if cand_p.is_absolute():
        disk_candidates.append(cand_p)
    else:
        if ref_base_dir:
            disk_candidates.append(Path(ref_base_dir) / cand_p)
        for bd in base_dirs:
            disk_candidates.append(bd / cand_p)
    if brief_anchor and brief_anchor == cand:
        bp = Path(brief_anchor)
        if bp.is_absolute():
            disk_candidates.append(bp)

    found_file: Path | None = None
    for dp in disk_candidates:
        if dp.is_file() and dp.stat().st_size > 0 and dp.suffix.lower() in IMAGE_EXTS:
            found_file = dp.resolve()
            break

    if found_file is None:
        return "", ""

    rp_str = str(found_file)
    if rp_str in rejected_paths or rp_str.lower() in rejected_paths:
        return "", ""

    computed_sha = hashlib.sha256(found_file.read_bytes()).hexdigest().lower()
    if computed_sha in rejected_shas:
        return "", ""

    if not cand_p.is_absolute() and ref_base_dir:
        ref_target = (Path(ref_base_dir) / cand_p).resolve()
        if ref_target == found_file:
            return cand, computed_sha
    return rp_str, computed_sha


def _normalize_palette_token(raw_palette: str, directives: list[str], archetype_id: str, layout_hint: str) -> str:
    if raw_palette in CANONICAL_PALETTES:
        return raw_palette
    if "eva" in raw_palette or "eva" in archetype_id or "eva-optical-darkroom" in layout_hint:
        return "eva-darkroom"
    is_base_dark = any(k in raw_palette or k in archetype_id for k in ("dark", "obsidian", "cobalt", "p3r"))
    is_base_warm = any(
        k in raw_palette or k in archetype_id or k in layout_hint
        for k in ("warm", "vermilion", "editorial", "calligraphy")
    )
    if "curated-palette" in raw_palette or "palette" in directives:
        if "layout" in directives:
            return "vermilion-ivory"
        return "vermilion-ivory" if is_base_dark else "cobalt-obsidian"
    if is_base_dark:
        return "cobalt-obsidian"
    if is_base_warm:
        return "vermilion-ivory"
    return "alabaster-crimson"


def _normalize_layout_token(raw_layout: str, directives: list[str], archetype_id: str) -> str:
    if raw_layout in CANONICAL_LAYOUTS:
        return raw_layout
    base_part, suffix = (raw_layout.split("--", 1) + [""])[:2] if "--" in raw_layout else (raw_layout, "")
    has_layout = "layout" in directives or "layout" in suffix
    has_motion = "motion" in directives or "motion" in suffix
    has_typo = "typography" in directives or "typography" in suffix
    if has_layout and has_motion:
        return "oblique-right-artwork"
    if has_layout:
        return "asymmetric-left-artwork"
    if has_typo:
        return "editorial-serif-spine"
    if "eva" in base_part or "eva" in archetype_id:
        return "eva-optical-darkroom"
    if "crystal" in base_part or "crystal" in archetype_id:
        return "frameless-crystal-centerpiece"
    if any(k in base_part or k in archetype_id for k in ("oblique", "p3r", "right")):
        return "oblique-right-artwork"
    if any(k in base_part or k in archetype_id for k in ("serif", "calligraphy", "scroll")):
        return "editorial-serif-spine"
    return "centered-astrolabe-axis"


def _normalize_motion_token(raw_motion: str, directives: list[str]) -> str:
    if raw_motion in CANONICAL_MOTIONS:
        return raw_motion
    if "curated-kinetic" in raw_motion or "motion" in directives or "kinetic" in raw_motion:
        return "kinetic-flock"
    if "density" in directives or "mechanism" in directives or "vernier" in raw_motion:
        return "precision-vernier"
    return "calm-orbital"


def _resolve_render_context(
    mode: str,
    task: str,
    brief: dict[str, Any],
    references: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Synthesize deterministic render context binding craft_genome, subject_contract, and verified slots."""
    craft_genome = brief.get("craft_genome") if isinstance(brief.get("craft_genome"), dict) else {}
    subject_contract = brief.get("subject_contract") if isinstance(brief.get("subject_contract"), dict) else {}
    raw_slots = brief.get("render_slots") if isinstance(brief.get("render_slots"), dict) else {}
    positive_refs = [r for r in _extract_positive_refs(brief, references) if not r.get("superseded_by")]
    base_dirs = _collect_candidate_base_dirs(brief, references)
    rejected_paths, rejected_shas = _collect_rejected_guards(brief, references, base_dirs)

    directives_set: list[str] = []
    for src_list in (
        raw_slots.get("kept_directives") if isinstance(raw_slots.get("kept_directives"), list) else [],
        *[
            ref.get("kept_aspects") if isinstance(ref.get("kept_aspects"), list) else []
            for ref in positive_refs
        ],
    ):
        for token in src_list:
            norm = str(token).strip().lower()
            if norm and norm not in directives_set:
                directives_set.append(norm)

    brief_anchor = str(raw_slots.get("primary_anchor") or "").strip()
    brief_sec_anchor = str(raw_slots.get("secondary_anchor") or "").strip()

    # Resolve verified image anchors from positive refs first, falling back to brief_anchor ONLY if verified & unrejected
    verified_img_slots: list[tuple[str, str]] = []
    for ref in positive_refs:
        ref_cands: list[str] = []
        hf = str(ref.get("hero_frame") or "").strip()
        if hf:
            ref_cands.append(hf)
        loc_imgs = ref.get("local_images")
        if isinstance(loc_imgs, list):
            ref_cands.extend(str(x).strip() for x in loc_imgs if isinstance(x, str) and str(x).strip())
        for extra_k in ("local_path", "preview_path"):
            ev = str(ref.get(extra_k) or "").strip()
            if ev:
                ref_cands.append(ev)
        for cand_str in ref_cands:
            resolved_src, resolved_sha = _resolve_verified_image_slot(
                raw_cand=cand_str,
                ref_base_dir=str(ref.get("base_dir") or ""),
                brief_anchor=brief_anchor,
                base_dirs=base_dirs,
                rejected_paths=rejected_paths,
                rejected_shas=rejected_shas,
            )
            if resolved_src and resolved_sha:
                verified_img_slots.append((resolved_src, resolved_sha))
                break

    if not verified_img_slots and brief_anchor:
        resolved_src, resolved_sha = _resolve_verified_image_slot(
            raw_cand=brief_anchor,
            ref_base_dir="",
            brief_anchor=brief_anchor,
            base_dirs=base_dirs,
            rejected_paths=rejected_paths,
            rejected_shas=rejected_shas,
        )
        if resolved_src and resolved_sha:
            verified_img_slots.append((resolved_src, resolved_sha))

    if len(verified_img_slots) < 2 and brief_sec_anchor:
        sec_src, sec_sha = _resolve_verified_image_slot(
            raw_cand=brief_sec_anchor,
            ref_base_dir="",
            brief_anchor=brief_sec_anchor,
            base_dirs=base_dirs,
            rejected_paths=rejected_paths,
            rejected_shas=rejected_shas,
        )
        if sec_src and sec_sha and all(s != sec_sha for _, s in verified_img_slots):
            verified_img_slots.append((sec_src, sec_sha))

    primary_anchor, primary_sha = verified_img_slots[0] if verified_img_slots else ("", "")
    secondary_anchor, secondary_sha = verified_img_slots[1] if len(verified_img_slots) > 1 else ("", "")

    explicit_palette = str(raw_slots.get("palette_polarity") or "").strip().lower()
    explicit_layout = str(raw_slots.get("layout_variant") or "").strip().lower()
    explicit_motion = str(raw_slots.get("motion_profile") or "").strip().lower()
    archetype_id = str(craft_genome.get("archetype_id") or "").strip()
    arch_lower = (archetype_id or str(brief.get("chosen_recipe") or "")).lower()
    craft_primitives = [
        str(x).strip() for x in (craft_genome.get("required_craft_primitives") or []) if str(x).strip()
    ]
    toolchain = str(craft_genome.get("production_toolchain") or "").strip()

    neutral_kernel_flag = bool(
        (brief.get("render_slots") or {}).get("neutral_kernel_mode")
        or ((brief.get("pack_verification") or {}).get("status") == "kernel_neutral" and not positive_refs)
    )
    layout_variant = _normalize_layout_token(explicit_layout, directives_set, arch_lower)
    if neutral_kernel_flag and layout_variant == "centered-astrolabe-axis":
        layout_variant = "editorial-serif-spine"
    palette_polarity = _normalize_palette_token(explicit_palette, directives_set, arch_lower, layout_variant)
    motion_profile = _normalize_motion_token(explicit_motion, directives_set)

    raw_claim = str(subject_contract.get("claim_or_task") or task or "").strip()
    focal_subject = str(subject_contract.get("focal_subject") or "procedural_focal_centerpiece").strip()
    composition_axis = str(subject_contract.get("composition_axis") or f"{mode}:{layout_variant}").strip()
    authored_asset = str(subject_contract.get("authored_asset_or_data") or (primary_anchor or "procedural_vector")).strip()

    fallback_titles = (
        {
            "web-stage": "建筑比例展台",
            "app-ui": "数据标尺工作台",
            "deck": "空间构图专论",
            "wechat": "专题结构手记",
        }
        if neutral_kernel_flag
        else {
            "web-stage": "行迹星盘展台",
            "app-ui": "视觉工坊工作台",
            "deck": "空间构图专论",
            "wechat": "视觉工艺手记",
        }
    )
    title_budget = 14 if mode == "deck" else 18
    subject_title = _clean_display_subject(raw_claim, fallback_titles.get(mode, "视觉作品"), max_chars=title_budget)

    # Independent sub-seeds so mutating ANY subject_contract or craft_genome field mutates geometry ([A8])
    focal_seed = _stable_seed(f"focal:{focal_subject}")
    axis_seed = _stable_seed(f"axis:{composition_axis}")
    asset_seed = _stable_seed(f"asset:{authored_asset}")
    genome_seed = _stable_seed(f"genome:{archetype_id}|{'/'.join(craft_primitives)}|{toolchain}")
    seed_val = _stable_seed(
        "|".join(
            [
                mode,
                subject_title,
                palette_polarity,
                layout_variant,
                motion_profile,
                ",".join(sorted(directives_set)),
                primary_sha[:16],
                str(focal_seed),
                str(axis_seed),
                str(asset_seed),
                str(genome_seed),
            ]
        )
    )

    recipe_detail = brief.get("recipe_detail") if isinstance(brief.get("recipe_detail"), dict) else {}
    min_stage_ratio = float(
        brief.get("min_stage_ratio")
        or recipe_detail.get("focus_ratio_min")
        or (0.70 if any(k in str(brief.get("chosen_recipe") or "") for k in ("UI_REC_02", "UI_REC_05")) else 0.65)
    )

    clean_authored_asset = re.sub(r"\|\s*primary_anchor=[^|]*\.html\b", "", authored_asset).strip()
    authored_asset_label = f"{clean_authored_asset} [{asset_seed:08x}]".strip()

    return {
        "mode": mode,
        "raw_task": raw_claim,
        "subject_title": subject_title,
        "focal_subject": focal_subject,
        "composition_axis": composition_axis,
        "authored_asset": authored_asset_label,
        "raw_authored_asset": authored_asset,
        "archetype_id": archetype_id or str(brief.get("chosen_recipe") or f"{mode}_default"),
        "craft_primitives": craft_primitives,
        "toolchain": toolchain,
        "chosen_recipe": str(brief.get("chosen_recipe") or ""),
        "min_stage_ratio": min_stage_ratio,
        "directives": directives_set,
        "palette_polarity": palette_polarity,
        "layout_variant": layout_variant,
        "motion_profile": motion_profile,
        "primary_anchor": primary_anchor,
        "primary_sha": primary_sha,
        "secondary_anchor": secondary_anchor,
        "secondary_sha": secondary_sha,
        "positive_refs": positive_refs,
        "seed": seed_val,
        "focal_seed": focal_seed,
        "axis_seed": axis_seed,
        "asset_seed": asset_seed,
        "genome_seed": genome_seed,
        "neutral_kernel_mode": bool(
            (brief.get("render_slots") or {}).get("neutral_kernel_mode")
            or ((brief.get("pack_verification") or {}).get("status") == "kernel_neutral" and not positive_refs)
        ),
    }


def _tapered_arc_path(
    cx: float,
    cy: float,
    radius: float,
    a0: float,
    a1: float,
    w_max: float,
    steps: int = 28,
) -> str:
    """Compute a variable-width tapered calligraphic ribbon path."""
    outer: list[tuple[float, float]] = []
    inner: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        ang = a0 + (a1 - a0) * t
        width = w_max * (math.sin(math.pi * t) ** 1.35)
        undul = 3.1 * math.sin(ang * 5.0 + radius * 0.03)
        ro = radius + undul + width * 0.5
        ri = radius + undul - width * 0.5
        outer.append((cx + ro * math.cos(ang), cy + ro * math.sin(ang)))
        inner.append((cx + ri * math.cos(ang), cy + ri * math.sin(ang)))
    pts = outer + list(reversed(inner))
    segs = [f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"]
    segs.extend(f"L {x:.2f} {y:.2f}" for x, y in pts[1:])
    segs.append("Z")
    return " ".join(segs)


def _build_procedural_astrolabe_svg(ctx: dict[str, Any]) -> tuple[str, int]:
    """Manufacture a >= 140-primitive multi-layer SVG centerpiece modulated by genome & subject_contract."""
    palette_polarity = ctx["palette_polarity"]
    layout = ctx["layout_variant"]
    seed = ctx["seed"]
    focal_mod = (ctx["focal_seed"] % 19) - 9
    axis_mod = (ctx["axis_seed"] % 15) - 7
    asset_mod = (ctx["asset_seed"] % 13) + 6

    cx = 420.0 + axis_mod * 1.5
    cy = 380.0 + focal_mod * 1.2
    phase_deg = (seed % 45) - 22
    phase_rad = math.radians(phase_deg)
    parts: list[str] = []
    primitive_count = 0

    if palette_polarity == "eva-darkroom":
        stroke_main = "#F2ECE1"
        accent_a = "#D91E2A"
        accent_b = "#E69F00"
        facet_fills = [
            ("#8F0B16", 0.94), ("#D91E2A", 0.88), ("#F6EFE2", 0.94), ("#E69F00", 0.86),
            ("#0C0910", 0.96), ("#B51724", 0.90), ("#DFD4C2", 0.90), ("#5E0811", 0.92),
        ]
        halftone_fill = "#D91E2A"
        grain_slope = "0.065"
    elif palette_polarity == "cobalt-obsidian":
        stroke_main = "#E8EFFD"
        accent_a = "#00C4FF"
        accent_b = "#E63956"
        facet_fills = [
            ("#0A3EA8", 0.92), ("#1967E6", 0.84), ("#F3F7FF", 0.95), ("#B6D9FF", 0.88),
            ("#0D1528", 0.94), ("#E63956", 0.88), ("#D8E8FF", 0.90), ("#00A8E8", 0.82),
        ]
        halftone_fill = "#4FB7FF"
        grain_slope = "0.045"
    elif palette_polarity == "vermilion-ivory":
        stroke_main = "#181A1F"
        accent_a = "#B51D30"
        accent_b = "#123C9B"
        facet_fills = [
            ("#B51D30", 0.92), ("#DF4A5C", 0.82), ("#FAF7F0", 0.96), ("#EADCD4", 0.90),
            ("#181A1F", 0.92), ("#123C9B", 0.86), ("#F2ECE0", 0.94), ("#9B1628", 0.86),
        ]
        halftone_fill = "#B51D30"
        grain_slope = "0.055"
    else:
        stroke_main = "#181A1F"
        accent_a = "#123C9B"
        accent_b = "#9F1735"
        facet_fills = [
            ("#123C9B", 0.92), ("#2456C8", 0.78), ("#FFFFFF", 0.96), ("#D9DFEC", 0.88),
            ("#15171C", 0.92), ("#9F1735", 0.86), ("#F2C6DE", 0.90), ("#1E49B0", 0.84),
        ]
        halftone_fill = "#183D9A"
        grain_slope = "0.050"

    # 1. Construction rings, 72 vernier ticks, and 4 CAD bleed axes
    r_shift = ctx["genome_seed"] % 9
    parts.append(f'<g class="layer-construction" stroke="{stroke_main}" stroke-opacity="0.26" fill="none">')
    for radius in (130 + r_shift, 210 + r_shift, 294, 344):
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius}" stroke-width="0.75" stroke-dasharray="4 6" />')
        primitive_count += 1
    for deg in range(0, 360, 5):
        rad = math.radians(deg) + phase_rad * 0.25
        r0 = 285.0 if deg % 15 == 0 else 291.0
        r1 = 304.0 if deg % 30 == 0 else 297.0
        sw = 1.2 if deg % 30 == 0 else 0.6
        x0, y0 = cx + r0 * math.cos(rad), cy + r0 * math.sin(rad)
        x1, y1 = cx + r1 * math.cos(rad), cy + r1 * math.sin(rad)
        parts.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke-width="{sw}" />')
        primitive_count += 1
    for dx, dy in ((1.0, 0.0), (0.0, 1.0), (0.866, 0.5), (-0.5, 0.866)):
        parts.append(
            f'<line x1="{cx - dx * 388:.1f}" y1="{cy - dy * 388:.1f}" '
            f'x2="{cx + dx * 388:.1f}" y2="{cy + dy * 388:.1f}" stroke-width="0.6" stroke-opacity="0.18" />'
        )
        primitive_count += 1
    parts.append("</g>")

    # 2. Angled halftone print dot crescent
    parts.append(f'<g class="layer-halftone" fill="{halftone_fill}" fill-opacity="0.18">')
    offset_x = 46 if (seed % 2 == 0) else -46
    for gx in range(-180, 181, 22):
        for gy in range(-180, 181, 22):
            dist = math.hypot(gx - offset_x, gy + 42)
            if 88 < dist < 245:
                dot_r = max(0.9, 3.4 * (1.0 - abs(dist - 166) / 86.0))
                parts.append(f'<circle cx="{cx + gx:.1f}" cy="{cy + gy:.1f}" r="{dot_r:.2f}" />')
                primitive_count += 1
    parts.append("</g>")

    # 3. Overprint registration-offset tapered calligraphic brush arcs
    arcs = [
        (238, -2.5 + phase_rad * 0.4, -0.3 + phase_rad * 0.4, 14.0, accent_a, 0.88, 0.0, 0.0),
        (238, -2.5 + phase_rad * 0.4, -0.3 + phase_rad * 0.4, 14.0, accent_b, 0.34, 4.5, -3.0),
        (256, 0.25 + phase_rad * 0.3, 2.35 + phase_rad * 0.3, 11.5, stroke_main, 0.86, 0.0, 0.0),
        (256, 0.25 + phase_rad * 0.3, 2.35 + phase_rad * 0.3, 11.5, accent_a, 0.30, -4.0, 3.0),
        (178, -0.9 - phase_rad * 0.2, 1.75 - phase_rad * 0.2, 10.0, accent_b, 0.82, 0.0, 0.0),
        (178, -0.9 - phase_rad * 0.2, 1.75 - phase_rad * 0.2, 10.0, accent_a, 0.28, 3.5, 2.5),
        (318, 1.9, 4.1, 8.2, stroke_main, 0.70, 0.0, 0.0),
        (146, 2.1, 4.7, 9.0, accent_a, 0.76, 0.0, 0.0),
    ]
    parts.append('<g class="layer-tapered-brushes">')
    for r, a0, a1, wmax, col, op, ox, oy in arcs:
        d = _tapered_arc_path(cx + ox, cy + oy, r, a0, a1, wmax, steps=30)
        parts.append(f'<path d="{d}" fill="{col}" fill-opacity="{op}" />')
        primitive_count += 1
    parts.append("</g>")

    # 4. Archetype-specific centerpiece core (Voronoi crystal spire vs darkroom cross-reticle monolith vs prism)
    parts.append(f'<g class="layer-crystal-core" data-layout-core="{html.escape(layout)}">')
    spire_outer = 128.0 if layout == "frameless-crystal-centerpiece" else (106.0 if layout == "eva-optical-darkroom" else 116.0)
    spire_inner = 72.0 + (asset_mod % 12)
    ring_pts: list[tuple[float, float]] = []
    for k in range(8):
        ang = math.radians(k * 45 - 22.5 + phase_deg * 0.3)
        rad = spire_outer if k % 2 == 0 else spire_inner
        ring_pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    for k in range(8):
        p1 = ring_pts[k]
        p2 = ring_pts[(k + 1) % 8]
        fill, op = facet_fills[k]
        d = f"M {cx:.1f} {cy:.1f} L {p1[0]:.1f} {p1[1]:.1f} L {p2[0]:.1f} {p2[1]:.1f} Z"
        parts.append(
            f'<path d="{d}" fill="{fill}" fill-opacity="{op}" stroke="{stroke_main}" stroke-width="1.05" />'
        )
        primitive_count += 1
    for k in range(12):
        ang = math.radians(k * 30 + 11 + phase_deg * 0.2)
        x0, y0 = cx + 18 * math.cos(ang), cy + 18 * math.sin(ang)
        x1, y1 = cx + (58 + (asset_mod % 9)) * math.cos(ang + 0.14), cy + (58 + (asset_mod % 9)) * math.sin(ang + 0.14)
        x2, y2 = cx + 44 * math.cos(ang - 0.12), cy + 44 * math.sin(ang - 0.12)
        parts.append(
            f'<path d="M {x0:.1f} {y0:.1f} L {x1:.1f} {y1:.1f} L {x2:.1f} {y2:.1f} Z" '
            'fill="#FFFFFF" fill-opacity="0.24" stroke="#FFFFFF" stroke-opacity="0.48" stroke-width="0.6" />'
        )
        primitive_count += 1

    if layout == "eva-optical-darkroom":
        # Optical darkroom cross-reticle & polarity blade
        parts.append(
            f'<polygon points="{cx:.1f},{cy - 168:.1f} {cx + 22:.1f},{cy:.1f} {cx:.1f},{cy + 168:.1f} {cx - 22:.1f},{cy:.1f}" '
            f'fill="{accent_a}" fill-opacity="0.45" stroke="{accent_b}" stroke-width="1.4" />'
        )
    else:
        parts.append(
            f'<path d="M {cx:.1f} {cy - 128:.1f} C {cx + 28:.1f} {cy - 76:.1f} {cx + 68:.1f} {cy - 44:.1f} '
            f'{cx + 76:.1f} {cy:.1f} C {cx + 58:.1f} {cy + 48:.1f} {cx + 22:.1f} {cy + 84:.1f} '
            f'{cx:.1f} {cy + 132:.1f} C {cx - 22:.1f} {cy + 84:.1f} {cx - 58:.1f} {cy + 48:.1f} '
            f'{cx - 76:.1f} {cy:.1f} C {cx - 68:.1f} {cy - 44:.1f} {cx - 28:.1f} {cy - 76:.1f} '
            f'{cx:.1f} {cy - 128:.1f} Z" fill="none" stroke="#B69150" stroke-width="1.8" stroke-opacity="0.88" />'
        )
    primitive_count += 1
    parts.append("</g>")

    # 5. Architectural coordinate reticle nodes
    parts.append(f'<g class="layer-reticles" stroke="{stroke_main}" fill="none">')
    for nx, ny in ((140, 145), (695, 165), (710, 560), (155, 610)):
        parts.append(f'<circle cx="{nx}" cy="{ny}" r="4" fill="{accent_b}" stroke="none" />')
        parts.append(f'<circle cx="{nx}" cy="{ny}" r="11" stroke-width="0.9" stroke-opacity="0.6" />')
        parts.append(f'<line x1="{nx - 17}" y1="{ny}" x2="{nx + 17}" y2="{ny}" stroke-width="0.7" />')
        parts.append(f'<line x1="{nx}" y1="{ny - 17}" x2="{nx}" y2="{ny + 17}" stroke-width="0.7" />')
        primitive_count += 4
    parts.append("</g>")

    has_brush_filter = (
        "typography" in ctx["directives"]
        or layout == "editorial-serif-spine"
        or any("feibai" in p or "brush" in p or "calligraphy" in p for p in ctx["craft_primitives"])
    )
    brush_filter_markup = (
        '    <filter id="dry-brush-feibai" x="-5%" y="-5%" width="110%" height="110%">\n'
        '      <feTurbulence type="fractalNoise" baseFrequency="0.18" numOctaves="2" result="bristle" />\n'
        '      <feDisplacementMap in="SourceGraphic" in2="bristle" scale="3.2" xChannelSelector="R" yChannelSelector="G" />\n'
        "    </filter>\n"
        if has_brush_filter
        else ""
    )

    svg = (
        '<svg id="procedural-artwork" viewBox="0 0 840 760" role="img" '
        'aria-label="程序化构造星盘与折晶主视觉">\n'
        "  <defs>\n"
        '    <filter id="film-grain" x="0%" y="0%" width="100%" height="100%">\n'
        '      <feTurbulence type="fractalNoise" baseFrequency="0.82" numOctaves="3" stitchTiles="stitch" result="noise" />\n'
        '      <feColorMatrix type="saturate" values="0" in="noise" result="grayNoise" />\n'
        '      <feComponentTransfer in="grayNoise" result="softNoise">\n'
        f'        <feFuncA type="linear" slope="{grain_slope}" />\n'
        "      </feComponentTransfer>\n"
        "    </filter>\n"
        f"{brush_filter_markup}"
        "  </defs>\n"
        + "\n".join("  " + p for p in parts)
        + '\n  <rect x="0" y="0" width="840" height="760" fill="none" stroke="none" filter="url(#film-grain)" pointer-events="none" />\n'
        "</svg>"
    )
    return svg, primitive_count


def _build_deck_emblem_svg(ctx: dict[str, Any]) -> str:
    """Manufacture a crisp >= 30-primitive architectural emblem modulated by subject_contract & genome."""
    palette_polarity = ctx["palette_polarity"]
    cx = 180.0 + ((ctx["axis_seed"] % 9) - 4)
    cy = 180.0 + ((ctx["focal_seed"] % 9) - 4)
    inner_span = 46 + (ctx["asset_seed"] % 16)
    accent = "#00C4FF" if palette_polarity == "cobalt-obsidian" else "#C82348"
    line_col = "#E8ECF6" if palette_polarity != "vermilion-ivory" else "#161920"
    phase = (ctx["seed"] % 36) * 10
    parts: list[str] = []
    for r in (56, 98, 138, 162):
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="none" stroke="{line_col}" '
            'stroke-opacity="0.28" stroke-width="0.9" stroke-dasharray="6 6" />'
        )
    for deg in range(0, 360, 15):
        rad = math.radians(deg + phase)
        r0 = 132.0 if deg % 45 == 0 else 136.0
        r1 = 148.0 if deg % 45 == 0 else 142.0
        parts.append(
            f'<line x1="{cx + r0 * math.cos(rad):.1f}" y1="{cy + r0 * math.sin(rad):.1f}" '
            f'x2="{cx + r1 * math.cos(rad):.1f}" y2="{cy + r1 * math.sin(rad):.1f}" '
            f'stroke="{line_col}" stroke-opacity="0.45" stroke-width="1" />'
        )
    d_arc = _tapered_arc_path(cx, cy, 114.0, -2.2, 0.8, 10.0, steps=24)
    parts.append(f'<path d="{d_arc}" fill="{accent}" fill-opacity="0.88" />')
    parts.append(
        f'<polygon points="{cx:.1f},{cy - inner_span:.1f} {cx + inner_span * 0.8:.1f},{cy:.1f} '
        f'{cx:.1f},{cy + inner_span:.1f} {cx - inner_span * 0.8:.1f},{cy:.1f}" '
        f'fill="{accent}" fill-opacity="0.22" stroke="{accent}" stroke-width="1.4" />'
    )
    parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="{accent}" />')
    return (
        '<svg class="deck-emblem" viewBox="0 0 360 360" width="220" height="220" role="img" aria-label="几何星标">\n'
        + "\n".join("  " + p for p in parts)
        + "\n</svg>"
    )


def _subject_attrs(ctx: dict[str, Any]) -> str:
    prims = ",".join(ctx["craft_primitives"]) if ctx["craft_primitives"] else "procedural_vector"
    return (
        f'data-archetype-id="{html.escape(ctx["archetype_id"])}" '
        f'data-craft-primitives="{html.escape(prims)}" '
        f'data-focal-subject="{html.escape(ctx["focal_subject"])}" '
        f'data-composition-axis="{html.escape(ctx["composition_axis"])}" '
        f'data-authored-asset="{html.escape(ctx["authored_asset"])}"'
    )


def _build_neutral_architectural_grid_svg(ctx: dict[str, Any]) -> tuple[str, int]:
    """Manufacture a neutral Swiss architectural proportion & elevation diagram (>= 48 primitives, zero IP/astrolabe motifs)."""
    esc_title = html.escape(ctx["subject_title"])
    stroke_main = "#111318" if ctx["palette_polarity"] not in ("cobalt-obsidian", "eva-darkroom") else "#F2F5FA"
    accent = "#0B3FD6" if ctx["palette_polarity"] not in ("cobalt-obsidian", "eva-darkroom") else "#00D2FF"
    offset = (ctx["focal_seed"] % 16) - 8
    parts: list[str] = []
    prim = 0

    # Outer architectural proportion frame & golden-section subdivisions
    for rx, ry, rw, rh, op in (
        (60, 56, 720, 648, 0.28),
        (60, 56, 445, 648, 0.18),
        (505, 56, 275, 400, 0.18),
        (505, 456, 275, 248, 0.18),
    ):
        parts.append(
            f'<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" fill="none" stroke="{stroke_main}" stroke-opacity="{op}" stroke-width="1.1" />'
        )
        prim += 1

    # Horizontal & vertical elevation datum lines + vernier ticks
    for idx in range(12):
        gx = 90 + idx * 60
        parts.append(
            f'<line x1="{gx}" y1="56" x2="{gx}" y2="704" stroke="{stroke_main}" stroke-opacity="0.08" stroke-width="1" />'
        )
        parts.append(
            f'<line x1="{gx}" y1="50" x2="{gx}" y2="62" stroke="{stroke_main}" stroke-opacity="0.42" stroke-width="1.1" />'
        )
        prim += 2

    for idx in range(9):
        gy = 104 + idx * 68 + offset * 0.5
        parts.append(
            f'<line x1="60" y1="{gy:.1f}" x2="780" y2="{gy:.1f}" stroke="{stroke_main}" stroke-opacity="0.09" stroke-width="1" />'
        )
        prim += 1

    # Architectural stepped structural elevation bars (modulated by subject seeds)
    bar_heights = [260 + ((ctx["seed"] + i * 37) % 240) for i in range(6)]
    for i, bh in enumerate(bar_heights):
        bx = 108 + i * 62
        by = 664 - bh
        fill_col = accent if i == (ctx["axis_seed"] % 6) else stroke_main
        fill_op = "0.86" if i == (ctx["axis_seed"] % 6) else "0.14"
        parts.append(
            f'<rect x="{bx}" y="{by}" width="42" height="{bh}" fill="{fill_col}" fill-opacity="{fill_op}" stroke="{stroke_main}" stroke-opacity="0.32" stroke-width="1" />'
        )
        prim += 1

    # Diagonal structural sightline + focal proportion marker
    parts.append(
        f'<line x1="60" y1="704" x2="505" y2="56" stroke="{accent}" stroke-opacity="0.55" stroke-width="1.3" stroke-dasharray="6 4" />'
    )
    parts.append(
        f'<circle cx="{505}" cy="{456}" r="6" fill="{accent}" />'
    )
    prim += 2

    svg = (
        f'<svg id="procedural-artwork" viewBox="0 0 840 760" role="img" aria-label="{esc_title} 建筑比例图解" '
        f'data-primitive-count="{prim}" data-neutral-kernel="true">\n  '
        + "\n  ".join(parts)
        + "\n</svg>"
    )
    return svg, prim


def _compile_web_stage(ctx: dict[str, Any], kernel_css: str, tactile_css: str) -> str:
    esc_title = html.escape(ctx["subject_title"])
    palette = ctx["palette_polarity"]
    layout = ctx["layout_variant"]
    motion = ctx["motion_profile"]
    directives = ctx["directives"]
    if ctx.get("neutral_kernel_mode"):
        svg_markup, prim_count = _build_neutral_architectural_grid_svg(ctx)
        nav_labels = ("比例网格与版面层级", "主次留白与阅读动线", "基准标尺与对照轴")
    else:
        svg_markup, prim_count = _build_procedural_astrolabe_svg(ctx)
        nav_labels = ("星盘构造与套印层", "折晶棱面与光轨场", "坐标标尺与测绘轴")

    if palette == "eva-darkroom":
        bg_solid = "#09060D"
        bg_grad = "radial-gradient(circle at 62% 42%, #240912 0%, #0D0812 56%, #060409 100%)"
        fg_main = "#F6F1E7"
        fg_soft = "#DDD4C6"
        accent_btn = "#C81D2B"
        accent_line = "#F2A922"
        particle_rgba = "rgba(217, 30, 42, 0.36)"
        title_class = "title-monolith halation-title-dark"
    elif palette == "cobalt-obsidian":
        bg_solid = "#090B10"
        bg_grad = "radial-gradient(circle at 36% 44%, #111622 0%, #090B10 62%, #05060A 100%)"
        fg_main = "#F5F7FC"
        fg_soft = "#C9D3E6"
        accent_btn = "#003CE6"
        accent_line = "#00D2FF"
        particle_rgba = "rgba(0, 210, 255, 0.34)"
        title_class = "title-monolith halation-title-dark"
    elif palette == "vermilion-ivory":
        bg_solid = "#F4F5F8"
        bg_grad = "linear-gradient(180deg, #FFFFFF 0%, #F4F5F8 100%)"
        fg_main = "#111318"
        fg_soft = "#3A4250"
        accent_btn = "#123E73"
        accent_line = "#123E73"
        particle_rgba = "rgba(18, 62, 115, 0.24)"
        title_class = "title-monolith halation-title"
    else:
        bg_solid = "#FAFAFA" if layout == "frameless-crystal-centerpiece" else "#F6F7F9"
        bg_grad = (
            "linear-gradient(180deg, #FFFFFF 0%, #FAFAFA 100%)"
            if layout == "frameless-crystal-centerpiece"
            else "linear-gradient(180deg, #FFFFFF 0%, #F6F7F9 100%)"
        )
        fg_main = "#111318"
        fg_soft = "#3E4552"
        accent_btn = "#0B3FD6"
        accent_line = "#0B3FD6"
        particle_rgba = "rgba(11, 63, 214, 0.24)"
        title_class = "title-monolith halation-title"

    if layout == "eva-optical-darkroom":
        grid_cols = "minmax(280px, 0.90fr) minmax(0, 1.10fr)"
        art_order = "2"
        axis_order = "1"
        cta_class = "sculpted-chamfer-cta stage-cta"
        title_extra_css = "letter-spacing: -0.04em;"
    elif layout == "frameless-crystal-centerpiece":
        grid_cols = "minmax(0, 1.16fr) minmax(270px, 0.84fr)"
        art_order = "1"
        axis_order = "2"
        cta_class = "sculpted-diamond-cta stage-cta"
        title_extra_css = "font-weight: 500;"
    elif layout == "oblique-right-artwork":
        grid_cols = "minmax(280px, 0.84fr) minmax(0, 1.16fr)"
        art_order = "2"
        axis_order = "1"
        cta_class = "sculpted-chamfer-cta stage-cta"
        title_extra_css = ""
    elif layout == "asymmetric-left-artwork":
        grid_cols = "minmax(0, 1.24fr) minmax(260px, 0.76fr)"
        art_order = "1"
        axis_order = "2"
        cta_class = "sculpted-diamond-cta stage-cta"
        title_extra_css = ""
    elif layout == "editorial-serif-spine":
        grid_cols = "minmax(0, 1.04fr) minmax(290px, 0.96fr)"
        art_order = "1"
        axis_order = "2"
        cta_class = "sculpted-chamfer-cta stage-cta"
        title_extra_css = "filter: url(#dry-brush-feibai);"
    else:
        grid_cols = "minmax(0, 1.12fr) minmax(270px, 0.88fr)"
        art_order = "1"
        axis_order = "2"
        cta_class = "sculpted-diamond-cta stage-cta"
        title_extra_css = "filter: url(#dry-brush-feibai);" if "typography" in directives else ""

    anchor_plate_html = ""
    if ctx["primary_anchor"] and ctx["primary_sha"]:
        enc_src = encode_rel_asset_url(ctx["primary_anchor"])
        if enc_src:
            sha_attr = html.escape(ctx["primary_sha"])
            anchor_plate_html = (
                f'<figure class="anchor-vignette" data-anchor-slot="primary">'
                f'<img src="{html.escape(enc_src)}" alt="{esc_title}" data-anchor-sha256="{sha_attr}" />'
                '<span class="anchor-veil" aria-hidden="true"></span>'
                "</figure>"
            )

    speed_mult = "1.45" if motion == "kinetic-flock" else ("0.7" if motion == "precision-vernier" else "0.95")
    particle_count = 36 if motion == "kinetic-flock" else 24
    clean_focus = _clean_semantic_phrase(ctx["focal_subject"]) or "核心空间关系"
    lead_copy = f"围绕「{ctx['subject_title'][:12]}」的{clean_focus[:10]}展开交互观测。"
    telemetry_text = f"{ctx['subject_title'][:14]} · 实时视图"[:36]
    directives_attr = html.escape(",".join(directives) if directives else "default")

    return f"""<!doctype html>
<html lang="zh-CN" data-palette-polarity="{html.escape(palette)}" data-layout-variant="{html.escape(layout)}" data-motion-profile="{html.escape(motion)}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{esc_title}</title>
<style>
{kernel_css}
{tactile_css}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0;
  min-height: 100dvh;
  background-color: {bg_solid};
  background-image: {bg_grad};
  color: {fg_main};
  font-family: var(--font-sans-ui);
  font-size: 16px;
  line-height: 1.55;
  overflow-x: hidden;
}}
#ambient-flock {{
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 0;
}}
main#stage-root {{
  position: relative;
  z-index: 1;
  min-height: 100dvh;
  width: 100%;
  padding: clamp(24px, 4vw, 56px) clamp(20px, 5vw, 72px) 64px;
  display: grid;
  grid-template-columns: {grid_cols};
  align-items: center;
  gap: clamp(20px, 4vw, 56px);
}}
figure.artwork-well {{
  order: {art_order};
  margin: 0;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
}}
#procedural-artwork {{
  width: min(100%, 620px);
  height: auto;
  overflow: visible;
  filter: drop-shadow(0 18px 34px rgba(18, 60, 155, 0.10));
  transition: transform 640ms var(--craft-ease-stage);
}}
figure.anchor-vignette {{
  position: absolute;
  right: 4%;
  bottom: 4%;
  margin: 0;
  width: clamp(96px, 14vw, 152px);
  aspect-ratio: 16 / 10;
  clip-path: polygon(10px 0%, 100% 0%, calc(100% - 10px) 100%, 0% 100%);
  overflow: hidden;
  opacity: 0.88;
}}
figure.anchor-vignette img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}}
.anchor-veil {{
  position: absolute;
  inset: 0;
  background: linear-gradient(135deg, rgba(15, 22, 38, 0.14) 0%, rgba(15, 22, 38, 0.42) 100%);
  pointer-events: none;
}}
section.curatorial-axis {{
  order: {axis_order};
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 22px;
  min-width: 0;
}}
h1.title-monolith {{
  margin: 0;
  font-family: var(--font-display-cn);
  font-size: clamp(50px, 5.2vw, 76px);
  line-height: 1.06;
  letter-spacing: -0.02em;
  color: {fg_main};
  overflow-wrap: anywhere;
  {title_extra_css}
}}
p.lead-line {{
  margin: 0;
  max-width: 28ch;
  font-size: 16px;
  color: {fg_soft};
}}
.leader-menu {{ border-top-color: {accent_line}; }}
.leader-link:hover,
.leader-link[aria-pressed="true"] {{ color: {accent_line}; }}
.leader-link:hover::before,
.leader-link[aria-pressed="true"]::before {{ background: {accent_line}; }}
.stage-cta {{ background: {accent_btn}; }}
footer.corner-telemetry {{
  position: fixed;
  left: 24px;
  bottom: 18px;
  z-index: 2;
  color: {fg_soft};
  margin: 0;
}}
@media (max-width: 960px) {{
  main#stage-root {{
    grid-template-columns: minmax(0, 1fr);
    padding-bottom: 68px;
  }}
  figure.artwork-well {{ order: 1; }}
  section.curatorial-axis {{ order: 2; }}
}}
</style>
</head>
<body>
<canvas id="ambient-flock" aria-hidden="true"></canvas>
<main id="stage-root" data-primary-stage="true" data-kept-directives="{directives_attr}" {_subject_attrs(ctx)}>
  <figure class="artwork-well">
    {svg_markup}
    {anchor_plate_html}
  </figure>
  <section class="curatorial-axis" aria-label="展陈交互导览">
    <h1 class="{title_class}">{esc_title}</h1>
    <p class="lead-line">{html.escape(lead_copy)}</p>
    <nav class="leader-menu" aria-label="视图章节">
      <button type="button" class="leader-link" aria-pressed="true" data-angle="0">{nav_labels[0]}</button>
      <button type="button" class="leader-link" aria-pressed="false" data-angle="24">{nav_labels[1]}</button>
    </nav>
    <button type="button" class="{cta_class}" id="enter-stage-btn">进入空间展映</button>
  </section>
</main>
<footer class="corner-telemetry" data-corner-telemetry="true">{html.escape(telemetry_text)}</footer>
<script>
(() => {{
  const canvas = document.getElementById("ambient-flock");
  const ctx = canvas.getContext("2d");
  const art = document.getElementById("procedural-artwork");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const speed = {speed_mult};
  let w = 0;
  let h = 0;
  let mx = -999;
  let my = -999;
  let active = !reduced;
  const items = Array.from({{ length: {particle_count} }}, (_, i) => ({{
    x: ((i * 113 + {ctx["focal_seed"] % 97}) % 1200) + 60,
    y: ((i * 67 + {ctx["axis_seed"] % 83}) % 720) + 40,
    vx: Math.cos(i * 0.85) * 0.55 * speed,
    vy: Math.sin(i * 1.15) * 0.45 * speed,
    sz: 3.6 + (i % 4) * 1.3
  }}));
  function resize() {{
    w = canvas.width = Math.max(window.innerWidth, 320);
    h = canvas.height = Math.max(window.innerHeight, 320);
  }}
  resize();
  window.addEventListener("resize", resize);
  window.addEventListener("pointermove", (e) => {{ mx = e.clientX; my = e.clientY; }}, {{ passive: true }});
  document.addEventListener("visibilitychange", () => {{ active = !document.hidden && !reduced; if (active) requestAnimationFrame(draw); }});
  function draw() {{
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "{particle_rgba}";
    ctx.lineWidth = 1.2;
    for (const p of items) {{
      if (active) {{
        const dx = p.x - mx;
        const dy = p.y - my;
        const d2 = dx * dx + dy * dy;
        if (d2 < 18000 && d2 > 1) {{
          const inv = 1 / Math.sqrt(d2);
          p.vx += dx * inv * 0.22 * speed;
          p.vy += dy * inv * 0.22 * speed;
        }}
        p.vx *= 0.986;
        p.vy *= 0.986;
        p.x = (p.x + p.vx + w) % w;
        p.y = (p.y + p.vy + h) % h;
      }}
      const ang = Math.atan2(p.vy, p.vx);
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.moveTo(p.sz * 1.4, 0);
      ctx.lineTo(-p.sz, -p.sz * 0.65);
      ctx.lineTo(-p.sz * 0.4, 0);
      ctx.lineTo(-p.sz, p.sz * 0.65);
      ctx.closePath();
      ctx.stroke();
      ctx.restore();
    }}
    if (active) requestAnimationFrame(draw);
  }}
  draw();
  const links = [...document.querySelectorAll(".leader-link")];
  links.forEach((btn) => {{
    btn.addEventListener("click", () => {{
      links.forEach((b) => b.setAttribute("aria-pressed", "false"));
      btn.setAttribute("aria-pressed", "true");
      if (art) art.style.transform = `rotate(${{btn.dataset.angle || "0"}}deg)`;
    }});
  }});
  const cta = document.getElementById("enter-stage-btn");
  let step = 0;
  if (cta) {{
    cta.addEventListener("click", () => {{
      step = (step + 1) % links.length;
      links[step].click();
    }});
  }}
}})();
</script>
</body>
</html>
"""


def _build_eight_states_strip() -> str:
    """Emit all 8 Persona-A interactive states (default/hover/focus-visible/active/disabled/loading/empty/error)."""
    return """
      <section class="eight-states-bar" aria-label="交互状态切换自检">
        <div class="states-controls" role="group" aria-label="控件交互态">
          <button type="button" class="btn-action" data-state="default">常规操作</button>
          <button type="button" class="btn-action is-hover-preview" data-state="hover">悬停反馈</button>
          <button type="button" class="btn-action is-focus-preview" data-state="focus-visible">键盘聚焦</button>
          <button type="button" class="btn-action" data-state="active" aria-pressed="true">激活锁定</button>
          <button type="button" class="btn-action" data-state="disabled" disabled>受限禁用</button>
        </div>
        <div class="states-controls states-triggers-row" role="group" aria-label="系统反馈态">
          <button type="button" class="btn-action state-trigger" data-target-state="loading">加载态</button>
          <button type="button" class="btn-action state-trigger" data-target-state="empty">空结果态</button>
          <button type="button" class="btn-action state-trigger" data-target-state="error">异常态</button>
        </div>
        <div id="live-state-banner" class="state-banner" data-state="loading" role="status" aria-live="polite" hidden>
          正在同步通道数据…
        </div>
        <div id="empty-state-banner" class="state-banner" data-state="empty" hidden>
          当前条件下暂无匹配记录，可清空检索词恢复。
        </div>
        <div id="error-state-banner" class="state-banner" data-state="error" role="alert" hidden>
          通道校验超时，请检查连接后重试。
        </div>
      </section>
"""


def _compile_app_ui(ctx: dict[str, Any], kernel_css: str, tactile_css: str) -> str:
    """Compile 5 distinct, domain-authentic interactive surfaces for UI_REC_01..05 ([A7])."""
    esc_title = html.escape(ctx["subject_title"])
    recipe_id = ctx["chosen_recipe"] or "UI_REC_01_curatorial_triage_workbench"
    palette = ctx["palette_polarity"]
    layout = ctx["layout_variant"]
    directives = ctx["directives"]
    directives_attr = html.escape(",".join(directives) if directives else "default")

    is_rec02 = "UI_REC_02" in recipe_id
    is_rec03 = "UI_REC_03" in recipe_id
    is_rec04 = "UI_REC_04" in recipe_id
    is_rec05 = "UI_REC_05" in recipe_id

    is_dark = palette in ("cobalt-obsidian", "eva-darkroom") or is_rec02 or is_rec03
    theme_attr = ' data-theme="dark"' if is_dark else ""
    min_ratio_str = f"{ctx['min_stage_ratio']:.2f}"

    anchor_preview = ""
    if ctx["primary_anchor"] and ctx["primary_sha"]:
        enc_src = encode_rel_asset_url(ctx["primary_anchor"])
        if enc_src:
            sha_attr = html.escape(ctx["primary_sha"])
            anchor_preview = (
                '<figure class="anchor-swatch" style="margin:12px 0 0;">'
                f'<img src="{html.escape(enc_src)}" alt="{esc_title}" data-anchor-sha256="{sha_attr}" '
                'style="width:100%;max-width:156px;height:88px;object-fit:cover;display:block;border:1px solid var(--border-hairline);" />'
                '<figcaption class="caption" style="margin-top:6px;font-size:13px;color:var(--fg-muted);">视觉参考母本</figcaption>'
                "</figure>"
            )

    rail_px = (
        168 + (ctx["axis_seed"] % 18)
        if (is_rec02 or is_rec05)
        else (182 + (ctx["axis_seed"] % 22) if is_rec03 else 190 + (ctx["axis_seed"] % 26))
    )
    rail_width = f"{rail_px}px"
    ledger_fr = f"{1.20 + (ctx['axis_seed'] % 28) * 0.01:.2f}fr"
    axis_flipped = layout in ("oblique-right-artwork", "eva-optical-darkroom") or ("right" in ctx["composition_axis"].lower())
    grid_tpl = f"minmax(0, 1fr) {rail_width}" if axis_flipped else f"{rail_width} minmax(0, 1fr)"
    grid_areas = '"result_stage filter_rail"' if axis_flipped else '"filter_rail result_stage"'

    prim_bar_count = max(3, min(len(ctx["craft_primitives"]), 8))
    calibrator_svg = (
        '<svg class="craft-calibrator" width="76" height="20" viewBox="0 0 76 20" aria-hidden="true">'
        + "".join(
            f'<rect x="{4 + i * 9}" y="{3 + ((ctx["genome_seed"] + i * 5) % 8)}" width="4" '
            f'height="{15 - ((ctx["genome_seed"] + i * 5) % 8)}" fill="var(--accent)" />'
            for i in range(prim_bar_count)
        )
        + "</svg>"
    )

    base_metric = 120 + (ctx["focal_seed"] % 80)
    delta_seed = (ctx["asset_seed"] % 17) + 3
    drawer_aside_html = ""
    drawer_css_extra = ""

    # Build distinct rail + primary stage + JS per executable pack ([A7])
    if is_rec02:
        rail_inner = f"""
      <h2 style="margin:0;font-size:18px;">触发与通道</h2>
      <div style="display:flex;flex-direction:column;gap:8px;">
        <button type="button" class="btn-action ch-toggle" data-ch="1" aria-pressed="true">CH1 载波</button>
        <button type="button" class="btn-action ch-toggle" data-ch="2" aria-pressed="true">CH2 包络</button>
      </div>
      <label for="timebase-slider" style="font-size:16px;">时基倍频</label>
      <input id="timebase-slider" type="range" class="tactile-slider" min="10" max="120" value="{45 + (ctx['axis_seed'] % 30)}" />
      {anchor_preview}
"""
        stage_inner = f"""
      <section class="scope-readout-strip" style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-bottom:1px solid var(--border-hairline);margin:16px 0;">
        <div style="padding:12px 16px 12px 0;border-right:1px solid var(--border-hairline);">
          <span class="meta-compact" style="color:var(--fg-muted);">主载波频率</span>
          <strong id="freq-readout" class="latin-num" style="display:block;font-size:42px;line-height:1.05;">{base_metric}.4 kHz</strong>
        </div>
        <div style="padding:12px 16px;border-right:1px solid var(--border-hairline);">
          <span class="meta-compact" style="color:var(--fg-muted);">峰峰值电压</span>
          <strong class="latin-num" style="display:block;font-size:24px;margin-top:6px;">3.{delta_seed:02d} Vpp</strong>
        </div>
        <div style="padding:12px 16px;">
          <span class="meta-compact" style="color:var(--fg-muted);">触发锁定</span>
          <strong class="latin-num" style="display:block;font-size:24px;margin-top:6px;">上升沿 0.8V</strong>
        </div>
      </section>
      <section class="scope-bay" aria-label="实时双通道示波窗口">
        <canvas id="telemetry-scope" width="820" height="220" style="width:100%;height:220px;display:block;background:var(--bg-subtle);border:1px solid var(--border-hairline);"></canvas>
      </section>
"""
        pack_js = f"""
  const scope = document.getElementById("telemetry-scope");
  const slider = document.getElementById("timebase-slider");
  const freqEl = document.getElementById("freq-readout");
  let ch1On = true, ch2On = true;
  function renderScope() {{
    if (!scope) return;
    const sctx = scope.getContext("2d");
    const w = scope.width, h = scope.height;
    const mult = (slider ? Number(slider.value) : 50) / 50;
    sctx.clearRect(0, 0, w, h);
    sctx.strokeStyle = "rgba(107, 167, 222, 0.20)";
    sctx.lineWidth = 1;
    for (let x = 0; x < w; x += 52) {{ sctx.beginPath(); sctx.moveTo(x, 0); sctx.lineTo(x, h); sctx.stroke(); }}
    for (let y = 0; y < h; y += 44) {{ sctx.beginPath(); sctx.moveTo(0, y); sctx.lineTo(w, y); sctx.stroke(); }}
    if (ch1On) {{
      sctx.strokeStyle = "#66CCEE";
      sctx.lineWidth = 2.2;
      sctx.beginPath();
      for (let x = 0; x < w; x++) {{
        const y = h * 0.45 + Math.sin(x * 0.028 * mult + {ctx['focal_seed'] % 7}) * 52 * Math.cos(x * 0.004);
        if (x === 0) sctx.moveTo(x, y); else sctx.lineTo(x, y);
      }}
      sctx.stroke();
    }}
    if (ch2On) {{
      sctx.strokeStyle = "#EE7788";
      sctx.lineWidth = 1.8;
      sctx.beginPath();
      for (let x = 0; x < w; x++) {{
        const y = h * 0.58 + Math.cos(x * 0.018 * mult) * 34;
        if (x === 0) sctx.moveTo(x, y); else sctx.lineTo(x, y);
      }}
      sctx.stroke();
    }}
    if (freqEl) freqEl.textContent = `${{({base_metric} * mult).toFixed(1)}} kHz`;
  }}
  renderScope();
  if (slider) slider.addEventListener("input", renderScope);
  document.querySelectorAll(".ch-toggle").forEach((btn) => {{
    btn.addEventListener("click", () => {{
      const next = btn.getAttribute("aria-pressed") !== "true";
      btn.setAttribute("aria-pressed", String(next));
      if (btn.dataset.ch === "1") ch1On = next; else ch2On = next;
      renderScope();
    }});
  }});
"""
    elif is_rec03:
        rail_inner = f"""
      <h2 style="margin:0;font-size:18px;">指令工作区</h2>
      <p style="margin:0;font-size:16px;color:var(--fg-secondary);">上下方向键移动，回车执行动作。</p>
      <div class="meta-compact">唤出：<kbd>Ctrl+K</kbd></div>
      <div class="meta-compact">确认：<kbd>Enter</kbd></div>
      {anchor_preview}
"""
        stage_inner = f"""
      <section class="launcher-deck" style="display:grid;grid-template-columns:minmax(0,1.25fr) minmax(220px,0.85fr);gap:20px;margin:18px 0;">
        <div class="launcher-palette" style="border:1px solid var(--border-strong);background:var(--bg-panel);padding:14px;">
          <label for="command-input" class="meta-compact" style="display:block;margin-bottom:6px;color:var(--fg-muted);">输入指令或简称</label>
          <input id="command-input" type="search" class="rail-input" placeholder="搜指令名称" autocomplete="off" />
          <ul id="command-list" role="listbox" aria-label="可执行指令列表" style="list-style:none;margin:12px 0 0;padding:0;display:flex;flex-direction:column;gap:6px;">
            <li role="option" class="cmd-option" data-cmd="build-specimen" data-desc="编译当前媒介的零外链独立页面并校验哈希" aria-selected="true" tabindex="0">
              <span>编译当前媒介成品</span><kbd>Alt+1</kbd>
            </li>
            <li role="option" class="cmd-option" data-cmd="run-geometry-gate" data-desc="在三组视口下测量真实几何边界与字阶对比度" aria-selected="false" tabindex="-1">
              <span>运行几何门禁核查</span><kbd>Alt+2</kbd>
            </li>
            <li role="option" class="cmd-option" data-cmd="sync-anchor-digest" data-desc="比对实盘图像字节摘要并刷新绑定槽位" aria-selected="false" tabindex="-1">
              <span>校验实盘图像摘要</span><kbd>Alt+3</kbd>
            </li>
            <li role="option" class="cmd-option" data-cmd="export-bundle" data-desc="打包离线字体与无外链静态交付目录" aria-selected="false" tabindex="-1">
              <span>导出离线交付包</span><kbd>Alt+4</kbd>
            </li>
          </ul>
        </div>
        <aside id="command-preview" aria-label="指令执行预览" style="border:1px solid var(--border-hairline);background:var(--bg-subtle);padding:16px;">
          <span class="meta-compact" style="color:var(--fg-muted);">累计调度次数</span>
          <strong id="cmd-exec-count" class="latin-num" style="display:block;font-size:42px;line-height:1.05;margin:4px 0 12px;">{delta_seed}</strong>
          <h2 id="cmd-preview-title" style="margin:0 0 8px;font-size:20px;">编译当前媒介成品</h2>
          <p id="cmd-preview-desc" style="margin:0 0 14px;font-size:16px;color:var(--fg-secondary);">编译当前媒介的零外链独立页面并校验哈希</p>
          <button type="button" class="btn-action" id="cmd-run-btn" aria-pressed="true">立即执行指令</button>
        </aside>
      </section>
"""
        pack_js = """
  const cmdInput = document.getElementById("command-input");
  const cmdItems = [...document.querySelectorAll("#command-list .cmd-option")];
  const prevTitle = document.getElementById("cmd-preview-title");
  const prevDesc = document.getElementById("cmd-preview-desc");
  const execCountEl = document.getElementById("cmd-exec-count");
  const runBtn = document.getElementById("cmd-run-btn");
  const emptyBanner = document.getElementById("empty-state-banner");
  let activeIdx = 0;

  function visibleCmds() {
    return cmdItems.filter((li) => li.style.display !== "none");
  }
  function selectCmd(targetLi) {
    if (!targetLi) return;
    cmdItems.forEach((li) => {
      const sel = li === targetLi;
      li.setAttribute("aria-selected", String(sel));
      li.tabIndex = sel ? 0 : -1;
    });
    if (prevTitle) prevTitle.textContent = targetLi.querySelector("span").textContent;
    if (prevDesc) prevDesc.textContent = targetLi.dataset.desc || "";
  }
  function execActive() {
    if (execCountEl) execCountEl.textContent = String(Number(execCountEl.textContent || "0") + 1);
  }
  cmdItems.forEach((li) => li.addEventListener("click", () => { selectCmd(li); }));
  if (runBtn) runBtn.addEventListener("click", execActive);
  if (cmdInput) {
    cmdInput.addEventListener("input", () => {
      const q = cmdInput.value.trim().toLowerCase();
      cmdItems.forEach((li) => {
        li.style.display = !q || li.textContent.toLowerCase().includes(q) ? "" : "none";
      });
      const vis = visibleCmds();
      if (emptyBanner) emptyBanner.hidden = vis.length > 0;
      if (vis.length > 0) { activeIdx = 0; selectCmd(vis[0]); }
    });
    cmdInput.addEventListener("keydown", (ev) => {
      const vis = visibleCmds();
      if (!vis.length) return;
      if (ev.key === "ArrowDown") { ev.preventDefault(); activeIdx = (activeIdx + 1) % vis.length; selectCmd(vis[activeIdx]); }
      else if (ev.key === "ArrowUp") { ev.preventDefault(); activeIdx = (activeIdx - 1 + vis.length) % vis.length; selectCmd(vis[activeIdx]); }
      else if (ev.key === "Enter") { ev.preventDefault(); execActive(); }
      else if (ev.key === "Escape") { cmdInput.value = ""; cmdInput.dispatchEvent(new Event("input")); }
    });
  }
"""
    elif is_rec04:
        s1 = 18 + (ctx["focal_seed"] % 24)
        s2 = 12 + (ctx["axis_seed"] % 22)
        s3 = 26 + (ctx["asset_seed"] % 20)
        rail_inner = f"""
      <h2 style="margin:0;font-size:18px;">实验批次筛选</h2>
      <label for="ledger-search" style="font-size:16px;">检索批次</label>
      <input id="ledger-search" type="search" class="rail-input" placeholder="检索实验组" />
      <div class="meta-compact">支持按数值列升降序重排</div>
      {anchor_preview}
"""
        stage_inner = f"""
      <section class="taste-ledger-strip" aria-label="瑞士高密实验总览">
        <div class="taste-hero-stat">
          <strong class="latin-num">{base_metric}.8%</strong>
          <span style="display:block;margin-top:6px;font-size:16px;color:var(--fg-secondary);">跨批次收敛中位效率</span>
        </div>
        <dl class="taste-secondary-rail">
          <div class="taste-metric-row"><dt class="meta-compact">有效样本组</dt><dd class="latin-num">4 组</dd></div>
          <div class="taste-metric-row"><dt class="meta-compact">置信区间</dt><dd class="latin-num">99.2%</dd></div>
          <div class="taste-metric-row"><dt class="meta-compact">基线偏差</dt><dd class="latin-num">0.{delta_seed:02d}%</dd></div>
        </dl>
      </section>
      <div style="overflow-x:auto;max-width:100%;">
        <table id="swiss-ledger" class="hairline-table">
          <thead>
            <tr>
              <th>批次编号</th>
              <th>实验对照项</th>
              <th>趋势微图</th>
              <th><button type="button" class="sort-btn" data-sort-col="throughput" aria-sort="descending">吞吐均值 ↓</button></th>
              <th><button type="button" class="sort-btn" data-sort-col="gain" aria-sort="none">收敛增益 ↕</button></th>
            </tr>
          </thead>
          <tbody id="ledger-rows">
            <tr data-throughput="94.6" data-gain="18.4">
              <td class="latin-num">EXP-01</td><td>多尺度稀疏注意力组</td>
              <td><svg class="sparkline" viewBox="0 0 88 26" width="88" height="26" role="img" aria-label="上升趋势"><polyline fill="none" stroke="var(--accent)" stroke-width="1.8" points="2,22 24,{s1 % 20 + 4} 48,11 86,4" /><circle cx="86" cy="4" r="2.5" fill="var(--accent)" /></svg></td>
              <td class="latin-num" data-numeric="true">94.6</td><td class="latin-num" data-numeric="true">+18.4%</td>
            </tr>
            <tr data-throughput="81.2" data-gain="9.1">
              <td class="latin-num">EXP-02</td><td>基线均匀采样对照组</td>
              <td><svg class="sparkline" viewBox="0 0 88 26" width="88" height="26" role="img" aria-label="平稳趋势"><polyline fill="none" stroke="var(--fg-muted)" stroke-width="1.6" points="2,18 28,{s2 % 18 + 5} 56,15 86,13" /><circle cx="86" cy="13" r="2.5" fill="var(--fg-muted)" /></svg></td>
              <td class="latin-num" data-numeric="true">81.2</td><td class="latin-num" data-numeric="true">+9.1%</td>
            </tr>
            <tr data-throughput="98.1" data-gain="24.7">
              <td class="latin-num">EXP-03</td><td>双阶段量化蒸馏组</td>
              <td><svg class="sparkline" viewBox="0 0 88 26" width="88" height="26" role="img" aria-label="高增益趋势"><polyline fill="none" stroke="var(--accent-ok)" stroke-width="1.8" points="2,23 30,{s3 % 16 + 6} 58,8 86,3" /><circle cx="86" cy="3" r="2.5" fill="var(--accent-ok)" /></svg></td>
              <td class="latin-num" data-numeric="true">98.1</td><td class="latin-num" data-numeric="true">+24.7%</td>
            </tr>
          </tbody>
        </table>
      </div>
"""
        pack_js = """
  const tbody = document.getElementById("ledger-rows");
  const sortBtns = [...document.querySelectorAll(".sort-btn")];
  const ledgerSearch = document.getElementById("ledger-search");
  const emptyBanner = document.getElementById("empty-state-banner");

  sortBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const col = btn.dataset.sortCol || "throughput";
      const asc = btn.getAttribute("aria-sort") === "descending";
      sortBtns.forEach((b) => b.setAttribute("aria-sort", "none"));
      btn.setAttribute("aria-sort", asc ? "ascending" : "descending");
      const rows = [...tbody.querySelectorAll("tr")];
      rows.sort((a, b) => {
        const va = parseFloat(a.dataset[col] || "0");
        const vb = parseFloat(b.dataset[col] || "0");
        return asc ? va - vb : vb - va;
      });
      rows.forEach((r) => tbody.appendChild(r));
    });
  });
  if (ledgerSearch) {
    ledgerSearch.addEventListener("input", () => {
      const q = ledgerSearch.value.trim().toLowerCase();
      let shown = 0;
      [...tbody.querySelectorAll("tr")].forEach((tr) => {
        const hit = !q || tr.textContent.toLowerCase().includes(q);
        tr.style.display = hit ? "" : "none";
        if (hit) shown += 1;
      });
      if (emptyBanner) emptyBanner.hidden = shown > 0;
    });
  }
"""
    elif is_rec05:
        init_val = 58 + (ctx["focal_seed"] % 28)
        hud_task_blob = f"{ctx['raw_task']} {ctx['subject_title']}"
        is_quota_hud = bool(
            re.search(r"quota|token|limit|pool|rate|window|额度|配额|槽位|余量|账号|速率|窗口", hud_task_blob, re.IGNORECASE)
        ) and not bool(re.search(r"audio|音频|监听|声场|混音", hud_task_blob, re.IGNORECASE))
        if is_quota_hud:
            preset_a_lbl, preset_a_val = "日常配额池", "76"
            preset_b_lbl, preset_b_val = "峰值预留池", "92"
            dial_caption = "窗口配额环"
            readout_label = "剩余可用配额余量"
            unit_suffix = "%"
            slider_label = "配额预警阈值滑轨"
            stepper_label = "并发配额槽："
            step_options = ["2 槽", "4 槽", "8 槽", "16 槽"]
        else:
            preset_a_lbl, preset_a_val = "静谧监听", "72"
            preset_b_lbl, preset_b_val = "全功率场", "90"
            dial_caption = "相位阻尼环"
            readout_label = "主声场增益读数"
            unit_suffix = " dB"
            slider_label = "连续阻尼滑轨"
            stepper_label = "采样步进："
            step_options = ["44.1 kHz", "48 kHz", "96 kHz", "192 kHz"]

        init_step_text = step_options[1]
        step_options_js = json.dumps(step_options, ensure_ascii=False)
        rail_inner = f"""
      <h2 style="margin:0;font-size:18px;">模式切换</h2>
      <div style="display:flex;flex-direction:column;gap:8px;">
        <button type="button" class="btn-action hud-preset" data-preset="{preset_a_val}" aria-pressed="true">{preset_a_lbl}</button>
        <button type="button" class="btn-action hud-preset" data-preset="{preset_b_val}" aria-pressed="false">{preset_b_lbl}</button>
      </div>
      {anchor_preview}
"""
        dial_ticks = "".join(
            f'<line x1="{90 + 68 * math.cos(math.radians(d)):.1f}" y1="{90 + 68 * math.sin(math.radians(d)):.1f}" '
            f'x2="{90 + 76 * math.cos(math.radians(d)):.1f}" y2="{90 + 76 * math.sin(math.radians(d)):.1f}" '
            'stroke="var(--border-strong)" stroke-width="1" />'
            for d in range(0, 360, 15)
        )
        stage_inner = f"""
      <section class="frameless-hud-grid" style="display:grid;grid-template-columns:{184 + (ctx['axis_seed'] % 20)}px minmax(0,1fr);gap:28px;align-items:center;padding:18px 0;border-bottom:1px solid var(--border-hairline);">
        <figure style="margin:0;display:flex;flex-direction:column;align-items:center;gap:8px;">
          <svg id="hud-dial-svg" viewBox="0 0 180 180" width="168" height="168" role="img" aria-label="{dial_caption}">
            <circle cx="90" cy="90" r="78" fill="none" stroke="var(--border-hairline)" stroke-width="1" />
            {dial_ticks}
            <circle cx="90" cy="90" r="52" fill="none" stroke="var(--accent)" stroke-width="2" stroke-dasharray="{200 + (ctx['asset_seed'] % 35)} 90" />
            <g id="hud-needle" transform="rotate({init_val * 2 - 90} 90 90)">
              <polygon points="90,26 96,90 90,104 84,90" fill="var(--accent-vermilion)" />
            </g>
            <circle cx="90" cy="90" r="5" fill="var(--fg-primary)" />
          </svg>
          <figcaption class="caption" style="font-size:13px;color:var(--fg-muted);">{dial_caption}</figcaption>
        </figure>
        <div style="display:flex;flex-direction:column;gap:18px;min-width:0;">
          <div>
            <span class="meta-compact" style="color:var(--fg-muted);">{readout_label}</span>
            <strong id="hud-main-val" class="latin-num" style="display:block;font-size:42px;line-height:1.05;">{init_val}{unit_suffix}</strong>
          </div>
          <div>
            <label for="gain-slider" style="display:block;margin-bottom:6px;font-size:16px;">{slider_label}</label>
            <input id="gain-slider" type="range" class="tactile-slider" min="10" max="100" value="{init_val}" />
          </div>
          <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
            <span style="font-size:16px;">{stepper_label}</span>
            <button type="button" class="btn-action stepper-dec" id="stepper-dec" aria-label="减小档位">&lt;</button>
            <strong id="stepper-val" class="latin-num" style="font-size:18px;min-width:64px;text-align:center;">{init_step_text}</strong>
            <button type="button" class="btn-action stepper-inc" id="stepper-inc" aria-label="增大档位">&gt;</button>
          </div>
        </div>
      </section>
"""
        pack_js = f"""
  const gainSlider = document.getElementById("gain-slider");
  const mainVal = document.getElementById("hud-main-val");
  const needle = document.getElementById("hud-needle");
  const rates = {step_options_js};
  const unitSuffix = {json.dumps(unit_suffix, ensure_ascii=False)};
  let rateIdx = 1;
  const stepVal = document.getElementById("stepper-val");

  function setGain(v) {{
    const num = Math.max(10, Math.min(100, Number(v) || 60));
    if (gainSlider) gainSlider.value = String(num);
    if (mainVal) mainVal.textContent = `${{num}}${{unitSuffix}}`;
    if (needle) needle.setAttribute("transform", `rotate(${{num * 2 - 90}} 90 90)`);
  }}
  if (gainSlider) gainSlider.addEventListener("input", () => setGain(gainSlider.value));
  document.querySelectorAll(".hud-preset").forEach((b) => {{
    b.addEventListener("click", () => {{
      document.querySelectorAll(".hud-preset").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      setGain(b.dataset.preset);
    }});
  }});
  const decBtn = document.getElementById("stepper-dec");
  const incBtn = document.getElementById("stepper-inc");
  if (decBtn) decBtn.addEventListener("click", () => {{ rateIdx = Math.max(0, rateIdx - 1); if (stepVal) stepVal.textContent = rates[rateIdx]; }});
  if (incBtn) incBtn.addEventListener("click", () => {{ rateIdx = Math.min(rates.length - 1, rateIdx + 1); if (stepVal) stepVal.textContent = rates[rateIdx]; }});
"""
    else:
        # UI_REC_01_curatorial_triage_workbench with real record inspector drawer & open/close focus return ([A7])
        pos_count = len(ctx["positive_refs"])
        functional_rows = [
            ("CH-A1", "主干分拣标尺轨", "已就绪", f"{base_metric}", "主干通道校核通过，具备完整行内检视记录。"),
            ("CH-A2", "对比度与字阶校核", "运行中", "4.8:1", "实时巡检各级正文与元数据对比度余量。"),
            ("CH-B1", "微交互响应时延", "已就绪", f"{168 + (ctx['axis_seed'] % 28)}ms", "仅驱动透明度与位移过渡，确保瞬时反馈。"),
            ("CH-B2", "参考色域映射槽", "已锁定", f"{max(pos_count, 1)} 组", "正向参考色域已绑定至当前工作台主题。"),
        ]
        tbody_html = "".join(
            f'<tr data-row-state="{html.escape(st)}" data-code="{code}" data-title="{html.escape(name)}" data-note="{html.escape(note)}">'
            f'<td class="latin-num">{code}</td><td>{name}</td><td>{st}</td>'
            f'<td class="latin-num" data-numeric="true">{metric}</td>'
            f'<td><button type="button" class="btn-action open-inspector-btn" data-code="{code}">检视</button></td></tr>'
            for code, name, st, metric, note in functional_rows
        )
        rail_inner = f"""
      <h2 style="margin:0;font-size:18px;">分拣筛选轨</h2>
      <label for="quick-filter" style="font-size:16px;">快速检索</label>
      <input id="quick-filter" type="search" class="rail-input" placeholder="检索条目" />
      <div style="display:flex;flex-direction:column;gap:8px;">
        <button type="button" class="btn-action filter-btn" data-filter="all" aria-pressed="true">全部通道</button>
        <button type="button" class="btn-action filter-btn" data-filter="已就绪" aria-pressed="false">仅看就绪</button>
      </div>
      {anchor_preview}
"""
        stage_inner = f"""
      <section class="taste-ledger-strip" aria-label="核心运行指标">
        <div class="taste-hero-stat">
          <strong class="latin-num" id="hero-metric">{max(pos_count, 1) * base_metric}</strong>
          <span style="display:block;margin-top:6px;font-size:16px;color:var(--fg-secondary);">当前活跃分拣节点</span>
        </div>
        <dl class="taste-secondary-rail">
          <div class="taste-metric-row"><dt class="meta-compact">响应时延</dt><dd class="latin-num">{168 + (ctx['axis_seed'] % 28)}ms</dd></div>
          <div class="taste-metric-row"><dt class="meta-compact">通道就绪</dt><dd class="latin-num">98.{delta_seed % 9}%</dd></div>
          <div class="taste-metric-row"><dt class="meta-compact">正向参考</dt><dd class="latin-num">{pos_count}</dd></div>
        </dl>
      </section>
      <div style="overflow-x:auto;max-width:100%;">
        <table class="hairline-table">
          <thead><tr><th>通道号</th><th>功能模块</th><th>状态</th><th>读数</th><th>操作</th></tr></thead>
          <tbody id="channel-rows">{tbody_html}</tbody>
        </table>
      </div>
"""
        drawer_aside_html = f"""
    <aside id="inspector-drawer" data-inspector-drawer="true" aria-label="条目详情检视抽屉">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding-bottom:12px;border-bottom:1px solid var(--border-hairline);">
        <strong id="drawer-code" class="latin-num" style="font-size:18px;">CH-A1</strong>
        <div style="display:flex;gap:8px;">
          <button type="button" class="btn-action" id="pin-inspector-btn" aria-pressed="false">标记复核</button>
          <button type="button" class="btn-action" id="close-inspector-btn">关闭检视</button>
        </div>
      </div>
      <div style="padding:14px 0 12px;border-bottom:1px solid var(--border-hairline);">
        <span class="meta-compact" style="color:var(--fg-muted);">当前通道实测读数</span>
        <strong id="drawer-metric" class="latin-num hero-stat" style="display:block;font-size:40px;line-height:1.06;margin-top:4px;">{base_metric}</strong>
      </div>
      <h2 id="drawer-title" style="margin:14px 0 8px;font-size:22px;">主干分拣标尺轨</h2>
      <p id="drawer-note" style="margin:0 0 14px;font-size:16px;color:var(--fg-secondary);">主干通道校核通过，具备完整行内检视记录。</p>
      <dl style="margin:0;display:grid;gap:10px;border-top:1px solid var(--border-hairline);padding-top:12px;">
        <div><dt class="meta-compact" style="color:var(--fg-muted);">焦点还原</dt><dd style="margin:4px 0 0;font-size:16px;">按 <kbd>Esc</kbd> 或关闭后回到触发行</dd></div>
      </dl>
    </aside>
"""
        drawer_css_extra = """
#inspector-drawer {
  grid-area: inspector_drawer;
  display: none;
  flex-direction: column;
  background: var(--bg-panel);
  border-left: 1px solid var(--border-hairline);
  padding: 20px 18px;
  min-width: 0;
}
#app-shell[data-inspect-open="true"] {
  grid-template-columns: minmax(0, 1fr) 310px;
  grid-template-areas: "result_stage inspector_drawer";
}
#app-shell[data-inspect-open="true"] #filter-rail {
  display: none;
}
#app-shell[data-inspect-open="true"] #inspector-drawer {
  display: flex;
}
@media (max-width: 1023px) {
  #app-shell[data-inspect-open="true"] {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas: "inspector_drawer";
  }
  #app-shell[data-inspect-open="true"] #result-stage {
    display: none;
  }
  #app-shell[data-inspect-open="true"] #inspector-drawer {
    min-height: 100dvh;
    border-left: 0;
  }
}
"""
        pack_js = """
  const shellEl = document.getElementById("app-shell");
  const rows = [...document.querySelectorAll("#channel-rows tr")];
  const filterBtns = [...document.querySelectorAll(".filter-btn")];
  const searchInput = document.getElementById("quick-filter");
  const emptyBanner = document.getElementById("empty-state-banner");
  const drawerCode = document.getElementById("drawer-code");
  const drawerMetric = document.getElementById("drawer-metric");
  const drawerTitle = document.getElementById("drawer-title");
  const drawerNote = document.getElementById("drawer-note");
  const pinDrawerBtn = document.getElementById("pin-inspector-btn");
  const closeDrawerBtn = document.getElementById("close-inspector-btn");
  let lastTriggerBtn = null;
  let activeState = "all";
  if (pinDrawerBtn) {
    pinDrawerBtn.addEventListener("click", () => {
      pinDrawerBtn.setAttribute("aria-pressed", String(pinDrawerBtn.getAttribute("aria-pressed") !== "true"));
    });
  }
  function applyFilter() {
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    let visible = 0;
    for (const tr of rows) {
      const st = tr.dataset.rowState || "";
      const txt = (tr.textContent || "").toLowerCase();
      const hit = (activeState === "all" || st === activeState) && (!q || txt.includes(q));
      tr.style.display = hit ? "" : "none";
      if (hit) visible += 1;
    }
    if (emptyBanner) emptyBanner.hidden = visible > 0;
  }
  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeState = btn.dataset.filter || "all";
      filterBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      applyFilter();
    });
  });
  if (searchInput) searchInput.addEventListener("input", applyFilter);
  document.querySelectorAll(".open-inspector-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      lastTriggerBtn = btn;
      const tr = btn.closest("tr");
      if (tr) {
        if (drawerCode) drawerCode.textContent = tr.dataset.code || "";
        if (drawerTitle) drawerTitle.textContent = tr.dataset.title || "";
        if (drawerNote) drawerNote.textContent = tr.dataset.note || "";
        const numCell = tr.querySelector("td[data-numeric='true']");
        if (drawerMetric && numCell) drawerMetric.textContent = numCell.textContent.trim();
      }
      if (shellEl) shellEl.setAttribute("data-inspect-open", "true");
    });
  });
  function closeInspector() {
    if (shellEl && shellEl.getAttribute("data-inspect-open") === "true") {
      shellEl.removeAttribute("data-inspect-open");
      if (lastTriggerBtn) lastTriggerBtn.focus();
    }
  }
  if (closeDrawerBtn) closeDrawerBtn.addEventListener("click", closeInspector);
  window.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") closeInspector();
  });
"""

    return f"""<!doctype html>
<html lang="zh-CN"{theme_attr} data-palette-polarity="{html.escape(palette)}" data-layout-variant="{html.escape(layout)}" data-recipe-id="{html.escape(recipe_id)}" data-min-stage-ratio="{min_ratio_str}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{esc_title}</title>
<style>
{kernel_css}
{tactile_css}
* {{ box-sizing: border-box; }}
#app-shell {{
  display: grid;
  width: 100%;
  min-height: 100dvh;
  background: var(--bg-canvas);
  color: var(--fg-primary);
  grid-template-columns: {grid_tpl};
  grid-template-areas: {grid_areas};
}}
#filter-rail {{
  grid-area: filter_rail;
  background: var(--bg-panel);
  border-right: 1px solid var(--border-hairline);
  border-left: 1px solid var(--border-hairline);
  padding: 20px 14px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
#result-stage {{
  grid-area: result_stage;
  min-width: 0;
  padding: 24px 28px;
}}
.stage-header {{
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--border-strong);
}}
.stage-header h1 {{
  margin: 0;
  font-size: 42px;
  line-height: 1.08;
  letter-spacing: -0.02em;
}}
.stage-toolbar {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
.btn-action, .sort-btn {{
  min-height: 44px;
  padding: 0 14px;
  font-size: 16px;
  font-family: var(--font-sans-ui);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  background: var(--bg-panel);
  color: var(--fg-primary);
  cursor: pointer;
  transition: transform 180ms var(--motion-ease), opacity 180ms var(--motion-ease);
}}
.sort-btn {{ min-height: 36px; padding: 0 10px; font-size: 14px; }}
.btn-action:hover:not(:disabled), .btn-action.is-hover-preview {{ transform: translateY(-1px); opacity: 0.92; }}
.btn-action.is-focus-preview {{ outline: 2px solid var(--focus-ring); outline-offset: 2px; }}
.btn-action[aria-pressed="true"] {{
  background: var(--accent);
  border-color: var(--accent);
  color: #FFFFFF;
}}
[data-theme="dark"] .btn-action[aria-pressed="true"] {{ color: #0D1117; }}
.btn-action:disabled {{ opacity: 0.45; cursor: not-allowed; }}
.rail-input {{
  width: 100%;
  min-height: 44px;
  padding: 0 10px;
  font-size: 16px;
  font-family: var(--font-sans-ui);
  color: var(--fg-primary);
  background: var(--bg-canvas);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
}}
.cmd-option {{
  min-height: 44px;
  padding: 8px 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  border: 1px solid var(--border-hairline);
  cursor: pointer;
  font-size: 16px;
}}
.cmd-option[aria-selected="true"] {{
  border-color: var(--accent);
  background: var(--bg-subtle);
}}
.taste-ledger-strip {{
  display: grid;
  grid-template-columns: minmax(200px, {ledger_fr}) minmax(0, 2fr);
  border-bottom: 1px solid var(--border-hairline);
  margin: 18px 0 22px;
}}
.taste-hero-stat {{ padding: 14px 20px 14px 0; border-right: 1px solid var(--border-hairline); }}
.taste-hero-stat strong {{ display: block; font-size: 42px; line-height: 1.04; letter-spacing: -0.02em; }}
.taste-secondary-rail {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 0; }}
.taste-metric-row {{ padding: 14px 16px; border-right: 1px solid var(--border-hairline); }}
.taste-metric-row:last-child {{ border-right: 0; }}
.taste-metric-row dt {{ font-size: 14px; color: var(--fg-muted); }}
.taste-metric-row dd {{ margin: 6px 0 0; font-size: 24px; font-weight: 600; }}
.hairline-table {{ width: 100%; border-collapse: collapse; }}
.hairline-table th, .hairline-table td {{
  text-align: left;
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-hairline);
  font-size: 14px;
}}
.hairline-table th {{ color: var(--fg-muted); border-bottom-color: var(--border-strong); }}
.eight-states-bar {{
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid var(--border-hairline);
}}
.states-controls {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.states-triggers-row {{ margin-top: 8px; }}
.state-banner {{
  margin-top: 12px;
  padding: 12px 14px;
  font-size: 16px;
  background: var(--bg-subtle);
  border: 1px solid var(--border-strong);
}}
.state-banner[data-state="error"] {{ border-color: var(--accent-danger); color: var(--accent-danger); }}
@media (max-width: 1023px) {{
  #app-shell {{
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas: "filter_rail" "result_stage";
  }}
  #filter-rail {{ border-left: 0; border-right: 0; border-bottom: 1px solid var(--border-hairline); }}
  .taste-ledger-strip, .launcher-deck, .frameless-hud-grid, .scope-readout-strip {{ grid-template-columns: 1fr !important; }}
  .taste-hero-stat {{ border-right: 0; border-bottom: 1px solid var(--border-hairline); padding-right: 0; }}
  .taste-secondary-rail {{ grid-template-columns: 1fr; }}
  .taste-metric-row {{ border-right: 0; border-bottom: 1px solid var(--border-hairline); padding: 12px 0; }}
}}
{drawer_css_extra}
</style>
</head>
<body>
  <div id="app-shell" data-app-shell="true" data-kept-directives="{directives_attr}">
    <aside id="filter-rail" aria-label="工作台侧轨">
      {rail_inner}
    </aside>
    <main id="result-stage" data-primary-stage="true" {_subject_attrs(ctx)}>
      <header class="stage-header">
        <div>
          <h1>{esc_title}</h1>
          <p style="margin:8px 0 0;font-size:16px;color:var(--fg-secondary);">围绕核心任务组织交互控件与实时指标反馈。</p>
        </div>
        <div class="stage-toolbar">
          {calibrator_svg}
          <button type="button" class="btn-action" id="polarity-toggle" aria-pressed="{"true" if is_dark else "false"}">切换明暗面</button>
          <kbd>Ctrl+K</kbd>
        </div>
      </header>
      {stage_inner}
      {_build_eight_states_strip()}
    </main>
    {drawer_aside_html}
  </div>
<script>
(() => {{
  const polBtn = document.getElementById("polarity-toggle");
  if (polBtn) {{
    polBtn.addEventListener("click", () => {{
      const root = document.documentElement;
      const dark = root.getAttribute("data-theme") === "dark";
      if (dark) root.removeAttribute("data-theme"); else root.setAttribute("data-theme", "dark");
      polBtn.setAttribute("aria-pressed", String(!dark));
    }});
  }}
  const stateMap = {{
    loading: document.getElementById("live-state-banner"),
    empty: document.getElementById("empty-state-banner"),
    error: document.getElementById("error-state-banner")
  }};
  document.querySelectorAll(".state-trigger").forEach((btn) => {{
    btn.addEventListener("click", () => {{
      const target = btn.dataset.targetState;
      Object.entries(stateMap).forEach(([k, el]) => {{
        if (el) el.hidden = k !== target ? true : !el.hidden;
      }});
    }});
  }});
  {pack_js}
}})();
</script>
</body>
</html>
"""


def _compile_deck(ctx: dict[str, Any], kernel_css: str, tactile_css: str) -> str:
    """Compile a strict 1920x1080 (16:9) cover composition with full-bleed plate & <=35 CJK chars ([A13/A22])."""
    esc_title = html.escape(ctx["subject_title"])
    palette = ctx["palette_polarity"]
    layout = ctx["layout_variant"]
    directives = ctx["directives"]
    directives_attr = html.escape(",".join(directives) if directives else "default")

    fullbleed_plate_html = ""
    has_fullbleed = False
    if ctx["primary_anchor"] and ctx["primary_sha"]:
        enc_src = encode_rel_asset_url(ctx["primary_anchor"])
        if enc_src:
            has_fullbleed = True
            sha_attr = html.escape(ctx["primary_sha"])
            fullbleed_plate_html = (
                '<figure class="deck-fullbleed-plate">'
                f'<img class="deck-anchor-img" src="{html.escape(enc_src)}" alt="{esc_title}" data-anchor-sha256="{sha_attr}" />'
                '<div class="deck-plate-veil" aria-hidden="true"></div>'
                "</figure>"
            )

    if has_fullbleed:
        bg_slide = "#090B10"
        fg_main = "#FFFFFF"
        fg_sub = "#E6ECF5"
        accent = "#00C4FF" if palette == "cobalt-obsidian" else "#D9324A"
        hero_shadow_css = "text-shadow: 0 2px 12px rgba(0, 0, 0, 0.78);"
    elif palette == "vermilion-ivory":
        bg_slide = "#F6F7F9"
        fg_main = "#111318"
        fg_sub = "#3A4250"
        accent = "#123E73"
        hero_shadow_css = ""
    elif palette == "cobalt-obsidian":
        bg_slide = "#090B10"
        fg_main = "#FFFFFF"
        fg_sub = "#D2DDF2"
        accent = "#00D2FF"
        hero_shadow_css = ""
    else:
        bg_slide = "#090B10"
        fg_main = "#FFFFFF"
        fg_sub = "#D4D8E0"
        accent = "#C82348"
        hero_shadow_css = ""

    # Enforce strict <= 35 visible CJK characters on cover slide ([A13])
    title_cjk = _count_cjk(ctx["subject_title"])
    remaining_cjk = max(6, 33 - title_cjk)
    raw_sub = "单焦点构图与高留白专题封面"
    trimmed_sub = raw_sub[:remaining_cjk] + "。"

    emblem_ctx = dict(ctx)
    if has_fullbleed and emblem_ctx["palette_polarity"] == "vermilion-ivory":
        emblem_ctx["palette_polarity"] = "alabaster-crimson"
    if ctx.get("neutral_kernel_mode"):
        neutral_svg_raw, _ = _build_neutral_architectural_grid_svg(emblem_ctx)
        emblem_svg = neutral_svg_raw.replace('id="procedural-artwork"', 'class="deck-emblem" width="260" height="235"')
    else:
        emblem_svg = _build_deck_emblem_svg(emblem_ctx)
        prim_ring_r = 120 + (len(ctx["craft_primitives"]) * 5) + (ctx["genome_seed"] % 11)
        emblem_svg = emblem_svg.replace(
            "</svg>",
            f'  <circle cx="180" cy="180" r="{prim_ring_r}" fill="none" stroke="{accent}" stroke-opacity="0.36" stroke-width="1" />\n</svg>',
        )

    rule_w = 64 + (ctx["focal_seed"] % 32)
    grid_cols = (
        "minmax(0, 0.92fr) minmax(0, 1.32fr)"
        if layout in ("oblique-right-artwork", "eva-optical-darkroom")
        else "minmax(0, 1.38fr) minmax(0, 0.90fr)"
    )

    return f"""<!doctype html>
<html lang="zh-CN" data-palette-polarity="{html.escape(palette)}" data-layout-variant="{html.escape(layout)}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{esc_title}</title>
<style>
{kernel_css}
{tactile_css}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0;
  width: 100%;
  height: 100dvh;
  background-color: #090B10;
  color: {fg_main};
  font-family: var(--font-sans-ui);
  font-size: 20px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}}
main#result-stage {{
  --slide-w: min(100vw, calc(100dvh * 16 / 9));
  --u: calc(var(--slide-w) / 1920);
  position: relative;
  width: var(--slide-w);
  height: min(100dvh, calc(100vw * 9 / 16));
  aspect-ratio: 16 / 9;
  container-type: inline-size;
  background-color: {bg_slide};
  padding: calc(88 * var(--u)) calc(112 * var(--u));
  display: grid;
  grid-template-columns: {grid_cols};
  gap: calc(64 * var(--u));
  align-items: center;
  overflow: hidden;
}}
.deck-fullbleed-plate {{
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  z-index: 0;
}}
.deck-anchor-img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}}
.deck-plate-veil {{
  position: absolute;
  inset: 0;
  z-index: 1;
  background: linear-gradient(96deg, rgba(9, 11, 16, 0.90) 0%, rgba(9, 11, 16, 0.72) 52%, rgba(9, 11, 16, 0.36) 100%);
  pointer-events: none;
}}
.slide-hero {{
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  gap: calc(24 * var(--u));
  min-width: 0;
  {hero_shadow_css}
}}
.slide-accent-rule {{ width: calc({rule_w} * var(--u)); height: max(2px, calc(3 * var(--u))); background: {accent}; }}
.slide-hero h1 {{
  margin: 0;
  font-family: var(--font-display-cn);
  font-size: calc(88 * var(--u));
  line-height: 1.08;
  letter-spacing: -0.02em;
  color: {fg_main};
  overflow-wrap: anywhere;
}}
.slide-hero p {{
  margin: 0;
  font-size: calc(27 * var(--u));
  line-height: 1.45;
  color: {fg_sub};
  max-width: 24ch;
}}
.slide-visual {{
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: center;
  gap: calc(20 * var(--u));
  min-width: 0;
}}
.slide-visual svg {{
  width: calc(220 * var(--u));
  height: auto;
}}
</style>
</head>
<body>
  <main id="result-stage" class="slide" data-slide="0" data-primary-stage="true" data-slide-role="cover" data-kept-directives="{directives_attr}" {_subject_attrs(ctx)}>
    {fullbleed_plate_html}
    <section class="slide-hero" aria-label="封面主题">
      <span class="slide-accent-rule" aria-hidden="true"></span>
      <h1>{esc_title}</h1>
      <p>{html.escape(trimmed_sub)}</p>
    </section>
    <section class="slide-visual" aria-label="封面视觉主体">
      {emblem_svg}
    </section>
  </main>
</body>
</html>
"""


_WECHAT_IMPL_TOKEN_RE = re.compile(
    r"(?:\b\d+px\b|\b\d+x\d+\b|\b(?:wechat|web-stage|app-ui|deck|curate|inline|css|svg|html|canvas2d|canvas|"
    r"masthead|editorial|magazine|seamless|vertical|material|slice|progression|lead|click-reveal|interactive|plates|"
    r"primary_anchor|procedural_only|procedural_vector|toolchain|persona-[ab]|unknown)\b|"
    r"[a-z0-9]+_[a-z0-9_]+|\.[a-z0-9]{2,5}\b)",
    re.IGNORECASE,
)


def _clean_semantic_phrase(raw_text: str) -> str:
    """Extract only genuine semantic Chinese/domain words, stripping router/CSS implementation tokens ([A23])."""
    scrubbed = re.sub(r"\[[0-9a-f]{8}\]", " ", str(raw_text or ""))
    scrubbed = scrubbed.split("|")[0]
    scrubbed = _WECHAT_IMPL_TOKEN_RE.sub(" ", scrubbed)
    cjk_runs = re.findall(r"[\u4e00-\u9fff]{2,18}", scrubbed)
    if cjk_runs:
        return cjk_runs[0]
    domain_runs = [
        tok
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,18}", scrubbed)
        if not _WECHAT_IMPL_TOKEN_RE.search(tok)
    ]
    return domain_runs[0] if domain_runs else ""


def _synthesize_wechat_editorial_copy(ctx: dict[str, Any]) -> tuple[str, str, str, str]:
    """Generate distinct, subject-grounded Chinese lead, body, observation, and slice caption ([A23])."""
    title = ctx["subject_title"]
    custom_focal = _clean_semantic_phrase(ctx["focal_subject"])
    custom_asset = _clean_semantic_phrase(ctx["raw_authored_asset"])
    blob = f"{ctx['raw_task']} {title} {custom_focal} {custom_asset}"

    if re.search(r"窑|瓷|釉|文物|博物|古建|书画|非遗|器物|青铜|宋|明|清", blob):
        focus_term = custom_focal or "釉色层次与器型比例"
        material_note = f"结合「{custom_asset}」的局部细节，" if custom_asset else ""
        lead = f"围绕「{title}」的器型比例、{focus_term}与漫射光感展开近距观察。"
        body_1 = (
            f"走近{title}，视线首先停留在{focus_term}的细微转折处。"
            f"柔和光线掠过器物表层时，呈现出温润而内敛的色泽层次，体现出传统造物对分寸与秩序的讲究。"
        )
        body_2 = f"{material_note}顺着连贯展开的视觉切片逐段对照，可以清晰辨认胎骨厚薄、开片走向与轮廓线条的呼应关系。"
        caption = f"图注：{title} · {focus_term}局部观察示意" + (f"（参考：{custom_asset}）。" if custom_asset else "。")
    elif re.search(r"声学|轨旁|高铁|信号|示波|传感|雷达|电磁|硬件|芯片|电机|通信|频谱", blob):
        focus_term = custom_focal or "微弱脉冲捕获与时频分离"
        material_note = f"围绕「{custom_asset}」展开对照，" if custom_asset else ""
        lead = f"聚焦「{title}」的传感链路设计、{focus_term}与复杂背景下的信号辨识思路。"
        body_1 = (
            f"面对{title}在高速运行环境中的强背景噪声干扰，核心在于围绕{focus_term}梳理清晰的判别脉络。"
            f"将瞬态特征与稳态底噪分层拆解后，关键频段的变化趋势得以直观显现。"
        )
        body_2 = f"{material_note}下方连贯展开的结构图解，按信号传递顺序呈现了从前端感知到特征提取的完整逻辑。"
        caption = f"图注：{title} · {focus_term}结构拆解示意" + (f"（参考：{custom_asset}）。" if custom_asset else "。")
    elif re.search(r"建筑|城市|空间|园林|展厅|光影|摄影|街区|景观", blob):
        focus_term = custom_focal or "动线纵深与采光切面"
        material_note = f"对照「{custom_asset}」的空间线索，" if custom_asset else ""
        lead = f"沿着「{title}」的{focus_term}与材料肌理重新审视场所体验。"
        body_1 = (
            f"步入{title}的核心区段，{focus_term}构成了衔接前景尺度与远景边界的视觉支点。"
            f"表皮明暗随自然光线角度缓步推移，让空间层次在行进过程中渐次展开。"
        )
        body_2 = f"{material_note}下方的连续剖面视图还原了视线转折处的进深比例与游览节奏。"
        caption = f"图注：{title} · {focus_term}空间关系示意" + (f"（参考：{custom_asset}）。" if custom_asset else "。")
    else:
        focus_term = custom_focal or f"{title}核心脉络"
        material_note = f"结合「{custom_asset}」的具体线索，" if custom_asset else ""
        lead = f"围绕「{title}」的来龙去脉与{focus_term}展开专题梳理。"
        body_1 = (
            f"理解{title}的关键，在于看清{focus_term}如何串联起具体场景中的关键细节。"
            f"把注意力放回核心事实本身，事物之间的内在脉络自然清晰浮现。"
        )
        body_2 = f"{material_note}下方连贯展开的图解切片将局部细节与整体结构放在同一视线轴上加以对照。"
        caption = f"图注：{title} · {focus_term}专题结构示意" + (f"（参考：{custom_asset}）。" if custom_asset else "。")

    return lead, body_1, body_2, caption


def _compile_wechat(ctx: dict[str, Any]) -> str:
    """100% inline-CSS 677px WeChat feature with 0px seamless slice stack & subject-driven prose ([A8/A18/A23])."""
    esc_title = html.escape(ctx["subject_title"])
    palette = ctx["palette_polarity"]
    layout = ctx["layout_variant"]
    directives = ctx["directives"]
    directives_attr = html.escape(",".join(directives) if directives else "default")

    if palette in ("cobalt-obsidian", "eva-darkroom"):
        bg_outer = "#141821"
        fg_main = "#F2F4F8"
        fg_sub = "#C6CEDC"
        accent = "#69B4FF"
        rule_col = "rgba(242,244,248,0.22)"
        svg_panel = "#1B2130"
    elif palette == "vermilion-ivory":
        bg_outer = "#F6F7F9"
        fg_main = "#111318"
        fg_sub = "#3E4552"
        accent = "#123E73"
        rule_col = "rgba(17,19,24,0.14)"
        svg_panel = "#EDF0F4"
    else:
        bg_outer = "#FAFAFA"
        fg_main = "#111318"
        fg_sub = "#3E4552"
        accent = "#0B3FD6"
        rule_col = "rgba(17,19,24,0.14)"
        svg_panel = "#F1F3F6"

    title_align = "center" if layout in ("editorial-serif-spine", "frameless-crystal-centerpiece") else "left"
    anchor_img_html = ""
    if ctx["primary_anchor"] and ctx["primary_sha"]:
        enc_src = encode_rel_asset_url(ctx["primary_anchor"])
        if enc_src:
            sha_attr = html.escape(ctx["primary_sha"])
            anchor_img_html = (
                f'<img class="wechat-slice-item" src="{html.escape(enc_src)}" alt="{esc_title}" data-anchor-sha256="{sha_attr}" '
                'style="display:block;width:100%;height:auto;margin:0;padding:0;border:0;vertical-align:top;" />'
            )

    cx_circle = 112 + (ctx["focal_seed"] % 24)
    init_bar_w = 116 + (ctx["asset_seed"] % 28)
    target_bar_w = 360 + (ctx["axis_seed"] % 40)
    prim_count = max(3, min(len(ctx["craft_primitives"]), 9))
    genome_ribs = "".join(
        f'<line x1="{196 + i * 44}" y1="{30 + ((ctx["genome_seed"] + i * 7) % 18)}" '
        f'x2="{196 + i * 44}" y2="{160 - ((ctx["genome_seed"] + i * 5) % 18)}" '
        f'stroke="{accent}" stroke-opacity="0.32" stroke-width="1" />'
        for i in range(prim_count)
    )
    lead_copy, body_copy_1, body_copy_2, caption_copy = _synthesize_wechat_editorial_copy(ctx)
    header_top_px = 2 + (ctx["genome_seed"] % 3)

    # 0px seamless vertical slice stack ([A18]): image slice and interactive SVG sit flush with 0px gap
    slice_stack_html = (
        '<section data-wechat-slice-stack="true" style="margin:20px 0 0;padding:0;font-size:0;line-height:0;">'
        f"{anchor_img_html}"
        f'<svg class="wechat-slice-item" viewBox="0 0 645 190" width="100%" style="display:block;width:100%;height:auto;margin:0;padding:0;border:0;vertical-align:top;background-color:{svg_panel};" role="img" aria-label="{esc_title}结构剖面">'
        f'<line x1="28" y1="95" x2="617" y2="95" stroke="{rule_col}" stroke-width="1" stroke-dasharray="4 6" />'
        f"{genome_ribs}"
        f'<circle cx="{cx_circle}" cy="95" r="{48 + (ctx["genome_seed"] % 12)}" fill="none" stroke="{accent}" stroke-width="1.4" />'
        f'<circle cx="{cx_circle}" cy="95" r="30" fill="none" stroke="{fg_sub}" stroke-width="0.9" stroke-dasharray="3 4" />'
        f'<polygon points="{cx_circle},52 {cx_circle + 30},95 {cx_circle},138 {cx_circle - 30},95" fill="{accent}" fill-opacity="0.22" stroke="{accent}" stroke-width="1.2" />'
        f'<rect x="214" y="54" width="{init_bar_w}" height="82" fill="{accent}" fill-opacity="0.16" stroke="{accent}" stroke-width="1.2">'
        f'<animate attributeName="width" from="{init_bar_w}" to="{target_bar_w}" dur="0.65s" begin="click" fill="freeze" />'
        "</rect>"
        f'<text x="230" y="100" fill="{fg_main}" font-size="15" font-family="PingFang SC,Microsoft YaHei,sans-serif">轻触展开「{html.escape(ctx["subject_title"][:10])}」剖面</text>'
        "</svg>"
        "</section>"
    )

    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8" />'
        '<meta name="viewport" content="width=device-width, initial-scale=1" />'
        f"<title>{esc_title}</title></head>"
        f'<body style="margin:0;background-color:{bg_outer};color:{fg_main};">'
        f'<section data-wechat-root="true" data-palette-polarity="{html.escape(palette)}" '
        f'data-layout-variant="{html.escape(layout)}" data-kept-directives="{directives_attr}" {_subject_attrs(ctx)} '
        f'style="max-width:677px;margin:0 auto;padding:22px 16px;background-color:{bg_outer};color:{fg_main};'
        "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;"
        'font-size:16px;line-height:1.78;box-sizing:border-box;overflow-wrap:anywhere;word-break:break-word;">'
        f'<header style="border-top:{header_top_px}px solid {fg_main};border-bottom:1px solid {rule_col};padding:16px 0 14px;margin-bottom:22px;text-align:{title_align};">'
        f'<h1 style="margin:0;font-size:30px;line-height:1.22;font-weight:700;color:{fg_main};overflow-wrap:anywhere;">{esc_title}</h1>'
        f'<p style="margin:10px 0 0;font-size:15px;line-height:1.55;color:{fg_sub};">{html.escape(lead_copy)}</p>'
        "</header>"
        f'<p style="margin:0 0 14px;font-size:16px;line-height:1.78;color:{fg_main};">'
        f"{html.escape(body_copy_1)}"
        "</p>"
        f'<p style="margin:0 0 18px;font-size:16px;line-height:1.78;color:{fg_main};">'
        f"{html.escape(body_copy_2)}"
        "</p>"
        f"{slice_stack_html}"
        f'<p class="meta-compact" style="margin:10px 0 0;font-size:13px;line-height:1.55;color:{fg_sub};">'
        f"{html.escape(caption_copy)}"
        "</p>"
        "</section></body></html>\n"
    )


def compile_specimen_html(
    mode: str,
    task: str,
    brief: dict[str, Any],
    references: list[dict[str, Any]] | None = None,
) -> str:
    """Compile a zero-AI-slop, zero-CDN standalone HTML specimen for the requested mode."""
    if mode not in {"app-ui", "web-stage", "deck", "wechat"}:
        raise ValueError("HTML studies support app-ui, web-stage, deck and wechat")
    ctx = _resolve_render_context(mode=mode, task=task, brief=brief, references=references)
    if mode == "wechat":
        return _compile_wechat(ctx)

    kernel_css = KERNEL_CSS_PATH.read_text(encoding="utf-8") if KERNEL_CSS_PATH.is_file() else ""
    tactile_css = TACTILE_CSS_PATH.read_text(encoding="utf-8") if TACTILE_CSS_PATH.is_file() else ""

    if mode == "web-stage":
        return _compile_web_stage(ctx, kernel_css, tactile_css)
    if mode == "deck":
        return _compile_deck(ctx, kernel_css, tactile_css)
    return _compile_app_ui(ctx, kernel_css, tactile_css)
