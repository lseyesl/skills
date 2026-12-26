---
name: ancient-tales-production
description: 中国神话视频的调研、策划、编剧、导演、美术、音频、本地化和交付流程；用于真实制作项目，不用于个人课程或 Wiki 摄取。
---

# 神话制作流程

三维角色按[协作契约](references/技能协作与交付契约.md#character-handoff)交给现有建模、动作和审查入口。涉及分件、换装或跨比例表演时，将[角色复测](references/shot-evidence.md#character-checks)纳入对应镜头。

需要检查旧证据失效、渲染帧序列或最终文件时，按[镜头复测与输出核验](references/shot-evidence.md)选择检查，沿用已有镜号、QA 与回执。

本技能提供专业流程与验收依据，不是自动调度器。制片／总控负责阶段推进，导演负责镜头决策与专业复审；通用 Skill 制作资产，项目后端装配和渲染。选择能力、处理规则冲突或跨阶段交接时，先读[技能协作与交付契约](references/技能协作与交付契约.md)。独立建模、拆件或图片任务可直接使用对应 Skill，不因使用能力工具而自动进入影片五 Gate。

皮影制作按[素材、动作与连续预览](references/工作流-角色组件分层拆分与提示词生成.md)执行：先做一个代表行为所需的真实素材，装配动作并连续观看，局部返修后再扩展。不把完整拆件、全动作覆盖、逐层审批或新增文档作为候选试片前置条件。

同一试片沿用镜头记录、素材 manifest 和动作数据。先检查项目实际可执行入口。固定二维舞台可直接使用拆件 Skill 的 `animate`，输出逐帧姿态给 [皮影动画接触检查](../shadow-puppet-animation/references/contact-audit.md)。需要镜头、灯光或动态遮挡时，在项目绑定的后端实现，再用相同事件时间和接触点回看。预览过的轨迹应重用，正式接入仅补平台差异。镜头记录引用原生文件与预览，不复制其内容。

自检沿用镜头记录。按用户或项目要求开展盲评与观众测试，保留真实反馈。技术对照按问题选用。

收到样片反馈时，在现有送审或 QA 条目保留版本、镜号、时间码和观众原话。导演注明决定与理由。返修追加改动、新版定位与复看结果，保留旧定位。未复看标为待复看，正式批准沿用对应 Gate 的签署流程。

## 当前权威边界

- 当前项目仓库拥有内容、提示词、生产总控、交接和批准记录；Obsidian 仅提供来源与知识查询，禁止向 Vault 写制作状态。
- 从项目 README、migration.json、content/制作/生产总控及最新 HANDOFF 读取当前事实。无总控的草案保持草案，不补造批准。
- 下列 references 是现行专业规范。历史审计可在 Git 提交 `d3a9a8b` 中查看迁移归档。
- 文本、规则、清单和代码进入项目 Git；媒体和工程二进制进入 HF。资产身份为 repository_id + project_id + bucket URI + SHA-256 + version，不能用 Git commit 证明二进制存在。
- 读取 sources.lock.json 核对来源；事实、研究解释和创作推演分层。不得改写来源层。
- 不改变既有项目 ID、风格或批准事实；同故事不同风格独立制作，不跨项目借用正式资产。
- 沿用五个 Gate 和 locked 上游依赖，不因迁移、导入或测试成功自动晋升。
- FFmpeg 编码和滤镜线程最多 max(1, floor(逻辑 CPU / 2))，并以低优先级运行。

正式交接或 Gate 送审前，按[交接校验与环境检查](references/交接校验与环境检查.md)运行校验；首次选用能力路线时增加 `--preflight`。探索任务不补造 locked 输入以满足正式契约。

## 按阶段读取

| 任务 | 专业参考 |
|---|---|
| 阶段与交接 | [全流程总控](references/工作流-全流程总控.md) |
| 事实与选题 | [神话调研](references/工作流-神话调研.md)、[策划](references/工作流-策划与制片.md) |
| 剧本与分镜 | [编剧](references/工作流-编剧.md)、[导演](references/工作流-导演.md) |
| 视觉与资产 | [美术](references/工作流-美术设计与资产.md)、[13 种镜头画风选型](references/visual-style-atlas.md)，再按已绑定视觉 profile 读取相应参考 |
| 音频与语言 | [音频](references/工作流-音频交付与导入.md)、[本地化](references/工作流-多语言本地化.md) |
| 终片 | [成片 QA](references/工作流-成片合成与质量检查.md) |

后端执行以当前项目 docs/backend 和实际脚本为准；不存在的历史脚本不能直接调用。需要技能锁定安装或 HF 资产管理时调用 [ancient-tales-pipeline](../ancient-tales-pipeline/SKILL.md)；安装依赖不表示自动运行它，其字节校验不替代专业审阅或批准。

Skill 库与 Obsidian 的源码及资源均完整保留在各自 Git 中；本技能的 HF 条款仅适用于独立制作仓库。原有 project.json 与 runtime manifest 必须与迁入的历史内容一并核对，发生冲突先审计，不以旧草案覆盖较新的工程事实。

完整动画短片遵循[导演交接](../film-directing/references/production.md)，已有项目沿用其镜号、批准与证据链。

独立人形动作按[技能协作契约](references/技能协作与交付契约.md#humanoid)选择 humanoid-motion 或 humanoid-bake。只交项目姿势 PNG 走 pose-reference，逐帧生图走 library-action，最终黏土镜头仍走 clay-shot。
