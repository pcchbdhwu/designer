"""Real Playwright Headless DOM Geometry Gate v2 (`gate_dom_geometry_v2.py`).

Measures live getBoundingClientRect() and getComputedStyle() across viewports
(default 1440x900, 1024x900, 390x844) via headless Chromium (dom_geometry_runner.mjs).

Enforces TASTE_INVARIANT_KERNEL.md thresholds:
  - Rejects >=3 equal-width sibling rounded/bordered/shadowed cards WITHOUT
    relying on self-reported data-card-role="ai-card" tags
  - Viewport clipping & text box overflow
  - Pairwise text BBox overlap
  - Primary stage ratio (#result-stage / [data-primary-stage] >= 0.65 on desktop;
    >= 0.70 with --dense-hud)
  - Medium-specific font floors & <14px handwriting font ban
  - WCAG contrast ratio (>= 4.5:1 normal, >= 3.0:1 large)
  - Pill/chip cap per card (<= 3)
  - Full G-06 banned English eyebrow/water-word regexes & G-07 internal jargon regexes
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

RUNNER_MJS = Path(__file__).resolve().parent / "dom_geometry_runner.mjs"

# Full G-06 banned meaningless AI English eyebrows / template residue / table status words
G06_BANNED_PATTERNS = [
    r"\bSPECIAL\s+REPORT\b",
    r"\bSYSTEM\s+OVERVIEW\b",
    r"\bEXECUTIVE\s+SUMMARY\b",
    r"\bKEY\s+TAKEAWAYS\b",
    r"\bPARADIGM\s+SHIFT\b",
    r"\bSMART\s+PROJECT\s+DOSSIER\b",
    r"\bMEASURABLE\s+BOUNDARY\b",
    r"\bPRIMARY\s+KPI\s+TARGET\b",
    r"\bROADMAP\s+OVERVIEW\b",
    r"\bVOL\.\s*20\d{2}\b",
    r"\bSYSTEM\s*//\s*20\d{2}\b",
    r"\b99\.9\d*%\s+UPTIME\b",
    r"\bSCROLL\s+TO\s+EXPLORE\b",
    r"\bRHINE\s+LAB\b",
    r"\bSYNTHESIZE\s+INFORMATION\b",
    r"\bPOWERED\s+BY\b",
    r"\bANALYSIS\s+OS\b",
    r"\bB-LINE\s+OS\b",
    r"\bCLOSING\s+LOOP\b",
    r"\bCLOSING\s+COMMANDS\b",
    r"\bDIGITAL\s+GATE\b",
    r"\bSAMPLE\s+GATE\b",
    r"\bROOT\s+CAUSE\b",
]

# Full G-07 banned internal engineering / ops jargon on user-facing canvas
G07_BANNED_PATTERNS = [
    r"只读快照",
    r"实测快照",
    r"湖仓检查点",
    r"零残差落盘",
    r"原子标定",
    r"正交拆分复合提示词",
    r"\bZstd-6\b",
    r"往返校验",
    r"51\s*核心字段契约",
    r"6/6\s*门禁全通",
    r"四重数字闸",
    r"二跳候选池",
    r"15m\s*窗口\s*60s\s*弃等",
    r"假性限流",
    r"失速态",
    r"连续冲线",
    r"静默窗冷却",
    r"\.parquet\b",
    r"\.mjs\b",
]

G06_REGEXES = [re.compile(p, re.IGNORECASE) for p in G06_BANNED_PATTERNS]
G07_REGEXES = [re.compile(p, re.IGNORECASE) for p in G07_BANNED_PATTERNS]


def parse_viewports(spec: str) -> list[dict[str, int]]:
    viewports: list[dict[str, int]] = []
    for token in spec.split(","):
        cleaned = token.strip().lower()
        if not cleaned:
            continue
        if "x" not in cleaned:
            raise ValueError(f"Invalid viewport token {token!r}; expected WxH (e.g. 1440x900)")
        w_str, h_str = cleaned.split("x", 1)
        w, h = int(w_str), int(h_str)
        if w < 240 or h < 240:
            raise ValueError(f"Viewport dimensions too small: {w}x{h}")
        viewports.append({"width": w, "height": h})
    if not viewports:
        raise ValueError("At least one viewport is required.")
    return viewports


def resolve_target_url(target: str) -> str:
    if re.match(r"^(https?|file)://", target, re.IGNORECASE):
        return target
    p = Path(target).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Target HTML file not found: {p}")
    return p.as_uri()


def evaluate_viewport_violations(
    vp_audit: dict[str, Any],
    mode: str,
    min_stage_ratio: float,
    require_primary_stage: bool,
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    vp_w = vp_audit["viewport"]["width"]
    vp_h = vp_audit["viewport"]["height"]
    vp_label = f"{vp_w}x{vp_h}"
    state_name = vp_audit.get("state", "browse")

    # 0. Explicit inspector trigger / state-open failure (A4)
    inspect_err = vp_audit.get("inspectError")
    if isinstance(inspect_err, dict):
        violations.append(
            {
                "code": str(inspect_err.get("code") or "INSPECT_STATE_ERROR"),
                "viewport": vp_label,
                "state": state_name,
                "message": str(inspect_err.get("message") or "Inspector state audit failed."),
            }
        )

    # 1. Untagged >=3 equal-width sibling card-wall check
    for wall in vp_audit.get("cardWallFindings", []):
        violations.append(
            {
                "code": "CARD_WALL_UNTAGGED",
                "viewport": vp_label,
                "message": (
                    f">=3 equal-width styled sibling cards ({wall['count']}x, widths={wall['widths']}, "
                    f"maxRadius={wall['maxRadiusPx']}px, shadow={wall['anyShadow']}) in {wall['container']}"
                ),
                "detail": wall,
            }
        )
    if vp_audit.get("explicitAiCardCount", 0) >= 3:
        violations.append(
            {
                "code": "CARD_WALL_TAGGED",
                "viewport": vp_label,
                "message": f"Found {vp_audit['explicitAiCardCount']} explicit data-card-role='ai-card' elements (>=3).",
            }
        )

    # 2. Viewport clipping & overflow
    for ov in vp_audit.get("overflows", []):
        violations.append(
            {
                "code": "VIEWPORT_CLIP_OR_OVERFLOW",
                "viewport": vp_label,
                "message": f"{ov.get('type')}: {ov.get('el', 'document')} {ov.get('text', '')}".strip(),
                "detail": ov,
            }
        )

    # 3. Text BBox overlap
    for ovl in vp_audit.get("overlaps", []):
        violations.append(
            {
                "code": "TEXT_BBOX_OVERLAP",
                "viewport": vp_label,
                "message": f"Text overlap ({ovl['ix']}x{ovl['iy']}px) between {ovl['a']} and {ovl['b']}",
                "detail": ovl,
            }
        )

    # 4. Primary stage presence & populated positive content at EVERY viewport ([A9]),
    #    plus desktop widthRatio & visibleAreaRatio floor (>= 1024px, honoring [A20] 0.70 floor)
    if mode in ("app-ui", "web-stage"):
        ps = vp_audit.get("primaryStage", {})
        state_name = vp_audit.get("state", "browse")
        doc_min_ratio = float(vp_audit.get("docMinStageRatio") or 0.0)
        eff_min_ratio = max(min_stage_ratio, doc_min_ratio)
        if ps.get("found"):
            stage_h = float(ps.get("height") or 0)
            if stage_h < 120.0 or not ps.get("populated", False):
                violations.append(
                    {
                        "code": "PRIMARY_STAGE_UNPOPULATED",
                        "viewport": vp_label,
                        "state": state_name,
                        "message": (
                            f"[{state_name}] Primary stage {ps.get('selector')} lacks populated visible positive content "
                            f"(height={stage_h}px, populated={ps.get('populated')})."
                        ),
                        "detail": ps,
                    }
                )
            if vp_w >= 1024:
                w_ratio = ps.get("widthRatio")
                a_ratio = ps.get("visibleAreaRatio")
                if a_ratio is None:
                    a_ratio = ps.get("areaRatio")
                if w_ratio is None or w_ratio < eff_min_ratio:
                    violations.append(
                        {
                            "code": "PRIMARY_STAGE_RATIO_LOW",
                            "viewport": vp_label,
                            "state": state_name,
                            "message": (
                                f"[{state_name}] Primary stage {ps.get('selector')} widthRatio={w_ratio} "
                                f"below minimum {eff_min_ratio:.2f}"
                            ),
                            "detail": ps,
                        }
                    )
                if a_ratio is None or a_ratio < eff_min_ratio:
                    violations.append(
                        {
                            "code": "PRIMARY_STAGE_AREA_LOW",
                            "viewport": vp_label,
                            "state": state_name,
                            "message": (
                                f"[{state_name}] Primary stage {ps.get('selector')} visibleAreaRatio={a_ratio} "
                                f"below minimum {eff_min_ratio:.2f} (width={ps.get('visibleWidth')}xheight={ps.get('visibleHeight')})"
                            ),
                            "detail": ps,
                        }
                    )
        elif require_primary_stage:
            violations.append(
                {
                    "code": "PRIMARY_STAGE_MISSING",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": f"Missing #result-stage, #stage-root, or [data-primary-stage] container in {mode} mode at {vp_label}.",
                }
            )

    # 4a. Anti-pattern fixture abuse guard (> 60% viewport coverage or 0 positive visible elements)
    ap_guard = vp_audit.get("antiPatternGuard") or {}
    if int(ap_guard.get("count") or 0) > 0:
        ap_ratio = float(ap_guard.get("areaRatio") or 0.0)
        pos_count = int(ap_guard.get("positiveVisibleCount") or 0)
        if ap_ratio > 0.60 or pos_count == 0:
            violations.append(
                {
                    "code": "ANTI_PATTERN_FULL_PAGE_ABUSE",
                    "viewport": vp_label,
                    "state": state_name,
                    "message": (
                        f"[data-anti-pattern='true'] covers {ap_ratio:.2%} of viewport (>60%) "
                        f"or leaves {pos_count} positive visible elements."
                    ),
                    "detail": ap_guard,
                }
            )

    # 4b. WeChat 677px inline-CSS contract checks
    if mode == "wechat":
        wc = vp_audit.get("wechatCheck", {})
        c_width = wc.get("containerWidthPx")
        if isinstance(c_width, (int, float)) and c_width > 679.0:
            violations.append(
                {
                    "code": "WECHAT_WIDTH_EXCEEDS_677PX",
                    "viewport": vp_label,
                    "message": f"WeChat container {wc.get('containerSelector')} width {c_width}px exceeds 677px contract.",
                    "detail": wc,
                }
            )
        if wc.get("styleTagCount", 0) > 0 or wc.get("externalStylesheetCount", 0) > 0:
            violations.append(
                {
                    "code": "WECHAT_NON_INLINE_CSS",
                    "viewport": vp_label,
                    "message": (
                        f"WeChat HTML relies on {wc.get('styleTagCount', 0)} <style> block(s) and "
                        f"{wc.get('externalStylesheetCount', 0)} external stylesheet(s); WeChat strips non-inline CSS."
                    ),
                    "detail": wc,
                }
            )

    # 5. Font floors & <14px handwriting ban
    doc_density = vp_audit.get("docDensity", "standard")
    for fc in vp_audit.get("fontChecks", []):
        size = float(fc["fontSizePx"])
        if size < 14.0 and fc.get("isHandwriting"):
            violations.append(
                {
                    "code": "HANDWRITING_BELOW_14PX",
                    "viewport": vp_label,
                    "message": f"Handwriting/decorative font under 14px ({size}px) on {fc['el']}: {fc['text']}",
                }
            )
        if mode == "app-ui":
            if size < 13.0:
                violations.append(
                    {
                        "code": "FONT_BELOW_HARD_13PX",
                        "viewport": vp_label,
                        "message": f"Unconditional <13px visible text ({size}px) on {fc['el']}: {fc['text']}",
                    }
                )
            else:
                body_floor = 15.0 if doc_density == "high" else 16.0
                if not (fc.get("isCaption") or fc.get("isCompactAllowed")) and size < body_floor:
                    violations.append(
                        {
                            "code": "FONT_BELOW_APP_UI_FLOOR",
                            "viewport": vp_label,
                            "message": (
                                f"Body/control text {size}px < {body_floor}px floor on {fc['el']} "
                                f"(only captions/td/th/.meta-compact/kbd/nav tabs may use 13-15px): {fc['text']}"
                            ),
                        }
                    )
        elif mode == "web-stage":
            # Unified Two-Tier Caption Policy (TASTE_INVARIANT_KERNEL.md):
            # - Peripheral .corner-telemetry / [data-corner-telemetry='true'] allows >= 11px (max 4, <= 36 chars each)
            # - General captions (figcaption, .caption, small, etc.) require >= 14px
            # - Primary stage copy requires >= 16px
            if fc.get("isCornerTelemetry"):
                floor = 11.0
            elif fc.get("isCaption"):
                floor = 14.0
            else:
                floor = 16.0
            if size < floor:
                violations.append(
                    {
                        "code": "FONT_BELOW_WEB_STAGE_FLOOR",
                        "viewport": vp_label,
                        "message": f"web-stage text {size}px < {floor}px on {fc['el']}: {fc['text']}",
                    }
                )
        elif mode == "deck":
            # Scale 1920x1080/1440x810 slide typography floor proportionally when letterboxed into narrow viewports (<1440px)
            slide_frame_w = min(float(vp_w), float(vp_h) * 16.0 / 9.0)
            slide_scale = min(1.0, slide_frame_w / 1440.0)
            base_floor = 18.0 if fc.get("isCaption") else 20.0
            floor = round(base_floor * slide_scale, 2)
            if size + 0.05 < floor:
                violations.append(
                    {
                        "code": "FONT_BELOW_HTML_SLIDE_FLOOR",
                        "viewport": vp_label,
                        "message": f"HTML slide text {size}px < {floor}px on {fc['el']}: {fc['text']}",
                    }
                )
        elif mode == "wechat":
            if size < 13.0:
                violations.append(
                    {
                        "code": "FONT_BELOW_HARD_13PX",
                        "viewport": vp_label,
                        "message": f"WeChat visible text {size}px < 13px floor on {fc['el']}: {fc['text']}",
                    }
                )
            else:
                floor = 13.0 if (fc.get("isCaption") or fc.get("isCompactAllowed")) else 15.0
                if size < floor:
                    violations.append(
                        {
                            "code": "FONT_BELOW_WECHAT_FLOOR",
                            "viewport": vp_label,
                            "message": f"WeChat body text {size}px < {floor}px on {fc['el']}: {fc['text']}",
                        }
                    )

    # 5b. Peripheral corner-telemetry element budget in web-stage (max 2 elements, <= 28 chars each, aligned with kernel)
    if mode == "web-stage":
        ct_items = vp_audit.get("cornerTelemetryElements", [])
        if len(ct_items) > 2:
            violations.append(
                {
                    "code": "CORNER_TELEMETRY_BUDGET_EXCEEDED",
                    "viewport": vp_label,
                    "message": f"Found {len(ct_items)} .corner-telemetry elements (max 2 allowed in web-stage; 4-corner HUD banned).",
                }
            )
        for ct in ct_items:
            if int(ct.get("charCount") or 0) > 28:
                violations.append(
                    {
                        "code": "CORNER_TELEMETRY_BUDGET_EXCEEDED",
                        "viewport": vp_label,
                        "message": f".corner-telemetry {ct.get('el')} has {ct.get('charCount')} chars (>28 cap): {ct.get('text')}",
                    }
                )

    # 6. Contrast >= 4.5:1 (or 3.0:1 for large text) + Media-backed contrast protection
    for cf in vp_audit.get("contrastFailures", []):
        violations.append(
            {
                "code": "CONTRAST_BELOW_WCAG",
                "viewport": vp_label,
                "message": (
                    f"Contrast {cf['ratio']}:1 < {cf['required']}:1 on {cf['el']} "
                    f"(fg={cf['fg']}, bg={cf['bg']}): {cf['text']}"
                ),
            }
        )
    for mc in vp_audit.get("unverifiedMediaContrast", []):
        if not mc.get("protected"):
            violations.append(
                {
                    "code": "UNPROTECTED_TEXT_OVER_MEDIA",
                    "viewport": vp_label,
                    "message": (
                        f"Visible text over {mc.get('media')} lacks gradient scrim, solid backing, "
                        f"backdrop-filter, or text-shadow on {mc.get('el')}: {mc.get('text')}"
                    ),
                    "detail": mc,
                }
            )

    # 7. Pill cap <= 3 per card
    for pv in vp_audit.get("pillViolations", []):
        violations.append(
            {
                "code": "PILLS_PER_CARD_EXCEEDED",
                "viewport": vp_label,
                "message": f"{pv['container']} contains {pv['pillCount']} pills (max {pv['maxAllowed']}).",
            }
        )

    # 8. G-06 & G-07 rendered text regexes
    visible_text = vp_audit.get("visibleText", "")
    for rx in G06_REGEXES:
        m = rx.search(visible_text)
        if m:
            violations.append(
                {
                    "code": "G06_BANNED_ENGLISH",
                    "viewport": vp_label,
                    "message": f"Forbidden G-06 English decoration/residue rendered: {m.group(0)!r}",
                }
            )
    for rx in G07_REGEXES:
        m = rx.search(visible_text)
        if m:
            violations.append(
                {
                    "code": "G07_BANNED_JARGON",
                    "viewport": vp_label,
                    "message": f"Forbidden G-07 internal engineering jargon rendered: {m.group(0)!r}",
                }
            )

    return violations


def _resolve_brief_min_stage_ratio(brief_path: str) -> float:
    if not brief_path.strip():
        return 0.0
    p = Path(brief_path)
    if not p.is_file():
        raise FileNotFoundError(f"Brief JSON file not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return 0.0
    best = 0.0
    direct = data.get("min_stage_ratio")
    if isinstance(direct, (int, float)):
        best = max(best, float(direct))
    rd = data.get("recipe_detail")
    if isinstance(rd, dict) and isinstance(rd.get("min_focus_area_ratio"), (int, float)):
        best = max(best, float(rd["min_focus_area_ratio"]))
    cg = data.get("craft_genome")
    if isinstance(cg, dict) and isinstance(cg.get("min_stage_ratio"), (int, float)):
        best = max(best, float(cg["min_stage_ratio"]))
    chosen = str(data.get("chosen_recipe") or "")
    if re.search(r"UI_REC_02|UI_REC_05", chosen, re.IGNORECASE):
        best = max(best, 0.70)
    return best


def run_dom_gate(
    target: str,
    mode: str = "app-ui",
    viewports_spec: str = "1440x900,1024x900,390x844",
    screenshots_dir: str = "",
    dense_hud: bool = False,
    require_primary_stage: bool = True,
    inspect_selector: str = "",
    brief_path: str = "",
) -> dict[str, Any]:
    if not RUNNER_MJS.is_file():
        raise FileNotFoundError(f"Playwright runner script missing: {RUNNER_MJS}")

    url = resolve_target_url(target)
    viewports = parse_viewports(viewports_spec)
    brief_min_ratio = _resolve_brief_min_stage_ratio(brief_path)
    url_min_ratio = 0.70 if re.search(r"UI_REC_02|UI_REC_05", url, re.IGNORECASE) else 0.0
    min_stage_ratio = max(0.70 if dense_hud else 0.65, brief_min_ratio, url_min_ratio)

    config_payload = {
        "url": url,
        "mode": mode,
        "viewports": viewports,
        "screenshotsDir": str(Path(screenshots_dir).resolve()) if screenshots_dir else "",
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
            f"Playwright DOM runner failed (exit {proc.returncode}):\n{proc.stderr.strip() or proc.stdout.strip()}"
        )

    raw_data = json.loads(proc.stdout)
    all_violations: list[dict[str, Any]] = []
    viewport_summaries: list[dict[str, Any]] = []

    seen_state_pairs: set[tuple[int, int, str]] = set()
    any_drawer_exists = False
    inspect_drawer_visibility: dict[tuple[int, int], bool] = {}

    for vp_audit in raw_data.get("viewports", []):
        vp_w = int(vp_audit["viewport"]["width"])
        vp_h = int(vp_audit["viewport"]["height"])
        st = str(vp_audit.get("state", "browse"))
        seen_state_pairs.add((vp_w, vp_h, st))

        drawer_info = vp_audit.get("inspectorDrawer") or {}
        if mode in ("app-ui", "web-stage") and drawer_info.get("exists"):
            any_drawer_exists = True
        if st == "inspect":
            inspect_drawer_visibility[(vp_w, vp_h)] = bool(drawer_info.get("visible"))

        vp_violations = evaluate_viewport_violations(
            vp_audit=vp_audit,
            mode=mode,
            min_stage_ratio=min_stage_ratio,
            require_primary_stage=require_primary_stage,
        )
        all_violations.extend(vp_violations)
        viewport_summaries.append(
            {
                "viewport": vp_audit["viewport"],
                "state": st,
                "screenshot": vp_audit.get("screenshot"),
                "primary_stage": vp_audit.get("primaryStage"),
                "inspector_drawer": drawer_info if drawer_info.get("exists") else None,
                "wechat_check": vp_audit.get("wechatCheck") if mode == "wechat" else None,
                "card_wall_count": len(vp_audit.get("cardWallFindings", [])),
                "overflow_count": len(vp_audit.get("overflows", [])),
                "overlap_count": len(vp_audit.get("overlaps", [])),
                "contrast_failure_count": len(vp_audit.get("contrastFailures", [])),
                "unverified_media_contrast_count": len(vp_audit.get("unverifiedMediaContrast", [])),
                "unprotected_media_contrast_count": sum(
                    1 for mc in vp_audit.get("unverifiedMediaContrast", []) if not mc.get("protected")
                ),
                "violation_count": len(vp_violations),
            }
        )

    # A4: Detect drawer presence at ANY sampled width & initial state, and require both 1024x900 and 1440x900 browse+inspect!
    requires_inspect_audit = bool(inspect_selector) or any_drawer_exists
    if any_drawer_exists and not inspect_selector:
        all_violations.append(
            {
                "code": "MISSING_INSPECT_SELECTOR_FOR_DRAWER",
                "viewport": "all",
                "state": "inspect",
                "message": (
                    "Page contains an inspector drawer (#inspector-drawer / [data-inspector-drawer] / aside.inspector); "
                    "pass --inspect-selector and include 1440x900,1024x900 so both browse and visibly opened inspect states are audited."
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
                        "message": f"Expected audit result for state={st!r} at {vp['width']}x{vp['height']} was not produced.",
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
                                f"Drawer-equipped app-ui requires both 1440x900 and 1024x900 in browse+inspect states; "
                                f"missing {req_w}x{req_h} [{req_st}]."
                            ),
                        }
                    )
            if (req_w, req_h, "inspect") in seen_state_pairs and not inspect_drawer_visibility.get((req_w, req_h), False):
                # Avoid duplicating if INSPECT_STATE_NOT_OPENED or MISSING_INSPECT_TRIGGER was already emitted for this viewport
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
                            "message": f"Inspector drawer was not visibly rendered at {req_w}x{req_h} in inspect state.",
                        }
                    )

    observed_doc_ratios = [
        float(vp_audit.get("docMinStageRatio") or 0.0) for vp_audit in raw_data.get("viewports", [])
    ]
    effective_min_stage_ratio = max([min_stage_ratio, *observed_doc_ratios])

    return {
        "schema": "DOM_GEOMETRY_GATE.v2",
        "pass": len(all_violations) == 0,
        "url": url,
        "mode": mode,
        "min_stage_ratio": effective_min_stage_ratio,
        "violation_count": len(all_violations),
        "violations": all_violations,
        "viewports": viewport_summaries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Real Playwright headless DOM geometry gate v2.")
    parser.add_argument("--url", required=True, help="Local HTML file path or http(s):// / file:// URL")
    parser.add_argument("--mode", default="app-ui", choices=["app-ui", "web-stage", "deck", "wechat"])
    parser.add_argument("--viewports", default="1440x900,1024x900,390x844")
    parser.add_argument("--screenshots-dir", default="")
    parser.add_argument("--inspect-selector", default="", help="Optional CSS selector to click and also audit inspector-open state")
    parser.add_argument("--dense-hud", action="store_true", help="Raise desktop primary stage floor to 0.70 (FE-PAT-01)")
    parser.add_argument("--brief", default="", help="Optional DesignBrief.json path to inherit recipe min_stage_ratio")
    parser.add_argument("--no-require-primary-stage", action="store_true")
    parser.add_argument("--out", default="", help="Optional JSON report output path")
    args = parser.parse_args(argv)

    report = run_dom_gate(
        target=args.url,
        mode=args.mode,
        viewports_spec=args.viewports,
        screenshots_dir=args.screenshots_dir,
        dense_hud=args.dense_hud,
        require_primary_stage=not args.no_require_primary_stage,
        inspect_selector=args.inspect_selector,
        brief_path=args.brief,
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
