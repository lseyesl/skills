# 画面间距与位移检查

仅需相机和两个可见网格。适用于道具、分件、角色动作或无骨架模型。使用项目副本，按交付分辨率设定阈值。不要为检查重绑角色或套用站定姿势。

```json
{"subject":"Kite","reference":"Roof","axis":"y","frames":[12,42],"gap_px":8,"span_px":36}
```

```bash
blender --disable-autoexec -b shot.blend --python-exit-code 1 -P scripts/fit_performance.py -- screen.json camera.json
```

- axis 选 x 或 y。先选取动作确实应保持分离的区间，首末帧都测。gap_px 是两网格沿所选轴的最小投影间隙，span_px 是主体中心沿同一轴的最小移动范围，单位为画面像素，均须为正数。
- 脚本对最终求值网格逐帧投影，支持透视和正交全幅相机。查看 samples 的 center_px、gap_px 和 clipped。位移不足、间隙不足或任一网格出框返回 REVISE 与非零退出码。无有效报告视为未验证。
- 一维范围重叠不能证明像素遮挡，机位运动也会造成投影位移。检查透明度、景深、其他前景遮挡和实际可见性仍需看片。持物和交接等有意接触按[接触量测](../../blender-python-modeling/references/shot-checks.md)检查。
- 此方案只读。只有[站定挥手专项](wave-fit.md)接受 --fit。写入新报告，不覆盖旧文件。
