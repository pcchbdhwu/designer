"""Genome-Grounded Recipe & Archetype Selector (Router v3) for the unified /designer skill.

Routes a task description + mode/persona + optional curated session picks against:
  - genome/GENOME_GRAPH_V3.json (14 forensics clusters, >=12 cross-medium archetypes)
  - recipes/RECIPE_INDEX.json (Persona-A / app-ui executable packs UI_REC_01..05)
  - web_specimens/WEB_SPECIMEN_INDEX.json (Persona-B / web-stage & wechat specimens)
  - archetypes/ARCHETYPE_INDEX.json (Deck / 16:9 PPT archetypes)

Emits a backward-compatible DESIGN_BRIEF.v2 payload extended with GENOME_GRAPH.v3
craft_genome, subject_contract, selection_rationale, disk-verified pack_verification,
curation-driven render_slots (prefer/keep_part ONLY), and review_material (reject ONLY).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_LIBRARY_ROOT = Path(__file__).resolve().parents[1] / "library"
SKILL_ROOT = Path(__file__).resolve().parent.parent
GENOME_GRAPH_PATH = SKILL_ROOT / "genome" / "GENOME_GRAPH_V3.json"

MODE_TO_PERSONA = {
    "app-ui": "Persona-A",
    "poster": "Poster",
    "web-stage": "Persona-B",
    "deck": "Deck",
    "wechat": "WeChat",
    "video-edit": "Video-Timeline",
    "curate": "Persona-A",
}

MODE_TO_REFERENCE = {
    "app-ui": str(SKILL_ROOT / "references" / "app-ui.md"),
    "poster": str(SKILL_ROOT / "references" / "poster.md"),
    "web-stage": str(SKILL_ROOT / "references" / "web-stage.md"),
    "deck": str(SKILL_ROOT / "references" / "deck-ppt.md"),
    "wechat": str(SKILL_ROOT / "references" / "wechat.md"),
    "video-edit": str(SKILL_ROOT / "references" / "video-edit.md"),
    "curate": str(SKILL_ROOT / "references" / "ego-curation-loop.md"),
}

FORMAL_DEFENSE_MARKERS = (
    "答辩",
    "盲审",
    "正式科研",
    "学位",
    "formal",
    "defense",
)

DENSE_APP_ARCHETYPES = frozenset(
    {
        "APP_SWISS_DENSE_LEDGER",
        "APP_EDA_TELEMETRY_SCOPE",
        "APP_COMPACT_HUD_PANEL",
    }
)

URL_CLUSTER_HINTS: dict[str, tuple[str, ...]] = {
    "WEB_ARKNIGHTS_PROCEDURAL_SVG": ("the-masses-travels", "hypergryph", "endfield", "arknights"),
    "WEB_KEMAO_FRAMELESS_CRYSTAL": ("teenage.engineering", "cargo.site"),
    "WEB_P3R_KINETIC_MASK_STAGE": ("p3re.jp", ),
    "WEB_EVA_DARKROOM_OPTICAL": ("eva",),
    "WEB_CALLIGRAPHY_CINEMA_SCROLL": ("书法", "板写"),
    "APP_EDA_TELEMETRY_SCOPE": ("kicanvas", "vofa", "foxglove", "stm32"),
    "APP_RAYCAST_LINEAR_OBSIDIAN": ("linear.app", "raycast.com", "animations.dev"),
    "APP_SWISS_DENSE_LEDGER": ("ourworldindata", "distill.pub", "seeing-theory"),
    "APP_COMPACT_HUD_PANEL": ("endfield",),
}

BUILTIN_APP_UI_FALLBACK_RECIPE = {
    "recipe_id": "UI_REC_01_curatorial_triage_workbench",
    "version": "2.0.0-builtin-contract",
    "name": "Persona-A 1px 建筑标尺非对称功能工作台（内核契约）",
    "persona": "Persona-A",
    "status": "READY_CONTRACT",
    "focus_ratio_min": 0.65,
}

STRUCTURAL_FORK_HINTS = (
    ("双方案", "explicit dual-direction request"),
    ("二选一", "explicit A/B fork request"),
    ("a/b", "explicit A/B fork request"),
    ("两种布局", "explicit dual-layout fork"),
    ("既可以做网站又可以做ppt", "cross-medium structural fork"),
)

IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg"})

_SHA256_CACHE: dict[tuple[str, int, int], str] = {}
_JSON_CACHE: dict[tuple[str, int, int], tuple[dict[str, Any], str]] = {}


def sha256_file(path: Path) -> str:
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    cached = _SHA256_CACHE.get(key)
    if cached is not None:
        return cached
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    _SHA256_CACHE[key] = digest
    return digest


def is_nonempty_file(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def load_json_if_exists(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.is_file():
        return None, None
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    cached = _JSON_CACHE.get(key)
    if cached is not None:
        return cached
    raw_bytes = path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    data = json.loads(raw_bytes.decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}, got {type(data).__name__}")
    _JSON_CACHE[key] = (data, digest)
    return data, digest


def load_genome_graph(input_hashes: dict[str, str]) -> dict[str, Any]:
    data, digest = load_json_if_exists(GENOME_GRAPH_PATH)
    if data is None or digest is None:
        raise FileNotFoundError(f"Required GENOME_GRAPH_V3.json not found at {GENOME_GRAPH_PATH}")
    if data.get("schema") != "GENOME_GRAPH.v3":
        raise ValueError(f"Unexpected genome graph schema: {data.get('schema')!r}")
    input_hashes[str(GENOME_GRAPH_PATH)] = digest
    return data


def tokenize(text: str) -> set[str]:
    lowered = text.lower()
    tokens: set[str] = set()
    buf: list[str] = []
    for ch in lowered:
        if ch.isalnum() or "\u4e00" <= ch <= "\u9fff":
            buf.append(ch)
        elif buf:
            tokens.add("".join(buf))
            buf = []
    if buf:
        tokens.add("".join(buf))
    cjk_chars = [c for c in lowered if "\u4e00" <= c <= "\u9fff"]
    for i in range(len(cjk_chars) - 1):
        tokens.add(cjk_chars[i] + cjk_chars[i + 1])
    return tokens


def is_formal_defense_task(task_lower: str) -> bool:
    return any(marker in task_lower for marker in FORMAL_DEFENSE_MARKERS)


def partition_curated_refs(
    curated_refs: list[dict[str, Any]] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    if not curated_refs:
        return accepted, rejected
    for ref in curated_refs:
        if not isinstance(ref, dict):
            continue
        verdict = str(ref.get("verdict") or "").strip().lower()
        if verdict == "reject":
            rejected.append(dict(ref))
        elif verdict in {"prefer", "keep_part"}:
            accepted.append(dict(ref))
    return accepted, rejected


_ARCH_META_TOKENS_CACHE: dict[str, set[str]] = {}


def score_archetype(
    archetype: dict[str, Any],
    task_lower: str,
    task_tokens: set[str],
    density: str,
    accepted_refs: list[dict[str, Any]],
) -> tuple[int, list[str], list[str]]:
    score = 0
    matched_keywords: list[str] = []
    curated_influence: list[str] = []

    raw_keywords = archetype.get("keywords") or []
    for kw in raw_keywords:
        kw_str = str(kw).strip()
        kw_low = kw_str.lower()
        if not kw_low:
            continue
        if kw_low in task_lower:
            weight = 6 if len(kw_low) >= 3 else 5
            score += weight
            matched_keywords.append(kw_str)
        elif kw_low in task_tokens:
            score += 4
            matched_keywords.append(kw_str)

    # Secondary overlap with archetype toolchain and studio lineage (memoized)
    arch_id_key = str(archetype.get("archetype_id") or id(archetype))
    meta_tokens = _ARCH_META_TOKENS_CACHE.get(arch_id_key)
    if meta_tokens is None:
        meta_blob = " ".join(
            [
                str(archetype.get("archetype_id") or ""),
                str(archetype.get("recipe_or_specimen_id") or ""),
                str(archetype.get("production_toolchain") or ""),
                str(archetype.get("author_studio_lineage") or ""),
            ]
        ).lower()
        meta_tokens = tokenize(meta_blob)
        _ARCH_META_TOKENS_CACHE[arch_id_key] = meta_tokens
    overlap_tokens = sorted(t for t in (task_tokens & meta_tokens) if len(t) >= 2)
    score += min(len(overlap_tokens), 4)

    if density == "high" and archetype.get("archetype_id") in DENSE_APP_ARCHETYPES:
        score += 2

    arch_id = str(archetype.get("archetype_id") or "")
    arch_mode = str(archetype.get("mode") or "")
    cluster_low = str(archetype.get("cluster_id") or "").lower()
    url_hints = URL_CLUSTER_HINTS.get(arch_id, ())

    for ref in accepted_refs:
        verdict = str(ref.get("verdict") or "").strip().lower()
        ref_persona = str(ref.get("persona") or "").strip().lower()
        ref_blob = " ".join(
            [
                str(ref.get("url") or ""),
                str(ref.get("canonical_url") or ""),
                str(ref.get("title") or ""),
                str(ref.get("comment") or ""),
                " ".join(str(x) for x in (ref.get("kept_aspects") or [])),
            ]
        ).lower()
        bonus = 0
        reasons: list[str] = []

        if ref_persona == arch_mode:
            bonus += 2 if verdict == "prefer" else 1
            reasons.append("persona_match")
        if any(hint in ref_blob for hint in url_hints):
            bonus += 6 if verdict == "prefer" else 4
            reasons.append("url_cluster_match")
        elif cluster_low and cluster_low in ref_blob:
            bonus += 5 if verdict == "prefer" else 3
            reasons.append("cluster_match")
        else:
            ref_kw_hits = [str(kw) for kw in raw_keywords if str(kw).lower() in ref_blob]
            if ref_kw_hits:
                bonus += 4 if verdict == "prefer" else 2
                reasons.append(f"ref_keywords:{','.join(ref_kw_hits[:2])}")

        if bonus > 0 and reasons:
            score += bonus
            ref_label = str(ref.get("title") or ref.get("url") or ref.get("id") or "curated_pick")
            curated_influence.append(f"{verdict}:{ref_label} (+{bonus} via {'+'.join(reasons)})")

    return score, matched_keywords, curated_influence


def load_index_lookup(
    target_mode: str,
    library_root: Path,
    input_hashes: dict[str, str],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any] | None, Path | None]:
    if target_mode == "app-ui":
        idx_path = library_root / "recipes" / "RECIPE_INDEX.json"
        data, digest = load_json_if_exists(idx_path)
        if data is not None and digest is not None:
            input_hashes[str(idx_path)] = digest
            entries = data.get("recipes") if isinstance(data.get("recipes"), list) else []
            by_id = {
                str(e.get("recipe_id") or e.get("id") or ""): e
                for e in entries
                if isinstance(e, dict) and (e.get("recipe_id") or e.get("id"))
            }
            return by_id, data, idx_path
        return {}, None, None

    if target_mode in ("web-stage", "wechat"):
        idx_path = library_root / "web_specimens" / "WEB_SPECIMEN_INDEX.json"
        data, digest = load_json_if_exists(idx_path)
        if data is not None and digest is not None:
            input_hashes[str(idx_path)] = digest
            entries = data.get("specimens") if isinstance(data.get("specimens"), list) else []
            by_id = {str(e.get("id") or ""): e for e in entries if isinstance(e, dict) and e.get("id")}
            return by_id, data, idx_path
        return {}, None, None

    idx_path = library_root / "archetypes" / "ARCHETYPE_INDEX.json"
    data, digest = load_json_if_exists(idx_path)
    if data is not None and digest is not None:
        input_hashes[str(idx_path)] = digest
        entries = data.get("archetypes") if isinstance(data.get("archetypes"), list) else []
        by_id = {str(e.get("id") or ""): e for e in entries if isinstance(e, dict) and e.get("id")}
        return by_id, data, idx_path
    return {}, None, None


def verify_pack_and_anchors(
    target_mode: str,
    archetype: dict[str, Any],
    index_entry: dict[str, Any] | None,
    library_root: Path,
    input_hashes: dict[str, str],
) -> tuple[list[str], dict[str, Any], list[str]]:
    """Verify selected pack files and visual anchors on disk and compute real SHA-256 digests."""
    verified_files: list[str] = []
    anchor_sha256: dict[str, str] = {}
    verified_anchors: list[str] = []
    notes: list[str] = []
    missing_detected = False
    verified_pack_file_count = 0

    def record_file(path: Path, is_anchor: bool = False, is_pack_file: bool = False) -> bool:
        nonlocal verified_pack_file_count
        if not is_nonempty_file(path):
            return False
        path_str = str(path)
        digest = sha256_file(path)
        input_hashes[path_str] = digest
        if path_str not in verified_files:
            verified_files.append(path_str)
        if is_pack_file:
            verified_pack_file_count += 1
        if is_anchor:
            anchor_sha256[path_str] = digest
            if path_str not in verified_anchors:
                verified_anchors.append(path_str)
        return True

    # 1. Require selected pack index entry and ALL mandatory pack files + indexed anchors on disk
    if index_entry is None:
        missing_detected = True
        notes.append(f"Selected pack index entry missing under {library_root}; falling back to verified anchors.")
    elif target_mode == "app-ui":
        dir_name = str(index_entry.get("directory") or index_entry.get("recipe_id") or "")
        pack_dir = Path(str(index_entry.get("pack_dir") or (library_root / "recipes" / dir_name)))
        files_map = index_entry.get("files")
        if not isinstance(files_map, dict) or not files_map:
            missing_detected = True
            notes.append(f"Selected app-ui pack declares no files: {pack_dir}")
        else:
            for rel_val in files_map.values():
                rel_path = Path(str(rel_val))
                cand = rel_path if rel_path.is_absolute() else (library_root / "recipes" / rel_path)
                if not cand.is_file():
                    cand = pack_dir / rel_path.name
                if not record_file(cand, is_anchor=False, is_pack_file=True):
                    missing_detected = True
                    notes.append(f"Missing pack file: {cand}")
    else:
        pack_dir_str = str(index_entry.get("pack_dir") or "")
        if not pack_dir_str:
            missing_detected = True
            notes.append("Selected specimen/archetype declares no pack_dir.")
        else:
            pack_dir = Path(pack_dir_str)
            if pack_dir.is_dir():
                required_pack_files = (
                    ("archetype.md", "tokens.json", "slots.json")
                    if target_mode == "deck"
                    else ("specimen.md", "tokens.json")
                )
                for req_name in required_pack_files:
                    probe = pack_dir / req_name
                    if not record_file(probe, is_anchor=False, is_pack_file=True):
                        missing_detected = True
                        notes.append(f"Missing required pack file: {probe}")
            else:
                missing_detected = True
                notes.append(f"Missing pack_dir on disk: {pack_dir}")

    # 2. Verify ALL archetype local_anchors AND ALL indexed visual_anchors on disk
    indexed_anchors: list[str] = []
    if index_entry is not None:
        for raw in index_entry.get("visual_anchors") or []:
            s = str(raw).strip()
            if s and s not in indexed_anchors:
                indexed_anchors.append(s)

    archetype_anchors: list[str] = []
    for raw in archetype.get("local_anchors") or []:
        s = str(raw).strip()
        if s and s not in archetype_anchors:
            archetype_anchors.append(s)

    for raw_anchor in archetype_anchors:
        p = Path(raw_anchor)
        if not record_file(p, is_anchor=True):
            missing_detected = True
            notes.append(f"Archetype local anchor missing on disk: {raw_anchor}")

    for raw_anchor in indexed_anchors:
        p = Path(raw_anchor)
        if not record_file(p, is_anchor=True, is_pack_file=True):
            missing_detected = True
            notes.append(f"Indexed visual anchor missing on disk: {raw_anchor}")

    # 3. Clean fallback to a verified local file if primary anchors were missing
    if not verified_anchors:
        # Only usable artwork can be an image anchor. CSS and metadata stay out of the artwork.
        missing_detected = True
        fallback_candidates = [
            library_root / "web_specimens" / "WEB_SPEC_END01_museum_side_whisper" / "anchor.jpg",
            library_root / "archetypes" / "A6_formal_defense_guide" / "visuals" / "anchor_cover.png",
        ]
        for fb in fallback_candidates:
            if record_file(fb, is_anchor=True):
                notes.append(f"Fallback verified anchor attached: {fb}")
                break

    status = (
        "verified"
        if (not missing_detected and verified_pack_file_count >= 1 and len(verified_anchors) >= 1)
        else "fallback_used"
    )
    pack_verification = {
        "status": status,
        "verified_files": verified_files,
        "anchor_sha256": anchor_sha256,
    }
    return verified_anchors[:2], pack_verification, notes


def resolve_ref_media_path(ref: dict[str, Any]) -> Path | None:
    candidates: list[str] = []
    hero = ref.get("hero_frame")
    if isinstance(hero, str) and hero.strip():
        candidates.append(hero.strip())
    imgs = ref.get("local_images")
    if isinstance(imgs, list):
        for img in imgs:
            if isinstance(img, str) and img.strip():
                candidates.append(img.strip())

    base_dir_raw = ref.get("base_dir") or ref.get("round_dir")
    base_dir = Path(str(base_dir_raw)) if isinstance(base_dir_raw, str) and base_dir_raw.strip() else None

    for raw in candidates:
        p = Path(raw)
        if p.is_absolute() and is_nonempty_file(p):
            return p
        if base_dir is not None:
            joined = (base_dir / p).resolve()
            if is_nonempty_file(joined):
                return joined
        cwd_joined = Path(raw).resolve()
        if is_nonempty_file(cwd_joined):
            return cwd_joined
    return None


def collect_rejected_signatures(rejected_refs: list[dict[str, Any]]) -> tuple[set[str], set[str]]:
    """Collect normalized paths and SHA-256 content hashes of all rejected references."""
    rejected_paths: set[str] = set()
    rejected_hashes: set[str] = set()

    for ref in rejected_refs:
        base_dir_raw = ref.get("base_dir") or ref.get("round_dir")
        base_dir = Path(str(base_dir_raw)) if isinstance(base_dir_raw, str) and base_dir_raw.strip() else None

        for hkey in ("sha256", "hero_frame_sha256", "content_sha256"):
            hval = ref.get(hkey)
            if isinstance(hval, str) and hval.strip():
                rejected_hashes.add(hval.strip().lower())

        raw_paths: list[str] = []
        for pkey in ("hero_frame", "path", "file"):
            pval = ref.get(pkey)
            if isinstance(pval, str) and pval.strip():
                raw_paths.append(pval.strip())
        imgs = ref.get("local_images")
        if isinstance(imgs, list):
            for img in imgs:
                if isinstance(img, str) and img.strip():
                    raw_paths.append(img.strip())

        for raw in raw_paths:
            rejected_paths.add(raw.lower())
            p = Path(raw)
            candidates = [p]
            if not p.is_absolute() and base_dir is not None:
                candidates.append(base_dir / p)
            for cand in candidates:
                resolved = cand.resolve()
                rejected_paths.add(str(resolved).lower())
                if is_nonempty_file(resolved):
                    rejected_hashes.add(sha256_file(resolved).lower())

    return rejected_paths, rejected_hashes


def is_rejected_media(path: Path, rejected_paths: set[str], rejected_hashes: set[str]) -> bool:
    if str(path).lower() in rejected_paths or str(path.resolve()).lower() in rejected_paths:
        return True
    if is_nonempty_file(path) and sha256_file(path).lower() in rejected_hashes:
        return True
    return False


def build_render_slots(
    archetype: dict[str, Any],
    verified_anchors: list[str],
    accepted_refs: list[dict[str, Any]],
    rejected_refs: list[dict[str, Any]],
    input_hashes: dict[str, str],
) -> dict[str, Any]:
    """Derive render_slots strictly from accepted (prefer/keep_part) refs + non-rejected defaults."""
    rejected_paths, rejected_hashes = collect_rejected_signatures(rejected_refs)
    kept_directives: list[str] = []
    positive_media: list[Path] = []

    for ref in accepted_refs:
        aspects = ref.get("kept_aspects")
        if isinstance(aspects, list):
            for asp in aspects:
                token = str(asp).strip()
                if token and token not in kept_directives:
                    kept_directives.append(token)
        media_path = resolve_ref_media_path(ref)
        if (
            media_path is not None
            and media_path not in positive_media
            and not is_rejected_media(media_path, rejected_paths, rejected_hashes)
        ):
            positive_media.append(media_path)

    eligible_fallback_anchors: list[Path] = []
    for raw_anchor in verified_anchors:
        ap = Path(raw_anchor)
        if is_nonempty_file(ap) and not is_rejected_media(ap, rejected_paths, rejected_hashes):
            eligible_fallback_anchors.append(ap)

    primary_anchor: str | None = None
    primary_sha = ""
    secondary_anchor: str | None = None

    ordered_pool: list[Path] = list(positive_media)
    seen_resolved = {str(p.resolve()).lower() for p in ordered_pool}
    seen_hashes = {sha256_file(p).lower() for p in ordered_pool if is_nonempty_file(p)}
    for fb in eligible_fallback_anchors:
        fb_res = str(fb.resolve()).lower()
        fb_sha = sha256_file(fb).lower()
        if fb_res not in seen_resolved and fb_sha not in seen_hashes:
            ordered_pool.append(fb)
            seen_resolved.add(fb_res)
            seen_hashes.add(fb_sha)

    if ordered_pool:
        primary_path = ordered_pool[0]
        primary_anchor = str(primary_path)
        primary_sha = sha256_file(primary_path)
        input_hashes[primary_anchor] = primary_sha
        if len(ordered_pool) >= 2:
            sec_path = ordered_pool[1]
            secondary_anchor = str(sec_path)
            input_hashes[secondary_anchor] = sha256_file(sec_path)

    base_layout = str(archetype.get("layout_variant") or archetype.get("archetype_id") or "default-stage")
    base_polarity = str(archetype.get("palette_polarity") or "light")
    base_motion = str(archetype.get("motion_profile") or "restrained-180ms")

    layout_variant = base_layout
    palette_polarity = base_polarity
    motion_profile = base_motion

    if kept_directives:
        sig = "-".join(sorted(kept_directives))
        layout_variant = f"{base_layout}--{sig}"
        if "palette" in kept_directives:
            palette_polarity = f"curated-palette-{base_polarity}"
        if "motion" in kept_directives:
            motion_profile = f"curated-kinetic-{base_motion}"

    return {
        "primary_anchor": primary_anchor,
        "primary_anchor_sha256": primary_sha,
        "secondary_anchor": secondary_anchor,
        "kept_directives": kept_directives,
        "layout_variant": layout_variant,
        "palette_polarity": palette_polarity,
        "motion_profile": motion_profile,
    }


def build_subject_contract(
    mode: str,
    task: str,
    archetype: dict[str, Any],
    render_slots: dict[str, Any],
) -> dict[str, str]:
    arch_id = str(archetype.get("archetype_id") or "")
    primitives = archetype.get("required_craft_primitives") or []
    lead_primitive = str(primitives[0]) if primitives else "authored_primary_surface"

    axis_by_mode = {
        "app-ui": f"asymmetric-functional-stage ({render_slots['layout_variant']}, focus >= 65%)",
        "curate": f"curatorial-triage-split ({render_slots['layout_variant']}, focus >= 65%)",
        "web-stage": f"100dvh-frameless-focal-axis ({render_slots['layout_variant']}, whitespace >= {archetype.get('negative_space_floor', 0.55):.0%})",
        "deck": f"16x9-monolith-visual-anchor ({render_slots['layout_variant']}, breathing >= {archetype.get('negative_space_floor', 0.50):.0%})",
        "wechat": f"677px-vertical-editorial-scroll ({render_slots['layout_variant']}, inline-CSS)",
    }

    focal_by_arch = {
        "APP_EDA_TELEMETRY_SCOPE": "Live multi-channel Canvas2D oscilloscope waveform & tabular-nums electrical readouts",
        "APP_RAYCAST_LINEAR_OBSIDIAN": "Keyboard-first obsidian command palette with live action preview pane",
        "APP_MINERAL_PAPER_CURATORIAL": "1px hairline curatorial ledger table with adaptive inspection workspace",
        "APP_SWISS_DENSE_LEDGER": "Asymmetric Swiss hero KPI strip + sortable experiment ledger with inline SVG sparklines",
        "APP_COMPACT_HUD_PANEL": "Opaque anti-bleed studio quota HUD with live SVG radial arc and channel load bars",
        "WEB_KEMAO_FRAMELESS_CRYSTAL": "Handcrafted multi-facet refractive crystal SVG centerpiece + polyline leader menu",
        "WEB_ARKNIGHTS_PROCEDURAL_SVG": "Real-time procedural SVG tapered astrolabe + halftone/overprint layer + Canvas2D flock",
        "WEB_P3R_KINETIC_MASK_STAGE": "Oblique cobalt grid + polygonal SVG stencil mask + Canvas2D caustic shimmer",
        "WEB_EVA_DARKROOM_OPTICAL": "Condensed heavy Mincho display title + optical halation bloom + film grain darkroom",
        "WEB_CALLIGRAPHY_CINEMA_SCROLL": "Variable-pressure feibai calligraphy SVG title plate + selective-color cinema frame",
        "DECK_FORMAL_ACADEMIC_DEFENSE": "Full-bleed optical-scrim thesis cover + restrained high-contrast scientific claim",
        "DECK_HARDWARE_TEARDOWN_MORPH": "Darkroom rim-lit hardware teardown cutout + persistent !! Morph callouts",
        "WECHAT_SLICED_MATERIAL_ESSAY": "677px magazine masthead + seamless 0px vertical material slice progression",
        "WECHAT_INTERACTIVE_SVG_ESSAY": "677px editorial lead + inline SVG click-reveal interactive plates",
    }

    authored_asset = (
        f"{lead_primitive} | primary_anchor={render_slots['primary_anchor'] or 'procedural_only'} "
        f"| toolchain={archetype.get('production_toolchain', '')}"
    )

    return {
        "claim_or_task": task.strip(),
        "focal_subject": focal_by_arch.get(arch_id, f"Primary {mode} visual centerpiece ({lead_primitive})"),
        "composition_axis": axis_by_mode.get(mode, f"single-focus-axis ({render_slots['layout_variant']})"),
        "authored_asset_or_data": authored_asset,
    }


def build_defaults_for_unknown(mode: str, density: str) -> list[dict[str, Any]]:
    if mode in ("app-ui", "curate"):
        return [
            {
                "unknown_id": "U-1_app_ui_surface_polarity",
                "default_choice": "Match domain polarity (Mineral paper #F7F6F2 light or Obsidian #111317 dark) with 1px architectural hairlines",
                "reversible": True,
                "strength": "candidate",
            },
            {
                "unknown_id": "U-2_dense_table_meta_floor",
                "default_choice": "Body/controls >=16px; td/th/.meta-compact/kbd >=13px tabular-nums; <13px hard fail",
                "reversible": True,
                "strength": "candidate",
            },
            {
                "unknown_id": "U-3_cjk_latin_stack",
                "default_choice": "Dual-platform PingFang SC / Microsoft YaHei UI / Noto Sans CJK SC + JetBrains Mono numerals",
                "reversible": True,
                "strength": "candidate",
            },
            {
                "unknown_id": "U-4_micro_interaction_states",
                "default_choice": "All 8 states (default/hover/focus-visible/active/disabled/loading/empty/error), 160-180ms transform/opacity, focus_return",
                "reversible": True,
                "strength": "candidate",
            },
            {
                "unknown_id": "U-density",
                "default_choice": density,
                "reversible": True,
                "strength": "candidate",
            },
        ]
    if mode == "poster":
        return [
            {
                "unknown_id": "U-poster-serial-benchmark",
                "default_choice": "Single-piece strict serial CP-P0->P5 benchmark first (end-to-end parallel batch banned before 1st approved benchmark; single-stage 2-3 subagent exploration enabled); coordinator inspects pixels via read_file",
                "reversible": False,
                "strength": "verified",
            },
            {
                "unknown_id": "U-poster-craft-split",
                "default_choice": "Base-driven craft_split (Route R coherent scene + FG/BG masks; Route A studio cutouts + code composition; Route B-Clean painterly full-bleed; Route S pure vector)",
                "reversible": True,
                "strength": "verified",
            },
            {
                "unknown_id": "U-poster-resolution-and-pack",
                "default_choice": "True borrowing (keep tone/effects, adapt by layer order & proportion, strip unlinked old-host shapes); raw >=1024px, final >=2400px, export poster_pack/ + tokens.json",
                "reversible": False,
                "strength": "verified",
            },
        ]
    if mode == "video-edit":
        return [
            {"unknown_id": "U-video-source", "default_choice": "Freeze rights, protected regions and empty slots before editing",
             "reversible": True, "strength": "contract"},
            {"unknown_id": "U-video-pilot", "default_choice": "Use the original rough cut as the control for one blind A/B pilot",
             "reversible": True, "strength": "contract"},
        ]
    if mode == "web-stage":
        return [
            {
                "unknown_id": "U-web-scale-target",
                "default_choice": "Heading/body >=3.0x hard floor, 100dvh frameless stage, <=12 structural chrome divs, procedural SVG/Canvas centerpiece",
                "reversible": True,
                "strength": "candidate",
            },
            {
                "unknown_id": "U-web-reduced-motion",
                "default_choice": "IntersectionObserver offscreen pause + prefers-reduced-motion static fade equivalent",
                "reversible": True,
                "strength": "verified",
            },
        ]
    if mode == "deck":
        return [
            {
                "unknown_id": "U-deck-dual-delivery",
                "default_choice": "Edit mode (editable text/charts) + Present/Distribute mode (1080p SLIDE_FONTS=[] + multi-layer transparent PNG !! Morph)",
                "reversible": True,
                "strength": "verified",
            },
            {
                "unknown_id": "U-deck-page-number",
                "default_choice": "Zero mechanical 01/12 badges on cover & creative decks; restrained footer page number only for formal academic defense",
                "reversible": True,
                "strength": "verified",
            },
        ]
    return [
        {
            "unknown_id": "U-5_wechat_dark_mode",
            "default_choice": "677px max-width, 100% inline CSS, 2x image assets on opaque soft plates, #1F2329 ink, zero border-left walls",
            "reversible": True,
            "strength": "candidate",
        }
    ]


def detect_structural_fork(task: str, force_swatch: bool) -> dict[str, Any]:
    if force_swatch:
        return {"required": True, "reason": "explicit --round0-swatch flag requested by caller"}
    lower = task.lower()
    for needle, reason in STRUCTURAL_FORK_HINTS:
        if needle in lower:
            return {"required": True, "reason": reason}
    return {
        "required": False,
        "reason": "Reversible unknowns resolved via defaults_for_unknown[]; proceed directly to Round-1 build.",
    }


def resolve_min_stage_ratio(
    target_mode: str,
    chosen_arch: dict[str, Any],
    index_entry: dict[str, Any] | None,
    library_root: Path,
    input_hashes: dict[str, str],
) -> float:
    base_ratio = float(chosen_arch.get("min_stage_ratio") or 0.65)
    if target_mode == "app-ui" and index_entry is not None:
        files_map = index_entry.get("files")
        if isinstance(files_map, dict) and files_map.get("recipe"):
            rel_rec = Path(str(files_map["recipe"]))
            rec_path = rel_rec if rel_rec.is_absolute() else (library_root / "recipes" / rel_rec)
            rec_data, rec_digest = load_json_if_exists(rec_path)
            if rec_data is not None and rec_digest is not None:
                input_hashes[str(rec_path)] = rec_digest
                fm = rec_data.get("focus_measurement")
                if isinstance(fm, dict) and isinstance(fm.get("min_focus_area_ratio"), (int, float)):
                    base_ratio = max(base_ratio, float(fm["min_focus_area_ratio"]))
    return round(base_ratio, 4)


def build_acceptance_checks(mode: str, min_stage_ratio: float = 0.65) -> list[str]:
    if mode in ("app-ui", "curate"):
        dense_flag = " --dense-hud" if min_stage_ratio >= 0.70 else ""
        pct = int(round(min_stage_ratio * 100))
        return [
            f"gate_dom_geometry_v2.py --mode app-ui{dense_flag} --viewports 1440x900,1024x900,960x720,390x844 (exit 0)",
            "gate_craft_v3.py --mode app-ui (exit 0; >=2.5x scale polarity, interactive controls, zero AI slop)",
            f"#result-stage / [data-primary-stage] >= {pct}% at 1440px and 1024px",
            "Zero >=3 equal-width rounded/bordered/shadowed sibling card walls",
            "Body/controls >=16px; td/th/.meta-compact/kbd >=13px; zero <13px text; zero <14px handwriting",
            "Contrast >=4.5:1; pills per card <=3; zero G-06/G-07 violations; all 8 interactive states + focus_return",
        ]
    if mode == "poster":
        return [
            "CP-P0 multi-angle deconstruction & borrowing spec locked first (creator layer_build_order + borrowed_tone_and_effects vs dropped_host_bound_shapes + proportion_adaptation + AI-vs-Code craft_split)",
            "CP-P1 coordinator read_file pixel QA on clean base/raw assets (>=1024px long edge, consistent lighting, clean Alpha/masks)",
            "CP-P2B -> CP-P2F single-layer effect freeze (lock foreground during background treatment; lock background during foreground response; zero-context blind review strips unlinked props before P4)",
            "gate_poster.py --poster <poster_final.png> --poster-pack <poster_pack_dir> [--raw-assets-dir <raw_dir>] [--reference <ref_roi.png>] (exit 0; >=2400px, valid borrowing_contract & semantic_contract, zero literal title echo, zero reference pixel copy)",
        ]
    if mode == "web-stage":
        return [
            "gate_dom_geometry_v2.py --mode web-stage --viewports 1440x900,1024x900,960x720,390x844 (exit 0)",
            "gate_craft_v3.py --mode web-stage (exit 0; authored SVG/Canvas centerpiece, <=12 chrome divs, zero admin box)",
            "100dvh hero without raw 100vh; heading/body >=3.0x; body >=16px; captions >=14px (corner telemetry >=11px)",
            "Offline / zero external CDN + prefers-reduced-motion + cross-family VLM blind review",
        ]
    if mode == "video-edit":
        return [
            "Original rough cut and single pilot pass blind review with and without audio",
            "video_gate.py timeline, geometry, provenance and delivery pass on the locked cut",
            "Human review confirms source fidelity and factual accuracy",
        ]
    if mode == "deck":
        return [
            "outline_check.py pre-build contract pass + gate_craft_v3.py --mode deck (exit 0)",
            "G-01..G-28 zero violations (G-06/G-07=0, G-22 merged stat box & >=0.22in spacing & 1.25x BBox overlap=0.00)",
            "Windows CMAP check (Source Han Serif SC Heavy symbols split; <=15pt vertical uses STFANGSO.TTF)",
            "PPTxWPS safe intersection (>=3 !! Morph entities 0.75-1.1s OR zero-onClick withEffect auto-play video)",
            "Office PowerPoint COM 1080p PNG export + 1:1 CJK typographic check + golden anchor side-by-side blind check",
        ]
    return [
        "100% inline CSS (zero <style> or CSS variable dependency); max-width 677px",
        "gate_dom_geometry_v2.py --mode wechat + gate_craft_v3.py --mode wechat (exit 0; zero border-left walls)",
        "2x/3x image assets with opaque dark-mode-safe backing; zero G-06/G-07 violations",
        "390x844 mobile viewport zero horizontal overflow & contrast >=4.5:1",
    ]


_PERSONA_PACK_CACHE: dict[tuple[str, int, int], dict[str, Any]] = {}


def load_mounted_persona_pack(pack_name: str, input_hashes: dict[str, str]) -> dict[str, Any] | None:
    norm = (pack_name or "public").strip().lower()
    if norm in ("public", "none", "off", "neutral", "false"):
        return None
    folder = "owner_taste_pack" if norm in ("owner", "default", "owner_taste_pack") else norm
    pack_path = SKILL_ROOT / "profiles" / folder / "AESTHETIC_PERSONA_PACK.json"
    if not pack_path.resolve().is_relative_to((SKILL_ROOT / "profiles").resolve()):
        raise ValueError("Choose a local profile name")
    if not pack_path.is_file():
        return None
    st = pack_path.stat()
    key = (str(pack_path), st.st_mtime_ns, st.st_size)
    if key not in _PERSONA_PACK_CACHE:
        _PERSONA_PACK_CACHE[key] = {
            "sha": sha256_file(pack_path),
            "data": json.loads(pack_path.read_text(encoding="utf-8")),
        }
    entry = _PERSONA_PACK_CACHE[key]
    input_hashes[str(pack_path)] = entry["sha"]
    return entry["data"]


def match_persona_style_module(
    pack_data: dict[str, Any] | None,
    mode: str,
    task_lower: str,
) -> dict[str, Any] | None:
    if not pack_data:
        return None
    raw_modules = pack_data.get("confirmed_5star_modules")
    if not isinstance(raw_modules, list):
        raw_modules = pack_data.get("style_modules") or []
    modules = [
        m
        for m in raw_modules
        if isinstance(m, dict)
        and str(m.get("confirmation_status") or "owner_confirmed_5star") == "owner_confirmed_5star"
    ]
    eligible = [m for m in modules if mode in (m.get("applicable_modes") or [])] or modules
    if not eligible:
        return None
    best_mod: dict[str, Any] | None = None
    best_hits = 0
    for m in eligible:
        hits = sum(1 for kw in (m.get("keywords") or []) if str(kw).lower() in task_lower)
        if hits > best_hits:
            best_hits = hits
            best_mod = m
    veto_list = [v for v in (pack_data.get("owner_veto_patterns") or []) if isinstance(v, dict)]
    compass = pack_data.get("owner_taste_compass") if isinstance(pack_data.get("owner_taste_compass"), dict) else {}
    if best_mod is None or best_hits <= 0:
        return {
            "pack_id": pack_data.get("pack_id", "owner_taste_pack"),
            "module_id": None,
            "name": "Owner Taste Compass (Zero-Hit Colorless Mode)",
            "confirmation_status": "owner_taste_compass",
            "verified_5star_anchors": [],
            "tokens": {},
            "spatial_grammar": "",
            "owner_taste_compass": compass,
            "owner_veto_patterns": veto_list,
        }
    return {
        "pack_id": pack_data.get("pack_id", "owner_taste_pack"),
        "module_id": best_mod.get("module_id"),
        "name": best_mod.get("name"),
        "confirmation_status": best_mod.get("confirmation_status", "owner_confirmed_5star"),
        "verified_5star_anchors": best_mod.get("verified_5star_anchors", []),
        "tokens": best_mod.get("tokens", {}),
        "spatial_grammar": best_mod.get("spatial_grammar", ""),
        "owner_taste_compass": compass,
        "owner_veto_patterns": veto_list,
    }


def load_taste_atom_file(atom_path: Path) -> tuple[dict[str, Any], str]:
    if not atom_path.is_file():
        raise FileNotFoundError(f"Taste atom JSON file not found: {atom_path}")
    raw_bytes = atom_path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    data = json.loads(raw_bytes.decode("utf-8-sig"))
    if not isinstance(data, dict) or data.get("schema") != "TASTE_ATOM.v1":
        raise ValueError(
            f"Expected TASTE_ATOM.v1 JSON object in {atom_path}, got schema={data.get('schema') if isinstance(data, dict) else type(data).__name__!r}"
        )
    return data, digest


def apply_ephemeral_taste_atom(
    mode: str,
    render_slots: dict[str, Any],
    subject_contract: dict[str, str],
    craft_genome: dict[str, Any],
    selection_rationale: dict[str, Any],
    taste_atom: dict[str, Any],
) -> dict[str, Any]:
    """Dynamically override DesignBrief render_slots from an ephemeral TASTE_ATOM.v1 (zero kernel mutation)."""
    dims = taste_atom.get("dimensions") if isinstance(taste_atom.get("dimensions"), dict) else {}
    overrides = (
        taste_atom.get("render_slot_overrides")
        if isinstance(taste_atom.get("render_slot_overrides"), dict)
        else {}
    )
    pal_dim = dims.get("palette_ladder") if isinstance(dims.get("palette_ladder"), dict) else {}
    spa_dim = dims.get("spatial_composition") if isinstance(dims.get("spatial_composition"), dict) else {}
    mat_dim = dims.get("material_optics") if isinstance(dims.get("material_optics"), dict) else {}
    typ_dim = dims.get("typography_tension") if isinstance(dims.get("typography_tension"), dict) else {}
    mot_dim = dims.get("motion_damping") if isinstance(dims.get("motion_damping"), dict) else {}

    polarity_class = str(
        overrides.get("taste_polarity_class") or pal_dim.get("polarity") or ""
    ).strip()
    canonical_pal = str(
        overrides.get("palette_polarity") or pal_dim.get("canonical_palette_polarity") or ""
    ).strip()
    if not canonical_pal and polarity_class:
        canonical_pal = "cobalt-obsidian" if polarity_class == "dark-obsidian" else (
            "alabaster-crimson" if polarity_class == "high-key-paper" else "cobalt-obsidian"
        )

    layout_variant = str(
        overrides.get("layout_variant") or spa_dim.get("recommended_layout") or ""
    ).strip()
    motion_profile = str(
        overrides.get("motion_profile") or mot_dim.get("motion_profile") or ""
    ).strip()
    mat_primitives = [
        str(x).strip()
        for x in (
            overrides.get("material_primitives")
            or mat_dim.get("suggested_craft_primitives")
            or []
        )
        if str(x).strip()
    ]
    oklch_tokens = overrides.get("oklch_tokens")
    if not isinstance(oklch_tokens, dict) and pal_dim:
        oklch_tokens = {
            k: pal_dim[k]
            for k in ("bg_oklch", "surface_oklch", "ink_oklch", "accent_oklch", "bg_hex", "surface_hex", "ink_hex", "accent_hex")
            if k in pal_dim
        }

    if canonical_pal:
        render_slots["palette_polarity"] = canonical_pal
    if polarity_class:
        render_slots["taste_polarity_class"] = polarity_class
    if layout_variant:
        render_slots["layout_variant"] = layout_variant
    if motion_profile:
        render_slots["motion_profile"] = motion_profile
    if mat_primitives:
        render_slots["material_primitives"] = list(mat_primitives)
    if isinstance(oklch_tokens, dict) and oklch_tokens:
        render_slots["oklch_tokens"] = dict(oklch_tokens)
    if typ_dim:
        render_slots["typography_tension"] = dict(typ_dim)
    if mot_dim:
        render_slots["motion_damping"] = dict(mot_dim)

    label = str(taste_atom.get("label") or "ephemeral_atom").strip()
    render_slots["taste_atom_ephemeral"] = True
    render_slots["taste_atom_label"] = label

    if layout_variant:
        subject_contract["composition_axis"] = (
            f"ephemeral-taste-axis ({mode}:{layout_variant}, polarity={polarity_class or canonical_pal})"
        )
    if mat_primitives:
        existing_prims = list(craft_genome.get("required_craft_primitives") or craft_genome.get("craft_primitives") or [])
        merged_prims = list(mat_primitives) + [p for p in existing_prims if p not in mat_primitives]
        craft_genome["ephemeral_material_primitives"] = list(mat_primitives)
        craft_genome["required_craft_primitives"] = merged_prims
        subject_contract["authored_asset_or_data"] = (
            f"{mat_primitives[0]} | ephemeral_taste_atom={label} | primary_anchor={render_slots.get('primary_anchor') or 'procedural_only'}"
        )

    inf_list = selection_rationale.setdefault("curated_influence", [])
    if isinstance(inf_list, list):
        inf_list.append(
            f"ephemeral_taste_atom:{label} (polarity={polarity_class or canonical_pal}, layout={layout_variant}, motion={motion_profile})"
        )

    return {
        "schema": "TASTE_ATOM.v1",
        "ephemeral": True,
        "label": label,
        "polarity": polarity_class or canonical_pal,
        "layout_variant": layout_variant,
        "motion_profile": motion_profile,
        "material_primitives": mat_primitives,
        "oklch_tokens": oklch_tokens if isinstance(oklch_tokens, dict) else {},
    }


def _video_manifests(root: Path) -> list[tuple[str, Path]]:
    """Only index the motion domain and the two curated rounds, never web specimens."""
    manifests = []
    for collection, name in (("domain_E", "manifest_r35_E.jsonl"),
                             ("r37", "r37_harvest_manifest.json"),
                             ("r39", "r39_harvest_manifest.json")):
        candidates = {root / name, root / "rounds" / name}
        if collection == "domain_E":
            candidates.add(root / "domain_E_video_and_motion" / name)
            candidates.update(root.glob(f"rounds/*/domain_E_video_and_motion/{name}"))
        candidates.update(root.glob(f"rounds/*/{name}"))
        for path in sorted(candidates):
            if path.is_file() and path.resolve().is_relative_to(root):
                manifests.append((collection, path))
    return manifests


def _video_rows(path: Path, input_hashes: dict[str, str], issues: list[str]):
    raw = path.read_bytes()
    input_hashes[str(path)] = hashlib.sha256(raw).hexdigest()
    text = raw.decode("utf-8-sig")
    if path.suffix == ".jsonl":
        for line_no, line in enumerate(text.split("\n"), 1):
            if not line.strip():
                continue
            try:
                yield line_no, json.loads(line)
            except json.JSONDecodeError:
                issues.append(f"{path.name}:{line_no} invalid JSON")
    else:
        data = json.loads(text)
        rows = data.get("items") if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise ValueError("expected a video metadata array")
        yield from enumerate(rows, 1)


def _video_evidence(row: dict[str, Any], manifest: Path, root: Path) -> tuple[str, Path] | None:
    if str(row.get("status", "success")).lower() not in ("success", "ok", "verified", "ready"):
        return None
    if str(row.get("kind", row.get("type", "video"))).lower() not in ("video", "motion"):
        return None
    if row.get("verification_tag") in ("SIMULATED", "AIGC_CONCEPT"):
        return None

    def local(raw: Any, suffixes: tuple[str, ...]) -> Path | None:
        if not isinstance(raw, str) or not raw.lower().endswith(suffixes):
            return None
        for base in (manifest.parent, manifest.parent.parent, root):
            candidate = base / raw
            if candidate.is_relative_to(root):
                resolved = candidate.resolve()
                if resolved.is_relative_to(root) and is_nonempty_file(resolved):
                    return resolved
        return None

    for field in ("raw_video_path", "video_path", "local_path", "path"):
        clip = local(row.get(field), (".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"))
        if clip:
            return "video", clip

    # Some successful harvests contain image carousels with a nominal duration.
    frames = row.get("frames")
    duration = row.get("duration_sec")
    if isinstance(frames, list) and type(duration) in (int, float) and duration > 0 and not any(
        "carousel" in str(frame).lower() for frame in frames
    ):
        stills = {p for frame in frames if (p := local(frame, (".jpg", ".jpeg", ".png", ".webp")))}
        if len(stills) >= 2:
            return "keyframes", min(stills)
    return None


def _video_brief(task: str, library_root: Path, density: str, force_swatch: bool,
                 curated_refs: list[dict[str, Any]] | None, persona_pack: str,
                 taste_atom: dict[str, Any] | None, taste_atom_path: Path | None) -> dict[str, Any]:
    root = library_root.resolve()
    accepted, rejected = partition_curated_refs(curated_refs)
    rejected_paths, rejected_hashes = collect_rejected_signatures(rejected)
    hashes: dict[str, str] = {}
    issues: list[str] = []
    counts = {"domain_E": 0, "r37": 0, "r39": 0}
    samples = []
    tokens = tokenize(task)
    for collection, manifest in _video_manifests(root):
        try:
            for row_no, row in _video_rows(manifest, hashes, issues):
                if not isinstance(row, dict):
                    issues.append(f"{manifest.name}:{row_no} expected an object")
                    continue
                evidence = _video_evidence(row, manifest, root)
                if not evidence:
                    continue
                kind, path = evidence
                if rejected and is_rejected_media(path, rejected_paths, rejected_hashes):
                    continue
                tags = " ".join(str(row.get(k, "")) for k in (
                    "mechanism_tags", "tags", "camera_and_lighting", "sub_category",
                    "core_design_dna", "category", "summary_zh", "title",
                ))
                matches = sorted(tokens & tokenize(tags))
                counts[collection] += 1
                samples.append({"collection": collection, "manifest": str(manifest), "row": row_no,
                                "evidence": kind, "path": str(path), "matched_keywords": matches})
        except (OSError, ValueError) as exc:
            issues.append(f"{manifest.name}: {exc}")
    samples.sort(key=lambda s: (-len(s["matched_keywords"]), s["evidence"] != "video",
                                s["manifest"], s["row"]))
    gap = None if samples else {"reason": "no_usable_local_video_samples", "library_root": str(root),
                                "collections": list(counts), "issues": issues}

    # Reference footage informs editing decisions. Only accepted user media can occupy a slot.
    reference = MODE_TO_REFERENCE["video-edit"]
    genome = {"mode": "video-edit", "archetype_id": "VIDEO_TIMELINE", "layout_variant": "timeline",
              "motion_profile": "cut-list", "palette_polarity": "source", "provenance_strength": "contract"}
    slots = build_render_slots(genome, [], accepted, rejected, hashes)
    subject = {"claim_or_task": task.strip(), "composition_axis": "timeline",
               "authored_asset_or_data": "authorized source slots"}
    rationale = {"matched_keywords": samples[0]["matched_keywords"] if samples else [],
                 "curated_influence": slots["kept_directives"].copy()}
    if taste_atom_path is not None:
        if taste_atom is None:
            taste_atom, _ = load_taste_atom_file(taste_atom_path)
        hashes[str(taste_atom_path)] = sha256_file(taste_atom_path)
    summary = (apply_ephemeral_taste_atom("video-edit", slots, subject, genome, rationale, taste_atom)
               if taste_atom is not None else None)
    pack = load_mounted_persona_pack(persona_pack, hashes)
    if pack:
        pack = {**pack, "confirmed_5star_modules": [
            m for m in pack.get("confirmed_5star_modules", []) if "video-edit" in m.get("applicable_modes", [])
        ]}
    return {
        "schema": "DESIGN_BRIEF.v2", "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "video-edit", "task": task, "density": density, "persona": MODE_TO_PERSONA["video-edit"],
        "mounted_persona_pack": match_persona_style_module(pack, "video-edit", task.lower()),
        "ephemeral_taste_atom": summary, "reference_doc": reference,
        "chosen_recipe": "VIDEO_TIMELINE@1", "recipe_detail": {
            "id": "VIDEO_TIMELINE", "version": "1", "source": reference, "evidence_strength": "contract"},
        "video_samples": samples[:3], "video_sample_gap": gap,
        "pack_verification": {"status": "gap" if gap else "local_media_present", "counts": counts},
        "input_hashes": hashes, "notes": issues, "selection_rationale": rationale,
        "review_material": {"rejected_references": rejected}, "alternative_candidates": [],
        "craft_genome": genome, "subject_contract": subject, "render_slots": slots,
        "isolation_guards": {"step_b_open_web_search": "OFF", "ppt_ooxml_loaded": False,
                             "wallpaper_backdrop_allowed": False, "serial_benchmark_first": True},
        "pre_flight_minefield_top5": ["主体不明", "叙事误读", "无动机切点", "冗余效果", "虚构事实"],
        "defaults_for_unknown": build_defaults_for_unknown("video-edit", density),
        "round0_swatch": detect_structural_fork(task, force_swatch),
        "acceptance_checks": build_acceptance_checks("video-edit"),
    }


def build_design_brief(
    mode: str,
    task: str,
    library_root: Path = DEFAULT_LIBRARY_ROOT,
    density: str = "standard",
    force_swatch: bool = False,
    curated_refs: list[dict[str, Any]] | None = None,
    persona_pack: str = "public",
    taste_atom: dict[str, Any] | None = None,
    taste_atom_path: Path | None = None,
    poster_pack_dir: Path | None = None,
) -> dict[str, Any]:
    if mode not in MODE_TO_PERSONA:
        raise ValueError(f"Unsupported mode {mode!r}; expected one of {sorted(MODE_TO_PERSONA)}")

    if mode == "video-edit":
        return _video_brief(task, library_root, density, force_swatch, curated_refs,
                            persona_pack, taste_atom, taste_atom_path)

    input_hashes: dict[str, str] = {}
    kernel_path = SKILL_ROOT / "kernel" / "TASTE_INVARIANT_KERNEL.md"
    css_path = SKILL_ROOT / "kernel" / "surface_and_cjk_recipes.css"
    for p in (kernel_path, css_path):
        if p.is_file():
            input_hashes[str(p)] = sha256_file(p)

    genome = load_genome_graph(input_hashes)
    clusters_by_id = {
        str(c["cluster_id"]): c
        for c in (genome.get("clusters") or [])
        if isinstance(c, dict) and c.get("cluster_id")
    }

    target_mode = "app-ui" if mode == "curate" else ("web-stage" if mode == "poster" else mode)
    task_lower = task.lower()
    task_tokens = tokenize(task)
    formal_defense = is_formal_defense_task(task_lower)
    accepted_refs, rejected_refs = partition_curated_refs(curated_refs)

    mode_archetypes = [
        a
        for a in (genome.get("archetypes") or [])
        if isinstance(a, dict) and a.get("mode") == target_mode
    ]
    if not mode_archetypes:
        raise ValueError(f"No archetypes found in GENOME_GRAPH_V3.json for mode={target_mode!r}")

    eligible = [
        a
        for a in mode_archetypes
        if not (formal_defense and bool(a.get("forbid_formal_defense")))
        and density in (a.get("compatible_densities") or ["standard", "high"])
    ]
    if not eligible:
        raise ValueError(
            f"All archetypes for mode={target_mode!r}, density={density!r} were excluded by eligibility guards"
        )

    scored_rows: list[tuple[int, str, dict[str, Any], list[str], list[str]]] = []
    for arch in eligible:
        sc, kws, inf = score_archetype(arch, task_lower, task_tokens, density, accepted_refs)
        scored_rows.append((sc, str(arch["archetype_id"]), arch, kws, inf))

    mounted_pack = load_mounted_persona_pack(persona_pack, input_hashes)

    # Deterministic ranking: highest score first, then lexicographic archetype_id.
    # When --persona-pack none is explicitly requested and no archetype keywords/curated refs matched (top_score == 0),
    # prefer a neutral Swiss/frameless architectural archetype instead of tie-breaking to owner IP specimens.
    scored_rows.sort(key=lambda row: (-row[0], row[1]))
    if mounted_pack is None and scored_rows and scored_rows[0][0] == 0 and not accepted_refs:
        neutral_pref = {
            "web-stage": "WEB_KEMAO_FRAMELESS_CRYSTAL",
            "app-ui": "APP_SWISS_DENSE_LEDGER",
            "deck": "DECK_BROADSHEET_EDITORIAL",
            "wechat": "WECHAT_EDITORIAL_LONGFORM",
        }.get(target_mode)
        if neutral_pref:
            scored_rows.sort(key=lambda row: (-row[0], 0 if row[1] == neutral_pref else 1, row[1]))

    top_score, top_arch_id, chosen_arch, matched_keywords, curated_influence = scored_rows[0]
    runner_up = scored_rows[1][1] if len(scored_rows) > 1 else None

    cluster_info = clusters_by_id.get(str(chosen_arch.get("cluster_id") or ""), {})
    # Guardrail: C14_UNVERIFIED_DISCOVERY_POOL_UNKNOWN must never be emitted as verified
    provenance_strength = str(chosen_arch.get("provenance_strength") or "UNKNOWN")
    if chosen_arch.get("cluster_id") == "C14_UNVERIFIED_DISCOVERY_POOL_UNKNOWN" and provenance_strength == "verified":
        provenance_strength = "UNKNOWN"

    index_lookup, index_data, index_path = load_index_lookup(target_mode, library_root, input_hashes)
    rec_or_spec_id = str(chosen_arch["recipe_or_specimen_id"])
    index_entry = index_lookup.get(rec_or_spec_id)

    verified_anchors, pack_verification, notes = verify_pack_and_anchors(
        target_mode=target_mode,
        archetype=chosen_arch,
        index_entry=index_entry,
        library_root=library_root,
        input_hashes=input_hashes,
    )

    if index_entry is not None and index_path is not None:
        if target_mode == "app-ui":
            version = str(index_entry.get("version") or (index_data or {}).get("schema") or "3.0.0")
            pack_dir = str(
                index_entry.get("pack_dir")
                or (library_root / "recipes" / str(index_entry.get("directory") or rec_or_spec_id))
            )
            ev_strength = index_entry.get("evidence_strength")
            if not isinstance(ev_strength, (str, dict)):
                ev_strength = provenance_strength
        else:
            version = str((index_data or {}).get("schema") or "GENOME_GRAPH.v3")
            pack_dir = str(index_entry.get("pack_dir") or "")
            ev_strength = provenance_strength if pack_verification["status"] == "verified" else "candidate"
        rec_name = str(index_entry.get("name") or index_entry.get("title") or rec_or_spec_id)
        rec_source = str(index_path)
    else:
        notes.append(f"{rec_or_spec_id} not found in library index under {library_root}; using GENOME_GRAPH.v3 contract.")
        version = "3.0.0-genome-contract"
        rec_name = str(chosen_arch.get("archetype_id") or BUILTIN_APP_UI_FALLBACK_RECIPE["name"])
        rec_source = str(GENOME_GRAPH_PATH)
        pack_dir = str(SKILL_ROOT / "genome")
        ev_strength = "candidate" if provenance_strength == "verified" else provenance_strength

    min_stage_ratio = resolve_min_stage_ratio(
        target_mode=target_mode,
        chosen_arch=chosen_arch,
        index_entry=index_entry,
        library_root=library_root,
        input_hashes=input_hashes,
    )

    recipe_detail: dict[str, Any] = {
        "id": rec_or_spec_id,
        "archetype_id": top_arch_id,
        "version": version,
        "name": rec_name,
        "source": rec_source,
        "pack_dir": pack_dir,
        "visual_anchors": verified_anchors,
        "evidence_strength": ev_strength,
        "min_stage_ratio": min_stage_ratio,
    }
    if index_entry is not None and isinstance(index_entry.get("files"), dict):
        recipe_detail["files"] = index_entry["files"]
    if index_data is not None and isinstance(index_data.get("interactive_calibration_tools"), list):
        recipe_detail["interactive_calibration_tools"] = index_data["interactive_calibration_tools"]

    alternatives = [
        {
            "id": str(row[2]["recipe_or_specimen_id"]),
            "archetype_id": row[1],
            "name": str(
                (index_lookup.get(str(row[2]["recipe_or_specimen_id"])) or {}).get("name")
                or (index_lookup.get(str(row[2]["recipe_or_specimen_id"])) or {}).get("title")
                or row[1]
            ),
            "score": row[0],
        }
        for row in scored_rows[1:3]
    ]

    craft_genome = dict(chosen_arch)
    craft_genome["provenance_strength"] = provenance_strength
    craft_genome["local_anchors"] = verified_anchors
    craft_genome["cluster_asset_count"] = int(cluster_info.get("asset_count", 0))
    craft_genome["cluster_provenance_tier"] = str(cluster_info.get("provenance_tier", "UNKNOWN"))
    craft_genome["min_stage_ratio"] = min_stage_ratio

    render_slots = build_render_slots(
        archetype=chosen_arch,
        verified_anchors=verified_anchors,
        accepted_refs=accepted_refs,
        rejected_refs=rejected_refs,
        input_hashes=input_hashes,
    )

    subject_contract = build_subject_contract(
        mode=mode,
        task=task,
        archetype=chosen_arch,
        render_slots=render_slots,
    )

    selection_rationale = {
        "score": top_score,
        "matched_keywords": matched_keywords,
        "runner_up": runner_up,
        "curated_influence": curated_influence,
    }

    review_material = {
        "rejected_references": rejected_refs,
    }

    isolation_guards = {
        "step_b_open_web_search": "OFF" if mode == "app-ui" else "ALLOWED_SINGLE_GENRE",
        "uupm_engine_scope": (
            "RESTRICTED_TO_UX_CHART_OR_STACK_ONLY"
            if mode == "app-ui"
            else "SECONDARY_ENGINEERING_ONLY"
        ),
        "ppt_ooxml_loaded": mode == "deck",
        "wallpaper_backdrop_allowed": mode in ("web-stage", "deck", "poster"),
        "formal_defense_guard_active": formal_defense,
        "serial_benchmark_first": True,
        "parallel_swarm_batch_banned_before_benchmark": True,
        "single_stage_subagent_exploration_enabled": True,
    }

    mounted_pack = load_mounted_persona_pack(persona_pack, input_hashes)
    matched_style_module = match_persona_style_module(mounted_pack, mode, task_lower)

    # Strict cross-medium isolation for `--mode poster`: never leak a `web-stage` website specimen
    # (e.g. WEB_SPEC_END01 / WEB_KEMAO_FRAMELESS_CRYSTAL) into a static poster DesignBrief.
    if mode == "poster":
        poster_refs = build_render_slots({}, [], accepted_refs, rejected_refs, input_hashes)
        recipe_detail = {
            "id": "POSTER_MULTI_ROUTE_CRAFT_KERNEL",
            "archetype_id": "POSTER_CRAFT_CONTRACT",
            "version": "3.0.0-poster-contract",
            "name": "Poster Multi-Route Craft Kernel (Route R / A / B-Clean / S)",
            "source": str(MODE_TO_REFERENCE["poster"]),
            "pack_dir": str(SKILL_ROOT / "references"),
            "visual_anchors": [],
            "evidence_strength": "contract",
            "min_stage_ratio": min_stage_ratio,
        }
        craft_genome = {
            "archetype_id": "POSTER_CRAFT_CONTRACT",
            "mode": "poster",
            "cluster_id": "POSTER_MULTI_ROUTE_CRAFT",
            "provenance_strength": "contract",
            "local_anchors": [],
            "cluster_asset_count": 0,
            "cluster_provenance_tier": "contract",
            "min_stage_ratio": min_stage_ratio,
            "production_toolchain": "D-P1..D-P4 deconstruction -> Route R / A / B-Clean / S -> poster_pack/ + gate_poster.py",
        }
        subject_contract = {
            "claim_or_task": task.strip(),
            "focal_subject": f"Poster focal subject derived from D-P1..D-P4 deconstruction ({task.strip()})",
            "composition_axis": "defined-in-spatial-energy-contract",
            "authored_asset_or_data": "poster_route_selected_at_CP_P0",
        }
        alternatives = []
        selection_rationale = {
            "score": 0,
            "matched_keywords": [],
            "runner_up": None,
            "curated_influence": ["poster_mode_isolated_from_web_stage_specimens"],
        }
        render_slots = {
            "palette_polarity": "derived-from-poster-deconstruction",
            "layout_variant": "poster-multi-route",
            "motion_profile": "static-print-2400px",
            "primary_anchor": poster_refs.get("primary_anchor") or "",
            "secondary_anchor": poster_refs.get("secondary_anchor") or "",
            "kept_directives": poster_refs.get("kept_directives", []),
            "material_primitives": [],
            "typography_tension": "adaptive-quiet-zone-or-optical-fusion",
        }
        pack_verification = {
            "pack_dir": str(SKILL_ROOT / "references"),
            "checked": True,
            "isolated_poster_mode": True,
            "missing_anchors": [],
        }

    # When --persona-pack none is explicitly requested without session-curated overrides,
    # strictly decouple from personal anchors, round paths, and owner IP archetypes across all 4 modes.
    if mounted_pack is None and not accepted_refs and mode != "poster" and persona_pack != "public":
        neutral_arch_id = f"NEUTRAL_{target_mode.upper().replace('-', '_')}_KERNEL"
        neutral_rec_id = (
            "UI_REC_04_swiss_dense_ledger"
            if target_mode == "app-ui"
            else f"NEUTRAL_{target_mode.upper().replace('-', '_')}_SPECIMEN"
        )
        recipe_detail = {
            "id": neutral_rec_id,
            "archetype_id": neutral_arch_id,
            "version": "3.0.0-neutral-kernel",
            "name": f"Neutral Architectural Kernel ({target_mode})",
            "source": str(kernel_path),
            "pack_dir": str(SKILL_ROOT / "kernel"),
            "visual_anchors": [],
            "evidence_strength": "kernel",
            "min_stage_ratio": min_stage_ratio,
        }
        craft_genome = {
            "archetype_id": neutral_arch_id,
            "mode": target_mode,
            "cluster_id": "NEUTRAL_SWISS_ARCHITECTURAL_KERNEL",
            "provenance_strength": "kernel",
            "local_anchors": [],
            "cluster_asset_count": 0,
            "cluster_provenance_tier": "kernel",
            "min_stage_ratio": min_stage_ratio,
            "craft_primitives": ["swiss_grid", "proportional_elevation", "hairline_rule"],
            "production_toolchain": "HTML5 / SVG / CSS Grid",
        }
        render_slots["primary_anchor"] = ""
        render_slots["primary_anchor_sha256"] = ""
        render_slots["secondary_anchor"] = ""
        render_slots["secondary_anchor_sha256"] = ""
        render_slots["layout_variant"] = "editorial-serif-spine"
        render_slots["palette_polarity"] = "vermilion-ivory"
        render_slots["motion_profile"] = "precision-vernier"
        render_slots["neutral_kernel_mode"] = True
        subject_contract = {
            "claim_or_task": task.strip(),
            "focal_subject": f"Neutral architectural {target_mode} proportion & typographic hierarchy",
            "composition_axis": f"swiss-asymmetric-grid ({render_slots['layout_variant']})",
            "authored_asset_or_data": "swiss_grid | primary_anchor=procedural_only | toolchain=HTML5/SVG/CSS",
        }
        pack_verification = {
            "status": "kernel_neutral",
            "verified_files": [str(kernel_path), str(css_path)],
            "anchor_sha256": {},
            "missing_count": 0,
        }
        alternatives = []
        selection_rationale = {
            "score": 0,
            "matched_keywords": [],
            "runner_up": None,
            "curated_influence": ["persona_pack=none (neutral architectural kernel active)"],
        }
        input_hashes = {
            k: v
            for k, v in input_hashes.items()
            if str(SKILL_ROOT) in k
        }

    loaded_taste_atom = taste_atom
    if loaded_taste_atom is None and taste_atom_path is not None:
        loaded_taste_atom, atom_sha = load_taste_atom_file(taste_atom_path)
        input_hashes[str(taste_atom_path)] = atom_sha
    elif loaded_taste_atom is not None and taste_atom_path is not None and taste_atom_path.is_file():
        input_hashes[str(taste_atom_path)] = sha256_file(taste_atom_path)

    ephemeral_taste_summary: dict[str, Any] | None = None
    if loaded_taste_atom is not None:
        ephemeral_taste_summary = apply_ephemeral_taste_atom(
            mode=mode,
            render_slots=render_slots,
            subject_contract=subject_contract,
            craft_genome=craft_genome,
            selection_rationale=selection_rationale,
            taste_atom=loaded_taste_atom,
        )

    pre_flight_minefield_by_mode = {
        "poster": [
            "禁残留旧主体伴生环境（如换主体仍垫山雾）",
            "禁把寓意直白画成玩具简笔画/连环画（须留语义余味）",
            "禁解释焦虑副标、中式无故红印章与跨题材等宽英文底签",
            "光学融字须守单字边缘对比度>=3:1与中文阅读序",
            "禁套测试夹具强抽空底图或死平矢量冒充手绘",
        ],
        "app-ui": [
            "禁壁纸底图(W-PIT-02)与宣传大标题+灰字副标",
            "禁6+1px切豆腐方框墙与3-4格等宽KPI条",
            "禁单卡>3胶囊药丸与960-1150px断字截断",
            "禁<14px手写体与脏灰蓝/泛黄腻子夹生底",
            "所有交互须8态完备且零歧义(<=240ms)",
        ],
        "web-stage": [
            "禁裸<video controls>与z=0二维贴纸拼凑",
            "禁切豆腐方框墙、大段工程旁白与假英文眉标",
            "禁暗房硬贴无羽化纯白截图与泥泞紫靛渐变",
            "须建立z_bg/z_mid/z_fg三层景深与无框L5.5控件",
            "须通过1440/1024/390三视口60fps双门禁",
        ],
        "deck": [
            "正文>=16pt且单页<=55字(封面<=30字零介绍导语)",
            "禁低对比柔焦磨砂玻璃字(G-13)与页底AI小字",
            "禁三等分等宽卡片盒与连页同构KPI仪表盘",
            "禁单字孤行/行首避头标点/编辑态文本框重叠(G-22)",
            "动态版严守PPTxWPS !! Morph安全交集或零onClick自播短片",
        ],
        "wechat": [
            "100% Inline CSS(<=677px)严禁依赖<style>或backdrop-filter",
            "禁柔焦低对比文字防微信二次压缩发糊及深色反色失效",
            "禁border-left引用砖墙与假英文装饰眉标",
            "高清2x/3x切片0px无缝衔接且浅/深色底板安全",
            "390x844零横向溢出且正文对比度>=4.5:1",
        ],
    }

    return {
        "schema": "DESIGN_BRIEF.v2",
        "genome_version": "GENOME_GRAPH.v3",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "persona": MODE_TO_PERSONA[mode],
        "mounted_persona_pack": matched_style_module,
        "pre_flight_minefield_top5": pre_flight_minefield_by_mode.get(mode, pre_flight_minefield_by_mode["poster"]),
        "ephemeral_taste_atom": ephemeral_taste_summary,
        "density": density,
        "task": task,
        "reference_doc": MODE_TO_REFERENCE[mode],
        "kernel_css": str(css_path),
        "chosen_recipe": f"{recipe_detail['id']}@{recipe_detail['version']}",
        "min_stage_ratio": min_stage_ratio,
        "recipe_detail": recipe_detail,
        "alternative_candidates": alternatives,
        "selection_rationale": selection_rationale,
        "pack_verification": pack_verification,
        "subject_contract": subject_contract,
        "craft_genome": craft_genome,
        "render_slots": render_slots,
        "review_material": review_material,
        "isolation_guards": isolation_guards,
        "input_hashes": input_hashes,
        "applied_preference_ids": [
            "TASTE-K1-MEDIUM-TACTILITY",
            "TASTE-K2-SCALE-POLARITY-SINGLE-FOCUS",
            "TASTE-K3-CRAFTED-WHITESPACE",
            "TASTE-K4-DECISIVE-POLARITY",
            "TASTE-K5-SPATIAL-INTERLOCK-OR-ZERO-WALLPAPER",
            "TASTE-K6-KINETIC-CONTINUITY-CROSS-HOST",
            "TASTE-K7-PLAIN-NATURAL-CHINESE",
        ],
        "defaults_for_unknown": build_defaults_for_unknown(mode, density),
        "round0_swatch": detect_structural_fork(task, force_swatch),
        "acceptance_checks": build_acceptance_checks(mode, min_stage_ratio=min_stage_ratio),
        "notes": notes,
    }


def load_curated_picks_file(picks_path: Path) -> list[dict[str, Any]]:
    if not picks_path.is_file():
        raise FileNotFoundError(f"Curated picks JSON file not found: {picks_path}")
    raw = json.loads(picks_path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        items = [x for x in raw if isinstance(x, dict)]
    elif isinstance(raw, dict) and isinstance(raw.get("items"), list):
        items = [x for x in raw["items"] if isinstance(x, dict)]
    else:
        raise ValueError(f"Curated picks file must be a JSON array or object with 'items': {picks_path}")
    base_dir = str(picks_path.resolve().parent)
    enriched: list[dict[str, Any]] = []
    for item in items:
        row = dict(item)
        row.setdefault("base_dir", base_dir)
        enriched.append(row)
    return enriched


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Match task + mode/persona to a genome archetype & recipe and emit DesignBrief JSON.")
    parser.add_argument("--mode", required=True, choices=sorted(MODE_TO_PERSONA))
    parser.add_argument("--task", required=True, help="Plain task description")
    parser.add_argument("--density", default="standard", choices=["standard", "high"])
    parser.add_argument("--library-root", default=str(DEFAULT_LIBRARY_ROOT))
    parser.add_argument("--round0-swatch", action="store_true")
    parser.add_argument("--curated-picks", default="", help="Optional JSON file of curated picks (prefer/keep_part/reject)")
    parser.add_argument("--persona-pack", default="public", help="public uses the bundled graph, none selects the neutral fallback, or name a local profile")
    parser.add_argument("--taste-atom", default="", help="Optional ephemeral TASTE_ATOM.v1 JSON path to dynamically override render_slots (zero kernel mutation)")
    parser.add_argument("--poster-pack", default="", help="Optional upstream poster_pack/ directory to lock tokens and layered plates for poster->web-stage / poster->deck expansion")
    parser.add_argument("--out", default="", help="Optional output path for DesignBrief JSON")
    args = parser.parse_args(argv)

    curated_refs = load_curated_picks_file(Path(args.curated_picks)) if args.curated_picks else None
    taste_atom_path = Path(args.taste_atom) if args.taste_atom else None
    poster_pack_dir = Path(args.poster_pack) if args.poster_pack else None
    brief = build_design_brief(
        mode=args.mode,
        task=args.task,
        library_root=Path(args.library_root),
        density=args.density,
        force_swatch=args.round0_swatch,
        curated_refs=curated_refs,
        persona_pack=args.persona_pack,
        taste_atom_path=taste_atom_path,
        poster_pack_dir=poster_pack_dir,
    )
    if poster_pack_dir and poster_pack_dir.is_dir():
        tokens_p = poster_pack_dir / "tokens.json"
        locked_tokens = json.loads(tokens_p.read_text(encoding="utf-8")) if tokens_p.is_file() else {}
        plates = sorted(
            (p.resolve() for p in poster_pack_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES),
            key=lambda p: (0 if p.name.startswith("hero_layer_") else (1 if p.name != "bg_surface.png" else 2), p.name),
        )
        plate_strs = [str(p) for p in plates]
        brief["upstream_poster_pack"] = {
            "dir": str(poster_pack_dir.resolve()),
            "tokens_path": str(tokens_p.resolve()) if tokens_p.is_file() else None,
            "locked_tokens": locked_tokens,
            "layered_plates": plate_strs,
        }
        if isinstance(brief.get("render_slots"), dict):
            brief["render_slots"]["locked_poster_tokens"] = locked_tokens
            if plate_strs:
                brief["render_slots"]["primary_anchor"] = plate_strs[0]
    rendered = json.dumps(brief, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
