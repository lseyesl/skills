[English](CHECK.md)　 · 　[简体中文](CHECK.zh-CN.md)　 · 　**日本語**

# 動きを確認する

`--check` は完成した JSON クリップを読み込み、床と重力に照らして測定します。何かが見つかった行には確認すべき時刻が表示されるので、かかとが何秒で滑るかをそのまま報告できます。AI エージェントがモーションを生成した後に同じ結果を読むこともできます。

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

## 各行の測定内容

| 行 | 測定内容 | 時刻を表示するしきい値 |
| --- | --- | --- |
| slide | かかと、または足指の付け根の点が、接地中（両足が立つ高さから 4 mm 以内）に床に沿って動いた距離 | 1 cm |
| dip | かかと、または足指の付け根の点がその高さより沈んだ深さ | 1 cm |
| pop | 前の 2 フレームと後の 2 フレームを通る 3 次曲線から関節が外れた距離。前後あわせて 0.25 秒間の通常値の 4 倍以上の場合 | 1 cm |
| fingers | 指または親指の関節の、レストポーズからの角度 | 120° |
| follow | 0.12～0.90 秒で手のひらが 20° 以上回転し、5 本の指の付け根のワールド回転角の中央値がその 30% 以下の場合。物に手を添えている場合は意図した動きか確認します。 | 左右の手ごとに警告 |
| fall | 重心の下向き加速度。0.1 秒の区間で読み取ります。滞空ごとにそのフレームだけでも当てはめます | 1.3 g |
| load | 両足にかかる力（体重比） | 5 |
| grip | 両足に必要な摩擦係数。水平方向の力を垂直方向の力で割った値で、両足が体重の 0.8 倍以上を支えている間だけ計算します | 1.0 |
| balance | 圧力中心から足裏の点までの距離。前後 0.3 秒のあいだ接地が変わらないときだけ計算します | 5 cm が 0.1 秒 |

しきい値は `movement/check.py` 冒頭の定数です。`--out` を指定すると、測定結果を JSON（メートル、秒、度、g）で書き出します。各行の最大値と、`kind`、`at`、`value`、`text` を持つ `found` のリストが入ります。

## 対象外

- 支えとして数えるのは床だけです。椅子に座る、机にもたれるクリップはバランスを外れたと判定されます。`props` 行にはクリップに含まれる物体が表示されます。
- バランスは立っている間だけ判定します。ステップや歩行・走行は判定しません。
- 脚は、その足の着地や蹴り出しの前後 0.05 秒はポップの判定から外します。軌道が実際に折れるためです。
- 手が物の上で止まるとポップとして表示されることがあります。このチェックは物体を認識しません。
- 重心は `movement/support.py` の固定の部位別重みを使います。圧力中心には回転の運動量を含めていません。

---

[Ajian Motion](../UPSTREAM.md)
