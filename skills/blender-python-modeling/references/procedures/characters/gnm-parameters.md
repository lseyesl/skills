# GNM Head 原生参数与正面拟合（实验）

先按[头部方法选择](head-modeling.md)确认适用性。只借用少量截面时可直接读取基础头模。需要人物身份时，先在 GNM 原生参数空间生成、比较和冻结基础模型，再决定是否修改顶点。贴片角色跳过本流程。

## 参考人脸还原与返修

适用于独立写实、半写实头像及已有角色身份返修。整身 [GNM Body](character-references.md#body-base-workflow) 在自身参数空间调整，不能直接套用本页 Head 系数或脚本。整身角色先按[头身衔接](head-modeling.md#head-body-integration)保留身体来源。先对齐相机、表情与姿势，按[锚点核对](../../reference-fitting/workflow.md#landmark-audit-and-independent-checks)区分投影、标点与真实几何偏差。确认身份结构偏差后，优先执行下方原生拟合。仅有视角、表情、材质或绑定问题时修正对应原因。

有旧模型时，除 A/B/C 外还须保留实际旧脸作为比较基线。按[固定视角](../../local-feature-review.md#visual-acceptance-by-view)比较原图、旧脸、候选与接回身体的白模，按各自拓扑重新定位同名特征。先看未标记图，再看留出误差。保持已验收的侧影、眼睑包覆、唇线和表情。只有目标差异缩小且保护项通过时才采用相应改动。仅训练误差下降或通用预览好看时，不替换旧脸。

标点前完成[头部参考检查](../../reference-preparation.md#head-reference)。选择已审的近正面中性图，在 `image` 和 `image_sha256` 中绑定实际标点文件，按该文件的原生坐标重标 `points`，另存原图对应关系。不能把全身像素直接抄到特写，也不能把侧面、斜面或不同文件坐标拼进同一次正面拟合。补图仅能在已审范围内作为设计约束。其留出点只检验对该图的拟合，另回原图或独立可信视角检查身份。若约定表情不适合中性拟合，保留原表情要求，改用合适的参考或方法。

## 运行边界

- [宿主脚本](../../../scripts/gnm_head.py)针对 [Google GNM Head](https://github.com/google/GNM/tree/main/gnm/shape) V4.0，参考版本 90ba15b。用独立 Python 3.12 环境安装锁定版本的 google-gnm 和 NumPy，指定可信的本地官方 head 权重。不要向 Blender 内置 Python 安装推理依赖。
- 自定义拟合只支持近正面、中性、弱透视的点对应。先检查目标、可见性、视角和比例。明显侧转、透视或夸张表情先校准，或另用合适的相机和姿态拟合。不要靠身份系数吸收视角。标注来自人工或另行验证的检测结果，脚本不会自动读图找点。
- 设计目标写成具名点及投影距离。例如眼宽由同侧内外眼角约束，嘴宽由两侧口角约束，下颌由可辨轮廓约束。调整配置中对应点再求解。身份基底是耦合的统计方向，不能把某一维当成鼻宽滑块。无法对应的印刷装饰留到风格化副本。

## 输入和调用

以下 JSON 仅示意字段。把散列、图像和所有点替换为本次核验的数据。点值依次为当前权重的零基顶点编号、左上原点 x 和向下 y 像素、用途。至少三个非共线 fit 点和一个不同的 check 点，分布覆盖多个部位。事先冻结留出点，不参与候选选择、调参或早停。使用已观察的留出结果修改方案后，原留出点只作回归。

```json
{
  "image": "front.png",
  "image_sha256": "替换为原图哈希",
  "weights_sha256": "替换为权重哈希",
  "points": {
    "mouth_left": [10701, 186, 250, "fit"],
    "mouth_right": [4573, 214, 250, "fit"],
    "chin": [12342, 200, 280, "fit"],
    "nose": [12296, 200, 232, "check"]
  },
  "seed": 23,
  "semantic": {"gender": "FEMALE", "ethnicity": "ASIAN", "count": 4},
  "expression": "HAPPY",
  "steps": 30,
  "regularization": 1.5,
  "radius": 2.5
}
```

语义标签只在有明确角色设定时选用。可删除 semantic 从平均头开始，或用 identity 数组传入已有系数。expression 可替换为 expression_vector 数组，rotations 为各关节轴角数组，translation 为三维向量。维数按实际模型检查，未指定的姿态与表情为零。示例的迭代预算、正则强度和相对初始身份的 L2 半径是实验起点，按标注尺度和可接受形变预先设定。

在本 Skill 目录下，分别用已配置的宿主环境和 Blender CLI。两个输出目录都须是新路径，输入和输出放在任务工作区。

```sh
python scripts/gnm_head.py --weights "$WEIGHTS" --config "$CONFIG" --output "$RUN/native"
"$BLENDER" -b --factory-startup --python-exit-code 1 -P scripts/gnm_preview.py -- "$RUN/native" "$RUN/preview"
```

1. A 为零身份，B 保留全部语义候选并按 fit 点均方根距离选取，或使用指定身份。未指定初值时 B 与 A 相同。记录种子、实际系数、依赖版本、权重和参考哈希。
2. C 交替求正交统一缩放与平移、带正则和半径限制的身份增量。只求中性身份，不改网格。检查 scores.json 中的误差、迭代历史与个别点。每组评分单独对齐，渲染机位固定。若眼口失真、下颌收缩、牙齿穿出或留出退化，保留失败结果并回到可用基线，另立实验调整约束或改选直接建模。
3. 可选 D 仅在明确选择 [Prediction](https://github.com/google/GNM/tree/main/gnm/prediction)、兼容环境已安装 predict 依赖且允许下载权重时，给第一条命令加 `--predict`。从单张图检测单脸并调用官方 GMR，prediction.npz 保留原始参数。D 仅以同一中性条件评价预测身份。此分支未经本机验证，未调用官方 Fitter。环境不兼容或定位失败时记录缺口，已生成的 A/B/C 可独立使用。
4. 每个 NPZ 包含原生 identity、expression、rotations、translation、中性与姿态顶点、四边面和逐角 UV。预览脚本只在独立后台空场景运行，保存重开后检查求值顶点、面序、零面积和 UV，输出正面、45°、侧面与 Pose。Pose 是单个求值结果的形态键，需另验实际绑定。预览只用于头部局部检查，不能替代完整角色的参考准备和[粗模验收](../../acceptance/blockout.md)。
5. 对照原图逐项检查可见结构，单图背面只作推定。冻结所选参数、原生网格与证据后按[头部方法选择](head-modeling.md)在副本上增减面和重构。分开报告原生与后处理结果。

<a id="batch-keys"></a>

## 批量表情形态键

从 [Google 官方 V4](https://huggingface.co/google/gnm-v4/tree/main/v4_0) 获取 gnm_openxr_head.npz，保留 Apache 2.0 声明。宿主脚本校验官方摘要，用 NumPy 执行 GNM 的绑定姿态线性叠加。可复用上一步中性候选的 vertices 和 quads。两种变体共享拓扑，身份向量维数不同，禁止直接复用系数。不要传入已减面、重排或带姿态的顶点。

```sh
python scripts/gnm_batch.py "$OPENXR" "$RUN/keys.npz" --neutral "$RUN/native/C.npz" --recipes "$RECIPES"
blender --background --factory-startup --python-exit-code 1 -P scripts/gnm_keys.py -- "$RUN/keys.npz" "$RUN/keys.blend"
```

省略 --neutral 使用平均头，省略 --recipes 展开全部 68 项。配方 JSON 使用具名通道和 0 到 1 的权重，例如 `{"Blink":{"eyes_closed_l":1,"eyes_closed_r":1},"Talk":{"jaw_drop":0.5}}`。名称取自 expression_names。输出包含中性顶点、逐角 UV、四边面、区域权重和相对位移。Blender 重开并核对每个键。组合可能超出自然范围，检查眼睑、唇齿及颈部。交付前在角色绑定和目标引擎复查，视线控制按需另接眼球骨骼。脚本不会打包模型权重。

<a id="facets"></a>
## 低多边形手绘头部与形态键

已有角色换头时，裁切前先划定[原造型保留区域](head-integration.md)，需要连续皮肤时按[头身焊接与形态键重建](head-integration.md#weld)处理。接回后复查发型、眉须和后颈动态轮廓。

1. 保留原版、拟合版及风格版。锁定正交相机、灯光、姿势、材质和渲染器，截取正面、转头及侧面。先匹配发际、颧宽、眼裂、鼻翼、颏形与眉须负形。保留原版特征的不对称。把比例修改同时应用到中性和每个目标，再求相对位移。仅平移局部时可复用位移。眼睑、眼球和口腔要联动。
2. 在局部坐标按部位遮罩叠加线性 RGB 顶点色。用大色块压暗眼窝、太阳穴、胡茬和颧下，提亮鼻梁与颧骨，少量斜笔刷打破对称。避免烘入固定灯光高光。贴面眉须用中性三角面的重心权重插值所有键，保留薄偏移。侧转检查悬浮、穿插。
3. 先划定颈口、接缝和附属件的保护范围，所有数组使用同一个连续顶点序。锁定眼睑、虹膜、唇缘、贴片与颈口。对四边面调用 scripts/gnm_facets.py，单次确定索引。简化成本考虑色差与主要运动方向，输出仍取全部原始键。锁点过多时实际面数可能超过目标。按屏幕大小选预算，单角色近景可先试 7 千三角面。

可选原生依赖仅用于重建。Linux 从 zeux/meshoptimizer 的 v0.25 标签源码编译，只加载可信本地库。运行测试时将 MESHOPT_LIB 设为其绝对路径。

```sh
# https://codeload.github.com/zeux/meshoptimizer/tar.gz/refs/tags/v0.25
# SHA256 68b2fef4e4eaad98e00c657c1e7f8982a7176e61dd7efdeaec67a025b8519be9
g++ -O2 -fPIC -shared src/simplifier.cpp src/allocator.cpp -o libmeshopt.so
```

```python
from gnm_facets import reduce_faces, corner_uv
# xyz, rgb [V,3], delta [V,K,3], locked [V], quads [Q,4], uv [Q,4,2]
ids, tri = reduce_faces(library, xyz, quads, delta, rgb, locked, 7040)
loop_uv = corner_uv(xyz, quads, uv, ids[tri])
xyz, rgb, delta, skin = xyz[ids], rgb[ids], delta[ids], skin[ids]
assert (np.linalg.norm(delta, axis=-1).max(axis=0) > 0).all()
```

4. 以 tri 建网格，按角写 UV。跨缝用最近原面选择 UV，仅为近似，依赖纹理时须检查图集并额外锁缝。多材质先分区处理并锁边。额头、颧面、下颌用平面法线，眼睑和口角局部平滑。写入 Basis 和 xyz + delta[:, k]，保存源文件，导出时禁止再次改变拓扑。
5. 引擎启用顶点色，检查通道名、数目与权重。停用随机眨眼、口型与镜头运动，清零后逐键打满，对照中性帧检查差异区域，口内键需要张口对照。再看半程过渡、闭眼、发音、左右表情和恢复中性。像素变化只证明有响应，另看轮廓、眼白泄漏、唇齿穿插和转头时的切面。

<a id="npc"></a>
## 已绑定角色的脸型和体型变体（实验）

`scripts/gnm_npc.py` 对已经装配 GNM 表情头的完整角色做空间变形。它复用底模的拓扑、UV、权重和造型语言。服装设计、年龄色块及职业道具由项目提供。GNM 原生预测权重无需更改。

每个角色从干净的单用户副本开始。应用对象缩放，确认静置姿势、无动作轨道、相同骨架和骨架空间的 +Z 向上、−Y 向前。服装、头发和配饰先绑定该骨架。标定脚底高度、原始身高、眼线高度和脸部中心 X，使用相同长度单位。当前适合直立人形，眼线约在全高 90%，髋、肩约在 52%、78%，极端比例应先调整分区。Blender 中将本技能 scripts 加入 sys.path 后调用：

```python
from gnm_npc import Identity, bake
shape = Identity(height=1.06, face=.94, jaw=.9, shoulders=.93, stoop=.02)
bake(rig, shape, floor=0., stature=1.7, eye=1.54, center=0.)
```

height、shoulders、waist、hips、depth 调整身高、肩宽、腰宽、胯宽和躯干厚度，stoop 为前倾位移占原身高的比例。face、length、jaw、cheeks、eye_spacing、nose 控制面宽、脸长、下颌、颊部、眼距和鼻部。默认比例 1、前倾 0，范围见 Identity。先单轴微调，再组合。纯数组接口 deform 接收末维 XYZ 的绝对位置，含整组键时先把相对位移加回 Basis。禁止直接把位移向量当顶点变形。

验收时记录参数与底模版本。同机位同光照检查中性脸、侧面和全身，隐藏职业配件并统一材质再看轮廓。逐键检查名称、顺序、有效位移、闭眼和复位，复测转头与张嘴叠加、领口和手持物。改变静置骨长后需单独验证动作重定向、落脚及持物接触。复合参数仍可能造成自交。

<a id="modular-clothes"></a>

## 已绑定 NPC 的模块化服装（实验）

体型与骨架确定后，按 [GNM 模块化服装](gnm-wardrobe.md) 制作衣片、裁面与导出副本，检查辅助骨骼、动态垂坠和穿模。
