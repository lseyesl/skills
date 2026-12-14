# 人形角色参考资产

先在施工计划写清要解决的部位和问题。新建完整人体（分件练习偶与机械结构除外）从库内身体网格起模。对照现有角色的手势或表情时，可以只打开对应示例。

| 任务 | 首选资产 | 在 Blender 中看什么 |
|---|---|---|
| 新建完整人体（分件练习偶与机械结构除外） | Human Base Meshes | 从下方四个身体集合选一个，追加后直接编辑身体网格。检查肩髋和指间的边环、体型与参考叠图的偏差。完整包另有头、手、脚和雕刻层级。 |
| 可变形手的建模与权重 | Snow | 追加独立集合 `Snow Hand.R`，按第 1、25、50 帧检查张掌、握拳、剪刀手。需要看腕与前臂的衔接时打开完整 Snow 的 `GEO-snow-body` 和 `RIG-Snow`。[独立蓝本与署名](../../../assets/hands/README.md) |
| 细长手型、弯指修形和着装皮肤 | Rain | 在 `GEO-rain-body` 看指根环线，比较 `Basis` 和 `FingerBends1` 顶点。沿修改器栈检查 `mask_arms`、`mask_legs`、`Mask` 和骨架，再看身体漫反射与粗糙度图的 1001–1003 号 UDIM。 |
| 角色造好后的摆姿与表情检查 | Ellie | 在 `Animation` 场景看 `RIG-Ellie.001` 的 `ANI-ellie.idle`。在任务副本暂时解除 idle，依次应用原生姿势 `Ellie full relaxed` 和 `Ellie full waving` 看肩腋，再用 `Ellie hand fist` 或 `Ellie face excited` 检查相应局部。 |

<a id="body-base-workflow"></a>

## 选型、追加与拟合身体底模

[身体资产库](../../../assets/characters/Human-Base-Bodies.blend) 包含四个可分别追加的集合。下图从左到右为女性写实、女性风格化、男性写实、男性风格化，均为相同相机下的基础网格。

![四种身体底模的正视图](../../../assets/characters/Human-Base-Bodies.jpg)

1. 用已审阅的正、侧视图，或无图任务中已确认的体型与用途，选择最接近的写实或风格化集合。以躯干厚度、肩髋比例、四肢长度和姿态适配程度选型。Low Poly 同样按体型选底模。
2. 追加为任务场景的本地可编辑对象，保存追加后的初始快照。从该网格直接拟合，先对齐头身比、眼线、颈肩、骨盆、肘腕、膝踝和足底，再调整局部造型。保留肩腋、颈根、髋部等关键部位的连接和关节体积。辅助几何可用于服装、附件和形体定位。
3. 在建模计划登记底模文件与集合、初始快照、实际编辑的身体对象及其比例改动。粗模检查保存拟合后的无衣视图，并与角色设计正侧视图或无图设计参数核对。需要低模时，用通过粗模检查的身体派生减面或重拓扑版本，复核剪影、关节与衣下肢体。重拓扑时记录源对象和派生对象的关系。

在文件浏览器用 **File → Append → Human-Base-Bodies.blend → Collection** 选一个集合，每个包含可编辑身体和两个随身体移动的眼球。也可将本技能的 `assets/characters` 注册为本地资产库，按 Realistic、Stylized 两个原始目录浏览。从仓库根目录启动 Blender 时可直接运行以下代码。若从其他目录启动，将 `skill_dir` 设为已安装技能的绝对路径。代码在目标工作场景中追加一次，去除上游用于陈列多个角色的横向偏移。

```python
from pathlib import Path
import bpy

skill_dir = Path("skills/blender-python-modeling").resolve()
library = skill_dir / "assets/characters/Human-Base-Bodies.blend"
name = "Body Female - Realistic"  # Female / Male，Realistic / Stylized
with bpy.data.libraries.load(str(library), link=False) as (source, target):
    if name not in source.collections:
        raise KeyError(name)
    target.collections = [name]
body_group = target.collections[0]
bpy.context.scene.collection.children.link(body_group)
body = next(obj for obj in body_group.objects if obj.parent is None)
body.location -= body_group.instance_offset
body_group.instance_offset = (0, 0, 0)
```

身体保留基础网格和 UV，写实款每具 10,590 面，风格化款每具 12,500 面。此子集移除了写实款的多级雕刻修改器及指向缺失遮罩的驱动。绑定和权重需按目标体型制作。拟合后先做[粗模验收](../../acceptance/blockout.md)，需要动作时再走[绑定与蒙皮](rigging-and-skinning.md)，用目标角色检查肩、肘、髋、膝和脚底接触。

## 取得完整原件

在项目目录运行下例，将 `SKILL` 指向当前安装的技能目录。键名可选 `human`、`snow`、`rain`、`ellie`。工具校验固定版本 ZIP 的 SHA-256，完整解压到指定的新目录，并打印可打开的实际文件路径。已有 ZIP 时可离线工作。

```bash
SKILL=/path/to/blender-python-modeling
python "$SKILL/scripts/prepare_character_reference.py" rain ./references/rain --archive "/assets/Rain v3.3.zip"
```

省略 `--archive` 时，工具从项目的 [Hugging Face 资产桶](https://huggingface.co/buckets/lseyesl/mv_assets/tree/blender_models) 下载所选的一包。私有桶使用环境中的 `HF_TOKEN`。也可从下方官方页面取得相同版本的 ZIP。保留解压目录层级以便 Snow、Rain 找到相邻的 `textures/`。Rain v3.3 包内的文件名为 `rain_v3.2.blend`。

制作资产只追加所需集合。需要完整 rig 时，优先在原件的任务副本中观察原生控制器。用 Blender 4.5 的 Python 检查 Snow 手势时，给 `RIG-Snow.animation_data` 设置对应 Action、其第一项 `action_slot`，再跳到动作起始帧。Ellie 的姿势在其原生 rig 上应用。记录姿势名、视角以及目标角色对应的控制器，在目标模型上重摆并按相同视角检查轮廓、体积与穿插。[手势验收](../../acceptance/hand-poses.md) · [关节修形验收](../../acceptance/joint-correctives.md)

## 来源与授权

| 版本 | 来源与复用说明 |
|---|---|
| Human Base Meshes v1.4.1 | Blender Studio 与 Blender 社区，包内 README 标明 CC0。仓库身体子集和对照图由此派生。[Blender 官方资产](https://www.blender.org/download/demo-files/#assets) |
| Snow v4.2 | Snow Rig (CC) Blender Foundation &#124; studio.blender.org，CC BY 4.0。[Snow 官方页](https://studio.blender.org/characters/snow/v4/) |
| Rain v3.3 | Blender Studio，CC BY 4.0。原件含制作说明 `ReadMe.txt`。[Rain 官方页](https://studio.blender.org/characters/rain/v3/) |
| Ellie Pose Library v2.0.0 | Blender Studio，包内 `README Animation` 和 `README Pose Library` 标明 CC BY。[Blender 官方示例](https://www.blender.org/download/demo-files/) |

分发 CC BY 资产或其衍生模型时，随模型记录作品名、来源、署名、许可和改动。人体子集可通过 [构建脚本](../../../scripts/build_human_base_library.py) 从完整 human 包重新生成。脚本将身体库和资产分类文件写入同一目录。如果目录已有分类文件，需包含随库提供的分类定义。

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python "$SKILL/scripts/build_human_base_library.py" -- \
  ./references/human/human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend ./Human-Base-Bodies.blend
```
