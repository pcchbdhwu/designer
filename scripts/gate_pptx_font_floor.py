"""Deterministic OOXML Font-Floor & Text-Budget Gate for .pptx Decks (`gate_pptx_font_floor.py`).

Enforces `deck-ppt.md` G-02 / G-05 readability floors directly on compiled `.pptx` archives
(prevents copying tiny `< 14pt` unreadable magazine body text):
  - Any visible slide text run `< 14pt` (1400 in OOXML `sz`) -> FAIL (`PPTX_FONT_BELOW_ABSOLUTE_FLOOR`)
  - Primary body runs (`>= 8` chars, non-caption) `< 16pt` (1600) -> FAIL (`PPTX_BODY_BELOW_16PT_FLOOR`)
  - Single slide visible CJK count `> 70` (or cover slide 1 `> 35`) -> FAIL (`PPTX_SLIDE_CJK_OVER_BUDGET`)
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _ordered_slides(zf: zipfile.ZipFile) -> list[str]:
    """Resolve PowerPoint's slide list to internal parts, excluding unlisted slides."""
    names = set(zf.namelist())
    main = "ppt/presentation.xml"
    relationships = "ppt/_rels/presentation.xml.rels"
    if main not in names and relationships not in names:
        # Older tests and callers also supply bare slide XML archives.
        parts = (n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
        return sorted(parts, key=lambda n: int(re.search(r"\d+", n).group()))

    slides = ET.fromstring(zf.read(main)).findall("./p:sldIdLst/p:sldId", NS)
    if not slides:
        return []

    targets = {}
    for rel in ET.fromstring(zf.read(relationships)):
        if rel.get("Type") != NS["r"] + "/slide" or rel.get("TargetMode", "Internal") != "Internal":
            continue
        rid = rel.attrib["Id"]
        if rid in targets:
            raise ValueError("Duplicate slide relationship")
        part = posixpath.normpath(posixpath.join("ppt", rel.attrib["Target"])).lstrip("/")
        targets[rid] = part

    rel_id = "{" + NS["r"] + "}id"
    ordered = [targets[slide.attrib[rel_id]] for slide in slides]
    if any(part not in names or not part.startswith("ppt/slides/") for part in ordered):
        raise ValueError("Missing or invalid slide part")
    return ordered


def audit_pptx(pptx_path: Path, body_floor_pt: float = 16.0, min_caption_pt: float = 14.0) -> dict:
    violations: list[dict] = []
    slides_report: list[dict] = []

    with zipfile.ZipFile(pptx_path, "r") as zf:
        try:
            slide_names = _ordered_slides(zf)
        except (KeyError, ValueError, ET.ParseError):
            slide_names = []
            violations.append({
                "code": "PPTX_SLIDE_ORDER_UNRESOLVED",
                "message": "Could not resolve the slide order. Check the presentation and its slide relationships.",
            })
        if not slide_names and not violations:
            violations.append({"code": "PPTX_NO_SLIDES"})
        for idx, sname in enumerate(slide_names, start=1):
            root = ET.fromstring(zf.read(sname))
            slide_cjk = 0
            min_pt_seen: float | None = None
            for sp in root.findall(".//p:sp", NS):
                for p_el in sp.findall(".//a:p", NS):
                    para_txt = "".join((t.text or "") for t in p_el.findall(".//a:t", NS)).strip()
                    if not para_txt:
                        continue
                    slide_cjk += len(CJK_RE.findall(para_txt))
                    def_rpr = p_el.find("./a:pPr/a:defRPr", NS)
                    def_sz = int(def_rpr.attrib["sz"]) / 100.0 if (def_rpr is not None and "sz" in def_rpr.attrib) else None
                    for r_el in p_el.findall("./a:r", NS):
                        r_txt = "".join((t.text or "") for t in r_el.findall("./a:t", NS)).strip()
                        if not r_txt:
                            continue
                        rpr = r_el.find("./a:rPr", NS)
                        sz_pt = (
                            int(rpr.attrib["sz"]) / 100.0
                            if (rpr is not None and "sz" in rpr.attrib)
                            else def_sz
                        )
                        if sz_pt is None:
                            violations.append({"code": "PPTX_FONT_UNRESOLVED", "slide": idx})
                            continue
                        min_pt_seen = sz_pt if min_pt_seen is None else min(min_pt_seen, sz_pt)
                        if sz_pt + 0.05 < min_caption_pt:
                            violations.append(
                                {
                                    "code": "PPTX_FONT_BELOW_ABSOLUTE_FLOOR",
                                    "slide": idx,
                                    "size_pt": sz_pt,
                                    "message": f"Slide {idx} text {sz_pt:.1f}pt < {min_caption_pt:.1f}pt floor: {r_txt[:32]!r}",
                                }
                            )
                        elif len(para_txt) >= 8 and sz_pt + 0.05 < body_floor_pt:
                            violations.append(
                                {
                                    "code": "PPTX_BODY_BELOW_16PT_FLOOR",
                                    "slide": idx,
                                    "size_pt": sz_pt,
                                    "message": f"Slide {idx} body run {sz_pt:.1f}pt < {body_floor_pt:.1f}pt floor: {r_txt[:32]!r}",
                                }
                            )
            cap = 35 if idx == 1 else 70
            if slide_cjk > cap:
                violations.append(
                    {
                        "code": "PPTX_SLIDE_CJK_OVER_BUDGET",
                        "slide": idx,
                        "cjk_count": slide_cjk,
                        "message": f"Slide {idx} has {slide_cjk} CJK chars (> {cap} cap).",
                    }
                )
            if min_pt_seen is None:
                violations.append({"code": "PPTX_NO_MEASURABLE_TEXT", "slide": idx})
            slides_report.append({"slide": idx, "cjk_count": slide_cjk, "min_font_pt": min_pt_seen})

    return {
        "schema": "PPTX_FONT_FLOOR_GATE.v1",
        "pass": len(violations) == 0,
        "pptx": str(pptx_path),
        "violation_count": len(violations),
        "violations": violations,
        "slides": slides_report,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Audit .pptx OOXML slides for >=16pt body font floor and CJK budget.")
    ap.add_argument("--pptx", required=True, help="Path to target .pptx file")
    ap.add_argument("--body-floor-pt", type=float, default=16.0)
    ap.add_argument("--min-caption-pt", type=float, default=14.0)
    args = ap.parse_args(argv)
    rep = audit_pptx(Path(args.pptx), args.body_floor_pt, args.min_caption_pt)
    sys.stdout.write(json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
    return 0 if rep["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
