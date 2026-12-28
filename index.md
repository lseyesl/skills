# 技能索引

按任务选择入口，再读取对应 `SKILL.md` 的执行流程与依赖。整片神话视频制作从制作流程进入；短剧本转分镜、独立图片、拆件、建模、文档或知识任务直接选择通用能力。项目基础设施按需使用。

## 问题排查与修复

[issue-resolution](skills/issue-resolution/SKILL.md) 从用户描述的偏差追到具体位置和成因，在本库查找合适的专业参考，按原条件复现、修复并验证。适合暂时不知道问题出在哪个环节的反馈；具体做法和质量标准沿用所选专业 Skill。

## 游戏关卡

[level-design](skills/level-design/SKILL.md) 按任务和故障现象直接阅读本地 Markdown。每份正文包含执行方法、检查条件和复测证据。可用于 [平台与白盒](skills/level-design/references/blockout.md)、[竞速与节奏](skills/level-design/references/pacing.md)、[回合与解谜](skills/level-design/references/events.md)、[多人地图](skills/level-design/references/combat.md) 等跨引擎任务。用 [统一验收](skills/level-design/references/review.md) 汇总结论。保留 The Level Design Book 的[逐页出处](skills/level-design/SOURCES.md)。只在需要穷举永久解锁路线时选用脚本。

## 制作流程

| 技能 | 适用场景与交付 |
|---|---|
| [ancient-tales-production](skills/ancient-tales-production/SKILL.md) | 神话视频从调研、策划、编剧、导演到素材、音频、本地化与成片交付。可按[镜头画风手册](skills/ancient-tales-production/references/visual-style-atlas.md)选择 13 种关键帧与动画方向。定义专业分工、五个 Gate 和交付契约，提供交接校验与能力环境检查；按项目配置调用通用 Skill 和后端。支持镜头证据绑定和输出解码。 |
| [film-directing](skills/film-directing/SKILL.md) | 统筹完整动画短片的分镜、建模、表演、镜头回读和交付，也可单独将短剧本改编成分镜。先定位场景转折和观众知情时机，再比较镜内调度与分切、确定镜头与机位覆盖，并指定画面和声音接点。适用于实拍及动画预演。可检查变速和切点的事件覆盖。 |

导演负责镜头决策与专业复审，制片／总控负责阶段推进，项目后端负责装配与渲染。调用关系与边界见[技能协作与交付契约](skills/ancient-tales-production/references/技能协作与交付契约.md)；制作状态与批准记录由具体项目拥有。

## 通用视觉能力

### 皮影动画

| 技能 | 适用场景与交付 |
|---|---|
| [shadow-puppet-animation](skills/shadow-puppet-animation/SKILL.md) | 结合两部参考片制作皮影镜头，可从[举灯与交灯](skills/shadow-puppet-animation/examples/lantern/README.md)重演或换资产，按镜头最大上屏倍率从 SVG 出分件，输出 MP4、事件帧和接触量测，支持[同帧美术返修](skills/shadow-puppet-animation/references/quality-review.md#art-retake)。 |

### 概念设计与二维资产

| 技能 | 适用场景与交付 |
|---|---|
| [concept-multiview-sheet](skills/concept-multiview-sheet/SKILL.md) | 从参考图生成同一对象的建模多视图；固定姿势成品沿用指定姿势，可复用类人主体默认采用 A pose，遮挡结构的配件可拆分出图，可补[独立头部五官特写](skills/concept-multiview-sheet/references/head-closeups.md)及其他局部多视图。分别检查原图忠实度与跨视图一致性，标注隐藏面的推定。 |
| [shadow-puppet-image](skills/shadow-puppet-image/SKILL.md) | 生成或修正皮影概念图，将参考帧分色描摹并按部位修成可编辑的分组 SVG，在交付景别核对侧脸、透光和持物手势。 |
| [2d-cutout-animation](skills/2d-cutout-animation/SKILL.md) | 二维拆件动画，适用于剪纸、皮影、手绘角色和游戏 NPC。支持[多视角分层纸偶](skills/2d-cutout-animation/references/multiview-cutout.md)、独立转头、侧视走跑跳及[服装分层与二级运动](skills/2d-cutout-animation/references/wardrobe.md)。从标注和分组 SVG 制作镜头所需的二维分件，支持按比例导出并保留支点和裁切位置。装配动作、道具挂接、手型和遮挡层序，输出连续预览与装配诊断。 |

### 三维建模与风格

| 技能 | 适用场景与交付 |
|---|---|
| [blender-python-modeling](skills/blender-python-modeling/SKILL.md) | 先按[现有资产与角色部件](skills/blender-python-modeling/references/procedures/characters/character-method-selection.md)选择实际构造方法，再按[文字原创、图片还原或三维参考](skills/blender-python-modeling/references/modeling-inputs.md)建模，支持纯提示词直接构造、按 GLB / OBJ / FBX 截面拟合已有资产，参考图按需提取整体构图与五官、机械或曲面的几何关系，单图预览限定可见范围，正式整模补齐多视图，再建模、固定镜头对比、局部与整体精修，按特征拟合并验收类人五官白模；另支持 [GNM VR 手部与衣袖](skills/blender-python-modeling/references/procedures/characters/gnm-vr-hands.md)、GNM Body 纸模衣饰与逐帧接触检查（实验）、参考校准、材质、场景、绑定、动画、求值后接触与控制器检查、渲染和导出；交付可复现脚本、场景与验证证据，不用于仅需二维图片的任务。 |
| [blender-styles](skills/blender-styles/SKILL.md) | 选择柔和低多边形黏土、稚拙手捏橡皮泥、折面纸塑与立体纸景等 Blender 风格，提供造型、材质、灯光与节奏规则；通用建模依赖 blender-python-modeling，风格验证状态见技能内索引。 |

### 动作参考与序列生成

| 技能 | 适用场景与交付 |
|---|---|
| [animation-principles](skills/animation-principles/SKILL.md) | 审查关键姿势、节奏、轨迹与跟随动作，按帧定位偏差并复核调整结果。 |
| [continuous-action](skills/continuous-action/SKILL.md) | 按交付物选择项目动作、控制器步态、重定向或 Ajian Motion。支持动作诊断、握持与视线、项目参考帧和精灵序列。可独立检查画面位移，按需加载表情、跟随与站定挥手校准。 |

这些能力可独立使用，也可按制作契约协作。工具技术通过只作为验收证据，不直接推进影片 Gate 或批准资产。

## 文档与知识

### 文档转换

| 技能 | 适用场景与交付 |
|---|---|
| [epub-xhtml-to-markdown](skills/epub-xhtml-to-markdown/SKILL.md) | 直接读取流式 EPUB 的 XHTML，按章转换 Markdown 并生成 Obsidian 嵌入总装笔记；普通流式 EPUB 优先使用，不适用于扫描书或需视觉重建的固定版式。 |
| [pdf-epub-to-markdown](skills/pdf-epub-to-markdown/SKILL.md) | 使用 marker-pdf 将 PDF、EPUB、Office 文档、HTML 或图片转换为面向 Obsidian 的 Markdown；支持范围与环境要求见技能说明。 |

### 知识检索与沉淀

| 技能 | 适用场景与交付 |
|---|---|
| [query-obsidian](skills/query-obsidian/SKILL.md) | 检索已有 Obsidian / ai-wiki 知识库，基于笔记回答并提供来源；普通查询保持只读。 |
| [distill-to-obsidian](skills/distill-to-obsidian/SKILL.md) | 将代码、文章、文档或讨论蒸馏为可复用知识并整合进 Obsidian；不用于临时摘要或逐字归档。 |

## 项目基础设施

| 技能 | 适用场景与交付 |
|---|---|
| [ancient-tales-pipeline](skills/ancient-tales-pipeline/SKILL.md) | 锁定、安装与检查共享 Skill；在明确启用的制作项目中索引、上传、恢复 HF 资产，校验身份、文件完整性和批准回执。不承担创作、阶段调度或资产批准。 |

技能库与 Obsidian 的源码、参考图片和项目动作由各自 Git 管理；HF 资产操作仅适用于明确配置的独立制作项目。

## 依赖、安装与验证

必需本库依赖、可选协作 Skill 与外部工具统一声明在 [skills.json](skills.json)。安装器只自动补齐必需项，不自动安装可选能力或外部工具。安装方式、固定版本消费与旧锁升级见 [README](README.md)。

仓库校验入口为 `python tools/check.py`；制作项目的交接与环境检查见[交接校验与环境检查](skills/ancient-tales-production/references/交接校验与环境检查.md)。

## 索引维护

- 新增、移除、重命名技能或改变适用范围时，同步更新本文件及依赖声明。
- 每个 `skills/<skill-name>/SKILL.md` 在对应用途分类中保留一个主入口。
- 本索引只保存选择入口所需的信息，详细流程、工具接口和契约保留在对应技能中。
- 未找到匹配项时，继续搜索 `skills/`，检查是否存在尚未同步的技能。

## 知识与问题定位

Skill 主分组见 [机器分类](catalog/taxonomy.json)，每个 Skill 的 knowledge.json 按任务、对象、症状及适用条件索引知识。源码查询：`python tools/knowledge.py search "握拳塌陷" --task repair --subject hand`。结果列出匹配依据、排除条件和缺失事实；必须核对正文后执行。组织规则见 [架构](docs/skill-architecture.md)。

实时树木制作见[中模半写实半国画树木、LOD 与风动](skills/blender-python-modeling/references/procedures/modeling/stylized-trees.md)。树冠穿屋、遮挡和关卡性能复测见[环境美术与叙事](skills/level-design/references/art.md)。

Blender 的网格恢复、角色与手部、粗模、分件转立体道具、绑定、烘焙、实时优化及交付验收统一从[知识索引](skills/blender-python-modeling/knowledge.json)定位。图片建模与返修见[分阶段要求](skills/blender-python-modeling/references/modeling-stages.md)，按任务查阅对应流程与验收条件。 新建或整身重制类人角色时，按[GNM Body V4 整身生成、原生绑定与适用性](skills/blender-python-modeling/references/procedures/characters/character-references.md#body-base-workflow)检查工作网格来源和关节连接。

多方案试改与高风险返修见[建模候选与快照回退](skills/blender-python-modeling/references/model-trials.md)。

三维角色先按[宿主与部件选型](skills/blender-python-modeling/references/procedures/characters/character-method-selection.md)。保留 GNM 原生人体，夸张比例与模块化角色可走 [DollKit 曲面和换装](skills/blender-python-modeling/references/procedures/characters/dollkit.md)，按[分件及镜头验收](skills/blender-python-modeling/references/acceptance/dollkit.md)复查，均从同一建模 Skill 进入。

可动画角色的身体与衣饰分开制作时，见 [GNM Body 与 ComfyUI TripoSG 联合建模](skills/blender-python-modeling/references/procedures/characters/gnm-triposg.md)（实验）。支持生成件碎片检查、宽袖试绑、遮罩前后碰撞检查和动画回读。已有分件可跳过 ComfyUI。

面部精修先[检查头部参考](skills/blender-python-modeling/references/reference-preparation.md#head-reference)，复用清晰裁区或补齐缺失的特写。角色头部建模再按[造型与解剖结构选择方法](skills/blender-python-modeling/references/procedures/characters/head-modeling.md)。适用的整身角色优先在 Body 内统一调整体型、脸和双手，贴片式橡皮泥角色优先直接建模。制作独立头像或修正已有角色人脸时，结构适用就优先用 Google GNM Head 的[原生参数拟合与 Blender 预览](skills/blender-python-modeling/references/procedures/characters/gnm-parameters.md)比较初值、迭代结果与可选预测。
- 实验性流程：在焊接好的 GNM 角色上[烘焙多种脸型和体型](skills/blender-python-modeling/references/procedures/characters/gnm-parameters.md)，同步处理骨架和全套表情。
