# 3D 建模精修 × `Google Flow` × 开源视频工具选型矩阵与前端无 AI 味融合管线

> **核心定位**：当纯 CSS/SVG 无法承载具象三维器物、复杂流体光影或电影级镜头推拉时，`/designer` 按风格中立原则调用 **AI 3D 精修链** 与 **`Google Flow` + 开源视频加工链**，确保产出的三维与视频资产达到 60fps 真实光学质感，并彻底杜绝裸 `<video controls>` 播放器方框与塑料泥模。

---

## 零、上半场 · `video-edit` 时间轴媒介专属 4 步拆解协议（`D-V1 → D-V4`）

拆解一条参考短片或动态海报视频，绝不按静态单帧思路硬抠，必须按时间轴与镜头运动拆清 4 个维度：
1. **`D-V1` 声画节拍与情绪曲线**：标记 BPM/重音切点、起承转合每段镜头时长（快切节奏 vs 慢推呼吸）与高潮揭示帧位置。
2. **`D-V2` 景别接续与运动动势**：拆解相邻镜头的推拉摇移方向、前景遮挡转场（Match Cut / 遮罩硬切）与视线重心连贯性。
3. **`D-V3` 首尾帧构图锚点与光学材质词**：为每段镜头锁定干净无字幕的首/尾关键帧构图，并用 [visual-terms-101.md](../references/visual-terms-101.md) 翻译光影、焦段、景深、体积雾与色调映射参数供 `google-flow` 控场。
4. **`D-V4` 真借鉴分拣与宿主封装形态**：保留参考短片的镜头节奏、光影色调与遮罩转场手法，剥离原片特定主体符号并按新主体重设首尾帧；明确最终交付宿主（独立成片 / 网页 `<3MB` 边缘羽化无缝循环 / `-g 1` `WebCodecs` 滚轮控帧流 / PPT 零 `onClick` 自动播内嵌短片），严禁暴露 `<video controls>`。
- **纵横双轴步进**：多镜头短片必须**先单点打透第 1 段标杆镜头与首处转场**（可在单镜头首尾帧构图或转场曲线单环节横向试 `2` 个方向择优），锁定色调与运动质感后再串行扩展其余镜头，严禁未验标杆直接批量生片。

---

### 宿主分流与能力探针

- 独立成片按时间轴逐帧验收。网页另验羽化、控帧、减动效与目标设备性能。网页预算不套给母版。
- 显式绑定同目录现代 FFmpeg 与 ffprobe，分别核版本并试编解码、回读帧数、PTS 与透明边。PATH 旧版或便携版启动失败即停用该组合。Playwright 定帧锁浏览器、字体、视口、随机种子与帧时钟，等字体和资源就绪，按帧号寻址截图，续跑核哈希。
- Krea 2 使用 ConditioningZeroOut 时只传正向提示，负面词仅供目检，不传负向参数或额外 CFG。记录模型、种子、尺寸、步数与输出哈希。空条目、仅就绪和超时均不算出图。
- 先核解释器、隔离配置与会话归属。超时先查热会话 GPU、服务就绪、作业和文件，优先续用。仅确认未提交时限次退避重试，状态未知禁止重复计费。只停止本次自建会话并复查 inactive。

## 一、下半场 · AI 3D 资产工程管线（零塑料泥模 × 60fps 实体 PBR）

### 1. 路由边界：何时手写 GLSL vs 何时走 AI 3D / CAD 管线
- **参数化几何 / 光学折射 / 粒子波场**：直接用 `Three.js` + 自定义 `GLSL ShaderMaterial`（双遍 FBO 折射、斯涅尔色散、程序化拓扑）实时绘制，零外部网格开销。
- **具象器物 / 建筑雕塑 / 机械硬件 / 有机体**：严禁使用裸 `BoxGeometry` / `ConeGeometry` 拼积木（触发 `G-27` 与 `SLOP_V4_GEN2_UNTEXTURED_3D_PRIMITIVE`），也严禁将 AI 3D 生成的原始高面数脏网格直接塞进浏览器。

### 2. 四阶段标准工程管线
```text
[阶段 1: 底模生成]   Hunyuan3D-2 / TRELLIS / Rodin / Tripo / SolidWorks STEP
        │
        ▼
[阶段 2: Blender 精修] 先验证本机可用的渲染后端，再以可信工程生成透明层和深度图。
        │  • Blender 5.0 无头分别试渲 Cycles / EEVEE，回读实际设备、相机矩阵与锚点。黑白底验 Alpha，连续深度另交同机位 Z、裁面与数值采样。
        │  • GLB 导出后重新导入，核原点、比例、法线、材质与相机，再上目标设备测帧率。
        │  • QuadRemesh / Decimate 将面数收敛至网页预算 3k–15k 三角面
        │  • 清理非流形边、重算法线、归零世界原点与真实物理尺度
        │  • 剥离死烘在漫反射贴图中的假高光，重建 PBR 通道（Normal / Roughness / Metallic / AO）
        │  • 导出标准 .glb (glTF 2.0 Binary)
        ▼
[阶段 3: 资产压缩]   @gltf-transform/cli
        │  • gltf-transform optimize in.glb out.glb --compress meshopt --texture-compress webp
        │  • （或 Draco 几何压缩 + KTX2/BasisU GPU 纹理压缩，体积压至 0.5–3 MB）
        ▼
[阶段 4: 实时渲染]   Three.js + IBL 环境光 + 色调映射
           • PMREMGenerator + RoomEnvironment / 定制暗房 HDR 环境贴图
           • MeshPhysicalMaterial / MeshStandardMaterial + ACESFilmicToneMapping
           • IntersectionObserver 离屏降频 + prefers-reduced-motion 静态摄影机位兜底
```

---

## 二、媒体输入

按授权选择拍摄、建模、合成或生成。保留无字原稿、记录许可和工具版本，先核对成本再使用云端服务。
## 三、前端三大无 AI 味视频接入范式（硬拦截 `<video controls>`）

> **硬门禁 `SLOP_NAKED_VIDEO_CONTROLS`**：`gate_craft_v3.py` 在 `web-stage`、`deck`、`wechat` 模式下对一切可见 `<video controls>` 直接判定**阻断失败**。浏览器原生灰色控制条与生硬矩形播放盒是典型 AI 模板味，严禁直接暴露。

### 范式 1：全出血边缘羽化环境融景层（Ambient Feathered Backdrop）
- **适用**：品牌首屏、暗房器物光影舞台、大报/纪录片情绪开场。
- **标配资产**：`poster.webp` + `edge_feather_snippet.css` + `ambient_loop.mp4`（`< 3MB`、`-an` 静音、Ping-Pong 或 `xfade` 无缝循环）。
- **工程铁律**：
  1. `<video autoplay muted loop playsinline preload="metadata" poster="./poster.webp" class="flow-ambient-video">`（**零 `controls`**、`pointer-events: none`）；
  2. 叠加 `.flow-edge-feather-linear` 或 `.flow-edge-feather-radial`，使视频四边 RGB 均值无接缝融进画布底色；
  3. 挂载 `IntersectionObserver` + `visibilitychange` 离屏自动 `pause()`；在 `@media (prefers-reduced-motion: reduce)` 下隐藏视频直接展示 `poster.webp`。

### 范式 2：滚轮 / 指针精准控帧层（Scroll-Scrubbed Cinema via `WebCodecs` / `Mediabunny`）
- **适用**：镜头推进拆解、工艺步骤演进、空间穿行叙事。
- **标配资产**：`scrub_keyframes.mp4`（`-g 1 -keyint_min 1 -bf 0` 全 I 帧编码，每帧独立可随机访问）+ `poster.webp`。
- **工程铁律**：通过 `Mediabunny` + `WebCodecs` 将 `scrollY` / 指针进度做阻尼插值（`lerp`）直接绘制到 `<canvas>`，实现 60fps 零解码延迟前后推镜；不支持 `WebCodecs` 时平滑回退到 `poster.webp` 静态关键帧。

### 范式 3：`Three.js VideoTexture` / `CanvasTexture` 实时着色器折射源
- **适用**：光学棱镜、液态玻璃、折射晶体、动态环境反射舞台。
- **标配资产**：`ambient_loop.mp4` + `poster.webp`。
- **工程铁律**：未首帧解码前先将 `poster.webp` 绑定至纹理槽消除黑帧；就绪后经 `requestVideoFrameCallback` 更新 `THREE.CanvasTexture` / `THREE.VideoTexture` 传入自定义 GLSL（折射/色散/菲涅尔反射），让视频成为物理光影场的真实光源而非贴屏方框。

---

## 四、一键预处理命令（`scripts/flow_video_for_web.py`）

```powershell
python -B "scripts/flow_video_for_web.py" `
  --input "<raw_flow_clip.mp4>" `
  --out-dir "<web_video_bundle_dir>" `
  --loop-mode pingpong `
  --max-mb 3.0
```

产出清单（全部记录 SHA-256 与边缘 RGB 采样值于 `video_web_manifest.json`）：
1. `poster.webp`（高质量非黑首帧兜底图）
2. `edge_feather_snippet.css`（四边 RGB 均值零接缝羽化遮罩 + 减动效回退 CSS）
3. `ambient_loop.mp4`（静音无缝循环，自适应 CRF 严控 `< 3MB`）
4. `scrub_keyframes.mp4`（`-g 1` 全关键帧，零延迟 `WebCodecs` / `Mediabunny` 控帧流）
5. `video_web_manifest.json`（元数据、预算核验与 `SLOP_NAKED_VIDEO_CONTROLS` 契约清单）
