# 数据约定 v1.0

先在现有任务记录或动作数据简记当前行为、观看尺度、接触和身份约束；`parts_plan.json` 是复杂拆分时的可选草案，不是开始素材制作或连续预览的前置文件。草案可记录未知边界／锚点为 null，执行前须解决到真实输入；计划不能直接当作已完成的 manifest。

## 可执行 manifest

```json
{
  "schema_version": "1.0",
  "coordinate_system": "image-pixels-y-down",
  "source_size": [256, 256],
  "nodes": [
    {"id": "torso", "parent": null, "pivot_global": [100, 100], "rotation_range": [-10, 10]},
    {"id": "forearm_l", "parent": "torso", "pivot_global": [120, 120], "rotation_range": [-30, 30]}
  ],
  "parts": [
    {
      "id": "forearm_l_front",
      "label": "角色左前臂前片",
      "character_id": "character_1",
      "node": "forearm_l",
      "file": "parts/forearm_l_front.png",
      "crop_origin": [110, 110],
      "pixel_size": [40, 70],
      "pivot_local": [10, 10],
      "z_index": 4,
      "inferred": true,
      "inferred_region_mask": "masks/forearm_l_front_inferred.png",
      "notes": "肘根增加隐藏接片，结构为推测"
    }
  ]
}
```

以上只是字段示例，不对应真实图片。输入路径相对 manifest 目录，也允许显式绝对路径及其他目录的实际文件；打包时另检查是否完整包含。工具接受 Pillow 可读的 RGB/RGBA 等图像和全不透明矩形，内部转 RGBA；空透明件报错。皮影独立成品通常使用 RGBA PNG，是否需要透明边界取决于实际设计。补全 mask 为灰度 L PNG，尺寸与部件一致，至少有一个非零像素，且不标记完全透明区域。

所有节点锚点是**参考姿态的全局坐标**。无旋转时，PNG 左上角就是 `crop_origin`，`pivot_local = nodes[node].pivot_global - crop_origin`，允许锚点在裁剪边界之外。父节点的静止锚点差即子节点静止位移，无需另行存储重复数据。一个节点可控制多个绘制片，片的 z_index 为全局绘制顺序，数值较大者在前；相同值按 parts 数组先后稳定绘制，Blender 内部使用不同对象深度。

在屏幕坐标下，正角度顺时针。工具对每个节点计算：

`T(node) = T(parent) × Translate(pivot_global + translation) × Rotate(angle_delta) × Scale(scale) × Translate(-pivot_global)`。

根父矩阵为单位矩阵。绘制片参考位置 `crop_origin + native_pixel / raster_scale` 经其节点矩阵变换。参考姿态已烘焙在 PNG 中，因此所有 angle_delta 为 0；不要把原图肢段倾斜角再次当作旋转输入。

姿态可指定 translations/scales，见 [通用工具](tools.md)。

### 逻辑画布与原生纹理密度

每个 part 可选 `raster_scale`，正整数，缺省为 1。它表示每个逻辑像素对应几颗原生纹素。比如一个裁后 `pixel_size: [192, 96]`、`raster_scale: 4` 的袖片占 48×24 个逻辑像素。`pixel_size` 与 PNG 文件的真实宽高必须相同；非整倍数裁边可以产生分数逻辑宽高。推测修补 mask 与该部件 PNG 同分辨率。

`source_size`、`crop_origin`、节点与接触点、`pivot_local`、平移和遮挡规则的 region 始终按逻辑画布填写。一张 manifest 可以混用 1× 舞台和 4× 镂空衣袖。整张画布尺寸改变时同步调整画布坐标；单纯替换更高密度的纹理时沿用原坐标。例如从 4× PNG 上量到腕点距离左边 16 纹素，`pivot_local` 的 X 应为 4。

Pillow 按目标姿态从原生纹理取样。静止且对齐网格的整倍数片件可以直接按目标像素面积合并。旋转或缩放的高密度片在可见范围内做一次仿射取样，再在每个输出像素内合并最多 4×4 个子样本。Blender 将原生 PNG 打包并按逻辑宽高建片。单帧显示效果仍取决于纹样尺度、最终画幅和实际后端的抗锯齿。1× 源图与整数原点静止回组仍逐像素对齐。

`rotation_range` 可省略，提供时是有序有限角度区间；静止参考偏移为 0，需显示静止姿态时应让区间包含 0。它是允许输入的角度范围，尚未视觉验证时须在 QA 中注明“暂定”。元数据合法不代表范围已通过视觉验收。全画布裁剪、半透明皮革叠加效果及运动遮挡切换须另行审查。

连续动作使用 `motion_plan.json` 的 `fps/clips/frames`，见 [工具说明](tools.md)。`target_ranges` 仅在选择关节范围试验时需要，见 [Blender 工作流](blender-workflow.md)。验收失败后缩小 manifest 范围时保留原动作目标及失败证据；不能以限位后成功替代用户要求。

## 最小静态输入

静态道具或单层素材不要求 nodes、node、pivot_local、rotation_range、character_id、label、inferred 或动作计划。parts 非空，每项必需 id、file、pixel_size；crop_origin 默认 [0,0]，z_index 默认 0，inferred 默认 false。动画节点的 pivot_global 必需，parent 默认 null；有 node 的片省略 pivot_local 时从全局锚点与裁剪原点计算。显式给出的局部锚点必须一致。推测区标 true 时仍需实际 mask，不能省略证据。

```json
{"schema_version":"1.0","coordinate_system":"image-pixels-y-down","source_size":[200,120],"parts":[{"id":"prop","file":"prop.png","pixel_size":[200,120]}]}
```

## 可选层级意图

`occlusion_rules` 声明绘制片 `front/back`，可附闭区间 `frames` 与半开画布矩形 `region`；`expected_parents` 声明控制节点到期望父级的映射，根用 null。编译标注同名字段保留到 manifest。引用与范围由 normalize 检查，按实际姿态校验用 [层级诊断](assembly-diagnostics.md)。运动父子循环本身仍由原有 manifest 校验拒绝。帧段规则属于验收意图；动作在关键帧用 `draw_order` 明确指定实际可见片及从后向前的顺序。详见[绘制状态](tools.md#performance-cels)。
