# GNM Body V4 整身基模与 Blender 绑定（实验）

<a id="body-base-workflow"></a>

## 选择工作身体

- 根据[文字设计、已审图片或对齐的三维参考](../../modeling-inputs.md)检查头身比、关节位置、掌指数量和体块连接。写实、半写实及保留人体结构的纸模、低模优先使用 [GNM Body Preview](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/README_BODY.md)。原生头、眼、口腔、双手与身体在同一模型内。无需另接头或追加手部。
- 用户指定的身体优先。已有角色局部返修保留原身体、权重、驱动器和表情，先做副本。独立头像、换头对照走 [GNM Head](gnm-parameters.md)。Body 与 Head 的身份向量不可互抄。
- 需要精确曲面分件时见 [DollKit](dollkit.md)。沿用已有身体和绑定，选择程序化分件不改变原生头身手能力。
- 夸张比例和风格化分件按[角色选型](character-method-selection.md)先试 DollKit。贴片脸、机械关节等局部可按设计直接建模。Q 版角色仍保留人体关节且需要复用动作时，可先试 Body 骨长与关节范围，独立卡通头模、发型和外衣见 [GNM 与 TripoSG 分件流程](gnm-triposg.md)。无合适权重或依赖时说明缺口，沿用用户提供的可用来源或按设计自建。用户明确要求 Body 时不把替代物当作 Body 交付。
- 完整人体先保存未经风格化的初始身体，后续工作使用副本。在计划中将 full_body_module 指向身体模块，method 取 reuse，source_snapshot 写入真实的原始身体文件路径，包括自建完整身体的冻结版本。分件练习偶等例外见[粗模要求](../../acceptance/blockout.md#covered-limbs)。

## 生成与调整

使用独立 Python 3.12 环境和 NumPy，参考组合为 NumPy 1.26.4 与 [GNM 源码 69a73d4](https://github.com/google/GNM/tree/69a73d4e70c0daacdb2af9e71cc8e52260868781)。若已具备 NumPy 后端依赖，可仅为宿主命令设置 PYTHONPATH 指向该源码根目录。保留现有 Head 环境。使用可信的[官方 V4.0 Body 权重](https://huggingface.co/google/gnm-v4/blob/main/v4_0/gnm_body.npz)，[宿主脚本](../../../scripts/gnm_body.py)校验固定 SHA-256。脚本不会联网或自动安装。

在任务目录先写计划草案，填写实际身体对象名（脚本默认为 `Body`）和预期快照路径。首次验证计划前完成以下预处理，成功后冻结快照。粗模第一步只在副本上加载和拟合。自建或指定身体也须在加载计划之前保存真实来源；迁移旧计划参见[来源检查](../../acceptance/blockout.md)。

设置 SKILL 为技能绝对路径，PY 为宿主 Python，WEIGHTS 为本地 gnm_body.npz。仅用[导入器](../../../scripts/gnm_body_rig.py)处理本次可信输出，独立后台进程将清空临时场景。只看 google-gnm 版本号无法区分早期 Head 和 Body。以下两种环境任选一种，均使用新宿主进程。

```bash
# 已安装支持 Body 的版本
"$PY" -c 'from gnm.shape import gnm_numpy as g; print(g.__file__, g.GNMVariant.BODY)'
```

若仍使用旧 Head 环境，将 GNM_SRC 指向上述固定提交的源码根目录。只对宿主命令加入该路径，保留原有安装。

```bash
PYTHONPATH="$GNM_SRC" "$PY" -c 'from gnm.shape import gnm_numpy as g; print(g.__file__, g.GNMVariant.BODY)'
```

确认模块路径后运行下列命令。安装版可去掉 PYTHONPATH 前缀。默认生成中性 A 姿态，调参时在宿主命令末尾追加 `--config body.json`。各候选使用全新输出目录，计划中的路径相对计划文件所在目录。

```bash
mkdir -p snapshots
PYTHONPATH="${GNM_SRC:-${PYTHONPATH:-}}" "$PY" "$SKILL/scripts/gnm_body.py" "$WEIGHTS" snapshots/body.npz
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python "$SKILL/scripts/gnm_body_rig.py" -- snapshots/body.npz snapshots/body.blend
```

body.json 示例，所有系数仅用于示范。仅做静态基模时省略 frames。

```json
{
  "identity": {"skel_left_knee": 0.04, "skel_right_knee": 0.04, "body_000": 0.3, "face_000": 0.5, "hand_000": 0.2},
  "fps": 24,
  "frames": [
    {},
    {"rotations": {"left_elbow": [-0.2, 0, 0]}, "translation": [0.01, 0, 0]}
  ]
}
```

1. 文字原创先定目标尺寸与中立姿势，三维参考先对齐锚点，图片拟合先校准全身正侧图的镜头、尺度和姿势。按 model.identity_names 选参数，skel_* 是相对骨长增量，0.04 表示该段加长 4%。先匹配肩髋、躯干、四肢和关节高度，再调整 body_*。每次改变体型须重新计算同身份的绑定关节。
2. 冻结身体后按设计比例或三维测量值（图片拟合先查[头部参考](../../reference-preparation.md#head-reference)）微调 face_*、eyes_* 和 teeth_*，用 hand_* 调双手共享形态，复查腕口、掌宽、指长和侧影。这些统计分量会耦合多处形体。按参考约束逐轮比较实际结果，脚本不从图片自动估计系数。调整脸部时回查颈肩及眼睑覆盖。
3. 使用[多候选快照](../../model-trials.md)的同机位原则审阅。记录来源、配置、工作对象、头颈、躯干骨盆和四肢的派生关系。保存无衣正侧视图和关节斜视图，检查双手和鞋内脚部。先验收身体，再据实际截面制作服装、鞋、头发和配饰。减面、重拓扑只改派生副本，重查 UV、权重和动作。

<a id="body-motion"></a>

## 动作与回读

frames 从第 1 帧连续采样。每帧独立，缺省量为零。rotations 按 model.joint_names 填父级相对旋转，以 GNM 静止世界轴表达轴角向量（弧度），脚本转换到模型骨轴。translation 是 GNM 米制整体位移，Y 向上，导入时转为 Blender Z 向上。长动作分段处理，宿主为每帧保存核对用顶点。改变体型时不要沿用旧的静止骨架。

- Body 使用 37,105 顶点、37,000 原生四边面和逐角 UDIM。region. 前缀组代表区域成员，与蒙皮组分开。64 个原生关节中，54 个在 Controls 中支持 FK，其余 10 个指尖 `*_4` 在隐藏的 Fingertip markers 集合内，只作定位。弯指驱动 `*_1` 至 `*_3`，指尖非零旋转会被拒绝。另有 24 个扭转辅助骨和 4 个分离大臂、大腿扭转的变形骨，共 92 骨、88 组权重中有 78 组非空。保持控制骨四元数模式和驱动器。非零姿态或位移生成 Action。面部表情、IK、视频追踪及引擎烘焙不在此转换范围内。
- 必须核对退出码及对应的 body.check.json 中 passed 为 true。重开后检查面序、逐角 UV、蒙皮、驱动器与每帧求值坐标。普通 FK 沿相邻四元数的短弧插值，重开后另查半帧是否有异常旋转。扭转驱动依赖旋转符号，遇到跨分支或奇异姿态时按错误帧展开源轴角或补中间姿态，不能仅翻转四元数符号。整数帧顶点最大偏差须低于 0.01 毫米。失败文件留作诊断，禁止直接交付。中性单帧不能证明动态结果。按[角色交付](../../character-delivery.md)独立检查目标姿势、扭腕、握持、肩髋和关节极值。特别检查大角度弯曲的体积损失和穿插。驱动器和控制骨在导出后须另验。
- 面向单顶点最多四骨影响的引擎，先读报告的 vertices_over_four 与 max_influences。V4.0 原始权重有 544 点超过四骨，最多六骨。仅在导出副本裁剪、归一化，复测关节极值和实际回读，保留原生权重。

已确认原生身体适合造型，且需要纸模交领宽袖、发髻、头饰或鞋履时，先冻结无衣饰快照，再按[衣饰与动作检查](wardrobe.md)处理。
