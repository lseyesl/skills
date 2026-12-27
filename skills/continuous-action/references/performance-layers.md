# 表情与次级动作

按[视线目标](ajian-motion.md#targets)处理独立眼骨，看目标时先眼后头，核对眼轴和上限。没有眼骨时按实际瞳孔位移检查，不能报告精确会聚。根据意图选择眨眼、眉毛和嘴角节拍，台词口型单独处理。用现有控制器时保留驱动。仅对已有独立相对形态键和无动画的辅助物体枢轴，可用以下可选层。

```json
{"faces":[{"object":"Face","keys":{"Blink":[[1,0],[12,1],[15,0]],"Brow":[[1,0],[22,0.4],[45,0]],"Smile":[[1,0],[31,0.7],[80,0.3]]}}],"follow":[{"object":"RibbonPivot","armature":"Actor","bone":"Head","axis":[1,0,0],"gain":0.55,"delay":3,"limit_deg":12}]}
```

`blender --disable-autoexec -b fixed.blend --python-exit-code 1 -P scripts/performance_layers.py -- layers.json layered.blend`。形态键写入指定帧和值。辅助物体先挂在跟随的衣摆、发束或饰品支点，按驱动骨局部旋转差在对应局部轴增加延迟，delay 为帧数，limit_deg 为角度上限。静止段应回到原位。该层不创建表情拓扑或模拟布料，拒绝覆盖已有动画。重开最终版本重跑脚锁和相机检查，检查闭眼穿插、口型冲突、发束撞脸、衣摆穿腿与停止后的回落。
