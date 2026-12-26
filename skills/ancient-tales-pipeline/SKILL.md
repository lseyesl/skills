---
name: ancient-tales-pipeline
description: 为制作项目锁定、安装和检查固定版本的共享技能，或在启用 HF 的制作项目中管理资产。浮动检出遵循消费项目入口。不负责创作和批准。
---

# 项目依赖与资产

本技能提供可执行的版本与存储操作，不编排制作阶段。调用方交付明确的项目根、操作及命名空间，返回锁文件／回执或完整性结果；故事、镜头、素材方法和批准由调用方制作项目的契约决定。独立使用技能安装功能无需安装 production。

权威源为 `lseyesl/skills`。本机位置用 `--source` 或 `ANCIENT_TALES_SKILLS_SOURCE` 指定，禁止独立修改受管安装副本。外部工具与可选协作关系见源库 `skills.json`；仅必需的本库 Skill 自动加入依赖闭包。

## Skill 锁定与安装

入口是本技能 `scripts/runtime.py`；已有项目可通过自己的 `tools/manage.py` 转发。以下命令适用于固定版本。浮动检出使用消费项目的接入与检查命令，不主动改为固定锁。首次固定安装示例：

```powershell
python <skill-dir>/scripts/runtime.py skills update --project <project> --source <skills-repo> --skill ancient-tales-production
python <skill-dir>/scripts/runtime.py skills install --project <project> --source <skills-repo>
python <skill-dir>/scripts/runtime.py skills check --project <project>
```

- `update` 只更新锁；`install` 检查本地冲突、暂存全部技能并核对暂存内容后才激活。锁中移除的受管技能随安装一并清理，本地修改冲突会中止安装，独立安装的技能保留。失败保持旧安装。
- 正式锁读取指定 commit 的 Git blob 字节，不受检出换行或公共源码当前 HEAD 影响。旧锁可显式 update 升级到 schema 2。
- `check` 验证安装、哈希、过期安装回执和必需依赖完整性，不要求源库或网络。
- 默认安装到项目 `.agents/skills/`。首次 update 可用 `--install-dir .claude/skills` 选择另一项目目录；不改客户端全局配置。
- 只有显式 `--allow-working-tree` 才锁定未提交开发内容。此类锁标为 `working-tree`，只能依赖完全匹配的本地快照。
- Skill 库的图片、动作库和其他媒体完整保留在自身 Git；Obsidian 也仅使用自身 Git。二者禁止纳入 HF 同步。

## 制作资产

上传、移除引用或覆盖文件前核对目标、范围及用户授权。启用配置本身不授予发布权限。

同一次 push 前，index 与 forget 在已有待推送清单上累积。再次 index 会跳过本轮已明确移除的路径。

仅在制作仓库存在启用的 `assets.config.json` 时使用，配置与清单的仓库及 bucket 身份必须一致：

```powershell
python <skill-dir>/scripts/runtime.py assets pull --project <project>
python <skill-dir>/scripts/runtime.py assets verify --project <project>
python <skill-dir>/scripts/runtime.py assets validate --project <project>
python <skill-dir>/scripts/runtime.py assets index --project <project> --repository-id <repository-id> --bucket <owner/bucket>
python <skill-dir>/scripts/runtime.py assets push --project <project>
python <skill-dir>/scripts/runtime.py git-check --project <project>
```

- `index` 生成 pending；原索引文件缺失时先恢复，不能用重新扫描删除其记录。过滤规则改变也不自动移除原条目。
- 字节未变的已有条目原样保留，包括业务版本、项目身份、批准回执与扩展字段；扫描不重新批准或重命名版本。清单级扩展元数据也保留。
- 需要移除引用时显式 `assets forget --path <relative-path>`；批准或锁定记录另需 `--allow-locked`。forget 只生成待变更清单；push 后才晋升，远端对象和本地文件都不删除。
- push 上传并回读验证后才替换正式锁；移除记录必须有明确 forget 标记。远端对象按内容哈希寻址，新发现条目默认以哈希初始化版本；已有业务版本不重写，approved/locked 文件改变必须新建路径。
- pull 先验证所选远端内容，再安装缺失项，保留本地改动。局部制作可从镜头依赖表取锁中的准确路径，用可重复的 `--path` 缩小 pull 或 verify 的范围。省略路径仍检查全量。
- `assets pull --project <project> --path projects/p/hero.png --dry-run` 离线输出待恢复、已有和冲突路径。用相同路径执行 pull 和 verify 可检查局部素材，正式整体验收仍执行全量校验。
- 凭据沿用用户现有 `hf auth`，不得打印 token 或写入仓库；这些命令不表示获得视觉批准。
- `verify` 检查路径、大小、SHA-256、已知状态与内容寻址 URI；已有 project_id 须匹配 projects/<id>/ 路径或配置的 project_id。兼容缺少身份字段的旧清单，但不为其补造批准。
- `validate` 是正式交接的严格模式：要求 asset_id、project_id、version，approved/locked 条目还需哈希绑定的 JSON 批准回执。格式与迁移见[资产校验契约](references/资产校验契约.md)。检查已有记录的一致性不等于证明人工批准真实性，也不判断画面或 Gate。

人形动作路线按需显式安装 continuous-action，烘焙再选 blender-python-modeling，审片按需选 animation-principles、film-directing。Ajian 源码和权重随动作技能同步，不单独安装上游提示。环境预检由消费契约负责，生成结果、用户人物与完整体验包不得写入受管目录。
