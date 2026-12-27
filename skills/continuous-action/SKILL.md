---
name: continuous-action
description: "编排、重建、迁移和修复角色动作。支持原地挥手、点头、移重心、走跑跳、眼神与握持目标、Ajian Motion（阿笺）、Mixamo、控制器、JSON/BVH、Blender 烘焙及项目关键帧和精灵图。只写分镜、静态建模或只审片时不生成动作。"
---

<a id="continuous-action"></a>

# 连续角色动作

先看用户要改变什么。已有角色保持原骨架、衣层和可写通道。只交数据不要求模型，只有制作镜头才进入全片交接。

| 当前任务 | 从这里开始 |
|---|---|
| 新编、导入、重建、迁移或转换动作 | [选择来源](#motion-source) |
| 只测画面位移、间距或出框 | [只读量测](references/screen-motion.md)，不改动作 |
| 修正站定挥手的手臂与脚位 | [限定条件与校准](references/wave-fit.md) |
| 已有动作只加眼神、眨眼或跟随 | [表演层](references/performance-layers.md)，保留身体动作 |
| 渲染项目关键帧、制作精灵图 | [项目阶段表](references/pose-references.md#render) |

完整短片由导演统筹。只评表演交[动画审查](../animation-principles/SKILL.md)，缺眼骨、表情键或蒙皮交[建模](../blender-python-modeling/SKILL.md)。皮影和二维分件沿用专项。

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

1. **源动作**。记录来源和版本、时间、事件、根位移、告警及复看结论。模板注明复用。单独交 JSON/BVH 到此结束，注明格式损失。
2. **角色动作**。写入前先看[现有宿主](references/retargeting.md#character-host)，锁定 GNM、DollKit 或混合角色的骨架、服装和表情。已有控制器优先用项目约束调整眼轴、握点和片段衔接。选用 Ajian 时按需做[视线、握持与拼接](references/ajian-motion.md#targets)，头转不代表眼睛对焦。重开最终角色，按[交付要求](references/motion-delivery.md)验证换装、循环或游戏导出。
3. **镜头**。按[镜头风险](references/motion-delivery.md#fit)提交量测，再在最终机位原速复看动作可读性、遮挡和切点。技术通过不能代替镜头签收。只修失败阶段及受影响的下游结果。

<a id="commands"></a>
<a id="image-generation-contract"></a>

## 项目参考帧与精灵图

仅需姿势时对照已审姿态。需要 PNG 时按[项目阶段表和渲染命令](references/pose-references.md#render)采样，禁止等距替代事件。只交参考帧无需生图。生成精灵时逐帧传入对应的已验证 PNG，复核前后关系、原色、时长和循环接缝。
