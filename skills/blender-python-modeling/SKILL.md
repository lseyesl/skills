---
name: blender-python-modeling
description: "通过可复现的 Python（`bpy`）脚本创建、检查或修改 Blender 模型与场景。实时场景使用 MCP，获准离线运行的独立文件可使用 CLI。适用于参考图分析、建模、UV、贴图烘焙、材质、几何节点、场景搭建、绑定、动画、物理、灯光、渲染合成、`.blend` 文件编辑和资产导出。配方以 Blender 4.5 LTS 为测试基线，版本相关接口需在实际运行的 4.x 或 5.x 版本中核验。其他数字内容制作软件、Blender 本体安装及纯二维生图需求另选相应流程。"
---

<a id="blender-python-modeling"></a>

# 使用 Python 在 Blender 中建模

检查任务场景，运行保存到文件的脚本，然后核验场景结构和外观。实时工作使用 Blender MCP；允许后台运行的独立文件任务可通过 Blender CLI 在任务专属副本上运行同一脚本。

<a id="decision-workflow"></a>

## 任务判断

先判断任务属于创建、检查、修复、优化、动画还是导出。实际制作时阅读 [任务分析](references/task-analysis.md)，涉及已有场景时查[场景诊断](references/scene-diagnosis.md)。需要选择方案时参照 [流程选择](references/procedure-selection.md) 和 [知识索引](knowledge.json) 决定执行路径。可移植脚本 `scripts/knowledge_catalog.py` 可搜索同级已安装技能的清单。缺少事实时先检查现场。

实际创建或修改资产时，在项目的 `task-analysis.json` 或等效记录里写明事实、假设、方法、需保留的数据、基线和验收标准。共用输入只保存一份，各阶段引用相同的源哈希和证据。修复前先重现问题，再用相同镜头、比例和照明拍摄修改前后的局部。优化前先测基线，明确收益与允许的退化范围。局部动画编辑或已有兼容绑定可复用已有资产与参考。新建整模按下文准备参考。

- 参考图与整模创建按[参考建模](references/modeling-stages.md)准备并审阅控制视图。新建完整人形角色沿用 Human Base Meshes 底模和手部参考要求。
- 复杂创建与主要形体修改按[粗模验收](references/modeling-stages.md#blockout-before-refinement)执行，未通过时继续修正。局部返修、纹理与批量渲染按[参考与返修检查](references/modeling-stages.md#参考与返修检查)保留固定视角、标志性细节及跨轮证据。
- 实际建模、恢复与交付按[适用阶段](references/modeling-stages.md#workflow)核对计划、证据、保存及回读。实时连接和启动脚本见 [MCP 工作流](references/mcp-workflow.md)与[脚本加载](references/modeling-stages.md#loading-a-persistent-script-through-mcp)。脚本交付标明是否实际执行。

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
- 每个实质阶段都要验证预期对象、数据和实际视觉结果。按需查阅上述参考与返修检查，保留原件、稳定标识和用户批准边界。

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
| AI 渲染图、照片、线稿或多视图输入 | [references/reference-image-analysis.md](references/reference-image-analysis.md) 和 [references/fidelity-and-completion.md](references/fidelity-and-completion.md) |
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

报告选用的知识条目 ID、诊断依据、基线与回归结果、脚本路径、场景修改、已运行的验证，以及 `.blend`、渲染图和导出文件路径。参考建模还须给出参考集合、校准与对比证据、目标阶段、必需模块数及匹配、简化、粗模、缺失数量和用户允许的每项简化。台账覆盖率不能解释为图像相似度或实测还原精度。说明已排除的 AI 伪影、推定修正，以及影响尺度、拓扑、材质或还原度的假设和未决事项。区分实机验证与仅写脚本；只有 `ready_to_claim_complete: true` 且参考对比和渲染审阅通过后，才能称为完成。
