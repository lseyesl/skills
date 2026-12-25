---
name: query-obsidian
description: "从用户已有的 Obsidian ai-wiki 中检索并回答问题。用户说“在我的知识库查找相关内容”“查一下知识库 / ai-wiki / Obsidian”“基于我的笔记回答”或“我以前保存过什么”时均适用。写入或提炼知识、普通代码搜索、网页调研及无检索需求的笔记编辑另走相应流程。"
compatibility: "需要文件系统搜索和读取权限。Obsidian CLI 为可选工具，关闭 Obsidian 后也应能执行检索。"
---

<a id="query-obsidian"></a>

# 检索 Obsidian 笔记库

根据用户的现有 `ai-wiki` 知识库，回答一个问题。将生成的 Wiki 视为主要综合层，将存储的源资料仅用于 Wiki 不足时的参考。

<a id="core-contract"></a>

## 基本约定

- 保持普通查询为只读模式。不要仅仅因为用户提出了问题，就创建笔记、更新页面、追加日志或更改存储库元数据。
- 区分库内 Wiki 综合结论、原始来源的直接证据及尚未核实的内容。
- 不猜测笔记库的位置，不创建替代库。
- 请勿在检索过程中暴露秘密、个人数据或无关的私人材料。

- 先按[定位与权限](#2-resolve-and-validate-the-vault)核对目标。先查授权范围内的 Wiki，使用索引和[检索方法](references/retrieval.md#4-search-the-generated-wiki-first)定位相关页面。
- 证据不足、冲突、过时或用户要求核实时，才按[来源回退](references/retrieval.md#5-consult-sources-only-when-needed)读相关来源。未经明确授权不读取个人资料、不转向外部服务。
- 默认中文，保留原文术语，按[引用要求](references/retrieval.md#6-compose-the-answer)先回答再提供就近依据。无匹配时说明检索范围和缺口。
- 查询不创建日志、缓存或临时文件，不修改笔记。另有明确知识写入授权时，完成只读查询后由 `distill-to-obsidian` 处理写入。

<a id="2-resolve-and-validate-the-vault"></a>

## 定位并验证笔记库

若用户在本次请求中明确给出笔记库根目录，验证后仅在本次使用。若测试或临时任务给出独立的候选路径文件，只使用该文件，不读取设备上的持久列表。

否则，使用已配置的共享设备级 `AI_WIKI_VAULT_ROOT`。在访问之前进行验证。如果未设置，则使用 [笔记库定位说明](references/vault-locations.md)。候选者只有在 `<vault-root>/ai-wiki/AGENTS.md` 存在时才有效。

- 一个有效候选目录：使用它。
- 多个有效候选目录：使用优先级最高的方案，并且仅在可能让用户感到意外的情况下才提及该选择。
- 没有有效的候选对象：停止并询问 vault 根目录。说明有效的目标必须包含 `ai-wiki/AGENTS.md`。

知识工作区是 `<vault-root>/ai-wiki/`。除非用户明确扩展范围且目标库规则允许，否则不要搜索其他笔记库。

<a id="3-load-the-local-query-rules"></a>

## 读取本地检索规则

在寻找答案之前：

1. 在授权范围内核对已有的根目录规则和 `<vault-root>/ai-wiki/AGENTS.md`。同一任务中已核实且未变化时可复用。
2. 阅读该文件所需的 Wiki 条目说明，通常表示为 `wiki/index.md`。
3. 遵循任何领域路由规则，阅读边界信息，或查询在那里声明的工作流程。

该存储库的 `AGENTS.md`规则在目录所有权、隐私边界、导航和证据处理方面覆盖了此技能。如果其规则与请求的访问权限发生冲突，请解释冲突情况并停止访问，而不是绕过规则。

可直接读取文件并用 `rg -F` 做字面检索。Obsidian 运行时也可按需使用 `obsidian-cli`。

完成前核对实质结论均可追溯，区分未核实与冲突内容，确认查询未产生写入。
