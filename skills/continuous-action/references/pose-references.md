# 项目动作与参考帧

使用可信项目副本。先将获准的动作适配到角色，合并需要的 NLA 层并烘焙，按真实事件填写项目阶段表。不要用网页标题代替本地 Action。

<a id="render"></a>

## 项目阶段表与渲染

示例 phases.json，替换对象、Action、事件和帧号。多槽时在片段内给出 slot 标识符，例如 OBTrialRig。

```json
{"rig":"TrialRig","meshes":["Body","Coat"],"clips":{"wave":{"action":"Ajian.take","frame_start":1,"frame_end":73,"phase_frame_range":[1,73],"loop_hint":false,"phase_markers":[{"phase":"start","frame":1,"priority":0},{"phase":"peak","frame":35,"priority":1},{"phase":"end","frame":73,"priority":0}]}}}
```

```bash
blender --disable-autoexec -b project.blend -t 2 --python-exit-code 1 -P skills/continuous-action/scripts/render_keyframes.py -- --catalog phases.json --action wave --count 3 --view left --output guides
```

Blender 4.5+，用空目录。检查退出码、manifest.json 和每个非空图像。默认正交 512 方图，--center 0 0 1 和 --scale 2.5 按世界坐标调整。角色面向 −Y、左侧 +X，front/back/left/right 按相机位置。--follow-hips 水平跟随，多根骨另填顶层 hips。仅渲染列出的主体网格，禁用骨架 NLA，核对约束和可见集合。自定义权重组、无材质或 shaded_polygons 全零时需人工标色或换机位复核。--format sheet 仅做预览，逐帧生成用默认 frames。

项目阶段表中的 `loop_hint`只是一个采样提示，并非经过验证的无缝循环证书。在提供循环之前，请检查从最后到第一的过渡以及根运动。每个片段的`phase_markers`都标识了一个观察到的运动事件、Blender帧以及优先级。`phase_frame_range`必须与片段的当前范围相匹配；如果发生了变化，旧的相位时间戳将无法被静默重用，渲染前需要重新审查。在更新任何源FBX文件后，即使其帧范围保持不变，也请检查各个阶段。

<a id="mixamo"></a>

## Mixamo 补充参考

在 [Animations](https://www.mixamo.com/#/?page=1&type=Motion%2CMotionPack) 按动作和表现检索。以下是[女性角色检索](https://www.mixamo.com/#/?page=1&query=female&type=Motion%2CMotionPack)的候选名称，不能作为本地动作 ID。按实际表演选择，不按性别预设步幅或摆胯。

| 任务 | 检索示例 | 比对重点 |
|---|---|---|
| 站姿、持物或坐姿 | Female Standing Pose、Female Sitting Pose | 支撑脚、坐骨接触、手与道具、袖口和裙摆间隙 |
| 步态与性格 | Female Walk、Female Tough Walk | 步幅、重心起伏、肩髋相位、手臂摆动 |
| 起步、停步 | Female Start Walking、Female Stop Walking | 重心转移、首步、制动及恢复平衡 |

以实际预览为依据，记录条目名称、链接或检索词和可见动作阶段。重名时区分具体条目。只有标题、登录受限或 WebGL 不可用时标为候选，未观察到的动态和侧面留待核验。未经授权不上传项目角色。

在目标骨架上检查比例、骨轴、根运动与脚底滑动。多视图用同一骨架同一帧切换机位，检查遮挡与穿插。静态姿势不能证明过渡自然。连续动作按实际接触、极值、恢复采样并回放，循环另查首尾。交付标明来源、参考方式与未验证项。

项目自制或获准使用的外部动作保留独立帧映射，不向 `render_keyframes.py` 传网页名称。

<a id="download-handoff"></a>

### 下载与交接

先检查已提供的 FBX、项目动作。已有资源够用或只需观察姿态时，不要求用户下载。按当前任务补缺，不预先收集整库。

- Agent 搜索并筛选需要的动作，逐项给出准确名称、用途、已核实的 Mixamo 条目链接和推荐下载设置。没有稳定详情链接时给出实际搜索结果链接、检索词和重名条目的区分特征。标明预览限制，不猜测下载地址或分享带凭证的临时链接。
- 按目标骨架和时间线推荐参数。一般选 FBX Binary、30 FPS、Keyframe Reduction 选 None。缺少基础角色时首个动作选 With Skin，已有兼容骨架或同角色后续片段选 Without Skin。需要原地循环时可选 In Place，需要保留行进位移时关闭。以条目实际选项为准。
- 用户自行登录并下载，将 FBX 或 ZIP 提供给 Agent。无需提供账号或凭证。等待文件期间继续处理独立任务。
- Agent 在项目副本中导入，核对骨架、比例、帧率、动作范围和根运动，必要时重定向。渲染同帧正、侧、背视图，回放检查接触、滑步、穿插与循环衔接，记录来源、结果和未验证项。原始文件留在项目中，不随 Skill 提交。

## 选帧与逐帧核对

1. 按目标动作、帧数、视角、角色、输出格式和循环要求选择 `clips` 中的片段。未命中时转到[动作参考选择](../SKILL.md#motion-source)。
2. 根据该动作在项目阶段表中已审的 `phase_markers` 采样，例如着地接触、支撑、摆动、起跳、腾空最高点、落地缓冲和恢复。渲染器按命名阶段选帧，**不能用等时间间隔替代**。检查实际运动，若标记错过动作事件，修正相应帧。一次性微调用 `--phase-frame PHASE=FRAME`；长期修正写入项目阶段表。如果阶段标记缺失、过期或不够覆盖所需帧数，先审查源动作、补充标记，重新核对阶段范围。**实际用户任务已指定动作及视角时才渲染。** 不要预渲染全部动作或角度存进技能目录。按 `loop_hint` 去除重复端点，并查看实际动作，再判断是否能循环或能否完整地从静止运动到静止。
   选帧后可按[姿势可读性与收势](../../animation-principles/references/motion-review.md#poses)对照源动作，回放时按[节奏与帧间距](../../animation-principles/references/motion-review.md#timing)复查每帧时长。
3. 在使用方项目的 `.tmp/continuous-action/` 下新建临时任务目录（或用 `--output` 指定空目录），为每个选定时刻渲染一张 PNG。保留记录图像 ID 与 Blender 帧号对应关系的 `manifest.json`。用目录中的基础角色网格渲染动作。
   对于 `left` 或 `right` 侧视图，必须能从 PNG 分辨近侧与远侧肢体。近侧维持原亮度；远侧的手臂、手、腿和脚压暗约 10%–20%（默认 15%），并增加仅用于参考图的冷色提示。在清单记录解剖学上的哪一侧靠近或远离镜头。
4. **先验证参考帧，再生图。** 查看整组缩略图和每张原尺寸 PNG。逐帧从肩到手、从髋到脚追踪近侧和远侧的四肢，检查弯曲、摆动方向及脚部接触。在审查记录中写下 `pass` 或仍有歧义的帧 ID。可见肢体的归属或姿势不清时，提高对比度后重新渲染受影响的序列，最多使用 `--far-limb-dim 0.20 --far-limb-cool-strength 1.5`，再做目视检查。肢体完全被遮挡时，若不改变动作含义，可从项目动作中取邻近帧；否则标记为遮挡。禁止将歧义帧当作四肢姿势已确认的参考传给生成器。
仅交参考帧时在此交付 PNG 和清单。以下步骤仅用于生成图。

5. **将每张已验证的 PNG 作为实际参考图传入**图像生成或编辑工具。逐帧要求保留身体动作、肢体归属、面向、剪影、构图及接触或腾空状态。每帧使用同一角色与风格描述、画布设置和相机要求。用对应的 Blender PNG 控制动作，用同一角色参考控制外观。远侧变暗和冷色仅用于诊断，**每张最终帧都应恢复角色原色**。在同一临时目录保存生成图，沿用帧 ID，记录源图与输出图的映射。不得仅以文字描述代替输入实际参考图。
   使用 `sprite-gen` 且要求精确对齐 Blender 姿势时，逐帧调用生成器，传入相同的角色底图及该帧对应的 Blender PNG。组件行模式能一次生成整段动作条，适合表达连贯循环，但不能保证逐帧姿势精确。用 sprite-gen 支持的工具导入并组装已核验的独立帧。生成器看过整组缩略图本身不能证明逐帧准确。
6. 角色转身时若出现掌宽、袖口或道具尺寸跳变，按[跨帧体积与材质形变](../../animation-principles/references/motion-review.md#volume)与对应源帧核对。将每张新图与对应的 Blender 关键帧、前后相邻的生成图对比。按[动作图验收](../standards/validation.md)和[帧间连贯性](../standards/continuity.md)检查肢体前后关系、承重与接触或腾空状态、面向、角色特征、尺度和循环接缝。仅使用原 Blender 关键帧重新生成受影响的图。若源片段本身缺少所需运动，回到步骤 1，询问用户如何处理。
7. 交付 Blender 关键帧、生成图和映射清单，附源帧率、各帧时长及仍存在的连贯性问题。按记录的时长播放，再判断接触时机和循环接缝。渲染器按选定动作阶段之间的间隔计时，循环时保留从末帧回到首帧所需的时间。非循环序列从首个选定姿势开始播放。

交付循环序列时可按[跨边界回放](../../animation-principles/references/shot-review.md#sequence)核查末帧到首帧的速度与时长，沿用项目阶段表中的来源与选帧规则。
