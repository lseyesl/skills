# 动作回读与交付

源、宿主和镜头各自记录通过、失败或未验证。只验交付范围。保留来源、时间单位、实际帧区间、根位移所有者、修复和复测结果。

- 只交源文件时核对数据格式、时间、事件与告警。Ajian 用[原始检查](ajian-motion.md#source)。项目或外部动作保留可编辑源文件和逐事件复看记录，注明实际采样数和授权来源。
- Ajian FK 保留原 .readback.json，核对遗漏骨、通道误差和 targets 残差。禁止用下方通用检查替换 FK 专项验证。
- [控制器和重定向](retargeting.md)结果在可信副本上用以下命令独立重开。map.json 是角色职责到实际骨名的非空字典，如 {"pelvis":"Hips","wrist":"Hand.R"}。source 是实际使用的轨迹、控制数据或源动作。只验证映射骨实际运动和宿主静姿，不能证明源动作相似度、约束正确或手脚接触。

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/readback_motion.py -- --host host.blend --source controls.json --output take.blend --armature TrialRig --map map.json --receipt take.readback.json
```

逐帧量测鞋底对独立支撑面、掌心对握点、眼轴对目标，报告误差峰值与时间。先裸绑定，再默认装和指定换装。按[角色表演](../../animation-principles/references/shot-review.md#character-performance)复看实际机位，失败返回源、绑定或镜头责任方。

## 游戏与片段

按角色分别核对片段边界、循环首末速度、位移归属和动作名。导出 GLB 后重导入，对照骨名、时长、腕部峰值、表情通道和根位移。Blender 4.5 从第 1 帧导出独立动作时使用 export_anim_slide_to_zero=True。进入 Godot 后实播并确认移动只执行一次。缺目标引擎时标明未验。

<a id="fit"></a>

## 按镜头风险选检查

重开实际交付工程，记录角色版本、帧区间、测量对象、项目阈值和最差帧。只选与镜头有关的检查。修正或换装后重新量测，沿用相同画幅与阈值。

| 需要验证 | 入口 |
|---|---|
| 脚底、手部、衣层或移动支撑 | [控制器与接触量测](../../blender-python-modeling/references/shot-checks.md)。行走仅在各自支撑段验脚 |
| 道具或肢体的画面间距、位移及出框 | [只读投影检查](screen-motion.md)，无需骨架 |
| 双脚固定的 FK 挥手需要修正 | [站定挥手校准](wave-fit.md)，保留原始动作对照 |
| 视线、表情、衣饰跟随 | [表演层](performance-layers.md)，按现有通道选用 |

只审片时交[动画审查](../../animation-principles/SKILL.md)，不启动生成。重开检查只能验证指定通道，不能替代实际播放。
