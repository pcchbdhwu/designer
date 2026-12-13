"""Run two checks on the supplied slide and edit. A fresh directory holds the entire review."""
from __future__ import annotations

import argparse
from copy import deepcopy
from html import escape
import json
from pathlib import Path
from string import Template
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from scripts.gate_pptx_font_floor import NS, audit_pptx
from scripts.video_gate import timeline

SLIDE = "ppt/slides/slide1.xml"


def save_json(path: Path, value: dict) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def make_pair(folder: Path) -> None:
    # The included fixture has one 12 pt caption. Never edit an input document in place.
    source = HERE / "fixtures" / "crest.pptx"
    with (folder / "before.pptx").open("xb") as target:
        target.write(source.read_bytes())
    with ZipFile(source) as original, ZipFile(folder / "after.pptx", "x") as target:
        for part in original.infolist():
            data = original.read(part)
            if part.filename == SLIDE:
                if data.count(b'sz="1200"') != 1:
                    raise ValueError("Expected a single 12 pt caption in the sample")
                data = data.replace(b'sz="1200"', b'sz="1800"')
            target.writestr(part, data)

    fixed = json.loads((HERE / "timeline.json").read_text(encoding="utf-8"))
    broken = deepcopy(fixed)
    broken["cuts"][1]["start"] += 1
    save_json(folder / "before.json", broken)
    save_json(folder / "after.json", fixed)


def inspect_pair(folder: Path, version: str) -> dict:
    deck = audit_pptx(folder / f"{version}.pptx")
    spec = json.loads((folder / f"{version}.json").read_text(encoding="utf-8"))
    try:
        edit = {"pass": True, **timeline(spec)}
    except ValueError as exc:
        edit = {"pass": False, "reason": str(exc)}
    return {
        "slide_pass": deck["pass"],
        "minimum_pt": deck["slides"][0]["min_font_pt"],
        "violations": [v["code"] for v in deck["violations"]],
        "second_start": spec["cuts"][1]["start"],
        "timeline": edit,
    }


def plot_and_caption(path: Path) -> tuple[str, str, float]:
    """Read the sample's real OOXML freeform points and caption for a schematic HTML view."""
    with ZipFile(path) as source:
        root = ET.fromstring(source.read(SLIDE))
    lines, caption, points = [], "", 0.0
    for shape in root.findall(".//p:sp", NS):
        name = shape.find("p:nvSpPr/p:cNvPr", NS).get("name", "")
        if name == "Caption":
            caption = shape.findtext("p:txBody/a:p/a:r/a:t", "", NS)
            points = int(shape.find("p:txBody/a:p/a:r/a:rPr", NS).get("sz")) / 100
        if not name.startswith("Crest curve "):
            continue
        prop = shape.find("p:spPr", NS)
        origin = prop.find("a:xfrm/a:off", NS)
        size = prop.find("a:xfrm/a:ext", NS)
        curve = prop.find("a:custGeom/a:pathLst/a:path", NS)
        color = prop.find("a:ln/a:solidFill/a:srgbClr", NS).get("val")
        x, y = (int(origin.get(axis)) / 12700 for axis in ("x", "y"))
        sx = int(size.get("cx")) / (12700 * int(curve.get("w")))
        sy = int(size.get("cy")) / (12700 * int(curve.get("h")))
        dots = " ".join(
            f'{x + sx * int(p.get("x")):.2f},{y + sy * int(p.get("y")):.2f}'
            for p in curve.findall(".//a:pt", NS)
        )
        lines.append(f'<polyline fill="none" stroke="#{escape(color)}" points="{dots}"/>')
    if not caption or not points or len(lines) != 10:
        raise ValueError("The review needs the original caption and all ten curves")
    return "\n".join(lines), escape(caption), points


def review(folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=False)
    make_pair(folder)
    pair = {key: inspect_pair(folder, key) for key in ("before", "after")}
    old, new = pair["before"], pair["after"]
    if (old["slide_pass"] or old["violations"] != ["PPTX_FONT_BELOW_ABSOLUTE_FLOOR"]
            or old["timeline"].get("reason") != "cuts[1]: gap at frame 48"
            or not new["slide_pass"] or not new["timeline"]["pass"]
            or old["minimum_pt"] != 12 or new["minimum_pt"] != 16
            or new["timeline"]["total_frames"] != 96 or new["timeline"]["fps"] != "24"
            or new["timeline"]["cuts"] != 2 or new["second_start"] != 48):
        raise ValueError("The checks did not reproduce both faults and both fixes")
    template = Template((HERE / "review.html").read_text(encoding="utf-8"))
    lines, caption, pt = plot_and_caption(folder / "before.pptx")
    lines_after, caption_after, pt_after = plot_and_caption(folder / "after.pptx")
    if lines != lines_after or caption != caption_after or (pt, pt_after) != (12, 18):
        raise ValueError("The sample should only change the caption size and cut boundary")
    save_json(folder / "results.json", pair)
    with (folder / "index.html").open("x", encoding="utf-8", newline="\n") as report:
        report.write(template.substitute(
            curves=lines, caption=caption, pt=int(pt), pt_after=int(pt_after),
            before_start=old["second_start"], after_start=new["second_start"],
            frames=new["timeline"]["total_frames"], fps=new["timeline"]["fps"],
        ))
    return pair


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path, help="New local folder for this example")
    args = parser.parse_args()
    try:
        result = review(args.out_dir)
    except FileExistsError:
        parser.error("Choose a new output directory. Existing files were left alone.")
    print(json.dumps(result, indent=2))
    print(f"Open {args.out_dir / 'index.html'}")


if __name__ == "__main__":
    main()
