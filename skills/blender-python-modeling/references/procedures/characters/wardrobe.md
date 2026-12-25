# GNM Body 纸模衣饰与动作检查（实验）

适合保留人体比例的交领宽袖、褶裙、高髻和纸模鞋。先按[身体选型](character-references.md)确认设计适合 GNM。工具按原生网格测量，服装轮廓由程序参数决定，不会从照片推断衣样。独立头模、自建身体、其他拓扑或写实布料不能直接套用。

## 输入与输出

使用本库导出的可信 V4 身体快照，保留米制、Z 向上、朝 -Y、未改动的 Body 与 GNM Rig、原始顶点组和静置关节。先冻结身体，按[文字设计、已审视图或三维截面](../../modeling-inputs.md)标出裙长、袖口、发型、遮挡与接点。看不见的设计只作推定。先检查身体和原动作，新增骨骼后勿用仅接受原生 92 骨的验收函数重新认定基模。

设置 SKILL 为技能绝对路径。用独立后台进程，输出到新文件。默认生成整套。自定义时可保存下例为 outfit.json。

```json
{
  "garments": {"pleats": 28, "hem": 0.49, "ease": 0.014, "bodice_ease": 0.008, "drop": 0.505, "opening": 0.068},
  "hair": {"locks": 12, "bun_size": 1.0, "length": 0.56, "lock_offset": 0.0},
  "accessories": {"pendant": 0.14, "streamers": true},
  "shoes": {"sole": 0.018, "ease": 0.006, "cuff": 0.118},
  "palette": {"jade": [0.403, 0.564, 0.493]}
}
```

```bash
blender --background --factory-startup --disable-autoexec body.blend --python-exit-code 1 \
  --python "$SKILL/scripts/wardrobe_build.py" -- dressed.blend --config outfit.json
```

[入口](../../../scripts/wardrobe_build.py)创建 Wardrobe 集合和独立分件，输出 dressed.blend 与 dressed.wardrobe.json。两者都要检查，回读失败可能仅有模型。只给衣物上色，保留身体材质和原动作。需要局部分件时可将 shoes、accessories 或 hair 设为 false，关掉发型也会跳过整组配饰。单独调用模块时传同一个 Wardrobe 实例，regalia 还需要 coiffure 和 dress 的返回值。

## 制作与调整

1. [量体](../../../scripts/garment_fit.py)读取静置网格和关节，取过中轴的环并排除手臂，检查腰、胯、胸、颈围及左右足区域。肩部合并多个截面时核对参考，禁止直接沿用异常围度。
2. [衣裙](../../../scripts/wardrobe_garments.py)按约 1.71 米标准体高缩放尺寸。hem 和 opening 是半径，drop 是袖下垂量。先调轮廓和松量，再调褶数。上衣按胸腰截面逐层放量，bodice_ease 是按标准身高计算的单侧松量，范围 0.005–0.025 米，默认 0.008 米。腰带、腰饰和披帛落点同步调整，ease 另管领部和胯部。核对胸腰横向尺寸、腋下褶痕、腰带上缘和裙头交叠，再检查抬臂与弯腰。上衣和交领采样附近四个皮肤顶点，只保留主躯干权重。袖口按前臂轴定向，手腕前保留空间，分开肩覆片、肘褶、翻边和双层袖口。用正面设定核对肩、肘和袖尖的相对高度。宽袖混合臂、肘与左右 drape，长裙使用 Drape、Hem，避免裙摆被双腿分别拉开。
3. [头发](../../../scripts/wardrobe_hair.py)以耳距和眼线缩放发束，locks 控制后发分束，bun_size 控制髻体，改髻后复核簪子。length 取 0.32 到 1.2，鬓发与衣领相交时可按头部尺度将 lock_offset 从 0 逐步增至 0.09，侧面复查悬空。[配饰](../../../scripts/wardrobe_accessories.py)含月簪、花饰、吊坠、披帛与裙边花枝。吊坠用 Pendant.0 和 Pendant.1，披帛为薄片，肩胛扣与腰后端点分别跟随上身和腰部，弯腰和转身时检查翻面、穿袖与挂点。发束随头转动，没有动力学。
4. [鞋履](../../../scripts/wardrobe_shoes.py)逐足构造凸包络，单独检查趾尖、鞋口、鞋底高度和地面。鞋随脚刚性绑定，踮脚和屈趾另做分段。
5. 在副本上检查原始面序、UV、权重、骨骼、驱动器和动作。用[回读检查](../../../scripts/wardrobe_checks.py)的 audit(body, collection, frames) 复验调整后的动作。默认遍历场景起止间每一整数帧，长片按镜头明确检查范围。检查身体对各分件及裙袖、衣发、袖发、裙鞋、披帛与袖、披帛与发的三角面交叉。可传 pairs 增加指定分组。未归一的绑定会抛错。
6. 纸模外观要对照原设定复核。用同机位正面、侧转和背面检查盘髻旋向、后发分束、裙摆高低和落地。必要时关闭发饰核对脸型。纸纹按米制生成，近景检查粗糙度与切边。角色专用妆面与动作另做，形态键调整后复核眼线和唇形。
7. review_required 为真时按对象名和帧号看正侧背、细节与动作峰值。区分发根、肩缝等预期接触与可见穿帮，修改曲线、松量或控制骨后独立复测。交叉数不代表穿透深度，不能排除完全包在内部、自交、未测层对和帧间问题。检查器不做布料模拟或自动消穿。未经多视图和目标动作复核仅交付试样。
