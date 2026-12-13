"""Live DOM/Runtime Positive Craft & Anti-AI-Slop Gate v3 (`gate_craft_v3.py`).

Schema: CRAFT_TELEMETRY_GATE.v3 (ZERO pixel-entropy hard gate!)

Pairs with `gate_dom_geometry_v2.py` to enforce positive craft telemetry and
eliminate AI-slop across all 4 `/designer` modes (`web-stage`, `app-ui`,
`deck`, `wechat`) using live Playwright Chromium evaluation (`dom_geometry_runner.mjs`):
  - `SLOP_SCALE_POLARITY`: mode-specific typographic hierarchy polarity
  - `SLOP_STERILE_WIREFRAME`: rejects bare text/table wireframes lacking authored craft
  - `SLOP_ADMIN_CHROME_ON_STAGE` & `SLOP_PICTURE_IN_BOX`: kills 0px admin boxes & picture-in-box web stages
  - `SLOP_META_PROMPT_COPY`, `SLOP_CHINESE_CLICHE`, `SLOP_MECHANICAL_BADGE`, `SLOP_HERO_COPY_BLOAT`
  - `SLOP_WECHAT_LEFT_BAR_WALL`: bans >= 3 repeated border-left callout walls in WeChat
  - `SLOP_EXTERNAL_CDN`: bans external http(s):// network assets in local standalone specimens
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
RUNNER_MJS = SCRIPT_DIR / "dom_geometry_runner.mjs"
EMPIRICAL_RULES_V4_PATH = SKILL_ROOT / "minefield" / "AI_SLOP_EMPIRICAL_RULES_V4.json"


def load_empirical_rules_v4() -> dict[str, Any]:
    if not EMPIRICAL_RULES_V4_PATH.is_file():
        return {"loaded": False, "rule_count": 0, "rule_ids": [], "sha256": None, "rules": []}
    raw_bytes = EMPIRICAL_RULES_V4_PATH.read_bytes()
    data = json.loads(raw_bytes.decode("utf-8"))
    rules = [r for r in (data.get("rules") or []) if isinstance(r, dict) and r.get("id")]
    return {
        "loaded": True,
        "schema_version": data.get("schema_version", "AI_SLOP_EMPIRICAL_RULES.v4"),
        "rule_count": len(rules),
        "rule_ids": [str(r["id"]) for r in rules],
        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "rules": rules,
    }

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gate_dom_geometry_v2 import parse_viewports, resolve_target_url  # noqa: E402

SCALE_POLARITY_FLOORS = {
    "app-ui": 2.5,
    "web-stage": 3.0,
    "deck": 3.0,
    "wechat": 1.8,
}

DEFAULT_VIEWPORTS_BY_MODE = {
    "app-ui": "1440x900,1024x900",
    "web-stage": "1440x900,1024x900",
    "deck": "1920x1080",
    "wechat": "1440x900,390x844",
}

META_PROMPT_COPY_RE = re.compile(
    r"摒弃.{0,12}套路|零圆角|卡片墙|假英文眉标|入库锚点|首轮(?:直出|打样|标本)|"
    r"保留维度|大字阶极差|高留白构图|共采锚点|画面校验|已落盘|"
    r"无脚本长图文容器|零像素无缝纵向切片|内联矢量动画|不编造推荐理由|"
    r"手工笔意替代冰冷模板|CRAFT\s+\d+P\b|ZERO-AI-SLOP|"
    r"只聚焦(?:两|三|四)件事|实盘截存样本|独立多模态像素盲审|可热插拔|/designer\b|/DESIGNER\b"
)

CHINESE_CLICHE_RE = re.compile(
    r"赋能|抓手|闭环生态|全方位矩阵|破局之道|沉浸式体验|星轨在夜色显影"
)

SLASH_PSEUDO_SERIAL_RE = re.compile(
    r"\b[A-Z]{2,}[A-Z0-9_-]*\s*//\s*[A-Z0-9\u4e00-\u9fff]|(?:^|\s)00\s+ALL\s+[A-Z]{3,}\b"
)

MECHANICAL_BADGE_RE = re.compile(
    r"(?:^|[\s·|])0[1-9]\s*/\s*0?[2-9](?:$|[\s·|])|\bSTEP\s*0?[1-9]\b",
    re.IGNORECASE,
)

# web-stage ONLY: universal demo/HUD/render-telemetry leakage + structural interaction-tutorial grammar
WEB_STAGE_NARRATION_RE = re.compile(
    r"scroll\s+to\s+explore|drag\s+to\s+rotate|\b60\s*fps\b|\bior\s*[=:]?\s*\d",
    re.IGNORECASE,
)
TUTORIAL_INPUT_NOUN_RE = re.compile(r"滚轮|拖动|拖拽|滑动|按住|双击|鼠标")
TUTORIAL_ACTION_MODAL_RE = re.compile(r"可|即可|来|以|查看|推动|旋转|推近|展开|扫过|缩放")


def _int_or_default(audit: dict[str, Any], key: str, default: int, fallback_key: str | None = None) -> int:
    if audit.get(key) is not None:
        return int(audit[key])
    if fallback_key is not None and audit.get(fallback_key) is not None:
        return int(audit[fallback_key])
    return default


def _float_or_default(audit: dict[str, Any], key: str, default: float) -> float:
    if audit.get(key) is not None:
        return float(audit[key])
    return default


def evaluate_v4_empirical_rules(
    vp_audit: dict[str, Any],
    mode: str,
    vp_label: str,
    state_name: str,
    v4_rules: list[dict[str, Any]],
    raise_on_eval_error: bool = False,
) -> tuple[list[dict[str, Any]], list[str], list[str], list[str], list[dict[str, Any]]]:
    """Evaluate all applicable rules in AI_SLOP_EMPIRICAL_RULES_V4.json by rule ID against live viewport telemetry."""
    if not v4_rules:
        return [], [], [], [], []

    vis_text = str(vp_audit.get("visibleText") or "")
    bg_oklch = list(vp_audit.get("bgOklch") or [1.0, 0.0, 0.0])
    accent_oklch = list(vp_audit.get("accentOklch") or [0.0, 0.0, 0.0])
    if len(bg_oklch) < 3:
        bg_oklch = [1.0, 0.0, 0.0]
    if len(accent_oklch) < 3:
        accent_oklch = [0.0, 0.0, 0.0]

    env: dict[str, Any] = {
        "bg_oklch": bg_oklch,
        "accent_oklch": accent_oklch,
        "borderedBoxes": _int_or_default(vp_audit, "borderedBoxCount", 0),
        "roundedCards": _int_or_default(vp_audit, "roundedCards", 0),
        "topBorderRadii": list(vp_audit.get("topBorderRadii") if vp_audit.get("topBorderRadii") is not None else []),
        "pillBadges": _int_or_default(vp_audit, "pillBadges", 0, fallback_key="wrappedFilterChipCount"),
        "gradientBgs": _int_or_default(vp_audit, "gradientBgs", 0),
        "purpleBlueGradients": _int_or_default(vp_audit, "purpleBlueGradients", 0),
        "shadowBoxes": _int_or_default(vp_audit, "shadowBoxes", 0),
        "smallMutedTexts": _int_or_default(vp_audit, "smallMutedTexts", 0),
        "threeOrFourEqualGrids": _int_or_default(vp_audit, "threeOrFourEqualGrids", 0),
        "hasBigTitlePlusSub": bool(vp_audit.get("hasBigTitlePlusSub")),
        "subtitleOklchL": _float_or_default(vp_audit, "subtitleOklchL", 0.0),
        "canvasCount": _int_or_default(vp_audit, "canvasCount", 0, fallback_key="activeCanvasCount"),
        "webglCanvasCount": _int_or_default(vp_audit, "webglCanvasCount", 0),
        "perspective3DNodes": _int_or_default(vp_audit, "perspective3DNodes", 0),
        # Explicit None check (NEVER `or 3` / `or 1`) so real measured 0 passes intact to predicates!
        "zLayerPlanes": int(vp_audit["zLayerPlanes"]) if vp_audit.get("zLayerPlanes") is not None else 3,
        "isPureFlat2D": bool(vp_audit["isPureFlat2D"]) if vp_audit.get("isPureFlat2D") is not None else False,
        "photographyCount": _int_or_default(vp_audit, "photographyCount", 0),
        "customShaderCount": _int_or_default(vp_audit, "customShaderCount", 0),
        "pbrMaterialCount": int(vp_audit["pbrMaterialCount"]) if vp_audit.get("pbrMaterialCount") is not None else 1,
        "envMapCount": int(vp_audit["envMapCount"]) if vp_audit.get("envMapCount") is not None else 1,
        "localWoff2Count": _int_or_default(vp_audit, "localWoff2Count", 0),
        "hasSlashDoubleHeader": bool(SLASH_PSEUDO_SERIAL_RE.search(vis_text)),
        "hasEmojiDecor": bool(re.search(r"[\U0001f300-\U0001faff]", vis_text)),
        "hasAiBuzzwords": bool(CHINESE_CLICHE_RE.search(vis_text)),
        "primaryFont": str(vp_audit.get("primaryFont") or ""),
        "visibleText": vis_text,
        "h1Text": str(vp_audit.get("h1Text") or ""),
        "maxHeadingPx": _float_or_default(vp_audit, "maxHeadingPx", 0.0),
        "primaryBodyPx": _float_or_default(vp_audit, "primaryBodyPx", 16.0),
        "scalePolarity": _float_or_default(vp_audit, "scalePolarity", 0.0),
        "svgPrimitives": _int_or_default(vp_audit, "svgPrimitives", 0),
        "letterSpacingEm": _float_or_default(vp_audit, "letterSpacingEm", 0.0),
        "heroSplitRatio": float(vp_audit["heroSplitRatio"]) if vp_audit.get("heroSplitRatio") is not None else None,
        "dataSourceVerified": bool(vp_audit["dataSourceVerified"]) if vp_audit.get("dataSourceVerified") is not None else True,
    }

    safe_globals = {
        "__builtins__": {
            "bool": bool,
            "int": int,
            "float": float,
            "len": len,
            "sum": sum,
            "min": min,
            "max": max,
            "abs": abs,
            "True": True,
            "False": False,
            "None": None,
        },
        "re": re,
    }

    blocking_hard_fails = {
        "SLOP_V4_GEN1_THREE_FOUR_EQUAL_CARD_GRID",
        "SLOP_V4_EMOJI_DECOR_AND_AI_BUZZWORD_COPY",
        "SLOP_V4_TITLE_BRACKET_TRACK_SLOP_COPY",
    }

    evaluated_ids: list[str] = []
    veto_hits: list[str] = []
    advisory_hits: list[str] = []
    eval_errors: list[dict[str, Any]] = []
    rule_violations: list[dict[str, Any]] = []

    for rule in v4_rules:
        rid = str(rule.get("id") or "")
        app_modes = rule.get("applicable_modes") or []
        if app_modes and mode not in app_modes:
            continue
        pred = rule.get("oklch_or_dom_predicate") or {}
        expr = str(pred.get("executable_expr") or "").strip()
        if not rid or not expr:
            continue
        evaluated_ids.append(rid)
        try:
            matched = bool(eval(expr, safe_globals, env))  # noqa: S307
        except Exception as exc:
            err_entry = {
                "rule_id": rid,
                "expr": expr,
                "error": f"{type(exc).__name__}: {exc}",
                "viewport": vp_label,
                "state": state_name,
            }
            eval_errors.append(err_entry)
            rule_violations.append(
                {
                    "code": "V4_RULE_EVAL_ERROR",
                    "severity": "ERROR",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"[V4 Empirical EVAL_ERROR] Rule {rid} failed to evaluate ({type(exc).__name__}: {exc}).",
                    "detail": err_entry,
                }
            )
            sys.stderr.write(
                f"[gate_craft_v3 WARN] V4 empirical rule {rid} failed at {vp_label}: {type(exc).__name__}: {exc}\n"
            )
            if raise_on_eval_error:
                raise RuntimeError(
                    f"V4 empirical rule {rid} evaluation failed at {vp_label}: {type(exc).__name__}: {exc}"
                ) from exc
            continue
        if not matched:
            continue
        sev = str(rule.get("severity") or "HARD_FAIL").upper()
        if sev == "VETO" or rid in blocking_hard_fails:
            veto_hits.append(rid)
            rule_violations.append(
                {
                    "code": rid,
                    "severity": sev,
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"[V4 Empirical {sev}] {rule.get('name', rid)} triggered at {vp_label}.",
                }
            )
        else:
            advisory_hits.append(rid)

    return rule_violations, evaluated_ids, veto_hits, advisory_hits, eval_errors


def evaluate_craft_viewport(
    vp_audit: dict[str, Any],
    mode: str,
    is_local_target: bool,
    rejected_tokens: list[str],
    v4_rules: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    vp_w = int(vp_audit["viewport"]["width"])
    vp_h = int(vp_audit["viewport"]["height"])
    vp_label = f"{vp_w}x{vp_h}"
    state_name = str(vp_audit.get("state") or "browse")

    # 0. Explicit inspector trigger / state-open failure ([A11])
    inspect_err = vp_audit.get("inspectError")
    if isinstance(inspect_err, dict):
        violations.append(
            {
                "code": str(inspect_err.get("code") or "INSPECT_STATE_ERROR"),
                "viewport": vp_label,
                "state": state_name,
                "message": str(inspect_err.get("message") or "Inspector state craft audit failed."),
            }
        )

    visible_text = str(vp_audit.get("visibleText") or "")
    scale_polarity = float(vp_audit.get("scalePolarity") or 0.0)
    max_heading_px = float(vp_audit.get("maxHeadingPx") or 0.0)
    max_display_px = float(vp_audit.get("maxDisplayPx") or 0.0)
    primary_body_px = float(vp_audit.get("primaryBodyPx") or 16.0)
    visible_heading_count = int(vp_audit.get("visibleHeadingCount") or 0)
    visible_body_para_count = int(vp_audit.get("visibleBodyParaCount") or 0)
    svg_prims = int(vp_audit.get("svgPrimitives") or 0)
    max_svg_h = int(vp_audit.get("maxSvgHeight") or 0)
    active_canvas = int(vp_audit.get("activeCanvasCount") or 0)
    full_bleed_media = bool(vp_audit.get("fullBleedMediaWithScrim"))
    chrome_divs = int(vp_audit.get("structuralChromeDivs") or 0)
    interactive_controls = int(vp_audit.get("interactiveControlCount") or 0)
    chrome_zones = int(vp_audit.get("chromeZoneCount") or 0)
    bordered_boxes = int(vp_audit.get("borderedBoxCount") or 0)
    pic_in_box = vp_audit.get("pictureInBoxFindings") or []
    hero_cjk = int(vp_audit.get("aboveFoldHeroCjk") or 0)
    total_vp_cjk = int(vp_audit.get("totalViewportCjk") or 0)
    breathing_ratio = float(vp_audit.get("nonTextBreathingRatio") or 0.0)
    wechat_left_bars = int(vp_audit.get("wechatLeftBarCount") or 0)
    ext_cdns = vp_audit.get("externalCdnUrls") or []

    # 1. Scale Polarity ([A10]: sculptural icon stage requires >=30 visible SVG prims + painted canvas + >=3 controls)
    req_scale = SCALE_POLARITY_FLOORS[mode]
    photography_count = int(vp_audit.get("photographyCount") or 0)
    is_sculptural_icon_stage = (
        mode == "web-stage"
        and visible_heading_count == 0
        and visible_body_para_count == 0
        and svg_prims >= 30
        and max_svg_h >= 240
        and active_canvas >= 1
        and interactive_controls >= 3
    )
    pbr_mat_count = int(vp_audit.get("pbrMaterialCount") or 0)
    env_map_count = int(vp_audit.get("envMapCount") or 0)
    is_3d_spatial_stage = (
        mode == "web-stage"
        and active_canvas >= 1
        and pbr_mat_count >= 2
        and env_map_count >= 1
        and breathing_ratio >= 0.80
        and interactive_controls >= 3
    )
    is_quiet_visual_gallery = (
        mode == "app-ui"
        and photography_count >= 3
        and interactive_controls >= 2
    )
    if (
        not is_sculptural_icon_stage
        and not is_3d_spatial_stage
        and not is_quiet_visual_gallery
        and scale_polarity + 0.02 < req_scale
    ):
        violations.append(
            {
                "code": "SLOP_SCALE_POLARITY",
                "viewport": vp_label,
                "state": state_name,
                "message": (
                    f"Scale polarity {scale_polarity:.2f}x (heading/display={max(max_heading_px, max_display_px)}px / "
                    f"body={primary_body_px}px) below {req_scale:.1f}x floor for {mode}."
                ),
            }
        )

    # 2. Mode-specific Positive Craft Telemetry & Anti-Sterile-Wireframe
    if mode == "web-stage":
        has_authored_centerpiece = (svg_prims >= 24) or (active_canvas >= 1) or full_bleed_media
        if not has_authored_centerpiece:
            violations.append(
                {
                    "code": "SLOP_STERILE_WIREFRAME",
                    "viewport": vp_label,
                    "message": (
                        f"web-stage lacks an authored graphic centerpiece "
                        f"(svgPrimitives={svg_prims} < 24, activeCanvas={active_canvas}, fullBleedMediaWithScrim={full_bleed_media})."
                    ),
                }
            )
        if chrome_divs > 12:
            violations.append(
                {
                    "code": "SLOP_STERILE_WIREFRAME",
                    "viewport": vp_label,
                    "message": f"web-stage has {chrome_divs} structural chrome <div>s (max 12 allowed).",
                }
            )
        if chrome_zones >= 3 or bordered_boxes >= 3:
            violations.append(
                {
                    "code": "SLOP_ADMIN_CHROME_ON_STAGE",
                    "viewport": vp_label,
                    "message": (
                        f"web-stage renders an admin-box shell "
                        f"(chromeZones={chrome_zones}, borderedBoxes={bordered_boxes})."
                    ),
                }
            )
        if pic_in_box:
            violations.append(
                {
                    "code": "SLOP_PICTURE_IN_BOX",
                    "viewport": vp_label,
                    "message": (
                        f"web-stage frames mid-sized <img> inside a 4-side-bordered box: "
                        f"{pic_in_box[0]}"
                    ),
                    "detail": pic_in_box,
                }
            )
        if hero_cjk > 50:
            violations.append(
                {
                    "code": "SLOP_HERO_COPY_BLOAT",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"web-stage first-fold hero prose has {hero_cjk} CJK chars (> 50 cap).",
                }
            )
        cloned_dark_boxes = int(vp_audit.get("clonedDarkAccentBarBoxes") or 0)
        if cloned_dark_boxes >= 2:
            violations.append(
                {
                    "code": "SLOP_CLONED_DARK_ACCENT_BAR_BOXES",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": (
                        f"web-stage repeats {cloned_dark_boxes} cloned dark rectangular boxes with single-side accent stripes (>= 2 banned)."
                    ),
                }
            )
        if bool(vp_audit.get("shortPageDualNavConflict")):
            violations.append(
                {
                    "code": "SLOP_SHORT_PAGE_DUAL_NAV_CONFLICT",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": "Short web-stage page stacks >= 3 aligned jump items alongside a separate filled primary CTA on the first fold.",
                }
            )
        narration_siblings = int(vp_audit.get("stageSiblingNarrationCaptions") or 0)
        if narration_siblings >= 3:
            violations.append(
                {
                    "code": "SLOP_STAGE_SIBLING_NARRATION_CAPTIONS",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"web-stage renders {narration_siblings} non-interactive sibling narration labels beside an active stage.",
                }
            )
        if bool(vp_audit.get("fourCornerHudShell")):
            violations.append(
                {
                    "code": "SLOP_FOUR_CORNER_HUD_SHELL",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": "web-stage scatters text/HUD controls across >= 3 screen corners around a central stage (AI demo HUD shell).",
                }
            )
        if bool(vp_audit.get("detachedDarkDrawerSlab")):
            violations.append(
                {
                    "code": "SLOP_DETACHED_DARK_DRAWER_SLAB",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": "Opened secondary drawer drops to a stark detached pitch-dark slab on a high-key stage instead of matching world materiality.",
                }
            )
        hue_families = int(vp_audit.get("hueFamilyCount") or 0)
        if hue_families >= 4:
            violations.append(
                {
                    "code": "SLOP_MULTI_HUE_FRANKENSTEIN",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"web-stage mixes {hue_families} distinct high-chroma hue families (>= 4 indicates cross-reference palette stitching).",
                }
            )

    elif mode == "app-ui":
        has_hierarchy = (
            (scale_polarity >= 2.5)
            or (max_display_px >= 32.0)
            or (active_canvas >= 1)
            or (svg_prims >= 8)
            or (photography_count >= 3)
        )
        if interactive_controls < 2 or not has_hierarchy:
            violations.append(
                {
                    "code": "SLOP_STERILE_WIREFRAME",
                    "viewport": vp_label,
                    "message": (
                        f"app-ui sterile wireframe detected "
                        f"(interactiveControls={interactive_controls} < 2 or lacks hierarchy: scale={scale_polarity}x, maxDisplay={max_display_px}px)."
                    ),
                }
            )

    elif mode == "deck":
        has_explicit_cover = bool(vp_audit.get("hasExplicitCover"))
        cover_slide_cjk = int(vp_audit.get("coverSlideCjk") or 0)
        is_single_slide_deck = bool(vp_audit.get("isSingleSlideDeck"))
        if has_explicit_cover and cover_slide_cjk > 35:
            violations.append(
                {
                    "code": "SLOP_DECK_COVER_COPY_BLOAT",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"deck cover slide [data-slide-role='cover'] visible CJK count {cover_slide_cjk} exceeds 35 char cap.",
                }
            )
        elif (not has_explicit_cover) and is_single_slide_deck and total_vp_cjk > 35:
            violations.append(
                {
                    "code": "SLOP_DECK_COVER_COPY_BLOAT",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"single-slide deck cover visible CJK count {total_vp_cjk} exceeds 35 char cap.",
                }
            )
        if total_vp_cjk > 55:
            violations.append(
                {
                    "code": "SLOP_STERILE_WIREFRAME",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"deck slide visible CJK count {total_vp_cjk} exceeds 55 char cap.",
                }
            )
        if breathing_ratio < 0.45:
            violations.append(
                {
                    "code": "SLOP_STERILE_WIREFRAME",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"deck non-text breathing area {breathing_ratio:.2%} below 45% floor.",
                }
            )

    elif mode == "wechat":
        if wechat_left_bars >= 3:
            violations.append(
                {
                    "code": "SLOP_WECHAT_LEFT_BAR_WALL",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"WeChat article repeats {wechat_left_bars} border-left callout boxes (>= 3 banned).",
                }
            )
        wechat_slice_gaps = vp_audit.get("wechatSliceGaps") or []
        if wechat_slice_gaps:
            first_gap = wechat_slice_gaps[0]
            violations.append(
                {
                    "code": "SLOP_WECHAT_SLICE_GAP",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": (
                        f"WeChat consecutive visual slices have {first_gap.get('gapPx')}px vertical gap "
                        f"(0px seamless stack required) between {first_gap.get('prev')} and {first_gap.get('next')}."
                    ),
                    "detail": wechat_slice_gaps,
                }
            )

    # 3. Copy Hygiene: Meta-Prompt Copy, Chinese AI Clichés, Mechanical 01/03 Badges
    meta_hit = META_PROMPT_COPY_RE.search(visible_text)
    if meta_hit:
        violations.append(
            {
                "code": "SLOP_META_PROMPT_COPY",
                "viewport": vp_label,
                "message": f"Prompt-reciting meta-copy leaked onto canvas: {meta_hit.group(0)!r}",
            }
        )

    cliche_hit = CHINESE_CLICHE_RE.search(visible_text)
    if cliche_hit:
        violations.append(
            {
                "code": "SLOP_CHINESE_CLICHE",
                "viewport": vp_label,
                "message": f"Banned Chinese AI cliché rendered on canvas: {cliche_hit.group(0)!r}",
            }
        )

    if mode == "web-stage":
        narr_hit = WEB_STAGE_NARRATION_RE.search(visible_text)
        if narr_hit:
            violations.append(
                {
                    "code": "SLOP_WEB_STAGE_NARRATION_COPY",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"Self-narrating demo/HUD copy leaked onto web-stage: {narr_hit.group(0)!r}",
                }
            )
        for leaf in vp_audit.get("leafTexts", []):
            ltxt = str(leaf.get("text") or "").strip()
            if 3 <= len(ltxt) <= 28 and TUTORIAL_INPUT_NOUN_RE.search(ltxt) and TUTORIAL_ACTION_MODAL_RE.search(ltxt):
                violations.append(
                    {
                        "code": "SLOP_INTERACTION_TUTORIAL_COPY",
                        "viewport": vp_label,
                        "state": state_name,
                        "message": f"Interaction-tutorial instruction leaked onto web-stage ({state_name}): {ltxt!r}",
                    }
                )
                break

    if mode in ("web-stage", "app-ui", "wechat"):
        for leaf in vp_audit.get("leafTexts", []):
            txt = str(leaf.get("text") or "").strip()
            if len(txt) <= 28:
                badge_hit = MECHANICAL_BADGE_RE.search(txt)
                if badge_hit:
                    violations.append(
                        {
                            "code": "SLOP_MECHANICAL_BADGE",
                            "viewport": vp_label,
                            "message": f"Mechanical counter badge {badge_hit.group(0).strip()!r} rendered on {leaf.get('el')}: {txt!r}",
                        }
                    )
                    break

    # 3b. Empirical V4 Color Polarity, Chip-Soup & Pseudo-Serial Guards (AI_SLOP_EMPIRICAL_RULES_V4)
    bg_ok = vp_audit.get("bgOklch") or [1.0, 0.0, 0.0]
    acc_ok = vp_audit.get("accentOklch") or [0.0, 0.0, 0.0]
    wrapped_chips = int(vp_audit.get("wrappedFilterChipCount") or 0)
    ceremonial_nav = int(vp_audit.get("ceremonialBoxNavCount") or 0)

    if len(bg_ok) == 3 and (0.14 <= bg_ok[0] <= 0.28) and (0.032 <= bg_ok[1] <= 0.098) and (245.0 <= bg_ok[2] <= 280.0):
        violations.append(
            {
                "code": "SLOP_MURKY_DARK_SURFACE",
                "viewport": vp_label,
                "state": state_name,
                "message": (
                    f"Indecisive murky dark-navy background OKLCH({bg_ok[0]:.3f}, {bg_ok[1]:.3f}, {bg_ok[2]:.1f}) "
                    f"detected; use pure low-chroma dark (C<=0.025) or decisive high-chroma surface."
                ),
            }
        )

    if (
        len(bg_ok) == 3
        and len(acc_ok) == 3
        and (0.90 <= bg_ok[0] <= 0.985)
        and (0.007 <= bg_ok[1] <= 0.045)
        and (55.0 <= bg_ok[2] <= 108.0)
        and (acc_ok[1] >= 0.11 and (acc_ok[2] <= 42.0 or acc_ok[2] >= 345.0))
        and (bordered_boxes >= 3 or wrapped_chips >= 6)
    ):
        violations.append(
            {
                "code": "SLOP_PUTTY_BRICK_TEMPLATE",
                "viewport": vp_label,
                "state": state_name,
                "message": (
                    f"Gen-2 putty-beige background OKLCH({bg_ok[0]:.3f}, {bg_ok[1]:.3f}, {bg_ok[2]:.1f}) "
                    f"+ brick-red accent + box/chip grid detected."
                ),
            }
        )

    if len(acc_ok) == 3 and (278.0 <= acc_ok[2] <= 325.0) and acc_ok[1] >= 0.13:
        violations.append(
            {
                "code": "SLOP_NEON_PURPLE_GLOW",
                "viewport": vp_label,
                "state": state_name,
                "message": f"AI purple/indigo neon accent OKLCH({acc_ok[0]:.3f}, {acc_ok[1]:.3f}, {acc_ok[2]:.1f}) detected.",
            }
        )

    if wrapped_chips >= 10:
        violations.append(
            {
                "code": "SLOP_CHIP_SOUP_WALL",
                "viewport": vp_label,
                "state": state_name,
                "message": f"Multi-row wrapped filter chip/pill brick wall ({wrapped_chips} controls across >=2 rows).",
            }
        )

    serial_hit = SLASH_PSEUDO_SERIAL_RE.search(visible_text)
    if serial_hit or ceremonial_nav >= 3:
        violations.append(
            {
                "code": "SLOP_SLASH_PSEUDO_SERIAL",
                "viewport": vp_label,
                "state": state_name,
                "message": (
                    f"Pseudo-serial '//' callsign or boxed ceremonial numerals detected: "
                    f"{serial_hit.group(0) if serial_hit else f'ceremonialBoxNav={ceremonial_nav}'!r}"
                ),
            }
        )

    # 4. External CDN network dependency ban for standalone local HTML files ([A14])
    if is_local_target and ext_cdns:
        violations.append(
            {
                "code": "SLOP_EXTERNAL_CDN",
                "viewport": vp_label,
                "state": state_name,
                "message": f"Standalone local specimen references {len(ext_cdns)} external network resource(s): {ext_cdns[0]}",
                "detail": ext_cdns,
            }
        )

    # 4b. Hard gate: visible <video controls> banned in web-stage, deck, wechat
    naked_video_controls = vp_audit.get("nakedVideoControlsFindings") or []
    if mode in ("web-stage", "deck", "wechat") and naked_video_controls:
        violations.append(
            {
                "code": "SLOP_NAKED_VIDEO_CONTROLS",
                "viewport": vp_label,
                "state": state_name,
                "message": (
                    f"Visible <video controls> element banned in {mode} mode "
                    f"({len(naked_video_controls)} found, first={naked_video_controls[0].get('el')}); "
                    f"use flow_video_for_web.py frameless ambient loop, WebCodecs scrub, or Three.js VideoTexture."
                ),
                "detail": naked_video_controls,
            }
        )

    # 5. Optional brief review_material leak guard (rejected references must NEVER appear on stage)
    for token in rejected_tokens:
        if token in visible_text:
            violations.append(
                {
                    "code": "SLOP_REJECTED_REF_ON_STAGE",
                    "viewport": vp_label,
                    "message": f"Rejected reference token {token!r} leaked onto positive stage.",
                }
            )
            break

    # 6. Execute V4 Empirical Slop Rules by Rule ID (AI_SLOP_EMPIRICAL_RULES_V4.json)
    v4_viols, v4_eval_ids, v4_veto_ids, v4_adv_ids, v4_eval_errors = evaluate_v4_empirical_rules(
        vp_audit=vp_audit,
        mode=mode,
        vp_label=vp_label,
        state_name=state_name,
        v4_rules=v4_rules or [],
    )
    violations.extend(v4_viols)

    return violations, {
        "evaluated_count": len(v4_eval_ids),
        "evaluated_rule_ids": v4_eval_ids,
        "veto_hits": v4_veto_ids,
        "advisory_hits": v4_adv_ids,
        "eval_errors": v4_eval_errors,
    }


def _extract_rejected_tokens(brief_path: str) -> list[str]:
    if not brief_path.strip():
        return []
    p = Path(brief_path)
    if not p.is_file():
        raise FileNotFoundError(f"Brief JSON file not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return []
    tokens: list[str] = []
    review_mat = data.get("review_material")
    if isinstance(review_mat, dict):
        rej_list = review_mat.get("rejected_references")
        if isinstance(rej_list, list):
            for item in rej_list:
                if not isinstance(item, dict):
                    continue
                for key in ("title", "url"):
                    val = str(item.get(key) or "").strip()
                    if len(val) >= 4 and val not in tokens:
                        tokens.append(val)
    return tokens


def run_craft_gate(
    target: str,
    mode: str = "web-stage",
    viewports_spec: str = "",
    brief_path: str = "",
    inspect_selector: str = "",
) -> dict[str, Any]:
    if not RUNNER_MJS.is_file():
        raise FileNotFoundError(f"Playwright runner script missing: {RUNNER_MJS}")

    url = resolve_target_url(target)
    is_local_target = url.lower().startswith("file://")
    resolved_vps = viewports_spec.strip() or DEFAULT_VIEWPORTS_BY_MODE[mode]
    viewports = parse_viewports(resolved_vps)
    rejected_tokens = _extract_rejected_tokens(brief_path)

    config_payload = {
        "auditKind": "craft",
        "url": url,
        "mode": mode,
        "viewports": viewports,
        "inspectSelector": inspect_selector,
    }

    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tf:
        json.dump(config_payload, tf, ensure_ascii=False)
        cfg_path = Path(tf.name)

    try:
        proc = subprocess.run(
            ["node", str(RUNNER_MJS), str(cfg_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    finally:
        if cfg_path.exists():
            cfg_path.unlink()

    if proc.returncode != 0:
        raise RuntimeError(
            f"Playwright craft runner failed (exit {proc.returncode}):\n{proc.stderr.strip() or proc.stdout.strip()}"
        )

    raw_data = json.loads(proc.stdout)
    all_violations: list[dict[str, Any]] = []
    viewport_summaries: list[dict[str, Any]] = []
    slide_summaries: list[dict[str, Any]] = []

    empirical_v4 = load_empirical_rules_v4()
    v4_rules_list = empirical_v4.get("rules") or []

    seen_state_pairs: set[tuple[int, int, str]] = set()
    any_drawer_exists = False
    inspect_drawer_visibility: dict[tuple[int, int], bool] = {}

    for vp_audit in raw_data.get("viewports", []):
        vp_w = int(vp_audit["viewport"]["width"])
        vp_h = int(vp_audit["viewport"]["height"])
        st = str(vp_audit.get("state") or "browse")
        seen_state_pairs.add((vp_w, vp_h, st))

        drawer_info = vp_audit.get("inspectorDrawer") or {}
        if mode in ("app-ui", "web-stage") and drawer_info.get("exists"):
            any_drawer_exists = True
        if st == "inspect":
            inspect_drawer_visibility[(vp_w, vp_h)] = bool(drawer_info.get("visible"))

        vp_violations, v4_vp_meta = evaluate_craft_viewport(
            vp_audit=vp_audit,
            mode=mode,
            is_local_target=is_local_target,
            rejected_tokens=rejected_tokens,
            v4_rules=v4_rules_list,
        )
        all_violations.extend(vp_violations)
        s_idx = vp_audit.get("slideIndex") if mode == "deck" else None
        s_cnt = vp_audit.get("slideCount") if mode == "deck" else None
        vp_summary = {
            "viewport": vp_audit["viewport"],
            "state": st,
            "slide_index": s_idx,
            "slide_count": s_cnt,
            "inspector_drawer": drawer_info if drawer_info.get("exists") else None,
            "scale_polarity": vp_audit.get("scalePolarity"),
            "max_heading_px": vp_audit.get("maxHeadingPx"),
            "max_display_px": vp_audit.get("maxDisplayPx"),
            "primary_body_px": vp_audit.get("primaryBodyPx"),
            "svg_primitives": vp_audit.get("svgPrimitives"),
            "active_canvas_count": vp_audit.get("activeCanvasCount"),
            "structural_chrome_divs": vp_audit.get("structuralChromeDivs"),
            "chrome_zone_count": vp_audit.get("chromeZoneCount"),
            "bordered_box_count": vp_audit.get("borderedBoxCount"),
            "interactive_control_count": vp_audit.get("interactiveControlCount"),
            "above_fold_hero_cjk": vp_audit.get("aboveFoldHeroCjk"),
            "cover_slide_cjk": vp_audit.get("coverSlideCjk") if mode == "deck" else None,
            "total_viewport_cjk": vp_audit.get("totalViewportCjk"),
            "non_text_breathing_ratio": vp_audit.get("nonTextBreathingRatio"),
            "wechat_left_bar_count": vp_audit.get("wechatLeftBarCount"),
            "wechat_slice_gap_count": len(vp_audit.get("wechatSliceGaps") or []) if mode == "wechat" else 0,
            "external_cdn_count": len(vp_audit.get("externalCdnUrls") or []),
            "naked_video_controls_count": len(vp_audit.get("nakedVideoControlsFindings") or []),
            "letter_spacing_em": vp_audit.get("letterSpacingEm"),
            "hero_split_ratio": vp_audit.get("heroSplitRatio"),
            "data_source_verified": vp_audit.get("dataSourceVerified"),
            "z_layer_planes": vp_audit.get("zLayerPlanes"),
            "pbr_material_count": vp_audit.get("pbrMaterialCount"),
            "env_map_count": vp_audit.get("envMapCount"),
            "v4_empirical_eval": v4_vp_meta,
            "violation_count": len(vp_violations),
        }
        viewport_summaries.append(vp_summary)
        if mode == "deck":
            slide_summaries.append(
                {
                    "viewport": f"{vp_w}x{vp_h}",
                    "slide_index": int(s_idx or 0),
                    "state": st,
                    "is_cover": bool(vp_audit.get("hasExplicitCover") or vp_audit.get("isSingleSlideDeck")),
                    "total_viewport_cjk": vp_audit.get("totalViewportCjk"),
                    "cover_slide_cjk": vp_audit.get("coverSlideCjk"),
                    "non_text_breathing_ratio": vp_audit.get("nonTextBreathingRatio"),
                    "scale_polarity": vp_audit.get("scalePolarity"),
                    "violation_count": len(vp_violations),
                }
            )

    # [A11]: Require both browse and visibly opened inspect craft evaluations whenever drawer exists or inspect_selector is passed
    requires_inspect_audit = bool(inspect_selector) or any_drawer_exists
    if any_drawer_exists and not inspect_selector:
        all_violations.append(
            {
                "code": "MISSING_INSPECT_SELECTOR_FOR_DRAWER",
                "viewport": "all",
                "state": "inspect",
                "message": (
                    "Page contains an inspector drawer (#inspector-drawer / [data-inspector-drawer] / aside.inspector); "
                    "pass --inspect-selector and include 1440x900,1024x900 so both browse and visibly opened inspect craft states are audited."
                ),
            }
        )

    expected_states = ["browse", "inspect"] if requires_inspect_audit else ["browse"]
    for vp in viewports:
        for st in expected_states:
            if (vp["width"], vp["height"], st) not in seen_state_pairs:
                all_violations.append(
                    {
                        "code": "MISSING_EXPECTED_STATE_RESULT",
                        "viewport": f"{vp['width']}x{vp['height']}",
                        "state": st,
                        "message": f"Expected craft audit result for state={st!r} at {vp['width']}x{vp['height']} was not produced.",
                    }
                )

    if mode == "app-ui" and requires_inspect_audit:
        for req_w, req_h in ((1440, 900), (1024, 900)):
            for req_st in ("browse", "inspect"):
                if (req_w, req_h, req_st) not in seen_state_pairs:
                    all_violations.append(
                        {
                            "code": "MISSING_REQUIRED_DRAWER_VIEWPORT",
                            "viewport": f"{req_w}x{req_h}",
                            "state": req_st,
                            "message": (
                                f"Drawer-equipped app-ui requires both 1440x900 and 1024x900 in browse+inspect craft states; "
                                f"missing {req_w}x{req_h} [{req_st}]."
                            ),
                        }
                    )
            if (req_w, req_h, "inspect") in seen_state_pairs and not inspect_drawer_visibility.get((req_w, req_h), False):
                already_flagged = any(
                    v.get("viewport") == f"{req_w}x{req_h}"
                    and v.get("code") in ("INSPECT_STATE_NOT_OPENED", "MISSING_INSPECT_TRIGGER")
                    for v in all_violations
                )
                if not already_flagged:
                    all_violations.append(
                        {
                            "code": "INSPECT_DRAWER_NOT_VISIBLE",
                            "viewport": f"{req_w}x{req_h}",
                            "state": "inspect",
                            "message": f"Inspector drawer was not visibly rendered at {req_w}x{req_h} in inspect craft state.",
                        }
                    )

    empirical_v4 = load_empirical_rules_v4()
    return {
        "schema": "CRAFT_TELEMETRY_GATE.v3",
        "pass": len(all_violations) == 0,
        "url": url,
        "mode": mode,
        "empirical_rules_v4": {
            "loaded": empirical_v4["loaded"],
            "rule_count": empirical_v4["rule_count"],
            "sha256": empirical_v4["sha256"],
            "rule_ids": empirical_v4["rule_ids"],
        },
        "violation_count": len(all_violations),
        "violations": all_violations,
        "viewports": viewport_summaries,
        "slides": slide_summaries if mode == "deck" else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Live DOM/runtime positive craft & anti-AI-slop gate v3.")
    parser.add_argument("--url", required=True, help="Local HTML file path or http(s):// / file:// URL")
    parser.add_argument("--mode", default="web-stage", choices=["app-ui", "web-stage", "deck", "wechat"])
    parser.add_argument("--viewports", default="", help="Comma-separated WxH list (defaults by mode)")
    parser.add_argument("--brief", default="", help="Optional DesignBrief.json path for rejected-ref leak verification")
    parser.add_argument("--inspect-selector", default="", help="Optional CSS selector to click and also audit inspector-open craft state")
    parser.add_argument("--out", default="", help="Optional JSON report output path")
    args = parser.parse_args(argv)

    report = run_craft_gate(
        target=args.url,
        mode=args.mode,
        viewports_spec=args.viewports,
        brief_path=args.brief,
        inspect_selector=args.inspect_selector,
    )
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    sys.stdout.write(rendered)
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
