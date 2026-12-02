# 从分组 SVG 导出已配准的高清分件

镜头需要放大脸、冠饰或持物的手时，先找可编辑 SVG 原稿或审阅过的局部描摹稿。以下命令把指定绘制组光栅化到原有分件的逻辑裁片中，产出新的清单和纹理包。未选中的位图逐字节复制，沿用原密度。

```bash
python "$SKILL/scripts/export_svg_parts.py" \
  --manifest ./actor/manifest.json --sources ./actor/svg-sources.json \
  --scale 3 --output ./takes/actor-3x
```

`SKILL` 指向已安装的 `shadow-puppet-part-splitter`。生成需要 Pillow 和 PATH 中的 Inkscape CLI。目标是一个新目录；成功时命令打印派生 manifest 的绝对路径，文件名与输入相同。回放时使用原来的动作、支点与接触坐标。

## 绑定画布与绘制组

```json
{
  "schema_version": 1,
  "layers": [
    {
      "source": "costume.svg",
      "groups": {"long-sleeve": "art-sleeve"}
    },
    {
      "source": "face/trace.svg",
      "source_rect": [120, 45, 113, 139],
      "groups": {"eye-and-brow": "region-brow-eye"}
    }
  ]
}
```

- `source` 相对于 sources JSON 所在目录。每个 `groups` 项的键是当前 manifest 的部件 ID，值是 SVG 中实际的 `<g id="…">`。一个绘制片只能绑定一次。画在同一页的其它组会被隔离，参考图可放在单独的未选层。所选组及其依赖的 `use`、图案、蒙版和滤镜必须由矢量几何或程序滤镜产生。若组内或其依赖含 `image`、`feImage` 或外部内容，请将位图留作原密度图层，并单独绑定重绘的矢量片。样式表的资源引用也会被检查。
- 完整画布的 SVG 可省略 `source_rect`，其原生页面宽高应与 manifest 的 `source_size` 相同。局部稿填写它在静止画布内的左、上、宽、高，四项均为逻辑像素整数；原稿宽高比须匹配。若用 `shadow-puppet-image` 的 `trace_reference.py` 从**同一张已配准源图**裁出了脸，把输出 review 的 `crop_xywh` 填到 `source_rect`。新草稿的切面、归属和藏在背后的部分需先审阅。素材另有缩放、镜像或旋转时，先将局部稿对齐项目画布。
- 同一配置可列多份 SVG。可选 `manifests` 数组按输入清单的文件名选择这一层，例如 `["manifest-handoff.json"]`。当前清单用到的组必须存在。输出不含绘制组以外的参考图和其它场次的角色。
- 导出按原 `crop_origin` 与现有逻辑尺寸裁切。小 SVG 放进较大的部件时，周围留透明；组内可见像素跨出部件注册框时会报出位置。扩大裁片需要在母版统一更新裁切及局部支点。可见笔画、有效透明孔和半透明染色均来自 SVG，原 PNG 才有的手工修补应先回到矢量原稿补齐，或将该片留作位图。
- `pixel_size` 记录真实纹理像素，`raster_scale` 给出它相对于逻辑像素的倍率。纹理宽高与原来的逻辑部件尺寸按倍率对应。逻辑尺寸允许有小数，例如 2× 的 7×5 纹理占 3.5×2.5 逻辑像素，重新光栅化时可选 2×、4× 等偶数倍率。程序调用 `compatible_scale(manifest_path, sources_path, minimum)` 会返回满足下界且所有被绑定部件都可整像素输出的最小整数倍率。CLI 的 `--scale` 按指定值执行；不兼容时提示下一可用倍率。导出的推测区遮罩使用最近邻注册到新纹理，并与新图的可见区域取交集。

## 回读与审阅

新包内的 `svg-export-report.json` 绑定源清单、来源配置、使用的 SVG 与输出文件哈希。若原件由拆件编译器生成，会先核验原报告和文件，并记录原报告哈希。静止画面、动作及镜头忠实度仍需审阅。保留源矢量、原始编译包和审阅记录，在同一画幅比较新旧输出。尤其查看实际放大的脸角、透孔、细线和腕口遮挡，以及手与道具握点。放大原位图未增加原稿中能辨认的结构。
