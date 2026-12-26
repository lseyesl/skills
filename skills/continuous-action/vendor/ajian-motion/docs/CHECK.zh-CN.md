[English](CHECK.md)　 · 　**简体中文**　 · 　[日本語](CHECK.ja.md)

# 检查动作

`--check` 读取一段完成的 JSON 动作，对照地面和重力进行测量。发现问题的每一行都会给出该看的时间点，反馈时可以直接写出脚跟在第几秒滑动。AI 代理生成动作后也可以读取同样的结果。

```sh
python motion.py --check examples/walk.json
python motion.py --check local/hello-21.json --out local/hello-check.json
```

```text
walk.json | 4.00 s | 241 frames at 60 fps
slide    no heel or ball travels over 1.0 cm while down (16 plants, most 0.1 cm)
pop      every joint keeps to the path its neighbouring frames trace (most 0.4 cm off)
fingers  no digit turns over 120 degrees from rest (most 22)
fall     the mass centre drops at 0.2 g at most (free fall is 1 g)
load     the feet carry 1.3 body weights at most
grip     the feet need a friction of 0.3 at most
balance  not judged, the footing never stays the same for 0.6 s
watch    nothing over the limits
```

## 各行测量的内容

| 行 | 测量内容 | 给出时间点的界限 |
| --- | --- | --- |
| slide | 脚跟或前脚掌的点在贴地期间（距双脚站立高度 4 mm 以内）沿地面移动的距离 | 1 cm |
| dip | 脚跟或前脚掌的点低于该高度的深度 | 1 cm |
| pop | 关节偏离由前两帧和后两帧确定的三次曲线的距离，且达到前后共四分之一秒内常见值的四倍 | 1 cm |
| fingers | 手指或拇指关节相对静止姿势的角度 | 120° |
| follow | 0.12–0.90 秒内掌部转动至少 20°，五个指根在世界空间中的转角中位数不超过掌部的 30%。接触物体时可能有意保持指向，需回看确认。 | 左右手分别提示 |
| fall | 质心向下的加速度，按十分之一秒读取。每段腾空另按其自身的帧拟合 | 1.3 g |
| load | 双脚承受的力，以体重为单位 | 5 |
| grip | 双脚所需的摩擦系数：水平力除以垂直力，仅在双脚承受 0.8 倍体重以上时计算 | 1.0 |
| balance | 压力中心到脚底各点的距离，仅在前后各 0.3 秒内接触不变时计算 | 5 cm 且持续 0.1 秒 |

界限是 `movement/check.py` 开头的常量。`--out` 会把测量结果写成 JSON，单位为米、秒、度和 g：各行的最大值，以及包含 `kind`、`at`、`value`、`text` 的 `found` 列表。

## 不包含的内容

- 只有地面算作支撑。坐在椅子上或靠在桌上的动作会被判为失去平衡。`props` 行会列出动作附带的物体。
- 平衡只在站立时判断，迈步和步态不做判断。
- 腿在自身落地或蹬地前后二十分之一秒内不判断跳变，因为那时轨迹确实会转折。
- 手停在物体上时可能显示为跳变。检查并不知道物体的存在。
- 质心使用 `movement/support.py` 中固定的各段权重。压力中心未计入转动动量。

---

[Ajian Motion](../UPSTREAM.md)
