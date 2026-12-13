# /designer · Antigravity 设计技能

**公开草稿**，从我自己使用的 Antigravity `/designer` 技能整理而来。入口是 [SKILL.md](SKILL.md)。它让 Agent 先拆参考、比较构图，再按交付媒介检查成品。

[English guide](README.en.md) · [七种任务的简报示例](examples/preview.py) · [设计规则](kernel/TASTE_INVARIANT_KERNEL.md) · [下载预览版](https://github.com/pcchbdhwu/designer/archive/refs/heads/main.zip)

例如，用户说「人物放在圆框里，要有冲出画面的感觉，活动日期要完整」。Designer 会把“冲出画面”记为目标，把“圆框”当成一种构图设想，把日期完整列为硬约束。先比较人物留在框内和越过框沿的两个方案，再看哪一版让人第一眼看到动作、第二眼读到日期。

## 在 Antigravity 里用

把本仓库作为名为 `designer` 的技能目录，保留 `SKILL.md` 与同级文件夹。使用已配置的技能目录，已有同名技能时请在独立环境预览。宿主发现技能后，可以这样发起任务。

```text
/designer 做一张 3:4 的活动海报。先拆参考图的层序、光线和留白。
只借构图，不沿用原主体。并排给我两个方向，定稿前先看缩略图。
```

| 交付物 | 进入哪份原生工作流 | 首先判断什么 |
| --- | --- | --- |
| 软件界面 | [app-ui](references/app-ui.md) | 工作区有多大，缩窄时先收起什么 |
| 平面海报 | [poster](references/poster.md) | 前景、背景与标题怎样穿插 |
| 展陈网页 | [web-stage](references/web-stage.md) | 视线和交互如何接续 |
| 演示文稿 | [deck](references/deck-ppt.md) | 从主张切到证据时，观众跟得上吗 |
| 微信公众号 | [wechat](references/wechat.md) | 677 像素栏宽下能否读清，切片是否连贯 |
| 视频剪辑 | [video-edit](references/video-edit.md) | 重音落在哪一帧，素材和剪辑点是否可追溯 |
| 参考共选 | [curate](references/ego-curation-loop.md) | 哪种手法值得留，哪些参考只能留在评审记录里 |

## 本地试一次

在仓库根目录运行，基础示例使用 Python 3.10+ 标准库。

```sh
python -B scripts/select_recipe.py --mode app-ui --task "双通道示波器波形工作台"
python -B examples/preview.py --out-dir preview
```

第一条命令输出 `DESIGN_BRIEF.v2`。看 `chosen_recipe` 选择了哪套布局，看 `subject_contract` 确认视觉主角，再看 `acceptance_checks` 怎样验收。此例会选中 `UI_REC_02_eda_telemetry_oscilloscope`。

第二条命令生成七份简报和四个 HTML 样张。打开 `preview/app-ui.html` 可以试操作模拟工作台。网页、演示封面和公众号也有 HTML 样张。海报、视频和共选示例只生成简报。完整简报会记录本机路径，分享前请检查。

## 设计怎么做、怎么验

- **拆解**。分开写目标 `INTENT`、草图假设 `SKETCH`、硬约束 `HARD_CONSTRAINT`。保留色调或构图手法，重新设计新主体需要的环境。
- **构图**。先锁基底，再分别调整前景和背景。比较两种阅读方向，拿掉一个次要元素，说明画面失去了什么。
- **复核**。独立评审第一次只看简报和成品。检查意图、尺度、关键选择、元素必要性和细节。[原生编排与盲审](references/native-orchestration.md) 说明了各阶段如何配合。
- **验证**。查看 [脚本与依赖](docs/tools.md)。浏览器几何、海报图层、PPT 字号和视频时间轴各有检查。未运行的检查要明确标出。

## 公开范围

保留原技能的 [配方选择器](scripts/select_recipe.py)、[设计图谱](genome/GENOME_GRAPH_V3.json)、[程序化打样](craft/art_pipeline.py) 和 [26 条设计检查规则](minefield/AI_SLOP_EMPIRICAL_RULES_V4.json)。审美分析是其中一条支线，见 [distill_taste.py](scripts/distill_taste.py)。

草稿移除了个人偏好包、私人素材、账号配置、浏览器采集桥接和机器专用路径。没有提供参考素材时，简报会如实标出回退或缺口。原生工具名称取自我的工作流，实际可用性取决于宿主。仓库当前提供的是技能目录，未打包成一键安装插件。
