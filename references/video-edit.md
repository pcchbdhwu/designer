# video-edit v3 · 独立时间轴成片（人定审美框 · 零盲渲）

先写观众看完能复述的一句话。谁在行动，期待什么，在哪一帧改变了结果？网页嵌入与羽化循环走[网页视频管线](../minefield/OPEN_SOURCE_VIDEO_AND_FLOW_PIPELINE.md)。

## 0 · 人机审美边界、素材天花板与停机熔断（防无头苍蝇盲渲）

- **素材天花板前置摊牌**：开工前直说物理上限——**静态照片＋代码动效**的天花板仅限平面动效预演或局部片头卡，绝不可能靠堆代码特效变成短视频爆款级实拍或后期炫技片；要做平台爆款级成片，动工前须先锁定其一：① 真动态实拍/授权视频＋NLE（剪映/Premiere/DaVinci/AE）可编辑工程交接；② 完整光影材质的真 3D 镜头；③ 仅用于单一破壁转场的受控 `i2v` 首尾帧镜头。
- **人定审美框 · AI 扛重工程**：由用户用 1–2 个真参考帧（明说「要什么＋删什么」）框定审美，并亲验**单一 Look-Dev 定调静帧**；**单帧未过用户肉眼验收，严禁写一帧时间轴代码或渲染整片**。AI 专职音频瞬态毫秒标尺、源图 1:1 目检、精准物理抠像、3D 独立通道与 NLE 工程包，接到具体视觉改法后极速交付并做 200% 边缘复核。
- **模糊批评停机闸与二次熔断**：遇模糊审美否定（「不够帅/廉价/土嗨/再炫一点」），**立即停机禁猜新特效重渲整片**，改用 `ask_question` 呈交 2–3 张机制不同的真参考或单帧 Look-Dev 对比图请用户指认具体取舍；同段连续 **2 轮** 未获认可即**强制熔断**，退回单帧校准或切换真动态素材/NLE 工程交接。
- **程序特效黑名单与源图 1:1 验真**：严禁 Python/OpenCV/Pillow 手画廉价特效冒充炫技（双色纯平放射条/漫画集中线、悬浮半透明雷达圆环/靶心、彩虹分段转盘、系统蓝屏梗、无遮挡糊在实拍正中的 3D 挂件、每拍全屏跳字卡）；所有非实拍元素必过**真物理遮挡或透视融入＋真光学大气质感＋删掉即有叙事损失**三门禁。所有外部静图/视频入片前须逐张 1:1 目检核验主体归属、无错地名与水印、字体无缺字框，严禁仅凭文件名入片。

## Ⅰ 连续逐帧拆解与运动 DNA 卡

1. 写清观众、主体和不可改的事实。用 `python -B scripts/select_recipe.py --mode video-edit --task "剪辑意图" --out brief.json` 找机制。遇 `video_sample_gap`，补授权视频或拆自有原片。
2. 原速看完全片，检测全片切点，逐帧复查叠化、遮挡与变速过渡。禁止仅凭 0.25s–1s 稀疏抽帧拼图下结论。每个核心切点前后**各抽连续 ≥12 帧**，转场保留整段及两端各 ≥12 帧。片头尾不足时标明缺证，禁复制补帧。
3. 按源帧率逐帧标出视线落点、位移方向、景别、遮挡边界与声音进出。对比删去该切点的版本，写出损失。只借动作关系，剥离原身份、场景和标识。
4. 每支参考片交匿名**运动 DNA 卡**。记帧率、全片切点帧号、均动量（低通后相邻帧平均绝对亮度差的均值）、速度落差比 P95/P10、静帧占比、均镜长（总时长除以镜头数）、有无音轨、音频瞬态跃升帧。对照波形听辨，缺音轨写无，未测写未知。另列核心窗口的蓄力、峰值、回落帧。

电影封面先看满幅镜头。删掉上下固定页眉页脚标尺，让主体出画、与标题穿插。画内横梁、叙事遮幅、字幕和片尾另判，仅凭像素疑似时转人工复看。

**停步点 ①** 只有形容词或关键帧时只评构图，拿到连续画面和原声证据再定节奏。

## Ⅱ 时间与重音先于素材

- 先锁节拍速度谱。画出拍网、慢入、加速、骤停和余韵，在全片选 2–3 处重音爆破点。从每个峰值帧倒推起势、遮挡与切点，再定镜长和素材需求。
- 卡点须从源音频实测瞬态样本，禁按秒猜切或累加取整拍长。核首尾 PTS、起样与解码跳样，偏移只补一次。采样率 S、帧率 p/q 时逐点取 floor((s−s0)p/(Sq)+0.5)，量化误差 ≤ 半帧，拒绝碰撞、越界。重采样按绝对时间映射，终片解码再配对。
- **Style Lock** 在补素材前冻结统一画风参考、角色三视图（正、侧、背）、比例、光向与材质。逐镜对照，禁止生成时漂移身份或捏造事实。
- 固定画幅、帧率和总帧数。Cut List 统一用从零起算的整数帧 `[start,end)`。逐槽标叙事作用、源区间、进出锚点、安全区与替换条件。**零占位卡**，缺素材只能补拍、AI 生成或删镜。缺口仅记在表里，严禁把空白占位卡渲染进先导片或成片。
- 归档原件、SHA-256 与授权。标人脸、标牌、手写等保护区，留掩膜与原层回贴。生成只用登记过的干净输入，例外逐项核准。
- 保留带标原件、来源与哈希。去水印衍生仅隔离内审，禁生成、发布或冒充高清。授权台账逐项记权利人、联系入口、衍生哈希、入出点、裁框、用途、媒介、期限、改编与署名凭据。索取获准母版，缺权换源、补拍或删镜。
- **双域色彩与物理不变量** 真实域锁肤色、标识色与白平衡，表现域可换材质和局部色度。逐帧查主光、接触阴影、透视、惯性和颗粒，灰阶查明暗，示波器对原色。

**停步点 ②** 时间谱、Style Lock、权利或保护区未定，停在镜头表。

## Ⅲ 核心破壁先导片 · Pilot A/B

只做最难的 **6–10 秒**。A 用原片硬切，B 只换一个[剪辑机制](./video-atoms.md)，同源、同时长、同声轨。打乱次序，隐藏意图。先静音复述动作，再带声找峰值。

| 镜头要解决的问题 | 执行引擎与交接物 |
| --- | --- |
| 3D 空间穿越、白模定运镜 | Blender 锁镜头轨迹、焦距与遮挡，交深度和掩膜 |
| 有机形变、首尾帧破壁 | i2v 首尾帧视频生成，锁两端姿态、轮廓与穿出方向 |
| 非线性曲线变速、WebGL 着色器转场、夹层大字合成 | HyperFrames 或 Remotion 逐帧驱动源时间、遮罩与层序 |
| 编解码、AAC priming 偏移实测补偿与门禁探针 | FFmpeg 解码最终文件，对照母带与成片同一瞬态，记录偏移，补偿后复测 |
| 辅助静图处理 | Pillow 等静态图像库仅做静图清理与裁切，退出时间轴，禁止逐帧拼图代替运动 |

写实片 Blender 5.0 白名单限低机位地标仰拍与 Z/Alpha 遮字、正交爆炸图复位、逐帧烘焙相机矩阵 CSV。交坐标系、时基、焦距、视图与投影矩阵、锚点回投，禁二次缓动。拒绝塑料手模、假人和平框装饰。

光学融字先在线性光合成场景与全部标题，再做高光扩散（halation）、编码，最后全幅一次施加物理胶片颗粒或注明模拟。禁在颗粒上浮贴干净数字字层。独立无障碍字幕另轨。

**正反双向零上下文盲审** 先导片和全片各交一份覆盖全程的 **8fps 连续联系表**与同版视频。只给匿名帧号。正向按时序看，指出节奏、蓄力、爆破与回落。反向倒看并静音，圈出像 PPT 的停页、匀速推图、字幕独闪和噪点假动，回原帧率核对起止帧。
**五问** 主体是谁？预期怎样建立？转折落在哪一帧？删掉效果损失什么？是否误导事实？

**停步点 ③** 静音误读就重排动作和切点。B 没有可复述收益就留 A。先导片双向盲审和门禁通过后才能扩产全片。

## Ⅳ 融合与硬门禁

音乐、环境、拟音、转场分轨混音。声明有意黑场和静默，复查保护区回贴。使用 GPU 或桌面前遵守所在设备的授权与人机交接要求，不抢占正在使用的桌面。

```text
python -B scripts/video_gate.py timeline --spec edit.json --out timeline.json
python -B scripts/video_gate.py geometry --spec edit.json --out geometry.json
python -B scripts/video_gate.py provenance --spec edit.json --out provenance.json
python -B scripts/video_gate.py delivery --spec edit.json --media final.mp4 --out delivery.json
python -B scripts/video_gate.py motion --spec edit.json --media final.mp4 --out motion.json
```

- **timeline** 正数 `fps` 可写分数，`total_frames` 为正整数。`cuts` 顺序无缝铺满，各含 `start, end, source_start, source_end, source_frames`。若有 `beat_grid`，递增帧号须覆盖切点与首尾。
- **geometry** 声明 `width, height`。`match_cuts` 各含 `before, after` 两个像素点，偏差 ≤ 短边 × `max_anchor_ratio`（默认 2%）。`crops` 各含 `crop, safe_zone` 两个左上右下矩形，画内裁切须包含安全区。两表都声明，至少一项可测。
- **provenance** `sources` 各含唯一 `id`、相对清单的 `path`、`sha256`、`authorized: true` 与 `protected_regions` 标签数组。`generation_inputs` 逐项写 `source_id, mode`，无生成写 `[]`。受保护输入须有 `exemption`，含 `approved: true` 和非空 `ref`。人工核批准凭据与像素保真。
- **delivery** 核帧率、总帧数、`video_codec, audio_codec`（默认 h264、aac）。综合响度 −14 ± 0.5 LUFS，True Peak 目标 −1.5 dBTP，硬上限 −1.0。黑帧（≥98% 像素亮度低于 32）和静音（−50 dB，≥0.1 秒）须在 `allowed_black_ranges, allowed_silence_ranges` 内。

按最终 EDL 反查实际采用项，音乐、字体、人物和标识分别核权。按作者去重并保留指定署名，生成片尾鸣谢，回看尾帧与可读时长。鸣谢不能代替许可。

另跑 [只读证据核对](../scripts/video_evidence_gate.py) `python -B scripts/video_evidence_gate.py --spec evidence.json`。v1 字段见脚本与测试夹具，文件相对清单定位。0 仅离线一致，1 违规，2 缺证或格式错误。预览与 REVIEW 均不得据此放行。

### motion · Anti-Slideshow

- `edit.json` 顶层 `profile` 默认 `kinetic_short`。硬限 `placeholder_frames == 0`、`static_frame_ratio <= 0.40`、`max_continuous_low_motion_s <= 0.75`、`ramp_ratio >= 8.0`、`full_frame_slams <= 3`。舒缓纪实用 `contemplative`，可在 `motion_thresholds` 按同名字段调整静帧占比、连续低动秒数、速度比，零占位和反作弊始终有效。
- 全帧解码，128×72 面积下采样加盒式平滑。相邻帧平均绝对亮度差 < 1 计低动，首帧无前帧不计。速度比用 P95/P10，分母下限 0.01。品牌或字标呼吸仅按 `allowed_hold_ranges` 从低动区间扣除，静帧占比照计。纯微缩放、仅字幕闪烁或纯噪点直接拒绝。
- 在清单登记 `placeholder_frames` 和 `full_frame_slams`，与解码检测取严。纯色空卡和短时全屏回弹仅能用像素筛查，复杂占位和冲击须逐镜核实。重音按顺序成对填 `accent_frames` 和成片实测 `audio_transient_frames`。音频晚到记正，先减 `audio_priming_offset_frames`（默认 0），逐对取绝对差，`accent_max_error_frames <= 3`。
- 可设 `FFMPEG_EXE`，无 ffprobe 自动用 FFmpeg。离线把 `--media final.mp4` 换为 `--probe-json probe.json`，共填 `fps, decoded_frames`。delivery 另填两项编解码器、`integrated_lufs, true_peak_dbtp, black_ranges, silence_ranges`。motion 填上述五项读数及 `global_micro_zoom_only, text_overlay_only_flicker, noise_only` 布尔标记。需豁免时提供原始 `low_motion_ranges` 帧区间，不能只交秒数。

**停步点 ④** 退出码 0 仅代表该项通过。离线探针只验规则。成片须真实解码、双向盲审，任一失败、事实误导或保护区漂移均不交付。

## L0 → L3 毕业条件

L0 原件与失败实验留在项目内。L1 单段 A/B 有效再复盘。L2 成片验收且在无关素材上复验后提炼通用候选。L3 输出确定、正反测试齐全且其他轨道无回归才进入硬门禁。
