# `curate` 单轨指南（`ego-browser` 人机共逛 → 筛选入库 → 即时首轮打样闭环）

> **定位**：把「用户刷到高审美参考 → 人工留页拍板 → 落盘入库与偏好标注 → 当场用 `/designer` 跑出首轮活体打样」压缩为一条零断层的单会话闭环。

## 一、端到端五步协议

### Step 1 · 选择参考

便携用法从 [示例取舍记录](../examples/picks.json) 开始。下列浏览器代码只用于已安装并获授权的 ego-browser，先执行 `ego-browser skill`。
- 禁止访问宿主浏览器档案。用已获授权的独立工作区，或手工记录取舍。
- 在同一个 `taskSpace("designer-curate-<topic>")` 中打开候选参考站（如已登录的精选设计站、小红书、B 站、Dribbble/Awwwards/Mobbin/GitHub 展示页），把初始候选标签页铺好。

```js
// 示例 round-01.mjs：打开候选标签并交接给用户自由浏览筛选
const task = await taskSpace("designer-curate-workbench");
const p1 = task.page("p1");
await p1.goto("https://example-ref-1.test");
const p2 = await task.newPage();
await p2.goto("https://example-ref-2.test");
console.log({ spaceId: task.spaceId, opened: (await task.tabs()).map((t) => t.url) });
await task.handOff();
```

### Step 2 · `task.handOff()` 人工实时筛选（关掉不要的，留下心动的）
- 告知用户：请直接在 `ego-browser` 窗口中自由浏览、关闭不满意的标签页、保留你认可的参考页（也可顺手打开新的参考页），并在回复中用一句大白话点出**保留哪个维度**（例如「只借布局」「只借字阶」「此场景不用」）。

### Step 3 · `takeOverTaskSpace` 回收留存标签与差异化维度指令
- 用户确认选好后，在新一轮 `.mjs` 中接管同一个 `spaceId`，读取 `await task.tabs()`，**按用户对每个参考页的真实取舍分别标注 `verdict`（`prefer` / `keep_part` / `reject`）、`persona`、`kept_aspects` 与 `rejected_aspects`**（严禁全员批量刷成相同维度！最多选 `<= 2` 张正向锚点驱动首轮槽位，`reject` 项仅入评审材料）：

```js
// 示例 round-02.mjs：接管空间并导出差异化取舍清单
import { writeFile } from "node:fs/promises";
const task = await takeOverTaskSpace(SPACE_ID);
const tabs = await task.tabs();
const picks = tabs
  .filter((t) => /^https?:\/\//i.test(t.url))
  .map((t, idx) => ({
    url: new URL(t.url).origin,
    title: t.title,
    verdict: idx === 0 ? "prefer" : "keep_part",
    persona: "web-stage",
    kept_aspects: idx === 0 ? ["layout", "motion"] : ["palette"],
    rejected_aspects: idx === 0 ? ["palette"] : [],
    comment: idx === 0 ? "借构图与动效节奏，不借原色盘" : "只借色彩极性"
  }));
await writeFile("curate_picks.json", JSON.stringify({ items: picks }, null, 2), {encoding:"utf8",flag:"wx"});
console.log({ harvested_tabs: picks.length });
```

### Step 4 · 保留与否决分轨

`python -B scripts/select_recipe.py --mode curate --task "参考取舍" --curated-picks examples/picks.json`

只用自己有权处理的文件。审阅 `review_material`，确认被否决的参考不在渲染槽位中。

### Step 5 · 双门禁实时验真与跨家族盲审
- 用已接受的维度在目标媒介做样张。网页样张可用 `gate_dom_geometry_v2.py` 和 `gate_craft_v3.py` 校核，再给独立读者做盲审。

## 二、安全与风控底线

- 遇到登录墙、验证码或反爬挑战时，严禁绕过或脚本破解，立即调用 `task.handOff()` 请用户在可视窗口内亲自完成。
- 严禁擅自虚构用户数字评分；用户未打数字分时，只记录 `verdict`、`kept_aspects[]`、`rejected_aspects[]` 与原话 `comment`，`user_aesthetic_score` 保持 `"UNKNOWN"`。
