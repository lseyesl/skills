# GNM 身体与 TripoSG 衣服、发型联合建模（实验）

用于把独立生成的服装、头发装到可动类人角色上。已有分件直接从网格诊断开始。仅做 GNM 身体见[基模工作流](character-references.md#body-base-workflow)，纸模造型见[纸模衣饰](wardrobe.md)，已有蒙皮服装的适配和辅助骨见[模块化服装](gnm-wardrobe.md)。按部件选择方法，不能把整身单图生成网格当作 GNM 身体或原生权重。

## 1. 先固定身体与动作

- 记录用途、目标视角、单位、姿势、关节范围、目标格式和验收容差。正式还原沿用[参考准备](../../reference-preparation.md)和[分阶段要求](../../modeling-stages.md)。仅正面图先作可见面预览，背部、深度、遮挡区标为推定。已指定只用现有资产时跳过生图、推理。
- 用 [Body V4 宿主与导入器](character-references.md#body-base-workflow)生成独立快照。Q 版先量头身比、肩宽、腰线、肘腕和膝踝高度。分段调整成对的 skel_*，重算静置骨架和蒙皮，检查手指、肘膝与足底。不要沿用另一角色的缩短百分比。关节不适用时保留对照并报告限制。
- 夸张圆脸可用独立头壳、眼睑和嘴形，明确与 GNM 原生头的区别。在副本保留可恢复原头，检查颈口和仰俯极值。头发、硬发饰用头骨父级并保持世界矩阵，软流苏另做摆动或注明刚性跟随。先冻结身体、动作与镜头，再调整服装。

## 2. 分件推理

1. 从已审设计单独准备同姿势、同尺度的透明衣服图和发型图。移除头、手、脚及背景，保留空袖口、腋下负空间、领口、下摆和发际线。细绳、睫毛等易碎件可另建。先检查透明通道和四边，不能让阴影成为实体。发型不要混入五官。
2. 核对当前安装的 ComfyUI 模型路径、共享输入输出目录、TripoSG 节点接口、权重和工作流。可导入 [ComfyUI 单件模板](../../../templates/triposg-part.json)（界面工作流，不是 API 请求体），或使用既有兼容工作流的副本。每件重新选择 LoadImage 的透明 PNG，替换占位文件 part.png，并将 SaveGLB 前缀改成该候选的独立相对路径。不同版本先检查实际端口，缺少节点时记录停在哪一步。
   - LoadImage 的 IMAGE 接 TripoSGPrepareImage。若 MASK 表示透明度且预处理要前景，经过一次 InvertMask 再接 mask。直接传 RGBA 且节点读取 alpha 时不再反相。检查预处理图，主体应完整且背景干净。
   - TripoSGModelLoader 选择 VAST-AI/TripoSG，与预处理图一起接 TripoSGInference。TRIMESH 经过 TrimeshToMESH 接 SaveGLB。小样可从固定 seed 0、20 步、CFG 7 起试，记录实际节点版本、精度、解码分辨率、耗时和显存。低显存先串行，勿假定各版本支持同一卸载参数。
3. 每件保存源图、参数、原始 GLB 和所有候选，实际检查输出，不预设有 UV、颜色或骨架。中间结果放任务目录。没有推理条件时可以检查现有网格，不能称为新生成。

## 3. 先看碎片与开口，再决定是否套用

在独立场景导入 GLB，按[三维参考](../../modeling-inputs.md)对齐轴向、静姿和尺度。将本技能 scripts 加入 sys.path，使用 [gnm_triposg.py](../../../scripts/gnm_triposg.py)。下列变量由场景脚本提供。

```python
from gnm_triposg import islands, sleeve_copy, contact_counts
from domain_checks import inspect_weights

report = islands(piece.data)
print({k: v for k, v in report.items() if k != "face_ids"})
# report["face_ids"] 按面数降序列出每块的原始面编号
```

- 按对象检查共享边连通块、最大块面数占比、截面、正侧背和内部。UV 拆点、独立花饰可能产生多个块。面数比例受细分影响，不能代替面积、覆盖或保留决定。禁止默认只留最大块。
- 主体连续、细节可辨时在副本去除确认无用的漂浮片，复查领口、袖口、裙底是否封死及头壳是否挡眼。封闭体积也可能没有可穿通道。先校准衣身与深度，再分别对齐两侧肩、肘、腕，发型按头宽、发际和后脑定位。
- 大片破碎、袖身粘连、开口缺失或断层跨越关键关节时，先查蒙版、姿势与解码，再选分件重试或按身体截面重建。可从生成物取多层宽深、褶量与轮廓，剔除漂浮片的干扰，按身体留量重建独立衣片、袖窿和袖筒，检查接缝及内层。标记哪些是生成网格，哪些仅参考截面。
- 正背 UV 分区。单面投影先检查蝴蝶结在衣身上的重影、鬓角、侧缝拉伸及背面重复。遮挡下层用独立底色或补图。勿把贴图中的五官、花纹或高光当成立体结构。

## 4. 袖子试绑与纠偏

在已对齐的未绑定衣服上绘制两个互斥袖区，沿高度和深度观察袖子与衣身间隙，在肩缝内渐变。将腰带、蝴蝶结、裙摆和不应受抬臂影响的区域标为保护组。缺口消失时按连通关系和多视图手工划分，不用整件的横坐标硬切。检查实际变形骨和腕部定位骨名。

```python
# 原物不改，返回未链接的试绑副本。blend 为肘部两侧各自的过渡距离，单位同骨架局部空间
trial = sleeve_copy(piece, rig, torso="hips", protected="Keep",
                    sides={"Sleeve.L": ("DEF.left_arm", "DEF.left_elbow", "left_hand"),
                           "Sleeve.R": ("DEF.right_arm", "DEF.right_elbow", "right_hand")},
                    blend=elbow_half_width)
trial_collection.objects.link(trial)
print(inspect_weights(trial, 3)["issues"])
```

仅限静置空间已对齐的初试，原件与试绑件分开显示。保护组中任何正权重都优先锁定到躯干。其余点按袖区权重在躯干和手臂间分配，沿前臂轴平滑过肘。没有袖权重的点随单一躯干骨。正式绑定按胸腰分区、前臂扭转、裙摆和动作细化，不能把试绑当作完整蒙皮。抬手牵动腰带先查保护组与跨侧泄漏，袖口露臂先查腔体深度、袖轴及肘部渐变，再决定是否需要辅助骨。裙摆可按步态加形态键，物理解算另走[布料流程](../simulation/cloth-collision-repair.md)。

## 5. 分开验证形变、遮罩和导出

- 固定镜头检查静姿、两侧抬臂屈肘、转头点头、眨眼、交替踏步、过渡帧和极值。头饰、睫毛、发梢、袖口和鞋底逐件看。按[动作检查](../../shot-checks.md)预先定义支撑脚、地面及接触时段，检查滑步、离地、穿地。未测动作不外推。
- 稳定拓扑用 [Surface 与 sample](../../../scripts/gnm_drape_checks.py) 做区域、距离和自交检测。Mask 等改变拓扑时，分别对完整身体副本和实际显示副本运行下例。对象必须在当前视图层可求值，预览与渲染修改器设置一致。空表面视为未能测量。每项统计与该目标相交的不同服装面数，不跨帧追踪面编号，不把多个目标计数相加当作去重数。

```python
frames = range(scene.frame_start, scene.frame_end + 1)
rows = contact_counts(frames, trial, [full_body, masked_body, hair])
# 流苏与头部等额外配对单独运行，先将曲线转为可求值的网格副本
```

- 相交需区分开口、内部和镜头可见区域，保留失败帧及局部复核。零交叉也不能排除完全包埋。优先改版型、权重和接缝。只在持续遮挡区使用可撤销遮罩，保护领袖和下摆边界。遮罩不消除原网格交叉。未解决时明确限制可用镜头与动作。
- 按[角色导出验收](../../acceptance/character-export.md)保留源场景，副本处理修改器和形态键，检查变形骨数、材质、动作和目标平台。GLB 重新导入空场景，检查实际起止秒、帧率、根位移、中间帧确有动作、眨眼时睫毛同步。循环按同一顶点对应和空间比较闭合姿势，视频排除重复尾帧。Blender 回读与引擎实测分别报告。

离线回归在技能目录运行 `blender -b --factory-startup --disable-autoexec --python-exit-code 2 -P tests/blender_gnm_triposg.py`。只检查共享工具，不证明生成质量或动作全部合格。
