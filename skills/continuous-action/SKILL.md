---
name: continuous-action
description: "使用随附的 Blender 动作库 A.blend 生成连续角色动作图、关键帧图或精灵图序列，或修复动作连贯性。先查 A.catalog.json 中实际可用的动作，再按需渲染关键帧，并把每一帧作为对应图像生成的参考。内置动作缺失或姿态不符时可直接查 Mixamo，支持女性角色步态、站姿和坐姿等参考选型。可按控制器映射生成步态或迁移源动作。支持 Ajian Motion（阿笺）人形动作事件、关键姿势重建、JSON/BVH、腕指、握点与视线目标。"
---

<a id="continuous-action"></a>

# 连续角色动作

接收 DollKit、GNM 或混合角色时，先按[宿主映射](references/retargeting.md#character-host)确认骨、根位移、衣层和表情。接收已绑定资产不触发重建或图生模型。

需要[程序步态或跨比例重定向](references/retargeting.md)时先确认角色可控、源动作获准使用。生成的骨架动作必须回读检查，不能凭规划轨迹签收。

<a id="motion-source"></a>

## 动作参考选择

用户指定的动作和参考优先。只需摆姿时直接对照关键姿态。需要连续动作时核对支撑转换、速度和收势。

- 优先复用已有项目动作和本地库。满足需求时无需重复下载。只有当前任务确需缺失的源文件时，按[下载与交接](references/blender-action-library.md#download-handoff)提供具体链接和参数，由用户登录下载，Agent 接收后导入 Blender 并验证。
- 内置片段匹配时使用下方本地流程。片段缺失、动作气质或服装限制不符，或用户点名时，直接到 [Mixamo 动作目录](https://www.mixamo.com/#/?page=1&type=Motion%2CMotionPack)查找[补充参考](references/blender-action-library.md#mixamo)。仅查姿态无需重建本地库。
- 仅有网页预览时可依据可见姿势在项目角色上摆姿或打关键帧，说明是自行制作。需要精确复现时用获准使用的源动作，在项目副本中适配并检查。外部动作使用自身的阶段和帧号，沿用下文的视觉验收要求。
- 缺少必要源文件或无法核实关键姿势时说明缺口，继续可独立完成的部分。需要用户补源或同意近似时再询问，不静默替换。

## 可编辑三维动作

按[Ajian Motion](references/ajian-motion.md)（实验）生成或诊断人形表演。已有获准的合适动作优先。站定招呼、移重心、挥手、关键姿势补间走事件或重建，需要直线走跑时与原规划器对照，跳跃沿用原库。先记录角色侧别、支撑、接触、时间和根位移归属。生成独立 JSON 无需 Blender。已有移动轨迹直接读取，禁止送入站定模型。

三维任务从动作源进入宿主适配、腕指/目标求解、烘焙回读和镜头检查。仅交动作不启动图片生成。明确报告新编、重建、控制器或模板。检查全部告警，角色换装后重测，不用骨架预览代替最终画面。需要动作图才转下方流程，不自动改写 A.catalog.json。

## 内置动作库

`assets/A.blend` 是随附渲染器的动作来源。选择、生成或修复动作序列时核对当前[动作目录](assets/A.catalog.json)，取得可用动作 ID、帧范围、循环提示、已审查的动作阶段及来源元数据。不要在本文缓存或枚举动作 ID。仅重建 A 时才需要源 FBX 文件；日常生成直接使用随附的 blend 文件。

<a id="workflow"></a>

## 工作流程

以下选帧与渲染命令适用于内置库。

1. 按目标动作、帧数、视角、角色、输出格式和循环要求选择 `clips` 中的片段。未命中时转到[动作参考选择](#motion-source)。
2. 根据该动作在 A.catalog.json 中已审的 `phase_markers` 采样，例如着地接触、支撑、摆动、起跳、腾空最高点、落地缓冲和恢复。渲染器按命名阶段选帧，**不能用等时间间隔替代**。检查实际运动，若标记错过动作事件，修正相应帧。一次性微调用 `--phase-frame PHASE=FRAME`；长期修正则更新并验证源码仓库中的目录，明确更新或安装新版技能。不要直接编辑受管理的已安装目录。如果阶段标记缺失、过期或不够覆盖所需帧数，先审查源动作、补充标记，再按需更新安装副本。**实际用户任务已指定动作及视角时才渲染。** 不要预渲染全部动作或角度存进技能目录。按 `loop_hint` 去除重复端点，并查看实际动作，再判断是否能循环或能否完整地从静止运动到静止。
   选帧后可按[姿势可读性与收势](../animation-principles/references/motion-review.md#poses)对照源动作，回放时按[节奏与帧间距](../animation-principles/references/motion-review.md#timing)复查每帧时长。
3. 在使用方项目的 `.tmp/continuous-action/` 下新建临时任务目录（或用 `--output` 指定空目录），为每个选定时刻渲染一张 PNG。保留记录图像 ID 与 Blender 帧号对应关系的 `manifest.json`。用目录中的基础角色网格渲染动作。命令与动作槽细节见[动作库说明](references/blender-action-library.md)。
   对于 `left` 或 `right` 侧视图，必须能从 PNG 分辨近侧与远侧肢体。近侧维持原亮度；远侧的手臂、手、腿和脚压暗约 10%–20%（默认 15%），并增加仅用于参考图的冷色提示。在清单记录解剖学上的哪一侧靠近或远离镜头。
4. **先验证参考帧，再生图。** 查看整组缩略图和每张原尺寸 PNG。逐帧从肩到手、从髋到脚追踪近侧和远侧的四肢，检查弯曲、摆动方向及脚部接触。在审查记录中写下 `pass` 或仍有歧义的帧 ID。可见肢体的归属或姿势不清时，提高对比度后重新渲染受影响的序列，最多使用 `--far-limb-dim 0.20 --far-limb-cool-strength 1.5`，再做目视检查。肢体完全被遮挡时，若不改变动作含义，可从 A 中取邻近帧；否则标记为遮挡。禁止将歧义帧当作四肢姿势已确认的参考传给生成器。
5. **将每张已验证的 PNG 作为实际参考图传入**图像生成或编辑工具。逐帧要求保留身体动作、肢体归属、面向、剪影、构图及接触或腾空状态。每帧使用同一角色与风格描述、画布设置和相机要求。用对应的 Blender PNG 控制动作，用同一角色参考控制外观。远侧变暗和冷色仅用于诊断，**每张最终帧都应恢复角色原色**。在同一临时目录保存生成图，沿用帧 ID，记录源图与输出图的映射。不得仅以文字描述代替输入实际参考图。
   使用 `sprite-gen` 且要求精确对齐 Blender 姿势时，逐帧调用生成器，传入相同的角色底图及该帧对应的 Blender PNG。组件行模式能一次生成整段动作条，适合表达连贯循环，但不能保证逐帧姿势精确。用 sprite-gen 支持的工具导入并组装已核验的独立帧。生成器看过整组缩略图本身不能证明逐帧准确。
6. 角色转身时若出现掌宽、袖口或道具尺寸跳变，按[跨帧体积与材质形变](../animation-principles/references/motion-review.md#volume)与对应源帧核对。将每张新图与对应的 Blender 关键帧、前后相邻的生成图对比。按[动作图验收](standards/validation.md)和[帧间连贯性](standards/continuity.md)检查肢体前后关系、承重与接触或腾空状态、面向、角色特征、尺度和循环接缝。仅使用原 Blender 关键帧重新生成受影响的图。若源片段本身缺少所需运动，回到步骤 1，询问用户如何处理。
7. 交付 Blender 关键帧、生成图和映射清单，附源帧率、各帧时长及仍存在的连贯性问题。按记录的时长播放，再判断接触时机和循环接缝。渲染器按选定动作阶段之间的间隔计时，循环时保留从末帧回到首帧所需的时间。非循环序列从首个选定姿势开始播放。

交付循环序列时可按[跨边界回放](../animation-principles/references/shot-review.md#sequence)核查末帧到首帧的速度与时长，沿用动作目录中的来源与选帧规则。

如果用户已有兼容骨架且需要渲染动作片段，项目支持动作适配时，直接使用该骨架与已审源动作。用户要精灵图或骨架无法渲染所需外观时，再使用图像生成。扩充动作库时，优先处理真实任务缺少且复用价值高的动作，审查接触和恢复阶段后再入库。

<a id="commands"></a>

## 命令

使用 Blender 4.5 或更新版本。调用方检查进程成功退出，再读取本次输出目录中的 manifest.json，核对请求帧数及每个 image 或整张 reference_image 文件后交接。使用实际技能目录提供资源，输出写入使用方项目。以下命令适用于源码仓库。

```bash
blender -b skills/continuous-action/assets/A.blend -t 2 \
  --python-exit-code 1 --python skills/continuous-action/scripts/render_keyframes.py -- \
  --action ACTION_ID_FROM_CATALOG --count 8 --view front --project /absolute/production-project
```

把 `ACTION_ID_FROM_CATALOG` 换成 `assets/A.catalog.json` 的 `clips` 中的键。视角支持 `front`、`back`、`left`、`right`。默认逐姿势输出 PNG 并打印临时 `manifest.json` 路径，清单的每一项均注明动作阶段。整段动作适合用一张横向帧条作参考时才使用 `--format sheet`，它输出一张有序图及区域元数据。已安装技能使用相同命令，将资源位置换为 `/actual/installed/continuous-action/assets/A.blend` 和 `/actual/installed/continuous-action/scripts/render_keyframes.py`。`--project` 指定使用方项目；标准 `.agents/skills/` 和 `.claude/skills/` 布局可自动推断项目根目录。`--output` 可指定技能资源及安装目录以外的任意空任务目录，包括项目中纳入版本管理的资产路径。需要永久交付时，审查后只复制最终选定图像到指定位置。只在技能源码仓库中重建。修改目录或源 FBX 后，运行 `blender -b -t 2 --python skills/continuous-action/scripts/build_action_library.py` 重建 A 并核验更新后的目录、阶段标记和渲染图。

<a id="image-generation-contract"></a>

## 图像生成要求

每张要生成的动作帧都附上对应的关键帧 PNG。提示词示例：“按[风格]绘制[同一角色或用户指定的设计]。严格对齐所附 Blender 帧的身体动作、角色自身左右肢体的位置、相机视角和裁切。整组保持服装、面部、比例及背景处理一致。侧视参考图压暗远侧肢体仅用于标明前后关系，请恢复肢体原色。保持肢体数量、动作方向和接触状态。”仅在用户提供了固定角色参考图时附加该图，用它控制外观，A 的关键帧控制动作。记录生成器未能保持动作的帧。

A 的渲染图仅提供动作依据。生成图可能有偏差，宣告序列完成前必须审查实际输出。
