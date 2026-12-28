---
name: blender-python-modeling
description: "通过可复现的 Python（`bpy`）脚本创建、检查或修改 Blender 模型与场景。实时场景使用 MCP，获准离线运行的独立文件可使用 CLI。支持 DollKit 多视图角色、程序化曲面与模块化换装。支持纯文字原创建模、图片还原和三维模型参考拟合。适用于参考图分析、建模、UV、贴图烘焙、材质、几何节点、场景搭建、绑定、动画、物理、灯光、渲染合成、`.blend` 文件编辑和资产导出。配方以 Blender 4.5 LTS 为测试基线，版本相关接口需在实际运行的 4.x 或 5.x 版本中核验。其他数字内容制作软件、Blender 本体安装及纯二维生图需求另选相应流程。"
---

<a id="blender-python-modeling"></a>

# 使用 Python 在 Blender 中建模

<a id="decision-workflow"></a>

## 任务判断

遵守用户指定与禁用的方法、原件保护、授权及下游契约。先分清已有资产、设计来源和交付格式，再按部件选方法。简单物体可直接用 bpy，不额外写计划。

1. **已有绑定优先保留**。只加动作直接读 [continuous-action](../continuous-action/SKILL.md#motion-source)，保留模型。局部返修先在[副本诊断](references/scene-diagnosis.md)，锁定骨架、权重、表情及静姿。整片委派先接收导演时窗和相机，按[角色交接](references/character-delivery.md)核实通道。
2. **按[设计来源](references/modeling-inputs.md)约束几何**。文字原创直接构造；三维参考先对齐姿势尺度、测截面，复核原绑定；图片还原保留原图，按[整体与局部分析](references/reference-image-analysis.md#visual-brief)量测。单图预览限可见范围，缺指定原图先补图。正式整模按[参考准备](references/reference-preparation.md)补齐视图并审阅推定面。
   对正交多视图整模，先按[量测与返修](references/reference-image-analysis.md#projection-feedback)执行 prepare 并核对遮罩，首版与返修后执行 check。优先用[构建与复测](references/reference-image-analysis.md#revision-loop)自动绑定每版，逐项处理反馈并复查退步。关键局部先[登记部件](references/reference-image-analysis.md#registered-parts)，各版传 --parts，核对缺件、遮挡与形状。分层角色有明确层序时按[衣层与动作复测](references/reference-image-analysis.md#layer-feedback)登记 --layers，先处理明显穿帮和动作失效。
3. **按下表进入实施**。新角色先读[宿主与部件选型](references/procedures/characters/character-method-selection.md)。只加载命中的流程。已有指定宿主时仅为新增件选择后端。

| 当前约束 | 第一项实际操作 |
|---|---|
| 多视图风格化角色，夸张比例、分层衣装、分件或机械关节主导造型，即使只需简单动作 | [DollKit](references/procedures/characters/dollkit.md#first-part) 从真实截面生成躯干或衣层，遇到扁面、前后异深或分片衣装优先实作[非椭圆截面与衣片](references/procedures/characters/dollkit.md#fitted-panels)，保留在工程中。刚性机械件可另用 bpy |
| 人体关节适配，需原生面手、标准动作或体型变体 | [GNM Body V4](references/procedures/characters/character-references.md#body-base-workflow) 生成或复用已核实的原生身体、蒙皮和骨架，先试目标极姿 |
| 独立写实头像或局部身份拟合 | [GNM Head](references/procedures/characters/gnm-parameters.md) 求值中性头并保留拟合对照。整身 Body 用自身脸部参数 |
| 新建车轮、带孔容器及连接件 | [轮辋与辐条](references/procedures/vehicles/wheel-construction.md) 先验贯通轮廓，需转动再验[轮轴](references/procedures/vehicles/wheel-motion.md)；[容器与连接](references/procedures/modeling/containers-and-connections.md) 检查腔、底、接缝及装配净空 |

**选中后执行**。用户指定的后端缺条件时报告阻塞，不静默替换。自动选中的专业后端先用目标部件实作，记录入口、生成对象和验收结果。只有依赖不可用、约束冲突或实测不适配时才改道，保留原因及替代检查。阅读、导入、空跑或手写同名算法均不能算作实际使用。程序化流程按结构与用途验收，无需为计数导入库。

<a id="core-contract"></a>

## 执行与验证

- 将脚本保存为 .py。实时场景按 [MCP 顺序](references/mcp-workflow.md#required-order) 先 get_addon_status、get_scene_info。获准离线时在任务副本使用 Blender CLI。按[工作区](references/production-workspace.md)保护原件，核对[版本兼容性](references/compatibility.md)。宿主依赖隔离，未经授权不装包。
- 复杂新建或主要形体修改先过[粗模验收](references/modeling-stages.md#blockout-before-refinement)，按实际渲染对照；返修保留[已审快照](references/model-trials.md)，同机位复看局部及整体。动作核对[中间帧和极值](references/shot-checks.md)。按[验证](references/verification.md)及[导出](references/export-and-packaging.md)要求重开交付件。

<a id="production-repair-routes"></a>
<a id="content-routing"></a>

## 按需查阅

[专业资源触发表](references/task-directory.md)、[常见修复流程](references/task-directory.md#production-repair-routes)、[建模与场景资料](references/task-directory.md#content-routing)、[完整执行约定](references/task-directory.md#core-contract)。不确定时查[方案选择](references/procedure-selection.md)与[知识索引](knowledge.json)。

<a id="completion-report"></a>

## 完成报告

报告实际文件、所用方法、检查结果、推断与未验证项。正式图片整模按[完整清单](references/task-directory.md#completion-report)和[还原验收](references/fidelity-and-completion.md)交付，只有 `ready_to_claim_complete: true` 且参考对比和渲染审阅通过才能称为完成。
