# DollKit 分件、动作与镜头验收（实验）

[建模入口](../procedures/characters/dollkit.md)定义项目变量。原工具命令从 scripts/dollkit 运行，优先传脚本绝对路径。按实际交付选择检查。上游[复核清单](../dollkit/review.md)是操作参考，正式交付仍走[角色绑定和导出](character-export.md)、[可用资产](usable-asset.md)及原项目约定。

## 先看，再量，再复看

- 原图固定相机、裁区、尺度和方向。用 refcheck.py 预查视图矛盾，compare.py 并排看原图、渲染和轮廓，保留未参与拟合的斜视。翻看 turntable.py 的 sweep、chin、灰模和 holes；区分反面、设计开口和破洞。记录身份特征和误差最大的部位，不能以自绘同源图、IoU 或运行成功替代审阅。
- 独立换装包先跑 check.py（路径、首皮肤关节、法线和权重初筛），再用适配器读取实际 GLB 与清单。后者仅适用于 Doll.export 的单皮肤完整包；普通 GLB、已有 GNM、混合宿主沿用其原生验收。检查骨名、父级、绑定矩阵、部件、每槽默认件、互斥隐藏、纹理和动作名。逐个换装并回读。若引擎或面部驱动是交付目标，实际导入验证缩放、遮挡、表情、重定向和动作循环。
- 晃动骨链、口型、手腕与握点按动作表复测。motions.py 的足部位移统计不判断支撑期脚滑，未匹配的骨名没有覆盖，显式填写 --feet、--hands、--ends、--home 或 --loops，按实际导出采样率传 --fps。形态键和非线性动画需另做实机回放。只在新副本修复，腕部修复后查翻转，再复测腕部和道具。darkfaces.py --fix 会写回，保留原文件。LOD 用 gaps.py 抽查整段动作及内衬，按秒设置 --every，默认 0.3 秒并非逐帧。另看易穿插的快速动作，保留细节损失与性能数据。

```bash
bash "$DK/run.sh" "$DK/refcheck.py" "$OUT/work/views.json"
bash "$DK/run.sh" "$DK/compare.py" "$OUT/Person.blend" "$OUT/work/views.json" "$OUT/compare.jpg"
bash "$DK/run.sh" "$DK/turntable.py" "$OUT/Person.blend" "$OUT/turn.jpg" --preset sweep --style colour,holes
bash "$DK/run.sh" "$DK/check.py" "$OUT" --layers "Tunic>Body,Coat>Body" --poses "$OUT/work/poses.json"
bash "$DK/run.sh" "$DK/../dollkit_adapter.py" "$OUT" --clip idle --clip wave --clip turn --report "$OUT/package.json"
bash "$DK/run.sh" "$DK/motions.py" "$OUT/Person_dressed.glb" --fps 30 --loops idle
bash "$DK/run.sh" "$DK/wrists.py" "$OUT/Person_dressed.glb" --fps 30
bash "$DK/run.sh" "$DK/flips.py" "$OUT/Person_dressed.glb" --fps 30
```

在独立工作副本临时试穿时，可用以下方法。将本 Skill 的 scripts 加入 Python 搜索路径，manifest 用已回读的清单对象，按实际槽名和项目 id 替换 Top、Coat。退出区块时恢复原可见性，脱下时传 None。另查集合遮挡和渲染层，确认底层确实恢复。

```python
from dollkit_adapter import preview_outfit
with preview_outfit(manifest, bpy.context.scene.objects, {'Top': 'Coat'}) as shown:
    print(sorted(shown))
    # 在此求值并拍摄指定姿势
```

## 动态衣层与返修

上游 check.py 的 layers 是同一局部坐标系、离散姿势、默认 0.02 单位射线、超过 0.2% 才报错的初筛。记录非零命中。它会忽略厚度修改器，可能漏掉深穿透、两个顶点之间的交叉和中间帧。需要动态验收时在实际工作副本使用[求值后检查](../shot-checks.md)，以足底、握点、袖口与领口为独立项目。结合原速回放，保留最差帧、接触位置和不适用原因。

1. 建模交付宿主版本、分件和槽位、材质、骨映射、动作表、变形极值、检查范围与缺口。缺测不能自动通过。
2. continuous-action 在适用时负责映射与步态，animation-principles 核对重量、跟随、接触和剪接后的可读性。分件交叉返建模，轨迹问题返动画，遮挡或切点问题返导演。
3. 仅当进入影片制作时，交出模型、场景、检查计划与报告的文件摘要，以及换装、镜号、源帧和成片时刻。机位或剪辑变更复看画面与映射；拓扑、权重、动作、模拟或衣层变更需重新求值和导出。项目导演负责视觉判断。技术报告不代签。

## 复现测试

在仓库根目录运行 python tools/check.py。显式选择已含 NumPy 和 SciPy 的 Blender 后，用 python tools/check.py --group dollkit --blender /path/to/blender 运行合成分件、换装、整身回读、衣层和 GNM 衣饰适配测试。默认测试不下载模型、编译辅助库或替用户准备推理环境。外部三视图拟合与成片质量必须另行实测。

## 来源与维护

上游 [king78122/dollkit](https://github.com/king78122/dollkit/tree/43263bebbb1e761cf76a42072c9b023ded9eeb26) 1.0.0，见 [MIT](../../scripts/dollkit/LICENSE) 和 [第三方说明](../../scripts/dollkit/NOTICE.md)。保留原 scripts 和 12 篇 references；原 Skill 流程合入本库，不安装第二入口。更新时对比固定提交，复核本地差异（按需加载、后台禁用自动执行、采样与修复保护、说明文档）并重跑独立测试。

Ajian 动作沿用[宿主交接](../character-delivery.md)。先查裸绑定，再查同动作同帧默认装及替换装。指链不全时记录缺失与实际握持代理。sway 链、眼神和道具归属单独验证，不能用源脚滑报告签收目标。
