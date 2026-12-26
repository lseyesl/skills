# Ajian Motion 人形动作（实验）

用于可编辑的骨骼表演。用户指定来源和已有合格动作优先。只交文字分镜不用生成。精确步数、腿长和跳跃先试[原规划器](retargeting.md)，直线走跑可在同宿主同距离对照。站定动作可以编排重心、手、头的重叠事件。原始 18 项含三种步态和 15 个保存轨迹，按实时目录取编号，不能把模板描述为新编动作。需要复杂翻滚、双人接触或特定演员表演时保留原参考和手工路线。

<a id="source"></a>

## 生成与诊断

在本技能目录运行，以下 OUT 指代使用方项目的新工作目录，用真实绝对路径替换。外部 Python 安装 [requirements.txt](../vendor/ajian-motion/requirements.txt)，仅站定重建还需 Node（测试 24，支持 AJIAN_NODE）。无需 CUDA。使用干净环境和获准使用的素材。保留[授权及来源](../vendor/ajian-motion/UPSTREAM.md)，不引入 AC02 或 Full Kit。

```bash
python scripts/ajian_motion.py --list
python scripts/ajian_motion.py --example 09 --seconds 4 --speed 1.18 --bvh --output OUT/walk
python scripts/ajian_motion.py --scene OUT/hello.json --keys 21 --output OUT/hello
python scripts/ajian_motion.py --example raise-cup --output OUT/cup
python scripts/ajian_motion.py --viewer OUT/index.html
```

可直接保存为 hello.json 的配方如下，左右以角色自身为准。

```json
{"label":"hello","seconds":4,"events":[
 {"kind":"look","at":0.35,"duration":2.9,"yaw":28},
 {"kind":"shift","side":"right","at":0.45,"duration":2.6},
 {"kind":"wave","side":"right","cycles":2,"at":0.8,"duration":2.1},
 {"kind":"nod","at":1.3,"duration":0.85}]}
```

- [事件参数](../vendor/ajian-motion/controls.md)和[格式](../vendor/ajian-motion/docs/FORMAT.zh-CN.md)。场景 1.2–18 秒，最多一段 walk，2–14 步。移动场景不传 keys。速度和时长选项仅用于步态示例。rotate 仅支持稀疏 ID 2–9、32–35，不能控制眼球、逐指手型或任意腿骨。
- 已完成的等间隔轨迹用 --track FILE，保留道具与未知元数据。只重建双脚固定的输入才用 --input FILE。自动选 7、13、21 个关键姿势，21 档只能等间隔。显式 grid 需含 0、40，间隔至少 2，不传 keys。关键接触另列事件，不把自动选点当作已审阶段。
- 目录内 motion.json 是动作主文件。source.json 保留输入，features.json 供 Blender，source-check.json 提供全部 found，manifest.json 最后生成，包含来源、编号、时间和摘要。失败换新目录，不接收缺清单的部分结果。用离线查看器骨架模式打开 motion.json，原速复看后逐帧定位异常。BVH 只含身体，不交付道具与脸。使用实验 VRM 桥、训练或原始 CLI 时直接从 vendor/ajian-motion 调用 motion.py、learning/train.py，见[模型说明](../vendor/ajian-motion/model/MODEL.zh-CN.md)。VRM 桥输出 NPZ，不能替代普通 GLB 的迁移。
- [检查规则](../vendor/ajian-motion/docs/CHECK.zh-CN.md)只测中性骨架。逐条记录 found 的时间、部位、数值与复看结论，合并相邻时刻时保留索引。sit 需另计座椅支撑，冲刺复核腾空，开合步区分有意拖步。没有告警仍要检查接触与画面。命令返回 0 仅表示运行成功。

<a id="targets"></a>

## 迁移与接触

确认[宿主](retargeting.md#character-host)和动作所有权。源 JSON 米制、Y 向上、Z 向前，稀疏关节按 rig.ids 排列。特征转换为 Blender 米制、Z 向上、−Y 向前，显式标左轴。用单手、横移与单脚动作核对手性。BVH 只在专用预设中做一次厘米换算。

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 2 -P scripts/mocap_features.py -- OUT/walk/motion.bvh OUT/cross.json --map ajian
blender -b --factory-startup --disable-autoexec --python-exit-code 2 -P scripts/ajian_bake.py -- OUT/host.blend OUT/hello/features.json OUT/take.blend --map gnm --fps 24
blender -b --factory-startup --disable-autoexec --python-exit-code 2 -P scripts/retarget_features_controls.py -- OUT/short.blend OUT/walk/features.json OUT/walk.blend --controls OUT/controls.json --fps 24
```

- FK 路线适合可写、已校正静姿的角色。--map gnm 对应 V4 原控制骨，dollkit 对应 Hips、LeftUpperArm 等，或传角色位到实际骨名的 JSON 字典。多骨架指定 --armature。默认宿主面向 −Y，可用 --forward 0 1 0 指定 +Y。骨滚转按各骨静姿换基，A/T 姿、原始屈肘或掌心差异须先校准。在副本中隔离 NLA，核对未映射链和原动画。旧 Action 保留为数据块，须单独合回脸、眼与辅助链，不覆盖驱动。默认 --owner hips，--owner path 分出首尾水平净位移的线性路径 path_m，保留上下起伏与转向。只适合直线，消费方只加一次路径，禁止叠加根骨和游戏移动。
- 短腿、大头优先原控制器路线。controls.json 可加 hand_map，如 {"rightHand":"Wrist.R","rightIndexProximal":"Index1.R"}，仅写独立腕指 FK 通道，不得与 arms、IK 重复。以项目鞋底和独立支撑面重新验脚滑。控制器结果按[项目回读](motion-delivery.md)验收，不冒用 FK 回执。
- 动画时间按含端点采样，4 秒 24 fps 是 97 个边界样本，剪辑输出 96 帧。事件以秒为主，按目标时间重采样后核对抬手、落脚、碰触、切点和循环速度。循环先确认首末姿势与净位移。可用 `python scripts/ajian_sequence.py OUT/plan.json OUT/joined.json` 合成身体片段，再以 --track 检查。示例 `{"fps":60,"clips":[{"file":"walk/motion.json"},{"file":"hello/motion.json","overlap":12,"yaw":0}]}`，overlap 是样本数，yaw 为绝对朝向偏转角。选择同侧支撑重叠区，脚锁、动作弧线与速度另验。工具拒绝丢失道具的拼接。
- FK 可加 --targets OUT/targets.json。场景预先布置独立目标与极向，帧区间含端点。grip 和 plant 解算两节直连链，offset 为末骨局部接触点（米），gaze 用眼骨局部视轴。不要用被测肢体反推每帧目标。不可达或冲突退回站位和动作，入出区间另排预备及缓冲。

```json
[
 {"id":"take","kind":"grip","side":"right","frames":[20,32],"target":"Handle","pole":"Elbow","offset":[0,0.04,0]},
 {"id":"stance","kind":"plant","side":"left","frames":[12,18],"target":"Mark","pole":"Knee"},
 {"id":"watch","kind":"gaze","bone":"Eye.L","axis":[0,1,0],"frames":[8,19],"target":"Butterfly","limit_deg":30}
]
```

道具 xyz_xyzw 按自身采样数对齐首末秒，持物前由场景控制，接触后用握点偏移接管，释放时保存世界变换再切到场景。双人传递一次只给一方驱动权。保留 kitchen 的时刻和刀轨，七刀演示的专用握形不会自动迁移。角色表情、口型、逐指贴合、模拟与道具网格由项目单独制作。

## 交付

检查 .readback.json 的宿主、输入输出摘要、通道误差、遗漏骨和目标残差。重开后按[求值检查](../../blender-python-modeling/references/shot-checks.md)独立测脚、手和穿插，缺样本标未验证。先裸绑定，再默认装与指定换装。对照[角色表演](../../animation-principles/references/shot-review.md#character-performance)看原速最终机位。只需源动作时可独立交源文件与检查，不增加导演批准要求。需要参考帧再审 phase_markers。游戏另做 GLB 重导入、循环、根位移和表现验证。Blender 4.5 从第 1 帧导出独立动作时启用 export_anim_slide_to_zero=True，避免 Godot 多出一帧。以回读时长、骨名、腕部峰值和位移为准。

测试从仓库根运行 `python tools/check.py --group ajian --blender BLENDER`。未安装协作技能时独立生成功能仍可用，标明缺失的目标量测和复看。所有脚本及示例为实验性能力，技术通过不证明观众体验改善。
