# Snow 独立右手蓝本

[Snow-Hand-R.blend](Snow-Hand-R.blend) 是独立右手的制作蓝本。集合 `Snow Hand.R` 内有手部网格和独立 FK 骨架。网格有 1,335 个基础面、两层 UV 和一个开放腕口。摄影机与灯光放在另一个集合，便于只追加手部。

| 帧 | 姿势 | 来源 |
|---|---|---|
| 1 | 张掌 | Snow 的 `Hand Spread` |
| 25 | 握拳 | Snow 的 `Hand Fist` |
| 50 | 剪刀手 | 在 Snow 指点姿势上采用张掌中的食、中指控制值 |

[掌心与手背参考图](Snow-Hand-R-gestures.jpg) 记录三个样例。示例手势由骨架动作和对应形态键共同组成。回到可编辑底模时，在任务副本解除手骨架和形态键的示例动作，清零表面修形并重置骨骼姿态。新手势按[手部姿势验收](../../references/acceptance/hand-poses.md)检查。腕口需按目标前臂匹配轮廓。使用左手时可以按角色骨架镜像网格、权重与骨轴后，复查拇指方向和弯曲。

## 来源与再生成

来源为 Snow v4.2 的 `snow_v4.2.blend`，SHA-256 为 `80fd0a81bca90f0efdcdcb98422df0e198ae57f4a1c239e13fb795922779b1fc`。按腕部裁取 Snow 左手并镜像，整平开放腕口。保留源 UV 和指部权重，将变形骨导出为独立 FK 层级，再烘焙姿势和对应表面修形。[Blender Studio 的 Snow](https://studio.blender.org/characters/snow/v4/)

署名为 **Snow Rig (CC) Blender Foundation | studio.blender.org**，授权为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。蓝本的 Blender 文本和资产集合均记载来源与许可。

用 Blender 4.5 LTS 运行 [生成脚本](../../scripts/build_snow_hand_template.py)。输出路径请使用任务目录中的新文件名。

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python skills/blender-python-modeling/scripts/build_snow_hand_template.py -- \
  /path/to/snow_v4.2.blend /path/to/Snow-Hand-R.blend
```
