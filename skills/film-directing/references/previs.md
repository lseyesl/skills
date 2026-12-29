# 内置 Blender 代理预演

按当前问题选读。下文的拍法和检查项可独立使用，工具输入以实际接口为准。

只比较拍法时先冻结同一份场景、动作、灯光、配色、帧率和审查窗口。导演写 JSON，执行器不接受外部资产、代码或专业后端。无导演知识组也可直接使用相同的执行器和输入契约。仅比较文字方案时无需运行。预演不进入正式资产制作。

## 运行与复看

从本技能目录执行。需要 Python 3.9+、Pillow 10.1+、Blender（实测 4.3.2，后台 Workbench 需要图形上下文）、FFmpeg 的 libx264 和 ffprobe。目标目录必须尚未创建。命令行可用 --blender 指定程序。

```sh
python scripts/previs.py examples/previs.json /tmp/directing-preview --shots examples/coverage.json
```

[场景与第一组镜头](../examples/previs.json)定义蓝方送出包裹、橙方接稳的六秒动作。[分切版](../examples/coverage.json)仅替换 shots 数组。可重复传入 --shots，每组单独生成 take 编号。改变走位或配色时另起一次运行，列明变动，不把它归因为机位差异。

- 先原速看各组 camera.mp4，问谁先握住、谁最后拿走。compare.mp4 每行左侧为同一成片帧，右侧是等比例俯视示意，+Y 朝上。青点为机位，射线示意水平视角，白线标头朝向。图中道具用外接矩形，俯视图不推断立体遮挡。先看单片避免俯视图泄底。
- 每组保留 plan.json、stage.blend、frames、geometry.json 和 blender.log。检查组间 stage 指纹，再按几何风险回看对应帧和前后动作。指纹覆盖除 shots 外的 JSON，跨运行对照还要固定脚本和环境。失败查看日志，在新目录重跑。
- 输出为 640×360 无声工作样片。当前执行移动机位与硬切，支持在镜内移动实体遮挡。转场可查两侧锚点，不合成叠化、字幕、粒子或声桥。两态间需要实际合成的项目另验，不虚报效果。

## 编写输入

- 米制，Z 向上。fps 为 1–120 整数，frames 为正整数。计划从 0 起算，含首不含尾。Blender 和 PNG 帧号加 1。mode 取 diagnostic（诊断）或 director（较柔和的配色），两者使用同一摄影棚光照。
- objects 使用唯一短英文数字 ID，可带下划线或短横线。role 按 lead、partner、third、key、danger、wall、floor、screen、nature 指定蓝、橙、紫、黄、红、灰、深灰、棕、绿。box、ball、cylinder、cone 的 size 为三个方向的全尺寸，track 每项为 [帧,x,y,z,绕Z角度]，位置是中心。
- actor 从双脚之间定位，固定身高约 1.8 米，省略 size。track 在上述五项后追加右臂抬角、左臂抬角、头相对偏航。默认面向 -Y，偏航 +90 度面向 +X。手臂从垂下到前伸为 0 到 90 度。摆腿由位移驱动。道具需独立给轨迹，手部接触和脚滑靠复看，未解算握持或足底约束。
- 轨迹从 0 起严格递增，线性插值，尾部保持。shots 由不重名的 id、start、end、eye（机位）、look（目标）、lens（毫米）组成，连续铺满。可加 intent、end_eye 和 end_look，在该镜最后一帧到达终值。大角度运动需安排中间机位，避免穿墙。
- monitor 列出目标 ID。可选 axis 给两个对象，windows 的每项给目标 id、start、end。要防止提前露出时加 hidden 为 true。分别标出保密和必须看清的窗口。

## 反馈和交接

每帧向目标局部中心区域投九条射线，人物采样胸部，先碰到同一人物的部件也计入 hits。inspect 标记要求可见却零命中，或要求隐藏却有命中的帧。edge_risk 标记受保护目标的包围盒越出画幅或裁剪面，可能偏保守。命中数不能换算成面积、可读率或首次认出时刻。

xy 从图像左上归一化。cuts 中 anchor_delta 为切点两帧中心的二维归一化距离，缺任一侧命中记 null。shot_frames 提供节奏检查。axis_changes 表示摄影机相对两对象连线换侧，人物走位也能触发。按叙事判断是否需要重建方位。先检查原速，再调整一个切点、机位或遮挡窗口，保存新版本复跑。

正式制作只沿用选定的镜号、机位参数、时窗、走位意图、资产尺寸需求和未决风险。在[制作交接](production.md)用实际资产重新验证动作可达性、接触和可见性。代理量测不能替代成片验收。

实机回归从本技能目录执行 `python tests/check_previs_blender.py`，覆盖故意泄底、道具遮挡、越轴和缺失锚点。

## 按导演意图回读与返修

要比较首版与返修，或复看关键表演、物件和运动，请按[关键事件与返修](previs-feedback.md)写入独立的事件检查表。该表只引用已有镜头表的帧与对象，不更改舞台。只做快速预演可沿用上面的命令。

可选案例见[从误读定位局部问题](targeted-diagnosis.md)。
