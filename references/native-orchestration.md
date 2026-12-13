# `/designer` 原生工具与插件编排

> 下列宿主工具和角色是可选示例，实际执行前核对可用性与权限。

> **核心原则**：斜杠命令（`/grill-me`、`/plan`）与标有 `disable-model-invocation: true` 的重型文档流（`egm-review-loop`）不可由技能越权自动触发；但它们底层的**原生工具（`ask_question`、`update_steps`、`write_file(RequestFeedback: true)`、`run_workflow`）**、**已注册只读金鱼子代理（`egm-zoom-out`、`egm-comprehension`）**以及**对口视觉/前端插件**均可在对应阶段按需直调——**只在真能省返工、提上限的卡口介入，绝不堆官僚流程**。

---

## 一、全流程阶段映射表

| 设计阶段 | 接入的原生能力 / 插件 | 触发条件（何时用 vs 何时跳过） | 期望结果 |
| :--- | :--- | :--- | :--- |
| **Stage 0 · 明确需求** | 宿主提问工具 | 用途、画幅或后端选择会影响结果时，请用户确定。使用收费资源前取得授权。 | 确定设计任务和资源范围 |
| **Stage 1 · 方案冻结与进度可视化**（轻量 Plan） | **`update_steps`** + 复杂任务 **`write_file(ArtifactMetadata={RequestFeedback: true})`** | **触发**：多阶段任务默认挂 `update_steps`；系列海报、品牌徽标/头像系统、多页网页或复杂设计系统在 Stop 1 输出带 **Proceed 按钮**的极简定调卡；<br>**跳过**：单张快速微调/复测无需重型计划卡。 | 顶部进度透明，高成本批量生图前一键拍板。 |
| **Stage 2–3 · 横向探索与结构化盲审**（轻量 EGM 引擎） | 原生 **`run_workflow`**（`phase` + `parallel` + 严格 JSON `schema`） | **触发**：需要同时跑 `2–3` 路并行拆解（`D-P1..P4`）或并行终审（视觉盲审员 + 门禁合规员）时；<br>**收敛上限**：借用 EGM 金鱼收敛纪律（见第三节），视觉评审最多 **2 轮**即交用户 A/B 拍板。 | 只带回结构化评审意见。 |
| **Stage 3.5 · 信息架构与“第一眼看懂”硬审**（定向 EGM 金鱼） | 直接 `invoke_subagent` 或在 `run_workflow` 中指定 **`egm-comprehension`** / **`egm-zoom-out`** | • **`egm-comprehension`（天真第一眼读图/读文档）**：零背景看成品图（支持 `read_file` 看图）或标题/UI，检验 **0.5 秒第一眼辨识度**、符号/徽标缩略图是否一目了然、有无晦涩黑话；<br>• **`egm-zoom-out`（减法/YAGNI 审校）**：仅用于 `app-ui` / `deck` / `wechat` 信息架构 Spec、多页设计方案或 `/designer` 自身规则升级。 | 避免作者视角自嗨；**硬边界：严禁把 `egm-design`（QPS/DB 软件架构模板）或整套 5 轮 `egm-review-loop` 套到纯平面海报构图上！** |
| **Stage 4 · 网页核查** | 用户授权的浏览器或独立的无头浏览器 | 人工选材与离线版式检查分开执行 | 记录实际视口与设备 |

---

## 二、资源与分工

同一阶段做两条构图探索。首个标杆确认后再批量扩展。将底图、简报、验收和版本归属分开记录。未获授权不调用付费引擎。
## 三、借用 EGM 的「轻量金鱼收敛三原则」（适配视觉迭代）

1. **零上下文隔离（Goldfish Isolation）**：盲审员与 `egm-comprehension` 只收「中性任务目标 + 硬底线 + 成图路径」，**严禁喂给它作者的自辩过程或历史对话**，同时在输出 JSON 中写入 `reviewed_image_sha256` 防止拿旧图盲审结果顶包。
2. **已裁决不翻旧账（Settled vs Re-open）**：用户已在 A/B 对比中拍板保留的风格取舍记为 `settled`，下一轮盲审若再提同一争议项自动忽略；但已声称修复的硬缺陷若下一轮复现，立即 `re-open`。
3. **两轮硬封顶防摆锤（Cap = 2 & Churn Guard）**：视觉盲审最多跑 **2 轮**；若第 2 轮新意见与第 1 轮改动互掐（`churn`），立刻停机并呈交「保留版 vs 精简版 A/B 对比图」由用户定夺，绝不陷入死循环。

---

## 四、`run_workflow` 标准并行盲审模板（可直接复用）

适用于海报、徽标/头像、网页首屏等需要「视觉工艺盲审 + 天真第一眼辨识度测试」并行汇总的场景（主控只拿结构化 JSON，零上下文污染）：

```python
phase("parallel-goldfish-visual-audit")
image_path = args["image_path"]
image_sha256 = args["image_sha256"]
brief_summary = args["brief_summary"]

review_schema = {
    "type": "object",
    "properties": {
        "reviewer": {"type": "string"},
        "verdict": {"type": "string", "enum": ["STRONG", "ADEQUATE", "TIMID", "OVERLOADED"]},
        "first_glance_0_5s": {"type": "string"},
        "top_strength": {"type": "string"},
        "blockers": {"type": "array", "items": {"type": "string"}},
        "reviewed_image_sha256": {"type": "string"},
    },
    "required": ["reviewer", "verdict", "first_glance_0_5s", "blockers", "reviewed_image_sha256"],
}

visual_critic = agent(
    f"Use read_file to inspect {image_path} with zero prior bias. Brief: {brief_summary}. "
    f"Evaluate motif sovereignty, spatial energy, craft cleanliness, and legibility. "
    f"Echo reviewed_image_sha256={image_sha256} verbatim.",
    schema=review_schema,
    role="Blind Visual Critic",
    type_name="research",
    model="flash",
)
naive_reader = agent(
    f"Use read_file to inspect {image_path} as a zero-context first-time viewer. "
    f"Report what you recognize in 0.5s, whether text/symbol/silhouette is unmistakable, and any confusing clutter. "
    f"Echo reviewed_image_sha256={image_sha256} verbatim.",
    schema=review_schema,
    role="EGM Comprehension First-Glance Probe",
    type_name="egm-comprehension",
    model="flash",
)

reports = await parallel([visual_critic, naive_reader], lambda a: a)
log("Goldfish parallel audit complete:", len(reports))
print(reports)
```
