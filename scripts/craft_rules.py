"""Fixed predicates for the public V4 craft catalog. Only Python source defines behavior."""
from __future__ import annotations

import re
from typing import Any, Callable

Metrics = dict[str, Any]


def _light_paper(m: Metrics) -> bool:
    light, chroma, hue = m["bg_oklch"][:3]
    return 0.92 <= light <= 0.985 and 0.008 <= chroma <= 0.045 and 55 <= hue <= 110


def _navy(m: Metrics) -> bool:
    light, chroma, hue = m["bg_oklch"][:3]
    return 0.16 <= light <= 0.28 and 0.03 <= chroma <= 0.09 and 245 <= hue <= 280


def _cluster(m: Metrics) -> bool:
    return sum((
        _light_paper(m), _navy(m), m["borderedBoxes"] >= 6, m["pillBadges"] >= 5,
        m["smallMutedTexts"] >= 8, m["hasBigTitlePlusSub"], m["gradientBgs"] >= 3,
        m["isPureFlat2D"], m["roundedCards"] >= 4, m["threeOrFourEqualGrids"] >= 1,
    )) >= 4


def _bracket_title(m: Metrics) -> bool:
    return bool(re.search(r"^【[^】]{2,12}】|[一-鿿]+：[一-鿿]+｜|2026\s*Qoder", m["h1Text"]))


# Preserve the original rule IDs, applicability, thresholds and hit categories.
# Only the trusted code below supplies patterns. Page text is always data.
PREDICATES: dict[str, Callable[[Metrics], bool]] = {
    "SLOP_V4_GEN1_TAILWIND_BLUE_SAAS_BENTO": lambda m: (
        0.08 <= m["accent_oklch"][1] <= 0.22 and 240 <= m["accent_oklch"][2] <= 275
        and m["accent_oklch"][0] >= 0.45 and (m["purpleBlueGradients"] >= 1 or m["gradientBgs"] >= 3)
    ),
    "SLOP_V4_GEN1_NEON_PURPLE_INDIGO_GLOW": lambda m: (
        265 <= m["accent_oklch"][2] <= 320 and m["accent_oklch"][1] >= 0.05
        and (m["purpleBlueGradients"] >= 1 or m["shadowBoxes"] >= 6)
    ),
    "SLOP_V4_GEN1_THREE_FOUR_EQUAL_CARD_GRID": lambda m: (
        m["threeOrFourEqualGrids"] >= 1 and (m["roundedCards"] >= 4 or m["borderedBoxes"] >= 6)
    ),
    "SLOP_V4_GEN2_PUTTY_BEIGE_EDITORIAL_SYNDROME": lambda m: (
        _light_paper(m) and (m["borderedBoxes"] >= 6 or m["hasBigTitlePlusSub"])
    ),
    "SLOP_V4_GEN2_BRICK_RED_ON_PUTTY_HIGHLIGHT": lambda m: (
        _light_paper(m) and 15 <= m["accent_oklch"][2] <= 42
        and m["accent_oklch"][1] >= 0.05 and m["borderedBoxes"] >= 4
    ),
    "SLOP_V4_GEN2_SONGTI_POETIC_TWO_LINE_SLOGAN": lambda m: (
        m["hasBigTitlePlusSub"] and m["maxHeadingPx"] >= 40
        and bool(re.search(r"[一-鿿]{4,10}[，,]\s*[一-鿿]{4,12}[。.]", m["visibleText"]))
    ),
    "SLOP_V4_GEN2_HAIRLINE_1PX_BOX_GRID": lambda m: (
        (m["borderedBoxes"] >= 6 and m["roundedCards"] >= 4) or m["borderedBoxes"] >= 24
    ),
    "SLOP_V4_GEN2_KPI_STRIP_3_4_EQUAL": lambda m: (
        m["threeOrFourEqualGrids"] >= 1 and len(re.findall(r"\b\d[\d,]{2,}\b", m["visibleText"])) >= 3
    ),
    "SLOP_V4_GEN2_MURKY_NAVY_CENTERED_TOTEM": lambda m: (
        _navy(m) and (m["hasBigTitlePlusSub"] or m["gradientBgs"] >= 1)
    ),
    "SLOP_V4_GEN2_SPACED_ALLCAPS_EN_EYEBROW": lambda m: (
        (m["hasBigTitlePlusSub"] or m["letterSpacingEm"] >= 0.18)
        and bool(re.search(r"\b[A-Z][A-Z\s·|/\-]{8,}[A-Z]\b", m["visibleText"]))
    ),
    "SLOP_V4_GEN2_LEFT_SLOGAN_RIGHT_TILTED_MOCKUP": lambda m: (
        m["hasBigTitlePlusSub"] and m["shadowBoxes"] >= 3
        and (bool(re.search(r"(?i)\b(mockup|preview|placeholder)\b", m["visibleText"]))
             or m["heroSplitRatio"] is not None)
    ),
    "SLOP_V4_GEN2_CHIP_SOUP_FILTER_PILL_WALL": lambda m: m["pillBadges"] >= 5,
    "SLOP_V4_GEN2_PSEUDO_TELEMETRY_SLASH_HEADER": lambda m: (
        m["hasSlashDoubleHeader"]
        or bool(re.search(r"(?:^|[\s·|])0[1-9]\s*/\s*0?[2-9](?:$|[\s·|])|//\s*[A-Z]{2,}", m["visibleText"]))
    ),
    "SLOP_V4_GEN2_UNTEXTURED_3D_PRIMITIVE": lambda m: (
        m["webglCanvasCount"] >= 1 and (m["pbrMaterialCount"] == 0 or m["envMapCount"] == 0)
        and m["perspective3DNodes"] < 2
    ),
    "SLOP_V4_GEN2_FAKE_OSCILLOSCOPE_WAVEFORM": lambda m: (
        m["svgPrimitives"] >= 30 and not m["dataSourceVerified"]
        and bool(re.search(r"(?i)waveform|oscilloscope", m["visibleText"]))
    ),
    "SLOP_V4_CSS_GRADIENT_BG_WASH": lambda m: m["gradientBgs"] >= 3,
    "SLOP_V4_BIG_TITLE_GRAY_SUBTITLE": lambda m: (
        m["hasBigTitlePlusSub"] and 0.55 <= m["subtitleOklchL"] <= 0.75 and m["scalePolarity"] < 3.0
    ),
    "SLOP_V4_SMALL_MUTED_TEXT_SPRAWL": lambda m: m["smallMutedTexts"] >= 8 or m["primaryBodyPx"] < 16,
    "SLOP_V4_PURE_FLAT_2D_NO_Z_DEPTH": lambda m: (
        m["isPureFlat2D"] or (m["canvasCount"] == 0 and m["perspective3DNodes"] == 0 and m["zLayerPlanes"] < 3)
    ),
    "SLOP_V4_FONT_FALLBACK_NO_LOCAL_WOFF2": lambda m: (
        m["localWoff2Count"] == 0
        or bool(re.search(r"(?i)(-apple-system|system-ui|Arial|Segoe UI|PingFang SC|Microsoft YaHei)", m["primaryFont"]))
    ),
    "SLOP_V4_BORDER_RADIUS_SOUP": lambda m: len(m["topBorderRadii"]) > 2 and m["roundedCards"] >= 4,
    "SLOP_V4_EMOJI_DECOR_AND_AI_BUZZWORD_COPY": lambda m: (
        m["hasEmojiDecor"] or m["hasAiBuzzwords"]
        or bool(re.search(r"赋能|抓手|闭环生态|全方位矩阵|破局之道|沉浸式体验|一站式|[🌀-🫿]", m["visibleText"]))
    ),
    "SLOP_V4_TITLE_BRACKET_TRACK_SLOP_COPY": _bracket_title,
    "SLOP_V4_ZERO_ASSET_SHADER_MATERIALITY": lambda m: (
        m["gradientBgs"] >= 1 and m["canvasCount"] == 0 and m["webglCanvasCount"] == 0
        and m["photographyCount"] == 0 and m["customShaderCount"] == 0
    ),
    "SLOP_V4_CO_OCCURRENCE_TOXICITY_CLUSTER": _cluster,
    "SLOP_V4_SELF_INFECTED_WAVE1_ATTRACTOR": lambda m: (
        (_light_paper(m) or _navy(m))
        and bool(re.search(r"摒弃.{0,12}套路|零圆角|卡片墙|假英文眉标|入库锚点|保留维度|大字阶极差|高留白构图", m["visibleText"]))
    ),
}


def validate_catalog(rules: list[dict[str, Any]]) -> None:
    """A damaged, incomplete or mixed-version install must never report a clean audit."""
    if not isinstance(rules, list) or any(not isinstance(rule, dict) for rule in rules):
        raise ValueError("Expected a list of V4 rule metadata")
    ids = [r.get("id") for r in rules]
    if (len(ids) != len(PREDICATES) or not all(isinstance(name, str) for name in ids)
            or set(ids) != set(PREDICATES)):
        raise ValueError("V4 catalog must contain each supported rule ID exactly once")
    for rule in rules:
        modes = rule.get("applicable_modes")
        if not isinstance(modes, list) or not modes or any(
            mode not in ("app-ui", "web-stage", "deck", "wechat") for mode in modes
        ):
            raise ValueError(f"Invalid modes for {rule['id']}")
        if rule.get("severity") not in ("VETO", "HARD_FAIL", "ADVISORY"):
            raise ValueError(f"Invalid severity for {rule['id']}")
        metadata = rule.get("oklch_or_dom_predicate")
        if not isinstance(metadata, dict):
            raise ValueError(f"Invalid rule metadata for {rule['id']}")
        if "executable_expr" in metadata:
            raise ValueError("Legacy rule formulas are unsupported. Update the complete Designer directory.")
