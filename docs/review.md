# A slide and a missing frame

[Designer](../README.md) · [中文版](../README.zh-CN.md) · [Example source](../examples/review.py) · [Tests](../tests/test_review.py)

A four-second edit has two shots. The slide says to change shots at the crest of a wave. At 24 frames per second, the crest at two seconds lands on frame 48. The original file leaves that frame empty.

![Designer showing the original 12 pt caption and the gap at frame 48](../assets/review.png)

**[Download the complete example](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/designer-review-v0.1.0.zip)** and open `index.html` after extraction. This [preview](https://github.com/pcchbdhwu/designer/releases/tag/v0.1.0) includes both editable slides, cut lists and results.

## Reproduce the findings

From the repository root, use Python 3.10+ with a new output directory.

```sh
python -B examples/review.py --out-dir review
```

Open `review/index.html` locally. You can use the arrow keys to switch between **Before** and **After** when the toggle has focus. The diagram uses the PowerPoint file’s vector points and caption. To check the actual slide layout, open the two PPTX files in a presentation editor.

### Check the slide

Run each command separately. The first returns exit code **1** for the deliberately small text. The second returns **0**.

```sh
python -B scripts/gate_pptx_font_floor.py --pptx review/before.pptx
python -B scripts/gate_pptx_font_floor.py --pptx review/after.pptx
```

The [editable fixture](../examples/fixtures/crest.pptx) has a 12 pt caption. The example changes that single run to 18 pt. Several labels remain 16 pt, so **16** is the expected minimum in the revised slide.

The checker reads sizes set on text runs and paragraph defaults in slide shapes. It flags sizes below 14 pt, uses a 16 pt threshold for paragraphs of at least eight characters and checks a Chinese character budget. It reports unresolved inherited sizes. Inspect text in images, charts, tables and master layouts separately. Check line breaks on the target display.

### Check the cut

The first command returns **1** with `cuts[1]: gap at frame 48`. The second returns **0** with 96 frames and two cuts.

```sh
python -B scripts/video_gate.py timeline --spec review/before.json
python -B scripts/video_gate.py timeline --spec review/after.json
```

Frame ranges are zero-based and exclude the end. The first shot covers `[0, 48)`, or frames 0 through 47. In the original, shot two starts at 49. Moving its start to 48 closes a gap of 1/24 second. This check reads the [timing specification](../examples/timeline.json). Playback and the quality of the cut require real footage.

## What you can share

The example writes a summary in `review/results.json`. The summary records the measured values and errors from both checks. It omits paths. The example only edits copies of its bundled sample. Run the two checkers separately on your own trusted files and review their diagnostics for private text before sharing.

## 中文复核提示

在新目录生成示例，浏览器中切换前后两版。两条 `before` 命令都应该返回 1，代表检测到了故意保留的问题。两条 `after` 命令都应该返回 0。示例里的波形是为讲解剪辑制作的图形，时间轴没有绑定实际影片。
