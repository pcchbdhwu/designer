# Designer · 设计技能

[English](README.md) · [Skills.sh](https://www.skills.sh/pcchbdhwu/designer/designer) · [SKILL.md](SKILL.md) · [样张](docs/gallery.md) · [技能包](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/designer-v0.1.0.zip) · [MIT](LICENSE)

[![Designer 的星盘封面，使用展陈网页工作流中的程序化图形绘制](assets/designer.png)](docs/gallery.md)

**Designer is an AI design skill for Antigravity and Codex.** Compare layouts for UI, web, poster and presentation design, then check the result in its intended medium.

这是我在 Antigravity 里日常使用的 `/designer` 的公开预览版。它帮 Agent 拆解参考图、比较两种构图，并把“好看一点”变成可以验收的要求。

**[下载离线交互示例](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/designer-review-v0.1.0.zip)**（ZIP，71 KiB）。完整解压后打开 `index.html` 就能查看两版幻灯片和时间轴，无需安装 Python。[版本说明](https://github.com/pcchbdhwu/designer/releases/tag/v0.1.0) · [校验值](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/SHA256SUMS.txt)

> 做一张摄影展海报。把人物放在圆框里，要有冲出画面的感觉。展期必须一眼就能看清。

这里，**冲出画面**是目标，**圆框**是一种想法，**展期清晰**是硬要求。让 Agent 先画两张小稿。一张让人物在框内向前倾，另一张让肩膀越过框沿。缩到手机预览大小，再看哪张既保留了动作，也读得清日期。

## 试一次真实检查

示例里有两个需要发现的问题。原始 PPTX 的说明文字只有 12 磅。时间轴的第二个镜头从第 49 帧开始，漏掉了第 48 帧。用 Python 3.10+ 在仓库根目录运行以下命令即可复现。

```sh
python -B examples/review.py --out-dir review
```

打开 `review/index.html`，点 **Before** 和 **After** 查看差异。修订版的说明文字是 18 磅，幻灯片里最小的文字是 16 磅。修正后的两段剪辑在第 48 帧衔接，完整覆盖 96 帧。输出目录中有两份可编辑的 PPTX、时间轴 JSON 和检查结果，未生成视频。

[![切换改前改后，检查 PPTX 字号和第 48 帧](assets/review.png)](docs/review.md)

[复核命令](docs/review.md) · [下载版本](https://github.com/pcchbdhwu/designer/releases) · [贡献指南](CONTRIBUTING.md)

## 先看两个实际样张

<a href="assets/app-ui.png"><img src="assets/app-ui.png" width="49%" alt="双通道示波器工作台，左侧切换通道，右侧对照两条模拟波形"></a>
<a href="assets/web-stage.png"><img src="assets/web-stage.png" width="49%" alt="数字博物馆展台，星盘与说明分列两侧，切换视角观察留白"></a>

左边的工作台要给读数和波形留足空间。右边的展台要让人先看到展品，再找到切换视角的入口。两张图都来自 [同一个示例脚本](examples/preview.py)，点图可看原尺寸。

## 在本地试一次

基础示例只用 Python 3.10+ 标准库，下载后可以离线运行。`preview` 必须是一个新目录。

```sh
git clone https://github.com/pcchbdhwu/designer.git
cd designer
python -B examples/preview.py --out-dir preview
```

打开 `preview/app-ui.html`，点一下 **CH2 包络**，再点一次恢复。打开 `preview/app-ui.json`，可以看到这个布局的选择依据。

| 简报字段 | 示波器示例 |
| --- | --- |
| `chosen_recipe` | 选中双通道示波器布局 `UI_REC_02_eda_telemetry_oscilloscope` |
| `min_stage_ratio` | 桌面主工作区至少占 70%，包括读数、波形和操作区 |
| `acceptance_checks` | 在 1440 和 1024 像素宽的视口复核主区宽度与可见面积 |

一次 [浏览器实测](docs/gallery.md) 中，1024 像素宽的窗口给主工作区留了 856 像素，约占 **83.6%**。换成你的需求，可以单独生成一份简报。

```sh
python -B scripts/select_recipe.py --mode poster --task "摄影展海报，人物向左走，右侧留给片名与展期"
```

## 交给 Agent 使用

先读 [SKILL.md](SKILL.md)。请先核对[工具边界](SECURITY.md)。在空白项目里用 [Skills CLI](https://github.com/vercel-labs/skills) 查看技能，再选择安装目标。已有同名技能时请用独立项目预览。

```sh
npx skills add pcchbdhwu/designer --list
npx skills add pcchbdhwu/designer --skill designer --agent antigravity --copy
```

使用 Codex 时，把第二条命令里的 `--agent antigravity` 换成 `--agent codex`。手动安装时保留整个 `designer/` 目录和内部相对路径。宿主发现技能后，可以这样提要求。

```text
/designer 帮我改双通道示波器界面。请比较左侧固定控件和顶部折叠控件两种布局。
在 1024 像素宽时保留两路波形和触发读数，分别说明收起了什么、为什么。
```

## 七种任务，七份简报

七条工作流共用一套[设计原则](kernel/TASTE_INVARIANT_KERNEL.md)，分别设置检查项。示例会写出七份 `DESIGN_BRIEF.v2`，其中四份配有 HTML 样张。

| 任务 | 工作流 | 先看什么 | 示例产物 |
| --- | --- | --- | --- |
| 软件界面 | [app-ui](references/app-ui.md) | 窗口缩窄后还能读到哪些数据 | 简报、交互工作台 |
| 平面海报 | [poster](references/poster.md) | 主体越过边界后，标题和日期是否清楚 | 简报 |
| 展陈网页 | [web-stage](references/web-stage.md) | 视线能否从展品自然移向交互入口 | 简报、展台网页 |
| 演示文稿 | [deck](references/deck-ppt.md) | 投影时能否一眼读清主题 | 简报、HTML 封面 |
| 微信公众号 | [wechat](references/wechat.md) | 窄屏下的字阶与图文衔接 | 简报、图文样张 |
| 视频剪辑 | [video-edit](references/video-edit.md) | 相邻镜头之间有没有空帧 | 简报 |
| 参考图取舍 | [curate](references/ego-curation-loop.md) | 借哪张图的留白，舍弃哪张图的字形 | 含取舍记录的简报 |

## 公开版的范围

- [选择器](scripts/select_recipe.py) 根据任务查找[设计图谱](genome/GENOME_GRAPH_V3.json)。[打样脚本](craft/art_pipeline.py) 生成 HTML。[检查工具](docs/tools.md) 能复核网页布局、海报图层、PPTX 字号和视频时间轴。七份简报的示例不导出 PPTX 或视频。另一个检查示例只对仓库里的教学用幻灯片做一处固定修改。
- [原生工作流](references/native-orchestration.md) 包含构图比较和独立评审。独立评审需要宿主支持，脚本生成简报后仍需看实际作品。
- [审美分析](scripts/distill_taste.py) 是可选分支。仓库不附个人偏好包、私人素材、账号或本机采集工具。完整简报可能含本机路径，分享时可参考[七份简报摘要](examples/briefs.json)筛选字段。

[运行检查与依赖](docs/tools.md) · [测试用例](tests/test_designer_skill.py) · [Agent 导航](llms.txt)
