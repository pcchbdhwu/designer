# `app-ui` 单轨指南（`Persona-A` 日常功能工作台与软件界面）

> **设计信条**。先保证任务顺手，让好看融入操作本身。
> **隔离纪律**：本轨道 **100% 物理隔离** PPT OOXML / 答辩规则；**严禁**在功能面板底板贴艺术壁纸（封杀 `W-PIT-02`）；**默认关闭开放联网 `Step B`**；外部 `uupm_engine` **仅允许 `--domain ux|chart` 或 `--stack react|html-tailwind|shadcn`** 做无障碍、图表容量与框架防泄漏核查，严禁覆盖配色、字阶与版式骨架。

## 零、上半场 · 功能界面普适 4 步拆解协议（`D-A1 → D-A4`，先拆透再选/改配方）

拿到任何优秀软件/工作台参考图，先不套死预设模板，派 **`>= 2` 路只读 Subagent** 按以下 4 步独立解剖，同步从用户明确提供的参考 检索互补的无框观测舱/极简导轨基因做融合，盲审存疑控件必出「保留 vs 精简 A/B 对比图」交用户拍板：
1. **`D-A1` 工作区主次面积比与导航收敛层序**：拆解参考界面如何让核心画布/数据主区守住 `>= 65–85%` 统治面积，以及筛选栏、检视抽屉在不同窗口宽度下的折叠先后逻辑。
2. **`D-A2` 无框层级与高数据墨水比手法**：拆解它如何靠微表面明度差（`ΔL ≈ 0.02–0.04`）、`1px` 标尺分割线、等宽数字与留白分组，彻底避开圆角阴影卡片墙与切豆腐 KPI 统计框。
3. **`D-A3` 真借鉴分拣（留交互质感 vs 去原业务专有壳）**：保留并借鉴其极性对比、快捷键/游标微交互（`<220ms`）与控件消隐克制感；剥离仅服务于原产品特定业务逻辑的专有菜单或装饰挂件，按当前任务真实功能重新长出控件。
4. **`D-A4` 完整 8 态与高缩放视口防截断审计**：梳理 `default / hover / focus-visible / active / disabled / loading / empty / error` 8 态表现与 `960–1100px` 缩放窗口零断字策略；设计阶段按**「先锁双断点网格骨架 → 再加核心画布/表格 → 最后补微控件与 8 态回焦」**单一注意力串行落地。

## 一、下半场 · 5 套正交可执行配方路由（`GENOME_GRAPH.v3` × `C09 / C13` 设计工程谱系）

告别单一米白左栏分流表模板，按任务本质由 `select_recipe.py` 命中唯一 1 套可执行配方包（`recipes/UI_REC_01..05`）：

| 配方编号 | 适用任务与结构特征 | 工艺谱系与核心工具链（`C09 / C13`） | 关键几何契约 |
| :--- | :--- | :--- | :--- |
| **`UI_REC_01_curatorial_triage_workbench`** | 资产评审画廊、条目分拣、双态检视工作台 | 矿物质纸面 `#F4F2ED` + `1px` 建筑标尺 + 双断点抽屉折叠 | `#result-stage >= 65%`，检视态左轨自动收敛 |
| **`UI_REC_02_eda_telemetry_oscilloscope`** | 嵌入式波形/示波器、串口遥测、PCB/EDA 仪表台 | `VOFA+ / Serial Studio / KiCanvas / Paul Tol` 色盲安全色盘 + 实时 Canvas2D 波形 | `#result-stage >= 70%`（`--dense-hud`），暗房实底 |
| **`UI_REC_03_obsidian_command_launcher`** | 键盘优先命令启动器、代码/任务执行器、差异对比面板 | `Linear / Raycast / Emil Kowalski` 光学微边 + `<220ms` 弹簧微动效 + `<kbd>` 快捷键 | 高对比黑曜石/钴蓝极性 + 8 态完整回焦 |
| **`UI_REC_04_swiss_dense_analytical_ledger`** | 高密科研数据表、对比账本、财务/实验参数分析 | 瑞士网格 + `Typst / OWID` 高数据墨水比 + `tabular-nums` + 嵌入式微型矢量折线 | `density="high"` 正文 `>= 15px`，表格 `>= 13px` |
| **`UI_REC_05_frameless_studio_hud`** | 声学/创作工具设置面板、AI 模型参数调校、极简启动台 | 无框光学微仪器光场 + 菱形游标微滑块 + `< value >` 精密步进器 | 左 `35–38%` 矢量仪表锚点 + 右 `62%` 无盒控件 |

## 二、核心硬约束（消费 `TASTE_INVARIANT_KERNEL.md`）

1. **纯净双极性实底 + `1px` 建筑标尺**：浅色采用矿物质纸面 `#F4F2ED`（面板 `#FAF9F6`），深色采用暗房炭黑 `#111317`（面板 `#171A20`，禁纯黑 `#000000` 阅读底）；无边框桌面浮窗必须铺设不透底实心衬板防透字（`FE-PAT-01`）。
2. **主舞台统治比 `>= 65%`**：桌面 `1024px` 与 `1440px` 下 `#result-stage` / `[data-primary-stage]` 占总工作区宽/面积 `>= 65%`（高密 HUD/示波器 `>= 70%`）且 `height >= 120px` 含实质可见内容；检视抽屉展开时左侧筛选轨自动折叠，**绝不三栏均分压垮主舞台**。
3. **字号与画廊静默豁免（拒绝八股大黑字标题绑架）**：正文与常规按钮 **`>= 16px`**（导航项、`td, th, .meta-compact, kbd` 允许 **`13–15px`**）；仪器/数据台由核心实时读数承担 `>= 2.5×` 极差，而**视觉画廊/策展流（如 Cosmos / Are.na 型页面）豁免巨型标题极差，严禁为了凑字阶硬塞 40px 傻大黑粗标题、解释段落或四格统计框**。
4. **反圆角白盒卡片墙、反切豆腐统计条与反汇报腔拷贝**：禁止 `>= 3` 个等宽圆角/描边/阴影兄弟卡片墙；**禁止在画廊/门户顶部堆砌四格 `1px` 统计条、公文序号（`一、二、`）或“本页聚焦两件事”式 AI 工作汇报文案**，首屏 `>= 85%` 可视面积必须直接呈现作品画面或核心画布。
5. **完整 8 态与键盘可用性**：必须实现 `default / hover / focus-visible / active / disabled / loading / empty / error` 全部 8 态；点击热区 `>= 44px`；微交互锁定 `180ms`（`160–240ms`）仅 `transform / opacity`；关闭详情抽屉或窄屏返回时必须恢复触发元素焦点与滚动位置（`focus_return`）。

## 三、正向构造原语 1：双断点自适应工作台外壳（`UI_REC_01`）

```css
/* 导入 ../kernel/surface_and_cjk_recipes.css 后直接复用 */
#app-shell {
  display: grid;
  width: 100vw;
  min-height: 100dvh;
  background: var(--bg-canvas);
  color: var(--fg-primary);
  gap: 0;
  /* 桌面默认浏览态：200px 筛选轨 + 主舞台（1024px 占 80.5%，1440px 占 86.1%） */
  grid-template-columns: 200px minmax(0, 1fr);
  grid-template-areas: "filter_rail result_stage";
}

#filter-rail {
  grid-area: filter_rail;
  background: var(--bg-panel);
  border-right: 1px solid var(--border-hairline);
  padding: 20px 16px;
  min-width: 0;
  text-align: left;
}

#result-stage {
  grid-area: result_stage;
  min-width: 0;
  padding: 24px 28px;
}

/* 展开右检视抽屉（>=1440px）：左轨折叠为 48px 图标条，主舞台占 (1440-48-360)/1440 = 71.7% */
#app-shell[data-inspect-open="true"] {
  grid-template-columns: 48px minmax(0, 1fr) 360px;
  grid-template-areas: "filter_rail result_stage inspector_drawer";
}

#inspector-drawer {
  grid-area: inspector_drawer;
  display: none;
  background: var(--bg-panel);
  border-left: 1px solid var(--border-hairline);
  padding: 20px;
  min-width: 0;
}

#app-shell[data-inspect-open="true"] #inspector-drawer {
  display: block;
}

/* 中等桌面（1024–1439px）展开检视抽屉：左轨折叠为 0px（由主舞台内按钮唤出），主舞台占 (1024-340)/1024 = 66.8% 完整可视面积 */
@media (max-width: 1439px) and (min-width: 1024px) {
  #app-shell[data-inspect-open="true"] {
    grid-template-columns: minmax(0, 1fr) 340px;
    grid-template-areas: "result_stage inspector_drawer";
  }
  #app-shell[data-inspect-open="true"] #filter-rail {
    display: none;
  }
}

/* 窄屏（<1024px）：主从单列栈，返回时恢复滚动与焦点 */
@media (max-width: 1023px) {
  #app-shell,
  #app-shell[data-inspect-open="true"] {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas:
      "filter_rail"
      "result_stage";
  }
  #filter-rail {
    border-right: 0;
    border-bottom: 1px solid var(--border-hairline);
  }
  #app-shell[data-inspect-open="true"] #result-stage {
    display: none;
  }
  #app-shell[data-inspect-open="true"] #inspector-drawer {
    grid-area: result_stage;
    border-left: 0;
  }
}
```

## 四、正向构造原语 2：无框纯视觉画廊流（Cosmos / Are.na 范式，严禁切豆腐 KPI 统计条）

画廊、母本打分与作品查看页必须遵循 **Show, Don't Explain（画面即界面）**：
- **零首屏废话**：顶栏仅保留 `48–52px` 单行无框纯文字切换（在 `960px / 1080px / 1440px` 全缩放窗口下零截断、零挤压），顶栏下方 `16–24px` 内立即进入无框错落画作流（Masonry / 非对称画幅网格），首屏纯画面面积占比 **`>= 85%`**。
- **隐形微控件**：打分按钮（`★` / `✕`）与画幅标题采用悬停渐显或画幅下方极简无框单行排版，拒绝给每张图套深灰描边卡片壳或泥褐色半透明按钮。
- **反断字孤行**：一切短词、数字+量词（如 `73 件`、`5 组`）强制 `white-space: nowrap` 整体连排，彻底杜绝单字掉行。

## 五、正向构造原语 3：8 态控件与高密标尺表

```css
.btn-action {
  min-height: var(--touch-target);
  padding: 0 16px;
  font-size: 16px;
  font-family: var(--font-sans-ui);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  background: var(--bg-panel);
  color: var(--fg-primary);
  cursor: pointer;
  transition: transform var(--motion-fast) var(--motion-ease),
              opacity var(--motion-fast) var(--motion-ease);
}
.btn-action:hover:not(:disabled) { transform: translateY(-1px); opacity: 0.92; }
.btn-action:active:not(:disabled) { transform: translateY(0); opacity: 0.84; }
.btn-action[aria-pressed="true"],
.btn-action.is-primary { background: var(--accent); border-color: var(--accent); color: #FFFFFF; }
.btn-action:disabled { opacity: 0.45; cursor: not-allowed; }
.state-banner[data-state="loading"] { border-left: 3px solid var(--accent); padding: 12px 16px; background: var(--bg-subtle); }
.state-banner[data-state="empty"]   { border: 1px dashed var(--border-strong); padding: 28px 20px; color: var(--fg-secondary); }
.state-banner[data-state="error"]   { border-left: 3px solid var(--accent-danger); padding: 12px 16px; background: var(--bg-subtle); color: var(--accent-danger); }

.hairline-table { width: 100%; border-collapse: collapse; }
.hairline-table th,
.hairline-table td {
  text-align: left;
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-hairline);
  font-size: 14px; /* >= 13px compact floor */
}
.hairline-table th { color: var(--fg-muted); font-weight: 600; border-bottom-color: var(--border-strong); }
```

## 六、受限工程核查命令（仅查无障碍/图表/框架）

```powershell
# 先确定应用布局和密度，再用真实界面逐项核验。
python -B scripts/select_recipe.py --mode app-ui --task "表格键盘焦点与高密度数据" --density high
```
- 验收必跑双门禁：`gate_dom_geometry_v2.py --mode app-ui --viewports 1440x900,1024x900,390x844`（含抽屉页必传 `--inspect-selector`）+ `gate_craft_v3.py --mode app-ui`，并人工核验无障碍和缩放行为。
