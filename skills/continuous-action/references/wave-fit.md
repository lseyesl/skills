# 站定挥手的角色校准与复验（实验）

仅在要求整段双脚固定、静姿脚位就是目标站位、手臂没有持物时使用。先保存原始烘焙与角色，检查实际臂长、腿长、肩髋宽、头部轮廓、脚底支撑和掌心前向。用单手动作验证侧别。T 姿势导致待机手外张时先校正 A/T 静姿换基，不能靠二次解算掩盖错误绑定。

要求 Blender 可写四元数 FK，直连上段、下段、末端，单位米、Z 向上、角色面向 −Y、角色左侧 +X，骨架应用变换，正交正面机位。默认骨名按 Left/Right 加 UpperArm、LowerArm、Hand、UpperLeg、LowerLeg、Foot，其他角色用 mapping 字典映射到实际骨名。行走、移动平台、带驱动或 IK 的控制器沿用原路线，不能套用静姿锁定。

```json
{"armature":"Actor","side":"Right","face":"Face","palm":"Palm","wave":[25,38,74,87],"gap_px":3,"span_px":18}
```

wave 依次是抬手起点、有效挥手首末帧、收手终点。face 和 palm 必须是分别对应面部和手掌的独立可见网格。按实际交付分辨率、画幅和表演意图调整最小水平净距和手掌中心横摆幅度，不能按失败结果放宽阈值。每次使用新路径，在技能目录运行。

```bash
blender --disable-autoexec -b take.blend --python-exit-code 1 -P scripts/fit_performance.py -- fit.json before.json
blender --disable-autoexec -b take.blend --python-exit-code 1 -P scripts/fit_performance.py -- fit.json camera.json --fit fixed.blend
```

第一次只检查。REVISE 返回非零，检查失败帧再决定是否修正。第二次按腕部原有节拍、可达长度与投影尺寸调整整条手臂，双腿用静姿踝点和朝前的膝向逐帧解算，重开后重新测量。检查报告只覆盖有效挥手段。水平包围范围重叠是风险提示，需要看图确认。未通过不能自动交付。检查出入动作、手指朝向与手臂穿插，独立用[实景量测](../../blender-python-modeling/references/shot-checks.md)检查左右脚全段 lock、实际鞋底及接触；仅脚骨固定不能证明没有悬空。换装、变速或更改镜头后全部复测。
