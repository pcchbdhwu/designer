# 从简报到样张 · Designer gallery

[中文](../README.zh-CN.md) · [English](../README.md) · [简报摘要 / Briefs](../examples/briefs.json) · [检查工具 / Checks](tools.md)

在仓库根目录运行以下命令。用浏览器打开 `preview` 下的 HTML 文件，旁边同名的 JSON 就是生成它时使用的设计简报。

Run the demo from the repository root with Python 3.10+ and a new output folder. Open each HTML file next to its matching JSON brief.

```sh
python -B examples/preview.py --out-dir preview
```

[Interactive slide and timeline review · 可交互的幻灯片与时间轴检查](review.md)

## 01 · 双通道示波器 / Waveform workbench

![深色双通道工作台，左侧是控制区，右侧是示波器的读数、波形与状态](../assets/app-ui.png)

在 `app-ui.html` 中关闭 **CH2 包络**，观察第二条曲线消失，再恢复它。缩窄窗口，看看控制区怎样让出空间。示例使用模拟数据。

Toggle **CH2** to hide and restore one simulated trace. Resize the window to see how the controls share space with the readings.

### 主工作区占了多少空间？

[示波器简报](../examples/briefs.json) 要求在两种桌面宽度下，主工作区的宽度占比和可见面积占比都至少达到 70%。测量对象是 `main#result-stage`，包括读数、波形和操作区。下面是一次 Chromium 实测，结果会随浏览器和视口变化。

The desktop width and visible area thresholds both apply to the entire workspace, including readings, plot and actions. These measurements come from one Chromium run.

| 视口 Viewport | 主区 Workspace | 宽度占比 Width | 可见面积占比 Area |
| --- | --- | --- | --- |
| 1440 × 900 | 1272 × 900 | 88.3% | 88.3% |
| 1024 × 900 | 856 × 900 | 83.6% | 83.6% |

已装好 [Node.js、Playwright 和 Chromium](tools.md) 后可运行以下命令复测。Inspect `viewports[].primary_stage` in the output.

```sh
python -B scripts/gate_dom_geometry_v2.py --url preview/app-ui.html --mode app-ui --dense-hud --viewports 1440x900,1024x900,960x720,390x844 --brief preview/app-ui.json
```

## 02 · 数字展台 / Digital exhibit

![数字博物馆网页，左边为程序生成的星盘，右边为标题与视角入口](../assets/web-stage.png)

在 `web-stage.html` 中切换「星盘构造与套印层」和「折晶棱面与光轨场」。星盘会旋转，文字保持原位。README 封面也用了 [这套星盘图形](../craft/art_pipeline.py)，重新编排了标题、配色和取景范围。

Switch between the two viewpoints to rotate the object while the text stays in place. The README cover uses the same procedural astrolabe with a different crop, palette and type treatment.

## 03 · 演示封面 / Presentation cover

<a href="../assets/deck.png"><img src="../assets/deck.png" width="49%" alt="原始封面，副标题最末的面字和句号单独换行"></a>
<a href="../assets/deck-reflow.png"><img src="../assets/deck-reflow.png" width="49%" alt="同一封面调整副标题行宽后，文字在一行内完整呈现"></a>

左图是早期样张，副标题换行后只剩「面。」。右图是当前 `deck.html` 的排版。生成器已经在 `.slide-hero p` 中把原先的 `max-width: 24ch` 替换为下面两行。

```css
max-width: 16em;
text-wrap: balance;
```

`ch` 以数字 0 的宽度计量，`em` 随当前字号缩放。这个例子里的 14 个中文字和标点有了足够的空间。在 1280、1440、1600、1920 像素宽的 16∶9 视口复测，副标题都在一行内。换成更长的文案或别的字体仍要复查。

The older cover on the left strands a character and a period. The current renderer uses the two lines above to keep this subtitle together, as shown on the right. The same caption fit on one line at all four tested widths. Recheck with your actual font and copy.

## 04 · 公众号图文 / WeChat article

<img src="../assets/wechat.png" width="330" alt="窄屏文章样张，细线连接圆形和可展开的长条">

在 `wechat.html` 中轻触右侧长条。再看一眼上面的静态图，确认不播放动画也能从图文中看出圆和长条的位置关系。真实发布前仍要在目标阅读器中复核。

Tap the bar to expand it. Check the still image as well. A reader should see the alignment even without animation. Verify the actual article in its target reader before publishing.

## 另外三份简报 / Three more briefs

| 文件 File | 可复核的决定 What to inspect |
| --- | --- |
| `poster.json` | 检查人物行进方向与片名位置。Review the direction of movement and the space reserved for the title. |
| `video-edit.json` | 无素材时会标记 `gap`。Use the [timeline example](../examples/timeline.json) to check where the two clips meet at frame 48. |
| `curate.json` | [参考样例](../examples/picks.json) 保留 A 的布局与 B 的字阶。C 留在否决记录中。Reference C stays in the review record and out of the rendering instructions. |

这三个示例只生成简报。完整 JSON 可能含本机路径，公开分享前请检查。These three tasks produce briefs only. Review local paths before sharing full JSON files.
