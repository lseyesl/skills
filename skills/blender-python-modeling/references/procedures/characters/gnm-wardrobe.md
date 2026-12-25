# GNM 模块化服装与动作检查（实验）

适用于已改拓扑、具有静置骨架和权重的角色。原生 Body V4 纸模服装见 [wardrobe](wardrobe.md)。先按[身份参数](gnm-parameters.md#npc)标定骨架空间和单位，在未挂动作的工作副本中生成。将技能的 scripts 加入 sys.path。指定服装版型、身体覆盖分区与接缝，不能仅靠包围盒判断哪些皮肤可删。

```python
from gnm_wardrobe import fit_panel, fit_outfit, merge_copy
from gnm_npc import Identity

# patch 和 interior 是源身体多边形编号集合。先标记手腕、领口和下摆留边。
coat = fit_panel(body, patch, "Coat", ease=.001)
visible = fit_outfit(body, Identity(shoulders=1.08, waist=1.12), patch | interior,
                     floor=0., stature=1.7, eye=1.54)
# 完成下文辅助骨和动画，保存可编辑源文件后，在导出副本中操作。选择骨架、visible 和 packed 导出。
packed = merge_copy([coat, belt], "Outfit")
```

- 贴身衣片复制表面、UV、法线及蒙皮，内部顶点沿法线留量，边缘锁定。避开会随表情移动的顶点。宽松衣摆需单独建模、绑定，按腿侧和高度渐变权重。可用 split_parts(kit, classify) 按面分件，分类标签要在混合权重前记录。分件后移出重复的 kit。
- fit_outfit 对同骨架的全套模块、身体键与静置骨只应用一次身份变形。保留隐藏的 GNM.Full 原件，visible 是裁面副本。只在动作全程遮住的区域使用额外 interior。改版型或体型从未烘焙的母版重建。
- merge_copy 接收同骨架、无形态键的部件，使用相同名称的 UV 和颜色层。不同材质仍占用独立绘制批次。纯常色配件可用 flat_colors=True 将颜色合到一个顶点色材质。避免把纹理、透明或特殊着色材质这样处理。带表情的主体单独导出，避免把零位移键扩展到全部配饰。

## 先定衣层，再绑辅助骨

[gnm_wardrobe.py](../../../scripts/gnm_wardrobe.py) 负责分件、适配、裁面和导出副本。[gnm_drape.py](../../../scripts/gnm_drape.py) 提供辅助骨绑定与逐帧烘焙，项目传入版型、顶点分区和主动作进度。需要布料解算时另查[布料接触](../simulation/cloth-collision-repair.md)。

贴身纹样优先画进原衣图集。需要独立轮廓的宽袖、长袍和围裙保留独立衣片。先确认静置轮廓与关节轴，再按变形后的骨架定位。以下骨名仅作示例。

| 症状 | 绑定与修正 | 重点复查 |
|---|---|---|
| 宽袖随手腕扭曲 | Sleeve.L/R 挂在前臂，轴心靠肘。按顶点沿肘到腕的投影分走部分前臂权重，腕前衰减至零 | 单臂抬起和回落时袖口与躯干、手及道具的间距 |
| 长袍跨步拉尖、围裙坐下像硬板 | Hem.L/R 挂在大腿，轴心放在髋膝之间，前围裙向布面偏移。膝前后补截面，沿髋膝深度逐渐转移同侧大腿权重。坐下时让末端绕膝向下折 | 侧看落座、起身和大跨步，检查膝盖顶穿、悬空及脚尖方向 |
| 腰腹挤成深折痕 | Sash 挂骨盆。前襟、腰带和重叠衣边共用连续的前腰权重，跨中线和 UV 缝平滑衰减。坐下时联合调旋转与小幅位移 | 比较静置与坐姿同一区域，侧看腹部是否塌陷。弯腰穿马甲时先尝试把总弯曲分给腰椎和胸椎 |

- 只改标记的衣料。按比例 t 将原骨权重 w 分成 w·(1−t) 和 w·t。腰腹整体接管时先将原权重整体乘 (1−t)。按引擎上限保留主要变形权重并归一化，检查辅助骨确有受影响顶点，接缝两侧变形一致。保护手、靴、头发、道具与表情区。
- 先做主动作，再叠加轻微延迟。循环可用左右反相的 sin(相位−延迟) 控制摆动，坐姿用平滑的入座进度控制折弯与回正。把偏移转到骨骼局部空间，逐段烘焙旋转和必要的位移。复查首尾、切换与新动作缺轨。烘焙不能自动适应不同座椅或外部碰撞。

### 最小接入

Blender 对象模式、单用户工作副本，+Z 向上，−Y 朝前。示例做左侧，右侧改用对应骨名与 side=-1。项目提供同骨架的 sleeve_mesh、robe 和两组顶点编号。合并衣身时用一个 mask 按顶点返回对应骨名。不可把头、皮肤或道具整件送进布料分区。

```python
import gnm_drape as d

hip = rig.data.bones["thigh.L"].head_local.z
knee = rig.data.bones["shin.L"].head_local.z
depth = lambda p: (hip-p.z)/(hip-knee)
helpers = [
    d.sleeve(rig, "Sleeve.L", "forearm.L", "hand.L"),
    d.hem(rig, "Hem.L", "thigh.L", "shin.L", depth),
    d.sash(rig, "Sash", "pelvis", depth, lambda p: d.ramp(-p.y, .01, .05)),
]
counts = d.bind(rig, helpers, {
    sleeve_mesh: lambda v,p,w: ["Sleeve.L"] if v.index in cuff_ids else [],
    robe: lambda v,p,w: ["Sash", "Hem.L"] if v.index in panel_ids else [],
})

# 在活动 Action 的每个采样帧，先写主骨再调用。phase 为弧度，sit 为 0..1。
d.swing(rig, frame, phase, side=1, cuff="Sleeve.L", skirt="Hem.L",
        walk=walking, bend=arm_degrees, sit=sit, fall=14)
d.compress(rig, "Sash", frame, sit, angle=-50, offset=(0, -.026, -.025))
```

mask 收到顶点、骨架空间位置、原变形权重。先处理 Sash，再按比例从父骨分给袖与摆。默认最多 4 根变形骨，保留非变形组。每个辅助骨须实际得到权重。重复绑定会拒绝，回到绑定前副本重建。可传 Helper 自定义权重函数。按身高重标定 tail、offset、front，示例长度按约 1 单位高的人形给出。角度用度，烘焙循环还需设置项目插值与导出范围。

## 穿模回归

1. 在 Blender 保存分件源文件，重开并重新导出。比较绑定、动作轨道、原有表情键的名称与有效位移（例如全部 24 通道），排除隐藏备份。在目标引擎同机位对照正侧背、彩色与灰模。
2. 用实际导入的待机、行走、跑步、弯腰、抬手、转身、坐姿逐段采样。可先每段均取 12 个时刻，再补极值、过渡与疑似穿插前后帧。重置姿态、定位时间、更新骨架后取求值网格。Godot 可用 MeshInstance3D.bake_mesh_from_current_skeleton_pose()，各层转换到同一坐标系。表情需另验。
3. 分别测贴身衣片对身体、自由衣摆对身体及贴身衣片、袖口对非手臂躯干。用衣片边段与目标三角面求交，按模型尺度缩短端点以排除共边接触。把命中点变换回骨盆静置空间，仅将预先标记的腰头缝合带单列。记录角色、动作、时间、部位、峰值与命中帧数。空区域或缺失轨道应报错。
4. 腰折用静置面编号固定区域，在求值后拓扑一致的网格上用 BVH 统计无共享顶点的相交面，每对只计一次。比较静置、旧姿势与修正姿势。围裙用同一排末端顶点到腿面的最近距离排查悬空，距离无符号，仍要检查穿透。两项均按角色建立基线。
5. 单向边段检测会漏掉反向穿透、完全包裹和帧间碰撞。可疑处补反向测试、剖视和加密采样，另查道具、靴子与座椅。报告采样范围和剩余重叠。固定设备、渲染器、分辨率、镜头、动作与人数，预热后比较绘制调用、图元、帧间隔中位数和 P90。VR 结论需目标设备复测。

### 检测接口

[gnm_drape_checks.py](../../../scripts/gnm_drape_checks.py) 使用世界空间和当前 Action。固定拓扑，区域用原始多边形编号。sample 会恢复时间，返回每个采样时刻每组对象的相交面编号对。同名区域自动排除邻面。BVH 命中含接触，须按接缝和基线复判。

```python
from gnm_drape_checks import Surface, sample
rows = sample([0, 5.5, 10], {"waist": (body, waist_faces), "cloth": (robe, None)},
              [("waist", "waist"), ("cloth", "waist")])
gaps = Surface(robe).distances(Surface(body), hem_vertices)
```

可选 [gnm_crossings.gd](../../../scripts/gnm_crossings.gd) 用 Godot 4 调试版及图形渲染设备。复制脚本到测试项目并预加载为 Audit。角色初始化后缓存 regions，要求命名绑定和点号分隔的骨名，可传辅助骨前缀与排除列表。仅在不检查袖口时传空数组。每个采样姿势更新后执行下列检测。panel 是独立贴身衣片，loose_ids 为合并服装某个 surface 中按三角形排列的自由下摆顶点索引。没有自由衣摆时传空 PackedVector3Array。waist 为骨盆还原后骨架空间的 Y 阈值，仅用于已筛出的衣摆，默认不豁免。epsilon 按骨架尺度设置，默认 .001。

```gdscript
var regions = Audit.sleeve_regions(body)
await RenderingServer.frame_post_draw
var loose = Audit.posed_faces(costume, rig, loose_ids, 0)
var hits = Audit.check_pose(rig, body, panel, regions, loose, "pelvis", waist)
# x 贴身穿插，y 自由下摆穿插，z 腰缝候选，w 袖口穿身
```

在技能目录运行最小回归。最后一条只测合成三角形，实际蒙皮检测需图形设备。

```sh
blender -b --factory-startup --python-exit-code 1 -P tests/blender_gnm_wardrobe.py
blender -b --factory-startup --python-exit-code 1 -P tests/blender_gnm_drape.py
godot --headless --script "$PWD/tests/godot_gnm_crossings.gd"
```
