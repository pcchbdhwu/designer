# `wechat` 单轨指南（677px 微信公众号长图文与移动端富文本）

> **核心原则**：微信公众号编辑器会剥离 `<style>` 标签、外部 CSS、大多数自定义脚本与高阶滤镜，且对图片施加二次有损压缩与深色模式自动反色。本轨道一切设计以**真实手机微信阅读器 100% 传播保真**为唯一验收准绳。

## 零、上半场 · 677px 公众号长文专属 4 步拆解协议（`D-M1 → D-M4`）

1. **`D-M1` 手机首屏停驻钩子与字阶极差**：拆解 677px 窄列在 390px 手机屏上的第一眼刊头结构（标题 ÷ 正文 `>= 1.8×`）与 3–4 行短段落呼吸节奏。
2. **`D-M2` 纵向单指滑屏视觉节拍**：拆解图文穿插间隔、报刊上下细线数据锚点，以及如何用 `0px` 无缝切片长图承载纵向演进或局部横滑槽位。
3. **`D-M3` 无脚本交互平替与反左竖线墙**：识别哪些折叠/展开/对比可用纯内联 `<svg><animate begin="click">` 零 JS 实现，并排查并封杀 `>= 3` 个重复左竖线灰盒。
4. **`D-M4` 真借鉴分拣与微信二次压缩/深色反色审计**：保留参考长文的刊头张力、色调与切片演进手法，剥离与当前主题无关的装饰框线；预先检查配图最小有效字号（`2×/3×` 导出等效 `>= 13px`）与深色模式透明底黑线隐身隐患。
- **纵横双轴步进**：设计时按**「先锁 677px 刊头与短段落阅读基底 → 再单独对核心信息图/`<svg><animate>` 互动槽做单环节双方案择优 → 最后统一做 Inline CSS 与深色反色验收」**推进，避免图文与交互一锅糊。

## 一、下半场 · 硬性工程与视觉契约

1. **100% Inline CSS 保真**：所有版面、字号、行高、颜色、内边距、边框必须直接写入元素的 `style="..."` 属性，严禁依赖 `<style>`、`@media`、CSS 变量 `var(--*)` 或外部样式表。
2. **677px 安全列宽与阅读节奏**：
   - 根容器锁 `max-width: 677px; margin: 0 auto; box-sizing: border-box; padding: 16px 14px;`；
   - 正文字号 `15px–16px`，`line-height: 1.75`，`letter-spacing: 0.04em`，段落间距 `16px–24px`；
   - 图注/脚注 `>= 13px`，颜色对比度 `>= 4.5:1`，严禁浅灰小字（如 `#bbbbbb`）。
3. **防微信二次压缩清晰度保障**：
   - 配图与信息图按 `2×`（`1354px` 宽）或 `3×` 导出，关键标注字号在成图内等效移动端 `>= 13px`；
   - 严禁在细小配图内塞密密麻麻 `0.5px` 细线或微小脚标，避免微信转码后糊成色块。
4. **深色模式（Dark Mode）防隐身检查**：
   - 避免透明底 PNG 上放纯黑线条/深黑文字（微信深色模式下会彻底隐身）；信息图、公式与架构图必须带实色温和底板或安全描边；
   - 正文文字避用极端纯黑 `#000000` 与纯白 `#FFFFFF`，改用 `#1F2329` / `#F4F2ED` 降低深色反色刺眼感。
5. **无脚本动态叙事平替（`C10` `samsam sam / iSVGDesign` 工艺 × `FE-PAT-03`）**：
   - 网页滚轮材质递进 → 平替为 **`0px` 零缝隙纵向切片长图连续演进**（`display: block; width: 100%; margin: 0; border: 0; vertical-align: top;`）；
   - 横向画卷推拉 / 交互揭层 → 平替为微信兼容的**局部横向滚动插槽**（`overflow-x: auto; white-space: nowrap;`）或**内联 `<svg><animate begin="click">` 零脚本点击展开**。
6. **去 AI 味排版与文案**：**严禁重复使用 `>= 3` 个 `border-left >= 2px` 引文灰盒**（AI 公众号头号套路，`gate_craft_v3.py` 以 `SLOP_WECHAT_LEFT_BAR_WALL` 硬拦截）；改用顶部/底部 `1px–2px` 报刊标尺线与数字大字阶；严守 `G-06`、`G-07`、零 `01/03` 角标与自然中文。

## 二、正向内联模板原语（可直接粘贴至微信编辑器，零左竖线盒墙）

```html
<section data-wechat-root="true" style="max-width:677px;margin:0 auto;padding:22px 16px;background-color:#F4F2ED;color:#1F2329;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;font-size:16px;line-height:1.78;letter-spacing:0.03em;box-sizing:border-box;">
  <!-- 报刊级简洁刊头（零假英文眉标、零机械页码、标题/正文 >= 1.8x） -->
  <header style="border-top:2px solid #17191C;border-bottom:1px solid rgba(23,25,28,0.18);padding:16px 0 14px;margin-bottom:22px;">
    <h1 style="margin:0;font-size:30px;line-height:1.22;font-weight:700;color:#17191C;">标题直指事实与核心反差</h1>
    <p style="margin:8px 0 0;font-size:14px;line-height:1.5;color:#555B64;">一行平实副注，交代时间或背景</p>
  </header>

  <!-- 精炼正文段落 -->
  <p style="margin:0 0 18px;font-size:16px;line-height:1.78;color:#1F2329;">
    正文坚持平实锋利的自然中文，每段控制在三至四行，以呼吸感与事实密度取胜，不用空洞修辞凑字数。
  </p>

  <!-- 报刊上下细线数据锚点（取代重复 border-left 灰盒） -->
  <section style="border-top:1px solid #17191C;border-bottom:1px solid rgba(23,25,28,0.22);padding:14px 0;margin:22px 0;">
    <p style="margin:0;font-size:34px;line-height:1.1;font-weight:700;color:#16446E;font-family:Consolas,Menlo,monospace;">71.7%</p>
    <p style="margin:6px 0 0;font-size:14px;line-height:1.55;color:#4B5058;">桌面检视态下主工作舞台实测占比，保持信息聚焦而不被侧栏挤压。</p>
  </section>

  <!-- 0px 无缝纵向切片 + 内联 SVG 点击揭层（零 JS 兼容微信客户端） -->
  <section style="margin:22px 0;font-size:0;line-height:0;">
    <svg viewBox="0 0 645 160" width="100%" style="display:block;background-color:#EAE6DD;" role="img" aria-label="轻触展开图解">
      <rect x="24" y="44" width="140" height="72" fill="#16446E" fill-opacity="0.18" stroke="#16446E" stroke-width="1.2">
        <animate attributeName="width" from="140" to="596" dur="0.6s" begin="click" fill="freeze" />
      </rect>
      <text x="40" y="90" fill="#17191C" font-size="24" font-family="PingFang SC,Microsoft YaHei,sans-serif">轻触色块展开完整剖面</text>
    </svg>
  </section>
  <p class="meta-compact" style="margin:8px 0 20px;font-size:13px;line-height:1.55;color:#5F656F;">图注：说明图像观察重点，字号不低于 13px。</p>
</section>
```

## 三、出厂自检

- 在 `390×844` 移动端视口与 `1440×900` 桌面预览下同时跑 `gate_dom_geometry_v2.py --mode wechat` 与 `gate_craft_v3.py --mode wechat`（实测 `<= 677px`、零 `<style>`、极差 `>= 1.8×`、零重复左竖线盒、零外链 CDN）；
- 切换深色模式反色检查全部配图底板与文字对比度 `>= 4.5:1`。
