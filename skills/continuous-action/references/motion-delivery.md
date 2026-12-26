# 动作回读与交付

源、宿主和镜头各自记录通过、失败或未验证。只验交付范围。保留来源、时间单位、实际帧区间、根位移所有者、修复和复测结果。

- 只交源文件时核对数据格式、时间、事件与告警。Ajian 用[原始检查](ajian-motion.md#source)。项目或外部动作保留可编辑源文件和逐事件复看记录，注明实际采样数和授权来源。
- Ajian FK 保留原 .readback.json，核对遗漏骨、通道误差和 targets 残差。禁止用下方通用检查替换 FK 专项验证。
- [控制器和重定向](retargeting.md)结果在可信副本上用以下命令独立重开。map.json 是角色职责到实际骨名的非空字典，如 {"pelvis":"Hips","wrist":"Hand.R"}。source 是实际使用的轨迹、控制数据或源动作。只验证映射骨实际运动和宿主静姿，不能证明源动作相似度、约束正确或手脚接触。

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/readback_motion.py -- --host host.blend --source controls.json --output take.blend --armature TrialRig --map map.json --receipt take.readback.json
```

逐帧量测鞋底对独立支撑面、掌心对握点、眼轴对目标，报告误差峰值与时间。先裸绑定，再默认装和指定换装。按[角色表演](../../animation-principles/references/shot-review.md#character-performance)复看实际机位，失败返回源、绑定或镜头责任方。

## 游戏与片段

按角色分别核对片段边界、循环首末速度、位移归属和动作名。导出 GLB 后重导入，对照骨名、时长、腕部峰值、表情通道和根位移。Blender 4.5 从第 1 帧导出独立动作时使用 export_anim_slide_to_zero=True。进入 Godot 后实播并确认移动只执行一次。缺目标引擎时标明未验。

<a id="fit"></a>

## 站定挥手的角色校准与复验（实验）

仅在要求整段双脚固定、静姿脚位就是目标站位、手臂没有持物时使用。先保存原始烘焙与角色，检查实际臂长、腿长、肩髋宽、头部轮廓、脚底支撑和掌心前向。用单手动作验证侧别。T 姿势导致待机手外张时先校正 A/T 静姿换基，不能靠二次解算掩盖错误绑定。

要求 Blender 可写四元数 FK，直连上段、下段、末端，单位米、Z 向上、角色面向 −Y、角色左侧 +X，骨架应用变换，正交正面机位。默认骨名按 Left/Right 加 UpperArm、LowerArm、Hand、UpperLeg、LowerLeg、Foot，其他角色用 mapping 字典映射到实际骨名。行走、移动平台、带驱动或 IK 的控制器沿用原路线，不能套用静姿锁定。

```json
{"armature":"Actor","side":"Right","face":"Face","palm":"Palm","wave":[25,38,74,87],"gap_px":3,"span_px":18}
```

wave 依次是抬手起点、有效挥手首末帧、收手终点。face 和 palm 必须是分别对应面部和手掌的独立可见网格。按实际交付分辨率、画幅和表演意图调整最小水平净距和手掌中心横摆幅度，不能按失败结果放宽阈值。每次使用新路径，在技能目录运行。

```bash
blender --disable-autoexec -b take.blend --python-exit-code 1 -P scripts/fit_performance.py -- fit.json before.json
blender --disable-autoexec -b take.blend --python-exit-code 1 -P scripts/fit_performance.py -- fit.json camera.json --fit fixed.blend
```

第一次只检查。REVISE 返回非零，检查失败帧再决定是否修正。第二次按腕部原有节拍、可达长度与投影尺寸调整整条手臂，双腿用静姿踝点和朝前的膝向逐帧解算，重开后重新测量。检查报告只覆盖有效挥手段。水平包围范围重叠是风险提示，需要看图确认。未通过不能自动交付。检查出入动作、手指朝向与手臂穿插，独立用[实景量测](../../blender-python-modeling/references/shot-checks.md)检查左右脚全段 lock、实际鞋底及接触；仅脚骨固定不能证明没有悬空。换装、变速或更改镜头后全部复测。

## 表情与次级动作

按[视线目标](ajian-motion.md#targets)处理独立眼骨，看目标时先眼后头，核对眼轴和上限。没有眼骨时按实际瞳孔位移检查，不能报告精确会聚。根据意图选择眨眼、眉毛和嘴角节拍，台词口型单独处理。用现有控制器时保留驱动。仅对已有独立相对形态键和无动画的辅助物体枢轴，可用以下可选层。

```json
{"faces":[{"object":"Face","keys":{"Blink":[[1,0],[12,1],[15,0]],"Brow":[[1,0],[22,0.4],[45,0]],"Smile":[[1,0],[31,0.7],[80,0.3]]}}],"follow":[{"object":"RibbonPivot","armature":"Actor","bone":"Head","axis":[1,0,0],"gain":0.55,"delay":3,"limit_deg":12}]}
```

`blender --disable-autoexec -b fixed.blend --python-exit-code 1 -P scripts/performance_layers.py -- layers.json layered.blend`。形态键写入指定帧和值。辅助物体先挂在跟随的衣摆、发束或饰品支点，按驱动骨局部旋转差在对应局部轴增加延迟，delay 为帧数，limit_deg 为角度上限。静止段应回到原位。该层不创建表情拓扑或模拟布料，拒绝覆盖已有动画。重开最终版本重跑脚锁和相机检查，检查闭眼穿插、口型冲突、发束撞脸、衣摆穿腿与停止后的回落。
