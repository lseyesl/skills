# 转换参数和输出约定

## 常用选项

```bash
# 不提取图片，只保留原始 src
python3 "<skill-dir>/scripts/epub_xhtml_to_markdown.py" book.epub book.md --no-images

# 把 spine 中 linear="no" 的附录、注释页也加入正文
python3 "<skill-dir>/scripts/epub_xhtml_to_markdown.py" book.epub book.md --include-nonlinear

# 不写书名、作者等 YAML frontmatter
python3 "<skill-dir>/scripts/epub_xhtml_to_markdown.py" book.epub book.md --no-frontmatter

# 兼容旧工作流：输出一个合并的 Markdown，不生成章节目录
python3 "<skill-dir>/scripts/epub_xhtml_to_markdown.py" book.epub book.md --single-file

# 明确覆盖已有输出
python3 "<skill-dir>/scripts/epub_xhtml_to_markdown.py" book.epub book.md --force
```

## 输出规则

- 默认按章节输出，并创建一个 Obsidian 总装文件。例如：

  ```text
  book.md
  book_chapters/
  ├── 001-序章.md
  ├── 002-第一章.md
  └── 003-第二章.md
  book_assets/
  └── ...
  ```

- 总装文件包含 YAML frontmatter、章节目录和正文嵌入：

  ```markdown
  ## 目录

  1. [[book_chapters/001-序章|序章]]
  2. [[book_chapters/002-第一章|第一章]]

  ## 正文

  ![[book_chapters/001-序章]]

  ![[book_chapters/002-第一章]]
  ```

- 章节文件名使用三位 spine 序号和 XHTML 首个标题，保证排序稳定；没有标题时使用源 XHTML 文件名。
- 总装 YAML frontmatter 尽量读取 OPF 的 title、creator、language、identifier、publisher 和 date；缺失字段不编造。
- 图片写入 `<Markdown 文件名>_assets/`，保持书内相对目录，避免同名文件冲突。
- 用户明确需要一个文件时使用 `--single-file`，章节间用 `---` 分隔。
- 忽略 CSS、脚本、字体和不在 spine 中的导航资源。
- XHTML 解析失败时记录警告并继续其他章节；如果所有章节都失败，则以非零状态退出。
- 转换器面向语义内容，不承诺复刻字体、分页、浮动布局或复杂表格样式。

## 故障处理

| 症状 | 处理 |
|---|---|
| `File is not a zip file` | 文件不是有效 EPUB/ZIP；确认下载完整且扩展名未伪装 |
| 找不到 `META-INF/container.xml` | EPUB 结构损坏或不是标准 EPUB |
| 找不到 OPF/manifest/spine | 报告包结构问题，不按文件名盲目拼接正文 |
| 部分 XHTML XML 解析失败 | 报告具体章节；可先用 EPUBCheck/编辑器修复非法 XHTML 后重试 |
| 总装文件没有展开章节 | 确认总装文件和 `<书名>_chapters/` 位于同一个 Obsidian vault，并在阅读视图检查 |
| 输出几乎为空 | 检查是否为图片型或 fixed-layout EPUB；此 skill 不应改走 OCR，除非用户另行要求 |
| 图片缺失 | 检查图片是否为远程 URL、data URI、加密资源或 manifest 外文件 |
