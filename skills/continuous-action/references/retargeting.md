# 步态生成与动作重定向

已有合适且获准使用的项目动作优先。只要动作图时用[项目阶段表](pose-references.md)。烘焙后按[交付与回读](motion-delivery.md)复核。角色身材差异大、没有适配片段或脚滑时才启用本页。下列路线是实验性实现，须在新工程副本检查。单位按米、Z 向上、左右按角色自身，先应用并核对尺度。脚跟、前掌和脚踝必须是不同且有效的基准点。

## 选择路线

| 输入 | 用法 | 重点检查 |
|---|---|---|
| 走、跑、跳缺少参考 | gait_planner.py 配合 apply_gait_controls.py | 按腿长、步幅、支撑占比与节奏调参。不要用速度变化代替跑步腾空 |
| 已有动作，目标为短腿、大头或自定义控制器 | mocap_features.py 提取相位相关数据，cycle_fit.py 分析周期，retarget_features_controls.py 迁移 | 重算目标落点、抬脚和手臂空间。无膝角色需配置 min_extension |
| 相近人形骨架且静置姿势一致 | retarget_world_delta.py 迁移世界旋转差 | 只支持带 control_rig_map 的上游兼容骨架和配套 CTRL、MCH 控制器。普通 Mixamo 目标不能直接用。先对齐 A/T 姿及朝向 |

## 可执行入口

从本技能目录执行。纯 Python 规划和周期拟合需要 NumPy，Blender 使用自带 Python。所有输出路径必须是新文件，项目副本需可信。先用短段，渲染交给项目后端。

```bash
python scripts/gait_planner.py walk 120 24 --leg 0.42 --set '{"step_frames":10}'
blender -b --factory-startup --disable-autoexec --python-exit-code 2 -P scripts/apply_gait_controls.py -- rig.blend walk.blend walk --controls controls.json --frames 120 --fps 24
blender -b --factory-startup --disable-autoexec --python-exit-code 2 -P scripts/mocap_features.py -- source.bvh features.json --map bvh
python scripts/cycle_fit.py features.json cycle.json
blender -b --factory-startup --disable-autoexec --python-exit-code 2 -P scripts/retarget_features_controls.py -- rig.blend features.json transferred.blend --controls controls.json --frames 120 --fps 24
blender -b --factory-startup --disable-autoexec --python-exit-code 2 -P scripts/retarget_world_delta.py -- compatible.blend source.fbx delta.blend --src_map mixamo
```

controls.json 示例中的值要换成工程骨名，hip、ankle、pivots 读取骨头起点。foot 是可写的脚控制器。脚掌 roll 属性需要绑定到真正的脚掌滚动机制。扩展 arms、head、overlap 等参见 [映射说明](../scripts/apply_gait_controls.py)。

```json
{"armature":"Rig","root":"Root","body":"Body",
 "foot":{"l":"Foot.L","r":"Foot.R"},"hip":{"l":"Hip.L","r":"Hip.R"},
 "ankle":{"l":"Ankle.L","r":"Ankle.R"},"roll_prop":"roll",
 "pivots":{"l":{"heel":"Heel.L","ball":"Ball.L"},"r":{"heel":"Heel.R","ball":"Ball.R"}}}
```

## 交付验证

记录源片段、实际导入 fps、目标控制映射、根运动归属、重采样和输出区间。源动作有完整周期才拟合。检查起止帧是否重复，loop 仅用于末姿重复首姿的循环。导入器的 fps 与源不符时先校准。禁止同时由根骨和世界路径叠加同一段行进距离。

比较首姿、支撑、换脚、抬脚、落地和回环。支撑段按独立地面或移动平台核对脚滑，手臂与大头碰撞另测。脚滑报告须有非空支撑样本。缺失骨骼、约束或权重时退回已审动作或手动关键姿势，注明未验证项。未确认局部变形和画面效果前不更新项目阶段表 phase_markers。

六个动作脚本改编自 [Kailli 0b13fe9](https://github.com/remi-kailli/blender-procedural-animation-skill/tree/0b13fe9cdc30b79fc08aee9e1c29b2e395c67ede/skills/three-d-body-animation/scripts)，保留 [MIT 许可](../LICENSE-Kailli)。本库拆除预览渲染分支、保护已有输出、调整帧数及参数检查。示例角色和品牌资产不随库引入。

<a id="character-host"></a>

## 可换装宿主与动作交接

1. 接收宿主和分件版本、角色尺度、上轴和面向、静止姿势、骨名与父级、约束、根位移策略、事件帧和源帧率。区分控制骨、变形骨、辅助链、表情和道具挂点。DollKit 自建骨架和 GNM 身体都需实查，不能按名称推断相同局部轴。TripoSG 分件随宿主绑定，不单独重定向。
2. 在副本标明骨映射、缺失通道和身高或腿长比例，先试静置、极限屈肘屈膝、转头和指定接触。检查短臂能否够到道具、大头是否遮手。不可达时改动作或请导演改调度。只转移可靠通道，保留口型、眼神、表情驱动和原控制器。根位移只消费一次。
3. 先验收裸 rig 的支撑与握持，再装默认件和镜头指定替换件。按依赖顺序重算衣摆、头发和道具，验证落脚、袖口、裙摆和脱换前后。输出事件区间、帧率、映射、根运动、未覆盖部位和最差帧。需要 Blender 量测时使用 [求值后检查](../../blender-python-modeling/references/shot-checks.md)。交 [动作审查](../../animation-principles/references/shot-review.md#character-performance) 复核烘焙回读和最终镜头。

## Ajian 数据

[JSON 入口与绑定](ajian-motion.md)保留全部局部通道。专用 --map ajian 只用于 Ajian 厘米 BVH，固定源朝向和横轴。原 auto、bvh、Mixamo 与 UE 规则不变。控制器路线读取显式 left，与角色自身左髋对照。仅在未映射腕指另有可写链时使用 hand_map。
