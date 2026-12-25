<a id="obsidian-vault-locations"></a>

# Obsidian 笔记库位置

在本机设置环境变量 `AI_WIKI_VAULT_ROOT`，值为包含 `ai-wiki/` 的笔记库根目录绝对路径。仅当 `<vault-root>/ai-wiki/AGENTS.md` 存在时才可使用该目录。

<a id="maintenance-rules"></a>

## 维护规则

- 仓库不保存设备路径。未配置环境变量且本次任务未提供路径或候选文件时，请用户指定根目录。
- 用户指定独立候选文件时，只按该文件中的优先级验证候选目录。不要自动创建目录或保存路径。
