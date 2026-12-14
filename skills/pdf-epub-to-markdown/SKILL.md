---
name: pdf-epub-to-markdown
description: "使用 Marker 将 PDF、扫描书、需版面重建的 EPUB、Office、HTML 或图片转为 Markdown。明确指定 Marker 时使用。普通流式 EPUB 优先用 epub-xhtml-to-markdown。"
---

<a id="pdf--epub--markdown-obsidian"></a>

# 将 PDF 或 EPUB 转换为 Obsidian 笔记

- 只要求阅读时无需转换。按目标库权限核对来源、输出、批量和覆盖范围，保留原文件。转换不自动授权知识摄取或启用付费 `--use_llm`。
- 已有可用 Marker 时核对格式支持。仅管理依赖时检查 uv，见[环境与依赖](references/marker.md#environment)。缺失依赖只阻塞相应转换，继续检查输入和路径冲突。
- 单文件、批量、OCR、图片与异常处理见[转换及排错](references/marker.md#convert)。超过 500 页先试转部分页面。
- 检查实际 Markdown 的章节、OCR、相对图片链接及目标库元数据。交付路径、缺失内容和未验证项。不得移动或删除原始图片导致链接失效。
