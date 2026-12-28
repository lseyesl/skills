# 建模专项资料与完整执行约定

从[任务判断](../SKILL.md#decision-workflow)进入，按需查表。角色选择以[宿主与部件选型](procedures/characters/character-method-selection.md)为准。

## 专业资源触发表

按当前问题选用对应资源。涉及多个部位时复用已核实的参考。

| 触发条件 | 资源与检查重点 |
|---|---|
| 新建角色、宿主选择或混合建模 | [按宿主和部件选型](procedures/characters/character-method-selection.md)，保留指定角色与已有绑定，单一骨架配多种造型来源 |
| 指定 DollKit、多视图夸张角色、Q 版分件或精确换装 | [DollKit 程序化建模](procedures/characters/dollkit.md)（实验）。按角色选型在目标部件实作；既有 GNM 身体仅接入目标件。执行[分件和动作复验](acceptance/dollkit.md) |
| 新建或整身重制类人角色 | [GNM Body V4 选型、生成和原生绑定](procedures/characters/character-references.md#body-base-workflow)。比例和关节适合时优先统一头身手。夸张多视图分件先走 DollKit，非人体结构按部件选择，指定资产与已有绑定优先 |
| 按图片精修面部、近景或还原角色身份 | 标点和拟合前先[检查头部参考](reference-preparation.md#head-reference)。清晰则复用，不足且获准时调用 concept-multiview-sheet 补独立特写并审图 |
| 已有角色换头、头身焊接、重复耳朵或颈部、眉须或发型走样、脖子发黑、后颈突出 | 先查[原造型保留与头颈返修](procedures/characters/head-integration.md)，核对共用顶点和形态键。按症状[排查发际线漏底、头颈色差与动态自交](procedures/characters/head-integration.md#seam-review) |
| 新建或大改角色头部、还原人脸、捏脸后仍不像 | 按设计来源确定比例和视角，再[判断头部结构](procedures/characters/head-modeling.md)。整身 Body 用自身 `face_*` 残差，独立头像或已有角色局部返修优先 [GNM Head 拟合](procedures/characters/gnm-parameters.md)，贴片五官直接建模。复验实际工作网格 |
| 五官线条、接缝或斜视折面受缩图影响 | [多尺度局部复测](local-feature-review.md#多尺度局部复测)，复查原尺寸和放大后的轮廓及内部差异 |
| VR 手部提取、第一人称袖管、手部减面合批或握持穿模 | [GNM VR 手部和衣袖](procedures/characters/gnm-vr-hands.md)（实验），先校准握姿再保护接触区，复核引擎蒙皮、画面与开销 |
| 独立手部、握持或手指弯曲 | 整身用原生双手，独立造型查[手部建模](procedures/characters/hand-construction.md)，权重和握持查[手部形变](procedures/characters/hand-deformation.md) |
| GNM Head 批量表情、游戏形态键 | [V4 OpenXR 形态键](procedures/characters/gnm-parameters.md#batch-keys)，按中性拓扑生成，绑定与引擎回读另验 |
| GNM Head 低多边形手绘脸、保留形态键减面 | [风格化与逐通道验证](procedures/characters/gnm-parameters.md#facets)，统一中性网格与表情索引 |
| 摆姿、扭转或肩腋变形 | [Body 姿态输入](procedures/characters/character-references.md#body-motion)及[关节修形](procedures/characters/joint-correctives.md)，回读实际变形网格 |
| GNM Body 纸模衣饰与动作检查 | [按身体截面制作交领、宽袖、褶裙、高髻、发饰与鞋履](procedures/characters/wardrobe.md)，在原生绑定副本上生成，回读后逐帧筛查接触（实验） |
| GNM 身体配合 ComfyUI TripoSG 生成衣服、头发，或生成件碎裂、抬臂带起腰带 | [分件生成、试穿、绑定和动画回读](procedures/characters/gnm-triposg.md)（实验）。先确认关节可用，再按部件决定沿用网格或按截面重建。单视图仅验可见面，遮罩后仍查碰撞 |
| 已绑定 NPC 的模块化服装、体型适配、遮挡裁面、合并导出、辅助骨骼、动态垂坠或动作穿模 | [GNM 服装与动作检查](procedures/characters/gnm-wardrobe.md)，调用 Blender 辅助骨、动作烘焙与 BVH 脚本，可选 Godot 蒙皮检测（实验） |
| GNM 参数化 NPC、脸型与体型变体 | [整身身份参数](procedures/characters/gnm-parameters.md#npc)，在已适配骨架的角色副本上同步网格、形态键和静置骨骼 |
| 缺少控制视图、需补 A/T 姿势或隐藏结构 | [多视图设计](../../concept-multiview-sheet/SKILL.md)，生成的隐藏面标为推定 |
| 人形动作、步态、站定重建、腕指或握点 | [选择动作来源](../../continuous-action/SKILL.md#motion-source)，依[宿主交付](character-delivery.md)保留已有骨架，多角度检查沿用同一时刻，回读实际换装 |

<a id="core-contract"></a>

## 执行约定

- 将可复用的代码保存在 `.py` 文件。已有项目沿用其脚本布局，新项目使用 `scripts/blender/<task-name>.py`。
- 实时场景与视口操作使用已配置的 `ahujasid/mcp-for-blender` 提供的 `mcp__blender__*` 工具。其他实现的同名工具不保证兼容。
- 修改实时场景前依次调用 `get_addon_status` 和 `get_scene_info`。按 [MCP 工作流](mcp-workflow.md#required-order) 核对请求字段与授权，保护凭证及隐私。
- 新建模型使用 [制作工作区](production-workspace.md)，在任务专属空场景中移除或避开默认立方体、相机和灯光，按需创建参考与摄影棚。编辑已有场景时保留用户数据。生成对象需有稳定的归属标记，仅替换目标模块，不得因重复运行而覆盖用户的 `.blend`。
- 多方案试改或高风险返修先冻结已审版，按[建模候选与快照回退](model-trials.md)隔离试改、保护网格、同机位审图。仅将通过审阅的版本作为下轮输入。
- 优先使用 `bpy.data`、`bmesh` 和直接属性赋值。只有数据 API 缺少合适方法时才使用 `bpy.ops`，并显式设置模式、活动对象、选择、区域及上下文覆盖。
- 在运行时核对 Blender 版本、RNA 属性、枚举标识、节点插口和操作器签名。不确定或受版本影响时查询 `bpy_api_lookup` 或 `describe_node_type`。
- Blender 4.5.12 LTS 是已测试基线。使用依赖版本的功能前查阅 [版本兼容性](compatibility.md)，并核实当前 4.x 或 5.x 环境。
- 宿主侧参考图工具使用本技能的 uv 项目（`uv run --project <skill-dir> ...`）。不要向 Blender 自带或用户全局 Python 安装 OpenCV、NumPy。
- 核验受影响的数据和实际外观。动作检查静止与极值，交付文件重开核对。未执行的脚本或未核验的结果如实标明。

<a id="production-repair-routes"></a>

## 常见修复流程

扫描或生成网格的修复见 [网格修复](procedures/modeling/generated-mesh-recovery.md) 和 [数据传递](procedures/modeling/data-transfer-repair.md)。基础绑定诊断后可使用 [关节校正](procedures/characters/joint-correctives.md)。表面与模拟问题分别查 [法线烘焙修复](procedures/surfacing/normal-bake-repair.md) 或 [布料接触修复](procedures/simulation/cloth-collision-repair.md)；交付阶段可查 [glTF验证](procedures/delivery/gltf-validation.md) 和 [实时优化](procedures/delivery/realtime-optimization.md)。

每条流程都说明输入、适用条件、诊断与独立验收。资料来源和适用边界见 [制作资料来源](sources/production-sources.md)。按需阅读，避免静默安装可选插件；实际任务和视觉证据确定适用范围前，这些流程保持实验状态。

<a id="content-routing"></a>

## 按任务查阅资料

只读取当前请求需要的参考：

| 任务 | 参考资料 |
|---|---|
| 折纸、软黏土、手捏橡皮泥或混合风格 | [blender-styles](../../blender-styles/SKILL.md)，然后查阅选定的 `styles/<id>/STYLE.md` |
| 图片、照片、线稿或多视图还原 | [整体与局部分析](reference-image-analysis.md#visual-brief)，精确角色拟合见[五官几何](procedures/characters/facial-feature-fitting.md) |
| 网格、曲线、硬表面、重复或有机形体 | [references/modeling-recipes.md](modeling-recipes.md) |
| UV 展开、纹素密度、光照贴图 UV、UDIM 或烘焙 | [references/uv-and-texture-baking.md](uv-and-texture-baking.md) |
| PBR、程序材质或几何节点 | [references/materials-and-nodes.md](materials-and-nodes.md) |
| 中模半写实半国画树木、叶簇风动、树木 LOD 跳变与预烘焙 | [风格化树木制作与实时验证](procedures/modeling/stylized-trees.md) |
| 重拓扑、面数、LOD、碰撞网格或引擎命名 | [references/game-assets.md](game-assets.md) |
| 相机、棚拍灯光、世界环境和渲染设置 | [references/scene-lighting-rendering.md](scene-lighting-rendering.md) |
| 渲染通道、Cryptomatte、降噪、合成或多层 EXR | [references/compositing-and-passes.md](compositing-and-passes.md) |
| 关键帧、约束、驱动器、骨架 | [references/animation-and-rigging.md](animation-and-rigging.md) |
| 蒙皮权重、形变绑定、形态键、根运动或角色导出 | [references/character-delivery.md](character-delivery.md) |
| 刚体、布料、流体、软体、力场或缓存 | [references/physics-and-simulation.md](physics-and-simulation.md) |
| 资产浏览器、复用资产、链接或追加库及库覆盖 | [references/asset-libraries.md](asset-libraries.md) |
| 静帧、动画、游戏资产、3D 打印或目标选择 | [references/output-targets.md](output-targets.md) |
| 保存、GLB/glTF、FBX、OBJ、STL、打包或回读 | [references/export-and-packaging.md](export-and-packaging.md) |
| Blender 版本或 API 差异 | [references/compatibility.md](compatibility.md) |

以下通用资料也适用：

- 工具顺序、本地 MCP 工具名、连接失败及分步执行，见 [MCP工作流程](mcp-workflow.md)。
- 幂等性、上下文安全、变换、命名与性能，见 [Python建模](python-modeling.md)。
- 结构、几何、视觉、渲染、保存和导出检查，见 [验收验证](verification.md)。

<a id="completion-report"></a>

## 完成报告

先报告实际产物、检查结果、局限和未验证项。快速任务只声明预览范围，标准任务说明对应验收结果。正式交付报告选用的知识条目 ID、诊断依据、基线与回归结果、脚本路径、场景修改、已运行的验证，以及 `.blend`、渲染图和导出文件路径。正式图片参考整模还须给出参考集合、校准与对比证据、目标阶段、必需模块数及匹配、简化、粗模、缺失数量和用户允许的每项简化。台账覆盖率不能解释为图像相似度或实测还原精度。说明已排除的 AI 伪影、推定修正，以及影响尺度、拓扑、材质或还原度的假设和未决事项。区分实机验证与仅写脚本；涉及正式图片参考还原时，只有 `ready_to_claim_complete: true` 且参考对比和渲染审阅通过后，才能称为完成。
