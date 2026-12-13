# `web-stage` 单轨指南（`Persona-B` 策展叙事与沉浸式交互网页）

> **适用场景**：品牌旗舰页、数字博物馆/特展、审美评测工作台、作品集叙事长卷与 WebGL/Shader 互动舞台。
> **隔离纪律**：不把高频表单/大表后台硬塞进 3D 展陈舞台（`G-26`），亦严禁在艺术底图上直接硬贴死白后台方框（`W-PIT-02`）；**绝不拿静态海报或 PPT 思路硬套视口交互网页**。

## 零、上半场 · 交互网页普适 4 步拆解协议（`D-W1 → D-W4`，支持多视角 Subagent 拆解）

拆解一座 5★ 交互网站，绝不止于扒配色，优先派 `2–3` 路只读 Subagent 沿空间层序、交互状态机与真借鉴分拣拆清以下 4 层：
1. **`D-W1` 视口光场与三平面制作层序**：逆推首屏 `100dvh` 内的「基底远景光场 → 中景主视觉 → 前景遮挡层」构建先后次序与渲染工艺（2.5D 透明双态板 / Three.js PBR+IBL / 羽化融景视频），并用 [visual-terms-101.md](./visual-terms-101.md) 记下光学参数。
2. **`D-W2` 滚轮/指针状态机与真借鉴分拣**：大方保留并借鉴原作同机位渐进演化的动态手法（纵转横画卷、滚轮材质相变、指针微倾视差）与色调氛围；**同步剥离仅绑定于原网站具体题材的专属图形符号**，按新题材主次比例重新适配。
3. **`D-W3` 画中图形如何接管交互控件**：看原作如何消隐“程序员黑方盒与四角 HUD”，直接把画面内生的几何切面、地形或轴线转化为可点击/可拖拽的无框控件（设计阶段在 `CP-2 / L5.5` 单环节可横向探 `2` 种控件内生方案择优）。
4. **`D-W4` 顶栏字数上限、呼吸净空与二级态材质延续**：实测顶栏可见词数（通常 `<= 2` 个图标或极简轴线）、首屏绝不覆字的净空区，以及点开抽屉/弹层时是否延续全站同源材质且零动效旁白字。
- **纵横双轴与口味包融合铁律**：拆解与 `CP-2 / L5.5` 关键单环节均派 **`>= 2` 路 Subagent** 并行探索，并仅在用户提供时从 `owner_taste_pack` 检索互补的光影/切面/动效做多尺度融合；下半场严守 `CP-1（锁纯净舞台，物理禁写 UI）→ CP-2（锁舞台做 L5.5 无框 UI + 访客删字审计）→ CP-3（锁 UI 做 60fps 动效 + 独立盲审 A/B 对比图交用户拍板[严禁未看先删] + 只读 L8 剧本）`。

## 一、下半场 · 五维动态审美蒸馏与资产三轨分流（素材仅作输入，不限固定风格）

- 规范与索引路径：
  - 通用去 AI 味底层定律与五维蒸馏协议：[ANTI_AI_SLOP_AND_DISTILLATION_SPEC.md](../minefield/ANTI_AI_SLOP_AND_DISTILLATION_SPEC.md) · [AI_SLOP_EMPIRICAL_RULES_V4.json](../minefield/AI_SLOP_EMPIRICAL_RULES_V4.json)
  - 可插拔历史样本库（仅作运行时检索源，严禁当作固定风格限制）：[GENOME_GRAPH_V3.json](../genome/GENOME_GRAPH_V3.json)
  - 程序化原语制造器：[art_pipeline.py](../craft/art_pipeline.py) + [tactile_craft_primitives.css](../craft/tactile_craft_primitives.css)
- **运行时五维动态提取 + 101 图形术语映射（零预设母本绑架）**：先做 `L0` 像素级色域占比/Hex 实测并抓出参考的唯一视觉魔法，配合 [visual-terms-101.md](./visual-terms-101.md) 将画面直觉翻译为精确物理参数（PBR / IBL / 面光源 / 接触阴影 / 焦散 / 清漆层 / 各向异性 / ACES），绝不在用户未要求时套用固定 IP 符号。若已有上游 [poster.md](./poster.md) 产出的 `poster_pack/` 分层母体，直接按其 `poster → web-stage` 四步跃迁法升维扩充。
- **资产三轨分流（按 L2 空间形式路由，严禁一刀切）**：
  - **2.5D 分层平面构成 / 跨环相变轨**：首选 **路线 A（孤立棚拍 + 程序化双态透明板）**——AI 仅在纯黑 `#000000` 底棚拍亮主体、在纯白 `#FFFFFF` 底棚拍暗主体（不让 AI 画 `1px` 几何线或排版），代码执行边界洪泛抠图并导出 1:1 对齐透明双态图层（体积/写实板 + 线条/等高板），供 Canvas2D/WebGL `clip` 60fps 实时相变；
  - **3D 连续光场 / 折射器物轨**：参数化折射/流体走 `Three.js` PBR + `PMREM` IBL；具象器物底模（`Hunyuan3D-2 / TRELLIS / Rodin` 或 CAD）必经 `Blender`（重拓扑减面至 `3k–15k` 面、剥离死高光重建 PBR 贴图、居中原点）→ `@gltf-transform/cli` 压缩 → `Three.js` 渲染；
  - **全出血实拍摄影 / 水彩晕染 / Flow 视频融景轨**：严禁对无法硬边抠图的连续氛围图硬跑洪泛抠图，直接通过 `google-flow` MCP + `scripts/flow_video_for_web.py` / `FFmpeg` / `OpenCut` / `Motion Canvas` / `Mediabunny (WebCodecs)` 做零控件边缘羽化融景或滚轮控帧（完整选型见 [OPEN_SOURCE_VIDEO_AND_FLOW_PIPELINE.md](../minefield/OPEN_SOURCE_VIDEO_AND_FLOW_PIPELINE.md)）。

## 二、Web 专属六条红线（`W-G1..W-G6`）

1. **`W-G1` 视口防跳动**：全屏舞台强制 `min-height: 100dvh`，禁用裸 `100vh / h-screen`。
2. **`W-G2` 自然中文去假指标**：禁文青生造词、禁假 SaaS 指标（`99.98% UPTIME` / `SYSTEM // 2026` / `Scroll to explore`），禁右上角/页脚刷 `01 / 04` 机械页码角标。
3. **`W-G3` 暗底与数字纪律**：阅读暗底用 `#0D1117 / #111317 / #14161B`（仅器物微距特写或无缝短片舞台允许 `#090B10` / `#000000`）；数据强制 `tabular-nums`。
4. **`W-G4` 同构图渐进过场**：多步交互页保持同机位/同构图渐进演化与状态驻留，终幕配大白话因果溯源。
5. **`W-G5` 动效分工边界**：`160–240ms` 仅约束常规功能按钮/控件；全屏叙事转场采用 `450–850ms`（斜切 `clip-path`、多层视差、滚轮材质递进）；循环动画必挂 `IntersectionObserver` + `visibilitychange` 离屏暂停与 `prefers-reduced-motion` 等效降级。
6. **`W-G6` WebGL 质感与无黑帧管线**：禁止裸 `Box/Cone` 积木塑料感（`G-27`），单幕精雕 IBL+PBR+后处理；视频贴图采用 `HTMLCanvasElement + THREE.CanvasTexture + requestVideoFrameCallback`（未就绪前无缝保持 `.webp` 首帧，配合 `ffmpeg tmix` Ping-Pong 循环避免跳切闪黑帧）。

## 三、正向构造原语 1：串行 L5.5 耦合 + 去旁白雕塑化 UI（反四角 Demo 壳与二级态回潮铁律）

> **核心觉悟（从画面自身生长 UI，彻底告别四角贴纸与技法说明书）**：
> - **`W-NO-NARRATION-COPY`（仅 `web-stage` 硬红线，不影响 `app-ui` 功能标签）**：设计语言由动效、光场与点击反馈表达，**文字越少越好**。严禁在首屏或**二级交互态（抽屉 / 弹层 / 详情面板）**塞技法自白、动效旁白（如给滚动材质相变硬配文字标签）、渲染参数（`60FPS / IOR`）或“拖动旋转/滚轮可推动”类操作说明书；
> - **`W-NO-FOUR-CORNER-HUD`**：严禁“3D/主图放中间 + 四角散落裸文字按钮/视角列表/假遥测标尺”的 AI Demo 壳；亦严禁 `0px` 三区后台壳（`SLOP_ADMIN_CHROME_ON_STAGE`）与四边描边画中贴框（`SLOP_PICTURE_IN_BOX`）；
> - **`W-SINGLE-FLOW-SHORT-PAGE`**：`<= 4` 屏短叙事页锁死唯一主阅读动线，禁止首屏同时堆砌多个平级跳转入口与主 CTA 冲突（`SLOP_SHORT_PAGE_DUAL_NAV_CONFLICT` 硬拦截）；目录统一收进右上极简双单线图标抽屉（且抽屉内也必须延续全站材质与无旁白规范）；
> - **`L5.5` 空间与光学耦合桥梁 + `W-SEE-IMAGE-BEFORE-UI`（确定性看图路径 + 写前 3 观察 + 写后删字审计）**：
>   1. **确定性寻图**。写控件 CSS 之前，从当次确认的参考图定位控件如何嵌入画面。没有参考时明确标为原创。
>   2. **写 CSS 前强制输出 3 项观察**：① 控件几何造型（无框引线 / 斜切刀锋 / 几何切削 / 画中图形直接接管，封杀重复深黑单侧亮条方框 `SLOP_CLONED_DARK_ACCENT_BAR_BOXES`）、② 顶栏可见词数与图标上限、③ 严禁覆字的呼吸净空区；
>   3. **UI 与画面三机制共生**：通过 **① Z 轴夹心穿插 + 接触投影、② 共享光场/材质、③ 直接接管画中既有图形元素为控件** 从当前画面长出 UI，严禁把另一张母本的固定布局硬贴到新题材上；
>   4. **L6 完成后强制「访客删字审计」**：逐条列出全站（含二级抽屉/弹层）所有可见中文词组，逐词质问“真实访客删掉它能否照常看懂或操作？”——凡解释动效/材质/构图的旁白标签（`SLOP_STAGE_SIBLING_NARRATION_CAPTIONS`）与重复标题一律删净；
> - **自动附赠只读 `L8` 破格剧本提案（零破坏稳健稿）**：当 L7 稳健稿通过多视口与二级态实拍验收（达成 ~4.7 分无 AI 味基线）后，**主控必须自动派发 1 个只读创意 Subagent**（审视 L7 实拍截图，严禁修改稳健稿代码），随稳健稿同步附交 **2 套「世界观内生、零增字」的 5.0 分破格动效剧本**（如主角开场破界入场 + 交互触发背景形态蜕变）；待用户点选某套剧本后，再在独立副本分支落地并回归 60fps 与双门禁；
> - **Chromium `position: sticky` 工程避坑**：`overflow-x: clip` 只能写在 `html` 上，严禁写在 `body` 上（会破坏后代 `sticky` 横向长卷）；禁止全局 `html { scroll-behavior: smooth; }` 干扰滚轮同步；
> - **媒体覆字保护与高调透明板原则**：凡叠加于全出血 `<img>/<picture>/background-image: url(...)` 之上的可见文字，必须具备渐变遮罩（`.optical-scrim-bottom` / `.hero-veil`）、实底衬板、`backdrop-filter` 或 `text-shadow`；**高调浅底作品（如白石膏/宣纸/水银折纸）优先导出透明 Alpha 主体板叠在纯 CSS 纸色背景上**，既保留纯净留白又避免全出血白图覆字冲突；微缩经文/故障代码等视觉肌理一律烘焙进透明图层或 `<canvas aria-hidden="true">`（`0` 个 DOM 文本节点）；含抽屉页面运行双门禁时**强制传 `--inspect-selector`** 同步核验二级态材质连贯度（浅底舞台严禁弹出割裂纯黑平板抽屉 `SLOP_DETACHED_DARK_DRAWER_SLAB`）。

### 结构原语范式：Z 轴夹心大字 + 画中图形接管热区 + 无框几何切削控件（严禁黑底毛玻璃方盒）

```html
<main id="result-stage" data-primary-stage="true" class="stage-sandwich">
  <!-- z=1: 底材与连续光场 / Canvas 相变舞台 -->
  <canvas id="stage-canvas" aria-label="主视觉交互光场"></canvas>
  <!-- z=2: 夹在后景与前景主体之间的巨幅主标题（Z 轴穿插） -->
  <h1 class="sandwich-title"><span>远海</span><span>观测志</span></h1>
  <!-- z=3: 前景破框透明主体层（与大字形成真实前后遮挡 + 接触暗影） -->
  <img class="fg-cutout-plate" src="./assets/hero_fg_plate.png" alt="" />
  <!-- z=4: 极简右上双单线图标 + 无框引线锚点 + 雕塑切削主入口（零四边黑方盒） -->
  <nav class="minimal-icon-bar" aria-label="全局控制">
    <button type="button" class="icon-trigger" aria-label="声音开关"><svg viewBox="0 0 24 24"><path d="M4 9h4l5-4v14l-5-4H4z"/></svg></button>
    <button type="button" class="icon-trigger" aria-label="目录抽屉"><svg viewBox="0 0 24 24"><path d="M4 7h16M4 17h16"/></svg></button>
  </nav>
  <button type="button" class="sculpted-blade-cta">进入篇章</button>
</main>
```

```css
.stage-sandwich {
  position: relative;
  min-height: 100dvh;
  overflow: clip;
}
#stage-canvas, .fg-cutout-plate {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
.sandwich-title {
  position: absolute;
  inset-inline: 7vw;
  bottom: 18dvh;
  z-index: 2;
  margin: 0;
  display: flex;
  justify-content: space-between;
  font-size: clamp(56px, 7.2vw, 108px); /* >= 3.5x over 16px body */
  line-height: 1.02;
  pointer-events: none;
}
.fg-cutout-plate {
  z-index: 3;
  object-fit: contain;
  filter: drop-shadow(0 18px 28px rgba(10, 14, 22, 0.24)); /* 真实层间接触暗影 */
}
.minimal-icon-bar {
  position: fixed;
  top: 24px;
  right: 32px;
  z-index: 5;
  display: flex;
  gap: 12px;
}
.icon-trigger {
  width: 44px;
  height: 44px;
  padding: 10px;
  background: transparent;
  border: 0;
  color: currentColor;
  cursor: pointer;
}
.icon-trigger svg { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.5; }
/* 无框几何切削主动作件（随当前母本色盘赋色，零四边描边黑盒、零单侧竖条克隆） */
.sculpted-blade-cta {
  position: absolute;
  right: 6vw;
  bottom: 6dvh;
  z-index: 4;
  min-height: 48px;
  padding: 0 30px;
  border: 0;
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.08em;
  clip-path: polygon(12px 0, 100% 0, calc(100% - 12px) 100%, 0 100%);
  cursor: pointer;
  transition: transform 200ms cubic-bezier(0.2, 0.8, 0.2, 1), opacity 200ms ease;
}
.sculpted-blade-cta:hover { transform: translateY(-2px); opacity: 0.92; }
```

## 四、正向构造原语 2：纵滑转横向宽幅画卷（严守 `html` 级 `overflow-x: clip`）

```css
/* 铁律：overflow-x: clip 仅允许写在 html，严禁写在 body 以免破坏 sticky 横卷！ */
html { overflow-x: clip; }
.horiz-gallery-section { position: relative; height: 320dvh; }
.horiz-sticky-viewport {
  position: sticky;
  top: 0;
  height: 100dvh;
  display: flex;
  align-items: center;
  overflow: clip;
}
.horiz-track {
  display: flex;
  gap: clamp(48px, 7vw, 112px);
  padding-inline: 10vw;
  will-change: transform;
}
```

## 五、流派深潜与离线交付验收

- 本轨道允许在动工前围绕已锁定的唯一流派执行针对性经典符号/高张力动效检索（与 `Step B` 一致），并贯彻首屏至终幕一脉相承（`G-28`）。
- 交付前必须同时通过双门禁：`gate_dom_geometry_v2.py --mode web-stage --viewports 1440x900,1024x900,390x844`（含 `#stage-root / #result-stage` 实质内容核验与覆字保护）+ `gate_craft_v3.py --mode web-stage`（正工艺遥测 + 反 `0px` 后台壳 + 离线零 CDN）、字体回退实测及 5 项跨家族视觉盲审。
