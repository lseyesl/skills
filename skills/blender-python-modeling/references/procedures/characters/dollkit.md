# DollKit · 从角色设定图到可换装模型（实验）

本页属于 blender-python-modeling。先按[角色选型](character-method-selection.md)定宿主。用户明确指定 DollKit 时按指定范围执行。它提供建模工具，需要为角色编写持久脚本，示例内部自绘的设定图只用于冒烟测试。外部角色还原保留真正原图，禁止使用建模参数反画参考、以旧模型冒充从零制作或用单一重叠率判定身份。

<a id="first-part"></a>

## 从实测截面开始

正交参考先按[构建与复测](../../reference-image-analysis.md#revision-loop)锁定校准，每版复用。

先在实际执行脚本的解释器检查 NumPy、SciPy 和下列导入。可用时直接生成目标部件，无需安装完整工具链。缺依赖时按下节隔离准备。校准同姿同尺度的正侧背图，排除手臂、道具和遮挡。将这段接入持久构建脚本，skill 为本技能目录的 Path。用自己的量测值替换示意数据。

```python
import sys
sys.path[:0] = [str(skill / "scripts/dollkit"), str(skill / "scripts")]
from dollkit.views import Views
from dollkit import geom
from dollkit_adapter import measured_loft, attach_part

v = Views.load("views.json")
# 从下往上，每行是图像 y、正面左右边界 x、侧面左右边界 x，均为全图像素
part = measured_loft(v, rows, "coat")
```

rows 至少两行。此近似用椭圆截面还原连续曲面，默认上下开口。真实衣摆按设计裁片、开衩、加厚，背面单独复核。非椭圆或不对称件可直接用 Views.fs/bs 与 geom.loft、sheet、tube，避免在构建脚本重写等价算法。沿用下文 attach_part 传入 part、实际变形骨、权重和材质表，或在 Blender 中将顶点转为 (x, -z, y) 并从面索引过滤负数。只转换一次。保留目标网格，记录其名称、来源截面与对应函数。先审正侧背、连接处与关节极姿，再批量细化。复核失败保留首版、改动和复测结果。

<a id="fitted-panels"></a>

### 拟合截面、开衩和搭接（实验）

沿用上面的 DollKit 导入路径。以下数值用于演示，换成实测的图轴像素。先从低到高记录高度 y、半宽 rx、中心线到前后表面的正距离 front、back。cx、cz 分别移动左右中心和前后分界。power 为 2 时两半截面各为半椭圆，增大到 3 或 4 可压平正面、收紧圆角。

```python
from dollkit.fitted_sections import Section, fitted_loft, interpolate_sections
from dollkit.garment_panels import garment_panels

rows = [Section(0, 30, 21, 16, 4), Section(40, 26, 18, 14, 3),
        Section(60, 23, 15, 12, 2, cx=1, cz=-2)]
# 连续外壳和分片衣装是两种用法，选其一接入工程
shell = fitted_loft(rows, 'Fabric', supports=(1, 39, 41))
parts = garment_panels(rows, 'Fabric', thickness=.5, lining='Inside', edge='Hem',
                       slit_y=20, slit_angle=12, overlap=5, trim='Gold', trim_radius=.3)
```

supports 按绝对高度插入支撑线。interpolate_sections(rows, (1, 39, 41)) 用保形三次插值补行，保留实测行，禁止外推。fitted_loft 默认两端开口，封闭件可用 caps=True。garment_panels 返回独立的 front、back 网格和可选的 front_trim、back_trim 网格，逐件传给 attach_part。thickness 沿法线向内加厚，edge 指定封边材质，滚边管沿外层四边闭合。

角度以归一化截面的正前方为零，向 +X 增大。两侧下摆各张开 slit_angle 度，至 slit_y 收合，再向上渐增到前片覆盖后片 overlap 度。省略 slit_y 时整段搭接。搭接会把前片侧缘向外抬起，需在侧视与内侧检查接缝、滚边交叠和露底。急弯处减小厚度或滚边半径，复核极姿穿插。此构造不解算碰撞。

## 环境与隔离

[工具和示例](../../../scripts/dollkit/example_person.py)固定在本 Skill 内。以下在本 Skill 根目录运行，项目变量指向任务目录。仅选用时加载，不改变 GNM 的 Python、宿主 uv 锁或项目依赖。优先沿用可用环境。装包或编译须有授权，准备空的专用缓存，不信任未知项目里的配置、动态库或脚本。setup 会联网安装依赖，无编译器时可能下载 Zig，未找到 Blender 时可能安装 bpy。按本库约定优先显式指定 Blender 4.5+，确认 Python ABI；上游兼容下限不修改本库版本约定。Windows 对应 setup.ps1 -Blender 和 run.ps1。

```bash
DK="$PWD/scripts/dollkit"
export DOLLKIT_HOME="$PROJECT/.cache/dollkit-1"
bash "$DK/setup.sh" --blender "$BLENDER"
bash "$DK/run.sh" --version
# OUT 是不存在的新任务路径，避免写入旧工程或 Skill 安装目录
test ! -e "$OUT" && bash "$DK/run.sh" "$DK/example_person.py" "$OUT"
```

脚本通过绝对路径启动。JSON、几何、绑定、纯色导出按需导入，不要求安装纹理工具。完整包见[依赖列表](../../../scripts/dollkit/requirements.txt)。已有环境可直接使用独立 Blender 后台脚本，将 scripts/dollkit 加入脚本搜索路径。不要在已开工作场景中运行示例、Doll 构造器、重载或修复脚本。实时操作仍用原 MCP 约定。

## 造型步骤

1. 核对[设定图](../../dollkit/reference-art.md)和[量测](../../dollkit/measuring.md)。沿用[参考准备](../../reference-preparation.md)与[分阶段验收](../../modeling-stages.md)。锁定地面、中心、站姿、焦距、方向、裁区和米/像素。views.json 的 image、ground、scale、eye、dist、side_faces 和每视图 cx/yaw/box 对应原始像素。保留不对称标志，斜视可留作独立验证。单图只证明可见范围，文字原创不强制补图。
2. 用 views.Views.fs/bs 合并正背与侧面，geom.loft 按截面放样。先在白模核对[脸和眼窝](../../dollkit/face.md)、下巴、肩髋、足底。封闭躯干以 opening、sprout 接出四肢，fork 分腿。拆分时配对接缝与权重。手脚可单独隐藏，幼态设计用覆盖完整的上衣和短裤作内搭。按角色设计选[手和道具](../../dollkit/hands-props.md)，连指样例不代表手指可独立控制。
3. [头发](../../dollkit/hair.md)先定发量，再用宽片和少数发束。[衣服](../../dollkit/cloth.md)先试领口、袖窿和髋部净空，再试 settle、内衬及摆动链。静态垂坠不代表动态模拟。换角色或碰撞体后重算缓存。[烘焙](../../dollkit/painting.md)保留底色、明暗、最终颜色和 UV。按镜头决定用几何还是贴图。
4. 新角色按[骨架与导出](../../dollkit/rig-export.md)和[动作](../../dollkit/motion.md)实现。沿用原有动作分析表，按目标建立眼、口、控制器、道具约束和根运动，不假定示例带完整表情或动力学。完整自建身体也按[身体快照](character-references.md#body-base-workflow)冻结，不能用内搭或导出物替代源资产。
5. 换装包按 slot、wornByDefault、hidesWhenWorn 登记，验证默认件、备选件、脱换和底层遮挡。按请求交付可编辑源、分件、整身、贴图和清单。完整上游包的 FBX 是无动作版本。轻量化另查[LOD](../../dollkit/lighter-levels.md)，保留高模。按[联合验收](../../acceptance/dollkit.md)复看；异常先查[故障表](../../dollkit/pitfalls.md)。

每一步交原图、模型、叠图同裁区对照。参考冲突时以指定主视为准并写明取舍，不可见处标为推断。近景按需要复看下巴七个方向、闭眼、张嘴与笑。随包交付组装、联动隐藏、改色、未测引擎与补画区域说明。单独道具从 [道具与握点](../../dollkit/hands-props.md)进入，按项目做挂点和导出，可省去身体及换装包。

## 接入既有 GNM 或自定义骨架

[适配器](../../../scripts/dollkit_adapter.py)只增建目标分件，不调用 Doll 构造器。将本 Skill 的 scripts 和 scripts/dollkit 放入路径。以下为已对齐的刚性发饰示意，head_name 是实际可变形骨名，material 是已有材质。更换目标后测量静置骨架，不复用他人比例。

```python
import numpy as np
from dollkit import geom
from dollkit_adapter import attach_part
pin = geom.tube(points_px, radius_px, 'pin')
part = attach_part(rig, 'Pin', pin, {geom.mat('pin'): material},
                   np.ones((len(pin.V), 1)), [head_name],
                   scale=units_per_px, origin=ground_in_rig_space)
```

从图轴 (x, 高, 前) 变换到骨架局部 (x, -前, 高)，再乘场景单位/像素并加原点。对齐后再绑定。柔性衣片按宿主骨轴、顶点区域与接缝计算新权重，逐列显式指定目标骨，保护肩领、腋下、指缝及原有表情。不能把 GNM 的顶点序或权重表直接套用到新网格。图生发饰按 [TripoSG](gnm-triposg.md) 在副本修复后共用宿主。
