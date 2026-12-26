# lseyesl Skills

[MITNC-1.1 许可协议](LICENSE) · [适用范围与第三方声明](#许可协议)

可复用的 Agent Skill 源码库。每个入口位于 `skills/<name>/SKILL.md`；用途见 [技能索引](index.md)，必需、可选及外部依赖统一声明在 [skills.json](skills.json)。

本库的源码、参考图片、动作工具及其他依赖完整保存于 Git，不上传 HF。Obsidian 同样仅使用自己的 Git；HF 工具只适用于明确启用的独立制作仓库。

已有产物出现问题时，可从[问题排查与修复](skills/issue-resolution/SKILL.md)进入。描述看到的现象即可，执行者结合项目和知识索引定位、复现，并按授权修复和复测。

## 制作流程与通用能力

`ancient-tales-production` 定义专业流程、Gate 和交接，`ancient-tales-pipeline` 提供技能安装及资产索引／传输工具。制作任务从项目配置选择通用 Skill 与后端；独立建模、拆件或图片任务可直接调用对应 Skill。具体调用与返回字段见[技能协作与交付契约](skills/ancient-tales-production/references/技能协作与交付契约.md)。

二维角色拆件、分层纸偶绑定和多视角动作使用 [2d-cutout-animation](skills/2d-cutout-animation/SKILL.md)。旧版 `shadow-puppet-part-splitter` 已更名。升级时将安装清单、脚本路径、显式调用和知识 ID 前缀改为 `2d-cutout-animation`，按项目流程重新同步。已有 manifest 和动作数据可继续使用。

皮影动画的资产、运动、镜头和参考品质对照使用 [shadow-puppet-animation](skills/shadow-puppet-animation/SKILL.md)，复用角色概念与拆件能力，正式项目仍遵守既有制作契约。

导演负责镜头决策和专业复审，制片／总控负责阶段推进，项目后端负责装配与渲染。当前提供工作流规范、能力工具及[交接契约校验与环境检查](skills/ancient-tales-production/references/交接校验与环境检查.md)，不会自动调度导演或授予批准。资产基础检查使用 `assets verify`，严格身份／回执检查使用 `assets validate`；旧清单迁移见[资产校验契约](skills/ancient-tales-pipeline/references/资产校验契约.md)。

皮影制作优先跑通“必要素材 → 动作装配 → 连续预览 → 局部返修”，再扩展镜头；不要求先完成全角色拆件或逐层审批。二维预览使用 [toolbox animate](skills/2d-cutout-animation/references/tools.md)，正式影片仍沿用既有 Gate。

## 安装到项目

以下命令适用于固定版本安装。使用浮动检出的项目（例如 Ancient Tales Blender）按项目自己的 `AGENTS.md` 和 `tools/manage.py skills setup/check` 接入。

需要 Python 3.10+ 和 Git。先把本库克隆到独立的源码目录，而不是把整个仓库嵌套进某个客户端的单个 Skill 目录：

```powershell
git clone https://github.com/lseyesl/skills.git ./skills
python ./skills/skills/ancient-tales-pipeline/scripts/runtime.py skills update --project ./my-project --source ./skills --skill blender-styles
python ./skills/skills/ancient-tales-pipeline/scripts/runtime.py skills install --project ./my-project --source ./skills
python ./skills/skills/ancient-tales-pipeline/scripts/runtime.py skills check --project ./my-project
```

macOS/Linux 使用相应路径和 `python3`。`--skill` 可重复；更新现有锁时可省略，沿用 `requested_skills`。上例自动补齐必需的 `blender-python-modeling`，可选协作 Skill 和外部工具不会自动安装或调用。

默认写入项目 `.agents/skills/<name>/`，保留兄弟 Skill 的相对布局。要使用项目的 `.claude/skills/`，在首次 `update` 增加 `--install-dir .claude/skills`。这两个目录是安装目标；具体客户端的发现方式以该客户端为准。也可以直接打开源码的 `SKILL.md` 按任务加载。

把 `skills.lock.json` 提交到消费项目；将 `.agents/` 或 `.claude/skills/` 及对应 `skills-receipts.json` 加入该项目忽略规则。已有非受管或被手改的安装副本会阻止覆盖。工具不修改客户端全局配置。

## 锁定、升级与旧锁迁移

- `update` 从库的依赖声明解析闭包，只更新项目锁；`install` 才激活依赖。
- 正式锁使用完整 commit 和 Git blob 内容哈希。安装直接提取该 commit，源库 HEAD 可以更新到别的版本，不需要为消费项目切换公共源码目录。LF/CRLF 检出不影响正式锁。
- `check` 仅检查本地安装与锁，不需要源库、网络或 HF 凭据。
- 修改只在源码库进行，验证并提交后，再在消费项目显式 `update`、`install`、`check`。
- 未提交开发快照需要 `update --allow-working-tree`，锁会标为 `working-tree`；此类锁只能从完全匹配的本地工作区恢复，不能声称可从远端 Git 恢复。
- 老锁仍按原工作区字节校验；运行一次新版 `update` 升级到 schema 2，再安装即可获得跨平台、固定 commit 和依赖闭包支持。工具不会自动改写其他项目的锁。

## HF 资产工具

仅当制作项目已配置 `assets.config.json` 时，才使用 [ancient-tales-pipeline](skills/ancient-tales-pipeline/SKILL.md)。`assets index` 发现原索引文件缺失会报错；先 `pull` 恢复，不把本地缺失解释为删除。

需要移除引用时显式使用 `assets forget --path <relative-path>`，已批准记录另加 `--allow-locked`。随后 `push` 验证并晋升待提交清单；远端对象和本地文件均不自动删除。不得在本 Skill 库或 Obsidian 上启用 HF 同步。

## 检查与测试

```powershell
python -m pip install -r requirements-ci.txt
python tools/check.py
```

默认入口检查全部 Skill 的元数据、索引、依赖图和活动文档相对链接，然后分进程运行同步工具、EPUB、皮影图像工具与建模审阅等轻量测试，不生成生产资产或连接 HF。CI 在 Windows/Linux、Python 3.10/3.13 上运行同一入口。

图像拟合测试另有 NumPy/OpenCV 环境，可使用对应 Skill 的 `pyproject.toml`；Blender 实机检查独立运行：

```powershell
python tools/check.py --group blender --blender blender
```

该检查使用隔离临时场景，技术测试通过不等于视觉批准。制作规范的迁移归档可在 Git 提交 `d3a9a8b` 中查看。

[GNM Body 原生绑定](skills/blender-python-modeling/references/procedures/characters/character-references.md#body-base-workflow)使用独立的实机回归组，需提供本地 V4.0 Body 权重和已支持 Body 的宿主 Python。使用源码时，先设置 PYTHONPATH 指向指定的 GNM 源码目录。此测试在新的 evals/runs 子目录中从空计划生成快照，检查蒙皮、指关节响应、跨半圈旋转和子帧，不下载权重。

```shell
python tools/check.py --group gnm-body --blender /path/to/blender --gnm-python /path/to/python3.12 --gnm-weights /path/to/gnm_body.npz
```

## 知识发现与修改评测

按 [架构规则](docs/skill-architecture.md) 将知识归入现有能力，不按每个对象新增 Skill。各 Skill 的 knowledge.json 与源码一同锁定安装。检索：

```shell
python tools/knowledge.py search "车轮偏心" --task repair --subject wheel
python tools/knowledge.py retrieve blender.wheel-motion
python tools/run_evals.py retrieval --split test --output .tmp/retrieval.json
```

锁定副本可直接运行 `<blender-skill-dir>/scripts/knowledge_catalog.py`，无需源码根目录。检索候选必须再核对现场条件。

[评测入口](evals/README.md) 说明任务记录、证据哈希和版本比较；每轮按 [测试输出规范](docs/test-output-standard.md) 检验输入/输出，并明确改进、无变化、变坏和无法判断的项；[收益规则](docs/evaluation-policy.md) 区分正向、负向、取舍与证据不足。轻量 CI 覆盖知识索引、检索与评分逻辑；Blender group 增加隔离的权重/姿势/枢轴/滚动/导出技术夹具。夹具通过不等于真实建模任务或视觉评测通过。

## P0 执行与验证进度

现有活动参考资料已经逐项索引；检索采用紧凑知识卡片 BM25，并区分混合意图与不支持请求。收益比较需绑定运行前声明的目标、成本上限和保护项。真实 Agent 执行器、独立评分校准、内容绑定验证回执及当前鉴权阻塞见 [P0 执行记录](docs/p0-execution.md)。知识审阅与过期机制见 [知识验证规则](docs/knowledge-review.md)。

Blender 新建模型从任务空场景开始；[生产工作区](skills/blender-python-modeling/references/production-workspace.md) 提供实际渲染预检与隔离 GLB 交付，避免默认对象和导出求值差异。容器连接、持久绑定和 [可用资产验收](skills/blender-python-modeling/references/acceptance/usable-asset.md) 继续归入现有 Skill；实机机制测试不等于图片还原或完整角色已通过。

`python tools/knowledge_audit.py` 检查已有验证声明；`python tools/check.py --group isolation` 显式检查 Linux 评测隔离。轻量流水线覆盖 main/work 分支及定期回归；Blender 双版本工作流需要配置带 blender 标签的专用 runner，实际未运行的版本不视为兼容性认证。

## Blender 制作处理流程

Blender Skill 增加生成/扫描网格恢复、属性迁移、关节修正、法线烘焙、布料碰撞、glTF 验证与实时优化七条条件化流程，并配套独立验收与 [一手来源记录](skills/blender-python-modeling/references/sources/production-sources.md)。它们归入既有 Skill，默认保持 experimental。

轻量检查不安装外部工具。`python tools/check.py --group blender --blender <executable>` 包含制作技术样例；显式提供 Node.js 和 gltf-validator 后，可用 `python tools/check.py --group gltf --blender <executable> --validator-module <installed-module-path>` 运行真实导出/规范验证及正反例。工具技术通过与生产级视觉/消费者验收分别记录。

Blender 复杂建模现使用分模块建模计划和基础形体验收；正式模板默认不生成 Cube，教学 Cube 示例单独保存。细化依赖与当前粗模/计划/证据匹配的作用域回执；已有资产和局部修改可以复用。详见 [基础形体流程](skills/blender-python-modeling/references/procedures/modeling/blockout-and-refinement.md)。

图片转模型先记录 [参考准备路线](skills/blender-python-modeling/references/reference-preparation.md)，并分别验证 [原图忠实度](skills/concept-multiview-sheet/references/source-fidelity.md) 与跨视图一致性。仅记录 Skill 名称或生成成功不能放行建模。

Blender 阶段验收现分别记录源拓扑、求值三角形和导出重载，按完整资产合计面数执行声明预算。参考分析增加遮挡/反光、重复结构和负空间的条件分支；机制检查通过仅说明检测覆盖，建模路线效果仍需 [等预算成对评测](docs/evaluation-policy.md#建模路线的等预算对比)。

## 许可协议

本仓库中由 lseyesl 持有版权并按本协议发布的原创内容采用 [MIT + No Capture License 1.1](LICENSE)（`LicenseRef-MITNC-1.1`）。这是源码可用许可。未被第 2 条排除的使用者可在遵守条款的前提下使用、修改、分发及商用。详情见 [MITNC-1.1 上游说明](https://github.com/the-shop/mitnc/tree/v1.1)。

单独分发 Skill 或复制本库的实质性部分时，请随附完整的 [LICENSE](LICENSE)，保留版权、署名和权利管理信息。

第三方代码、文档和素材沿用各自的许可及权利声明。相关来源包括 [Ajian Motion](skills/continuous-action/vendor/ajian-motion/NOTICE.md)（[接入与测试](skills/continuous-action/references/ajian-motion.md)）、 [DollKit](skills/blender-python-modeling/scripts/dollkit/LICENSE) 及其[依赖说明](skills/blender-python-modeling/scripts/dollkit/NOTICE.md)、[Animation Principles](skills/animation-principles/LICENSE-upstream)、Kailli 的[建模脚本](skills/blender-python-modeling/LICENSE-Kailli)和[动作脚本](skills/continuous-action/LICENSE-Kailli)，以及[评测参考图](evals/image-to-3d-baseline-v1/ATTRIBUTION.md)。
