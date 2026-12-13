# 运行与检查

从仓库根目录执行。请在新的输出目录中试用。仓库不含个人素材、偏好包和浏览器账号。使用自己的本地文件时，简报里的 `input_hashes`、`reference_doc` 和素材路径会指向本机。

## 简报与共选

```sh
python -B scripts/select_recipe.py --mode poster --task "人物向左走的摄影展海报"
python -B scripts/select_recipe.py --mode curate --task "取舍构图与字阶" --curated-picks examples/picks.json
python -B examples/preview.py --out-dir preview
```

`public` 默认使用工作流内置的图谱。当没有授权素材库时，`fallback_used` 表示使用了内置规则，`gap` 表示缺少可用素材。`--library-root` 只指向你有权使用的库。`--persona-pack none` 可请求中性回退。不要把含有本机文件路径、私人评论或账号信息的简报提交到仓库。

[取舍样例](../examples/picks.json) 只含匿名决策。`prefer` 和 `keep_part` 保留指定维度。`reject` 只进入评审记录。采集、发布、付费和外部账号操作均需要独立授权。

## 工具按需使用

| 任务 | 脚本 | 依赖与边界 |
| --- | --- | --- |
| 媒介与配方 | [select_recipe.py](../scripts/select_recipe.py) | Python 3.10+ 标准库，输出 `DESIGN_BRIEF.v2` |
| 生成 HTML 样张 | [art_pipeline.py](../craft/art_pipeline.py) | 工作台、展陈网页、演示封面、公众号四类，示意数据 |
| 浏览器几何与视觉工艺 | [gate_dom_geometry_v2.py](../scripts/gate_dom_geometry_v2.py)、[gate_craft_v3.py](../scripts/gate_craft_v3.py) | Node.js、Playwright 或 playwright-core、可运行的 Chromium。可设置 `PLAYWRIGHT_CORE_PATH` 和 `PLAYWRIGHT_CHROMIUM_EXE`。只检查可信的页面 |
| 海报与图层 | [gate_poster.py](../scripts/gate_poster.py) | NumPy、Pillow，需要实际作品，部分检查需要分层母版与盲审记录 |
| PPTX | [gate_pptx_font_floor.py](../scripts/gate_pptx_font_floor.py) | 标准库。对可信 PPTX 内的形状文本检查显式字号与段落默认字号。遇到无法解析的字号需人工检查。字体继承、图中文字、表格、版式和投影效果另验 |
| 审美分析 | [distill_taste.py](../scripts/distill_taste.py) | NumPy、Pillow，视频另需 FFmpeg。只在有权使用的素材上运行。生成的 `TASTE_ATOM.v1` 可供 `--taste-atom` 使用。不要在只读分析时传入修改画像的参数 |
| 网页视频 | [flow_video_for_web.py](../scripts/flow_video_for_web.py) | NumPy、Pillow、FFmpeg，读取已有视频，输出到新目录 |
| 成片 | [video_gate.py](../scripts/video_gate.py)、[video_evidence_gate.py](../scripts/video_evidence_gate.py) | 时间轴用标准库，实际媒体检查按需使用 FFmpeg 与 ffprobe |

## 最小验证

```sh
python -B -m unittest discover -s tests -p "test_*.py" -v
python -B scripts/video_gate.py timeline --spec examples/timeline.json
```

[剪辑示例](../examples/timeline.json) 是一个 24 fps、96 帧的时间轴。两段在第 48 帧衔接。把第二段的 start 改成 49 后，检查应报告一个空帧。时间轴通过不代表视频已经渲染。

如已安装上述浏览器依赖，并生成了 `preview` 目录，可以检查工作台样张。

```sh
python -B scripts/gate_dom_geometry_v2.py --url preview/app-ui.html --mode app-ui --viewports 1440x900,1024x900,390x844 --brief preview/app-ui.json
python -B scripts/gate_craft_v3.py --url preview/app-ui.html --mode app-ui --brief preview/app-ui.json
```

查看每个视口的实际结果。检查脚本的技术指标不能替代人工对照和盲审。
