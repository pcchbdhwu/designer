"""Run the real /designer selector on seven briefs. Build four standalone HTML studies."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.select_recipe import build_design_brief, load_curated_picks_file
from craft.art_pipeline import compile_specimen_html

TASKS = {
    "app-ui": "双通道示波器波形工作台",
    "poster": "为摄影展做一张海报，人物向左走，保留右侧片名",
    "web-stage": "无框晶体数字博物馆展台",
    "deck": "海岸观测研究答辩",
    "wechat": "公众号图文切片",
    "video-edit": "两镜头剪辑，先听见潮声再看到海面",
    "curate": "挑选画廊参考，分离布局、字阶与否决项",
}
HTML_MODES = {"app-ui", "web-stage", "deck", "wechat"}


def sample(mode):
    picks = load_curated_picks_file(ROOT / "examples" / "picks.json") if mode == "curate" else None
    return build_design_brief(mode, TASKS[mode], curated_refs=picks)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, required=True, help="A new local folder")
    args = ap.parse_args()
    try:
        args.out_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        ap.error("Choose a new directory. Existing samples were left alone.")
    for mode in TASKS:
        brief = sample(mode)
        # Full briefs contain local verification paths. Keep them in the private output folder.
        with (args.out_dir / f"{mode}.json").open("x", encoding="utf-8") as f:
            json.dump(brief, f, ensure_ascii=False, indent=2)
            f.write("\n")
        if mode in HTML_MODES:
            markup = compile_specimen_html(mode, TASKS[mode], brief)
            with (args.out_dir / f"{mode}.html").open("x", encoding="utf-8") as f:
                f.write(markup)
        print(f"{mode:12} {brief['schema']}  {brief['chosen_recipe']}")


if __name__ == "__main__":
    main()
