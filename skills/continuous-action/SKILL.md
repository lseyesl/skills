---
name: continuous-action
description: "编排、重建、迁移和修复角色动作。支持原地挥手、点头、移重心、走跑跳、眼神与握持目标、Ajian Motion（阿笺）、Mixamo、控制器、JSON/BVH、Blender 烘焙及项目关键帧和精灵图。只写分镜、静态建模或只审片时不生成动作。"
---

<a id="continuous-action"></a>

# 连续角色动作

先确认交付物、已有角色和动作、允许及禁止的来源。只写分镜交导演，只评节奏交动画审查，只修眼球节点或蒙皮交建模，皮影和二维分件沿用对应制作流程。上述任务到对应交付物为止。单独交动作数据不要求角色或镜头。

<a id="motion-source"></a>

## 每个片段选一个动作来源

用户指定和排除优先。按表自上而下匹配，只读所选分支。多段分别选择，记录时长、角色自身左右、支撑脚、接触点和根位移归属。缺少必要输入时说明缺口，继续独立部分，不静默换源。

| 需求或输入 | 下一步 |
|---|---|
| 转换或诊断已有 Ajian JSON | [导入、重建与检查](references/ajian-motion.md#source)，移动轨迹禁止站定重建 |
| 项目 Action、获准 FBX/BVH 或控制器已有动作 | 同骨架直接复用，跨比例或脚滑走[重定向](references/retargeting.md)。仅点名 Mixamo 或确需补充参考时看[候选与交接](references/pose-references.md#mixamo) |
| 双脚固定且需要关键姿势补间 | [站定重建](references/ajian-motion.md#source)，保留原始输入和接触时刻 |
| 跳跃、精确腿长步幅、短腿控制器 | [程序步态](references/retargeting.md)，在实际支撑面复测 |
| 新编挥手、点头、移重心、先看再抬手、直线走跑 JSON | [Ajian Motion 事件与走跑](references/ajian-motion.md#source)（实验）。只有需要比较时才与程序步态在同宿主同距离对照 |
| 指定演员表演、复杂翻滚或双人互动 | 保留获准参考，按项目手工打关键帧，分别验证接触和交接 |

<a id="workflow"></a>

## 按交付物停在对应阶段

整片中的三维动作必须在实际角色上重开回读，按[角色校准与复验](references/motion-delivery.md#fit)检查脚锁、手掌轮廓、眼神和次级运动，输出对应镜头的检查报告。动作源单独交付时只报告源级结论。

1. **源动作**。记录来源和版本、时间、事件、根位移、告警及复看结论。模板注明复用。单独交 JSON/BVH 到此结束，注明格式损失。
2. **角色动作**。写入前先看[现有宿主](references/retargeting.md#character-host)，锁定 GNM、DollKit 或混合角色的骨架、服装和表情。已有控制器优先用项目约束调整眼轴、握点和片段衔接。选用 Ajian 时按需做[视线、握持与拼接](references/ajian-motion.md#targets)，头转不代表眼睛对焦。按[回读与交付](references/motion-delivery.md)检查实际文件、换装、循环或游戏导出。
3. **镜头**。在最终机位原速复看动作可读性、遮挡和切点。技术通过不能代替镜头签收。只修失败阶段及受影响的下游结果。

<a id="commands"></a>
<a id="image-generation-contract"></a>

## 项目参考帧与精灵图

仅需姿势时对照已审姿态。需要 PNG 时按[项目阶段表和渲染命令](references/pose-references.md#render)采样，禁止等距替代事件。只交参考帧无需生图。生成精灵时逐帧传入对应的已验证 PNG，复核前后关系、原色、时长和循环接缝。
