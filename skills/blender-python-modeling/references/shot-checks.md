# 求值后接触与控制器检查

用于三维角色的量测。二维幕面仍按自己的像素坐标审查。先在副本中设置测试动作，保留原始骨架、控制器和模型。由事件表独立确定承重时间与目标，不得每帧用被测手脚的位置反算目标。

在本技能目录运行，使用可信项目副本和新的报告路径。

```bash
blender -b --disable-autoexec shot.blend --python-exit-code 2 -P scripts/shot_checks.py -- plan.json report.json
```

```json
{"checks":[
  {"id":"hand","kind":"contact","frames":[12,18],"mesh":"Hand","vertex":8,"plane":"GripTarget","distance_m":0.002,"penetration_m":0.001,"degrees":12},
  {"id":"stance","kind":"control","frames":[8,13],"substeps":2,"mode":"lock","armature":"Rig","bone":"Foot.L","support":"Deck","distance_m":0.003,"degrees":2}
]}
```

帧使用工程原生编号，含首尾。substeps 为每帧划分数，默认 1，2 表示检查半帧。以角色尺度、交付画幅、支撑面和风格校准阈值，上例只是格式示意。查看脚本退出状态、当次报告、每项状态和帧号。没有有效报告时标未验证。通过只说明所选量测满足阈值。

## 手部与支撑

- contact 以独立目标物原点为锚点，局部 +Z 朝向接触物。逐时刻重新取得修改器求值后的局部网格，检查指定顶点到锚点的距离、顶点法线与目标反向法线的夹角、整个被测网格相对无限平面的最小有符号净空。按场景单位转换为米。
- 只选有稳定顶点编号且适合该平面的局部接触网格。核对拓扑、法线和有效接触面。曲面握持、双面衣物或任意两网格碰撞改用项目对应采样器，不能从本工具推出全身无穿模。接触前后、松手和指间轮廓另看连续回放。
- 外部采样可在 scripts 目录导入 shot_checks.verify(track, spec)，按 contact_track.py 的输入提供一段单点轨迹。spec 声明 id、frames 和 substeps。缺帧、关闭激活或错误 ID 不能算完整通过。底层 contact_track.audit 只检查收到的样本。必测净空需显式设 require_clearance 为 true。
- 先确认手能到达，再定手型与腕向。超出骨架可达范围交回动作设计，避免拉长手臂。单个接触段拆成接近、接触、承重、释放，分别核对持有者和支撑者。

## 控制器试验

control 使用求值后的输出骨，测位置与转角。移动平台指定 support（刚性物体），不随平台移动的测试省略它。每种测试需在时间线上确实制作相应动作，工具不替你触发开关。

| mode | 准备 | 复核 |
|---|---|---|
| match | 在两个端点以 FK、IK 分别复现同一姿势，反向再做一次 | 比较同一输出骨首尾。对手、腕、肘分别测试，另比静置位和首帧 |
| lock | 移动躯干或平台，保持支撑 | 全区间相对首样本检查。脚跟抬起后换前掌接触点，避免误判正常滚动 |
| step | 在关键帧间切换或伸直，增加子帧 | 检查相邻样本跳变。阈值按采样间隔调整。另看肘膝朝向和极限压缩，连续不等于朝向正确 |

控制器、权重或衣服有改动时复测动作极值和中间帧。相机改动仅在量测依赖屏幕空间时重算几何，正式构图始终重看。

contact_track.py 及合成单测改编自 [Kailli 0b13fe9](https://github.com/remi-kailli/blender-procedural-animation-skill/tree/0b13fe9cdc30b79fc08aee9e1c29b2e395c67ede/skills/three-d-hands-contacts/scripts)，本库另实现覆盖检查与求值采样。[许可](../LICENSE-Kailli)

## 衣层与角色版本

在上述 plan 的 checks 中按需加入 layers。可选 character 用于正式镜头绑定，下例指纹为占位示意。需要绑定时保存并重新打开实际工程，填写锁定宿主或整身交付件的真实 SHA-256。分件、外部链接、缓存与时间映射另列入直接依赖。技术报告保留 visual_review 为 pending。

```json
{
  "character":{"run_id":"R7","shot_id":"S001","model_sha256":"0000000000000000000000000000000000000000000000000000000000000000"},
  "checks":[
    {"id":"girl-cuff","kind":"layers","mode":"closed","outer":"Sleeve","inner":"Body","frames":[12,18],"substeps":2,"penetration_m":0.0002},
    {"id":"girl-straps","kind":"layers","mode":"intersection","outer":"Straps","inner":"Shirt","frames":[12,18]}
  ]
}
```

- 对当前场景中可求值的不同网格，按世界变换及场景单位计算三角面相交，保留示例面号。两种模式命中均标 REVISE。设计允许的缝合处单独划分检查区域并记录排除依据。不要用宽松阈值掩盖交叉。
- closed 要求内层闭合、定向一致、无自交，逐外层顶点进行多方向奇偶判定。penetration_m 仅用于埋入深度，默认 0，算法数值偏移为 0.0000001 米。汇报超限点数、最深值和示例顶点。先检查网格尺度与拓扑，不能据此证明不存在自交、微小薄层或帧间碰撞。
- intersection 允许开放内层，只查表面相交，不能排除完全埋入，不接受非零深度阈值。需要体积检查时另建经核对的封闭代理，记录差异。高速动作加密子帧并复看连续输出，核对缓存、驱动、渲染与视口修改器一致性。
- 计划绑定时报告写入 character、scene_sha256、plan_sha256、source_fps。重复测量用新报告名。建模只交量测，动画复核运动，制作流程按需绑定[镜头证据](../../ancient-tales-production/references/shot-evidence.md#character-checks)。

Ajian 的 source-check.json 在中性比例上发现可疑时刻。按秒映射到工程帧，在相邻帧和半帧复查。以独立地面、杯柄、座椅或移动平台为准。脚跟与前掌分段，接触区间不得为空。报告源动作、控制器、蒙皮和换装各自最差帧，退回对应制作环节。
