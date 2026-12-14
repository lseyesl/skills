---
name: distill-to-obsidian
description: 从正在阅读的源码、仓库、文章、文档或讨论中提炼可复用的知识，写入用户的 Obsidian 笔记库。用户说“提取到知识库”“蒸馏到知识库”“沉淀到 Obsidian / ai-wiki”“把这个知识点记到我的知识库”时均可触发。临时摘要、普通项目文档、缺少长期保存意图的“记住这个”和原样归档不适用。
compatibility: 需要文件系统搜索、读取和写入权限。采集网页还需要 defuddle 技能。编辑 Obsidian Markdown 应使用 obsidian-markdown 技能。Obsidian CLI 可选。
---

<a id="distill-to-obsidian"></a>

# 提炼知识并写入 Obsidian

从用户正在研究的材料中提炼可长期复用的知识，对现有 Obsidian Wiki 做一次范围明确的更新。把新内容整合到相关知识页，避免堆放原文或为每个来源各写一篇孤立摘要。

<a id="core-contract"></a>

## 基本约定

- 用户明确要求将指定材料沉淀到知识库，或上下文已明确长期保存目标并授权写入时，执行最小必要更新。普通保存、临时摘要和含糊的“记住这个”不授权写库。明确只读、禁止保存或仅查询时不写入，即使检索命中本技能。
- 更倾向于改进现有的概念、共享框架、项目页面或领域页面，而不是创建平行的总结。
- 保留来源和不确定性信息。此生成的维基页面仅作为综合内容，并不能替代核实其来源。
- 不要仅因为某个仓库、笔记库或大量资料可用就对其进行扫描。
- 切勿向未知的笔记库发送内容。请先确定并验证目标。
- 切勿泄露或保存源材料中发现的凭据、令牌、私钥、个人数据或其他机密信息。

- 核实[材料范围](references/integration.md#1-resolve-the-material-being-referenced)，不把上下文中其他文件当作已授权来源。
- 先按下方规则验证目标和权限，再按[来源类型](references/integration.md#4-preserve-provenance-according-to-source-type)保留出处。网页、代码、已有来源和临时材料分别处理。
- 按[最小更新](references/integration.md#5-find-the-smallest-useful-integration)定位已有页面，按[知识提炼](references/integration.md#6-distill-for-understanding-and-retrieval)合并事实并标注[证据和冲突](references/integration.md#7-handle-evidence-and-uncertainty)。

<a id="2-resolve-and-validate-the-vault"></a>

## 定位并验证笔记库

若用户在本次请求中明确给出笔记库根目录，验证后仅在本次使用。若用户为测试或临时环境指定了单独的候选路径文件，本次只使用该文件。将任何一项写入持久列表前须先征得同意。

否则，使用已配置的共享设备级 `AI_WIKI_VAULT_ROOT`。在访问之前进行验证。如果未设置，则使用 [设备备用方案](references/vault-locations.md)。候选者只有在 `<vault-root>/ai-wiki/AGENTS.md` 存在时才有效。

- 一个有效候选目录：使用它。
- 多个有效候选目录：使用优先级最高的方案，并在完成报告中提及该选择。
- 无有效目录时暂缓写入，询问并验证目标根目录。本次提供的路径不自动加入设备列表。

知识工作区是 `<vault-root>/ai-wiki/`。切勿仅为了让无效的候选结构通过验证而创建替代 `ai-wiki` 结构。

<a id="3-load-the-vaults-local-rules"></a>

## 读取笔记库的本地规则

在决定要修改什么之前：

1. 在授权范围内核对已有的根目录规则和 `<vault-root>/ai-wiki/AGENTS.md`。同一任务中已核实且未变化时可复用。
2. 阅读该文件所需的 Wiki 条目说明，通常表示为 `wiki/index.md`。
3. 在创建或编辑 Markdown 笔记之前，请先加载 `obsidian-markdown`。
4. 只有在搜索、导航或笔记库操作需要时才使用 `obsidian-cli`。
5. 加载 `AGENTS.md` 所需的任何特定于源的技能，例如用于网页的 `defuddle`。

目录归属、数据结构、命名、摄取、索引、日志及确认要求，以笔记库的 `AGENTS.md` 为准。遇到无法遵守的规则时停止并说明冲突，不要另建一套结构。

<a id="8-write-and-validate"></a>

## 写入并验证

在已核实的范围内直接完成最小更新。目标或来源不明确、需要覆盖、扩大批量或触及本地确认要求时，先核实授权。

在编辑后：

1. 验证 `AGENTS.md` 中要求的属性和允许的值。
2. 请检查新的维基链接是否指向了存在的本地资源。
3. 确认原始文件未被修改。
4. 确认日志是追加的，而非重写的。
5. 请仔细审查这些已更改的文件，确保没有因意外而进行的无关编辑，并且没有泄露任何机密信息。

<a id="completion-report"></a>

## 完成报告

告诉用户：

- 选择了哪个笔记库；
- 哪些原始素材被提取出来了；
- 哪些文件被创建或更新了；
- 最重要的知识已添加或修订；
- 任何未解决的疑问、冲突或后续问题。

请保持报告简洁，并在界面支持可点击路径时，链接到本地文件。
