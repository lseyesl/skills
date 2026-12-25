---
name: epub-xhtml-to-markdown
description: "从 EPUB 压缩包直接读取 XHTML/HTML，依照阅读顺序逐章转换为 Markdown，再创建使用 ![[note]] 嵌入各章的 Obsidian 总装笔记。适用于 EPUB 分章节、直接读取 XHTML 和免 OCR 的流式电子书转换。PDF、扫描书及需要版面重建或 OCR 的固定版式 EPUB 应使用其他流程。"
compatibility: "需要 Python 3.10 或更高版本。随附转换器只使用 Python 标准库。"
---

<a id="epub-xhtml--markdown"></a>

# 将 EPUB 的 XHTML 正文转换为 Markdown

将标准流式 EPUB 当作 ZIP 容器打开，读取 `META-INF/container.xml`、OPF manifest/spine 和书内 XHTML，再按阅读顺序为每章生成独立 Markdown。额外生成一个总装文件，用 Obsidian `![[note]]` 嵌入全部章节。这个流程不做 OCR，也不依赖 marker、Calibre 或 Pandoc。

## 适用边界

优先用于正文已经是 XHTML/HTML 的流式 EPUB，因为直接读取文本通常比 OCR 更快、更准确。

不要用于：

- PDF、扫描图片书或只有页面截图的 EPUB；
- 依赖复杂绝对定位、SVG 页面或排版复刻的 fixed-layout EPUB；
- DRM 加密 EPUB。发现 `META-INF/encryption.xml` 且正文无法解析时，停止并说明 DRM/加密限制，不尝试绕过。

## 工作流程

1. 确认输入是 `.epub` 文件，并确定总装 `.md` 路径。用户未指定时，在 EPUB 同目录生成同名 `.md`。
2. 为避免覆盖已有笔记，总装文件、章节目录或资源目录已存在时先询问用户，除非用户明确要求覆盖。
3. 运行随 skill 附带的转换器：

   ```bash
   python3 "<skill-dir>/scripts/epub_xhtml_to_markdown.py" \
     "/path/to/book.epub" \
     "/path/to/book.md"
   ```

4. 检查命令摘要，并抽查 Markdown 的开头、一个中间章节和结尾。默认分章模式检查以下项目；单文件或禁用图片时按[所选模式](references/converter.md#输出规则)核对相应产物。
   - 章节顺序遵循 OPF spine；
   - `<输出文件名>_chapters/` 中每个 spine 章节对应一个编号 Markdown；
   - 总装文件按顺序使用 `![[<章节目录>/<章节文件>]]` 嵌入各章；
   - 标题、段落、列表、引用、链接和代码块可读；
   - 图片已提取到 `<输出文件名>_assets/`，章节 Markdown 使用相对路径；
   - 没有明显的导航页重复、空章节或整段粘连。
5. 报告输出 Markdown、资源目录、转换章节数及警告。不要删除源 EPUB。

单文件、非线性章节、图片、属性及覆盖参数见[转换器选项](references/converter.md#常用选项)。按所选模式核对[输出规则](references/converter.md#输出规则)，遇到缺章、空输出或资源异常时查[故障处理](references/converter.md#故障处理)。
