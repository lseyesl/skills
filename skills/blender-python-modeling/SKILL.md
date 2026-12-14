---
name: blender-python-modeling
description: "通过可复现的 Python（`bpy`）脚本创建、检查或修改 Blender 模型与场景。实时场景使用 MCP，获准离线运行的独立文件可使用 CLI。适用于参考图分析、建模、UV、贴图烘焙、材质、几何节点、场景搭建、绑定、动画、物理、灯光、渲染合成、`.blend` 文件编辑和资产导出。配方以 Blender 4.5 LTS 为测试基线，版本相关接口需在实际运行的 4.x 或 5.x 版本中核验。其他数字内容制作软件、Blender 本体安装及纯二维生图需求另选相应流程。"
---

<a id="blender-python-modeling"></a>

# 使用 Python 在 Blender 中建模

检查任务场景，运行保存到文件的脚本，然后核验场景结构和外观。实时工作使用 Blender MCP；允许后台运行的独立文件任务可通过 Blender CLI 在任务专属副本上运行同一脚本。

<a id="decision-workflow"></a>

## 任务判断

用户当前指令优先于 Skill 默认流程。遵守授权、原件保护、命名、格式及下游契约。按用途加载资料，以下参考分析方法为实验性。

- 简单物体、造型试验可直接建模。普通场景按构图、姿态、材质和光色概括目标。无需另写长提示词、计划或差异清单。
- 有参考图时保留原图。角色、机械、复杂曲面或高精度还原按[整体与局部分析](references/reference-image-analysis.md#visual-brief)提取关键关系，用实际渲染对照。单图预览只声明可见范围。
- 复杂新建或主要形体修改按[粗模验收](references/modeling-stages.md#blockout-before-refinement)核对比例、连接和用途，再细化。完整人体查[底模选型](references/procedures/characters/character-references.md#body-base-workflow)，分件练习偶可自建。
- 正式参考整模按[参考准备](references/reference-preparation.md)审阅多视图，按[分阶段交付](references/modeling-stages.md#workflow)和[还原验收](references/fidelity-and-completion.md)保留计划、台账和证据。绑定、动画或导出按目标检查，预览升级须补验。
- 已有资产按[场景诊断](references/scene-diagnosis.md)定位。返修复现问题，用[固定视角](references/modeling-stages.md#参考与返修检查)比对局部及受影响的整体；优化先测基线与允许退化范围。可复用合格绑定和已有参考。

方案不明确时查[任务分析](references/task-analysis.md)、[流程选择](references/procedure-selection.md)或[知识索引](knowledge.json)。实时执行见[MCP 工作流](references/mcp-workflow.md)和[脚本加载](references/modeling-stages.md#loading-a-persistent-script-through-mcp)。

## 专业资源触发表

按当前问题选用对应资源。涉及多个部位时复用已核实的参考。

| 触发条件 | 资源与检查重点 |
|---|---|
| 新建或整身重制类人角色 | [Human Base Meshes 身体库](references/procedures/characters/character-references.md#body-base-workflow)，优先用指定的完整参考模型，直接拟合全身网格，验收后再制作服装 |
| 五官线条、接缝或斜视折面受缩图影响 | [多尺度局部复测](references/local-feature-review.md#多尺度局部复测)，复查原尺寸和放大后的轮廓及内部差异 |
| 独立手部、握持或手指弯曲 | [Snow 独立右手网格](assets/hands/README.md)，对照张掌、握拳与分指。弯指修形、权重异常查[手部形变](references/procedures/characters/hand-deformation.md)及 Rain |
| 表情、摆姿或肩腋变形 | [Ellie 原生姿势及完整角色资源](references/procedures/characters/character-references.md)，完整包按需取得 |
| 缺少控制视图、需补 A/T 姿势或隐藏结构 | [多视图设计](../concept-multiview-sheet/SKILL.md)，生成的隐藏面标为推定 |
| 角色步态、转身、坐姿或连续动作 | [动作参考选择](../continuous-action/SKILL.md#motion-source)，内置片段不匹配时可直接参考 Mixamo。多角度检查沿用同一姿势和时刻 |

<a id="core-contract"></a>

## 执行约定

- 将可复用的代码保存在 `.py` 文件。已有项目沿用其脚本布局，新项目使用 `scripts/blender/<task-name>.py`。
- 实时场景与视口操作使用已配置的 `ahujasid/mcp-for-blender` 提供的 `mcp__blender__*` 工具。其他实现的同名工具不保证兼容。
- 修改实时场景前依次调用 `get_addon_status` 和 `get_scene_info`。按 [MCP 工作流](references/mcp-workflow.md#required-order) 核对请求字段与授权，保护凭证及隐私。
- 新建模型使用 [制作工作区](references/production-workspace.md)，在任务专属空场景中移除或避开默认立方体、相机和灯光，按需创建参考与摄影棚。编辑已有场景时保留用户数据。生成对象需有稳定的归属标记，仅替换目标模块，不得因重复运行而覆盖用户的 `.blend`。
- 优先使用 `bpy.data`、`bmesh` 和直接属性赋值。只有数据 API 缺少合适方法时才使用 `bpy.ops`，并显式设置模式、活动对象、选择、区域及上下文覆盖。
- 在运行时核对 Blender 版本、RNA 属性、枚举标识、节点插口和操作器签名。不确定或受版本影响时查询 `bpy_api_lookup` 或 `describe_node_type`。
- Blender 4.5.12 LTS 是已测试基线。使用依赖版本的功能前查阅 [版本兼容性](references/compatibility.md)，并核实当前 4.x 或 5.x 环境。
- 宿主侧参考图工具使用本技能的 uv 项目（`uv run --project <skill-dir> ...`）。不要向 Blender 自带或用户全局 Python 安装 OpenCV、NumPy。
- 核验受影响的数据和实际外观。动作检查静止与极值，交付文件重开核对。未执行的脚本或未核验的结果如实标明。

<a id="production-repair-routes"></a>

## 常见修复流程

扫描或生成网格的修复见 [网格修复](references/procedures/modeling/generated-mesh-recovery.md) 和 [数据传递](references/procedures/modeling/data-transfer-repair.md)。基础绑定诊断后可使用 [关节校正](references/procedures/characters/joint-correctives.md)。表面与模拟问题分别查 [法线烘焙修复](references/procedures/surfacing/normal-bake-repair.md) 或 [布料接触修复](references/procedures/simulation/cloth-collision-repair.md)；交付阶段可查 [glTF验证](references/procedures/delivery/gltf-validation.md) 和 [实时优化](references/procedures/delivery/realtime-optimization.md)。

每条流程都说明输入、适用条件、诊断与独立验收。资料来源和适用边界见 [制作资料来源](references/sources/production-sources.md)。按需阅读，避免静默安装可选插件；实际任务和视觉证据确定适用范围前，这些流程保持实验状态。

<a id="content-routing"></a>

## 按任务查阅资料

只读取当前请求需要的参考：

| 任务 | 参考资料 |
|---|---|
| 折纸、软黏土、手捏橡皮泥或混合风格 | [blender-styles](../blender-styles/SKILL.md)，然后查阅选定的 `styles/<id>/STYLE.md` |
| 图片、照片、线稿或多视图还原 | [整体与局部分析](references/reference-image-analysis.md#visual-brief)，精确角色拟合见[五官几何](references/procedures/characters/facial-feature-fitting.md) |
| 网格、曲线、硬表面、重复或有机形体 | [references/modeling-recipes.md](references/modeling-recipes.md) |
| UV 展开、纹素密度、光照贴图 UV、UDIM 或烘焙 | [references/uv-and-texture-baking.md](references/uv-and-texture-baking.md) |
| PBR、程序材质或几何节点 | [references/materials-and-nodes.md](references/materials-and-nodes.md) |
| 重拓扑、面数、LOD、碰撞网格或引擎命名 | [references/game-assets.md](references/game-assets.md) |
| 相机、棚拍灯光、世界环境和渲染设置 | [references/scene-lighting-rendering.md](references/scene-lighting-rendering.md) |
| 渲染通道、Cryptomatte、降噪、合成或多层 EXR | [references/compositing-and-passes.md](references/compositing-and-passes.md) |
| 关键帧、约束、驱动器、骨架 | [references/animation-and-rigging.md](references/animation-and-rigging.md) |
| 蒙皮权重、形变绑定、形态键、根运动或角色导出 | [references/character-delivery.md](references/character-delivery.md) |
| 刚体、布料、流体、软体、力场或缓存 | [references/physics-and-simulation.md](references/physics-and-simulation.md) |
| 资产浏览器、复用资产、链接或追加库及库覆盖 | [references/asset-libraries.md](references/asset-libraries.md) |
| 静帧、动画、游戏资产、3D 打印或目标选择 | [references/output-targets.md](references/output-targets.md) |
| 保存、GLB/glTF、FBX、OBJ、STL、打包或回读 | [references/export-and-packaging.md](references/export-and-packaging.md) |
| Blender 版本或 API 差异 | [references/compatibility.md](references/compatibility.md) |

以下通用资料也适用：

- 工具顺序、本地 MCP 工具名、连接失败及分步执行，见 [MCP工作流程](references/mcp-workflow.md)。
- 幂等性、上下文安全、变换、命名与性能，见 [Python建模](references/python-modeling.md)。
- 结构、几何、视觉、渲染、保存和导出检查，见 [验收验证](references/verification.md)。

<a id="completion-report"></a>

## 完成报告

先报告实际产物、检查结果、局限和未验证项。快速任务只声明预览范围，标准任务说明对应验收结果。正式交付报告选用的知识条目 ID、诊断依据、基线与回归结果、脚本路径、场景修改、已运行的验证，以及 `.blend`、渲染图和导出文件路径。正式参考整模还须给出参考集合、校准与对比证据、目标阶段、必需模块数及匹配、简化、粗模、缺失数量和用户允许的每项简化。台账覆盖率不能解释为图像相似度或实测还原精度。说明已排除的 AI 伪影、推定修正，以及影响尺度、拓扑、材质或还原度的假设和未决事项。区分实机验证与仅写脚本；涉及正式参考还原时，只有 `ready_to_claim_complete: true` 且参考对比和渲染审阅通过后，才能称为完成。
