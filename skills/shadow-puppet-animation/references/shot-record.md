# 记录与示例

复用项目已有记录结构；下列是最小信息契约，不是新增渲染器 API，也不要求重复生产总控。拆件仍保留 splitter 的原生 manifest；由项目适配层关联这些记录。

<a id="rehearse"></a>

## 从原生分件生成镜头

固定二维舞台的排练可以直接使用 [rehearse_shot.py](../scripts/rehearse_shot.py)。它调用拆件工具的 `animate`，用同一次渲染实际求出的姿态检查接触。以下命令在仓库根目录运行；安装到其他位置时，使用对应脚本和镜头文件的实际路径。需要 Pillow、FFmpeg，以及同级的 `2d-cutout-animation`。单独安装的拆件工具可用 `--splitter-scripts` 指向其 scripts 目录。

```bash
python skills/shadow-puppet-animation/scripts/rehearse_shot.py \
  --shot skills/shadow-puppet-animation/examples/lantern/shot.json \
  --output ./lantern-take-01
```

复制[可编辑示例](../examples/lantern/README.md)后修改 `shot.json`。其中 `manifest`、`motion`、可选的 `stage` 和 `contacts` 均相对该 JSON 所在目录。只需选一个 `clip` 并在 `beats` 中按先后列出要回看的帧号和标签。帧号沿用动作自身的起始编号。画面里需要读清的接触，在 contacts 文件中写成「谁的哪个点，在什么区间，靠在哪里」；纯空镜可省略该文件。中文事件标签可用 `--font` 指定本机中文字库。

输出目录使用新名字，每次保存独立版本。先看 `shot.mp4` 确认动作和结果，再用 `beats.jpg` 看关键姿势，用 `contacts.json` 定位超差帧，回到 `preview/clip-000/frames/` 查手指穿插、衣袖缝隙和道具前后关系。退出码 1 表示声明的接触超差，此时可保留影片用于返修；输入或渲染错误返回 2。片中需要台词、声音或摄影机运动时，继续交由项目后端制作。

<a id="svg-closeups"></a>

## 推近时从 SVG 母版出图

录入参考图时先校正可见轮廓、眼线与刻口，并给要单独活动的片指定组名。单张截图看不到袖后和手后的位置时，可用同一动作的相邻帧补证。参考、静态分组母版和经过试动的分件各自保留。[从参考画面取得可编辑 SVG](../../shadow-puppet-image/references/vector-from-reference.md)

在已有镜头 JSON 中添加 `"svg_sources": "svg-sources.json"`，沿用上面的排演命令。来源表将现有 manifest 中的绘制片映射到一个或多个 SVG 的组。角色和幕景可以来自不同文件；导出需要本机 Inkscape。没有矢量源的片沿用自身的位图密度。来源表可参考[交灯分件映射](../examples/lantern/svg-sources.json)和[分件导出说明](../../2d-cutout-animation/references/svg-export.md)。

排演用实际播放的每一帧检查绘制层和进入画幅的部件包围框，计入父级缩放、转动和镜像。取伸长最大方向的倍率，向上选取能保持所有已绑定部件逻辑尺寸的最小整数密度，再统一导出。原片宽 7 个纹理像素、密度为 2 倍，它在画布上占 3.5 个逻辑像素，导出倍率应为偶数。例如交灯镜头把人物放到原设计的 1.8 倍，导出 2 倍纹理，仍交付 640 × 360。分件按原逻辑位置合成，避免先把它缩回 1 倍再放大。输出的 `assets/` 可直接供其他镜头复用。仅有 PNG 的镜头继续使用原 manifest。

查看 `density.json` 中每片的 `peak_scale`、首次达到峰值的 `frame` 和实际纹理密度 `raster_scale`。`undersampled_parts` 列出已上屏而源像素不足的片。该量测针对排演器的最终画布；后期另裁切放大或更改交付分辨率时，按新的上屏尺寸重新导出。审片时固定姿态、背景和输出尺寸，对比鼻尖、眼线、衣纹细桥和握灯手，复核接触报告。稿中未画的细节需补画；屈肘时袖片被拉长需修正拆件或关节。

## 最小记录

| 记录 | 内容 |
|---|---|
| 参考 | URI／本地路径、SHA-256、时间码、审阅方法、实见／推断／建议、限制 |
| 风格 | 身份锚点、角色与环境配色、纹样尺度、平面程度、材质光感、目标参考维度 |
| 资产 | ID／版本／文件引用、朝向状态、控制父级、绘制层序、枢轴、接触锚点、隐藏区策略、目标和已验收范围 |
| 镜头 | shot_id、fps、帧区间及时间原点、场所、相机、开始／结束状态、注意力中心、上下镜连续性 |
| 动作事件 | actor、target、动作意图、阶段、接触／释放／命中时间、锚点、结果、声音同步点 |
| 审阅 | 产物版本／哈希、范围、方法、时间码、通过／失败／未验证、证据与剩余问题 |

## 可执行到后端前的镜头示例

这是原创制作示例，不是对参考 A/B 的逐帧转录。具体数字为排练起点，必须实播调整。

```yaml
shot_id: SH010
status: planned
purpose: 行人停下，把篮子交给同伴后离开
clock:
  fps: 30
  space: shot-local-frame
  interval: '[0, 180)'
  global_start_frame: 900
assets:
  - id: walker
    state: right-facing-carry
    manifest_ref: resolve-existing-character-manifest
  - id: receiver
    state: left-facing-wait
    manifest_ref: resolve-existing-character-manifest
  - id: basket
    anchors: [handle, base]
movement_owners:
  root_paths: project-backend
  limb_pose: character-animation
  basket: contact-state-controller
  background: static
  camera: static-orthographic
beats:
  - frames: '[0, 60)'
    intent: 持篮靠近
    contacts: ['walker.hand -> basket.handle', 'alternate support feet -> ground']
    result: 到达同伴前
  - frames: '[60, 90)'
    intent: 停步并递出
    contacts: ['walker.hand -> basket.handle', 'both feet -> ground']
    result: 篮子进入双方手可及空间
  - frames: '[90, 105)'
    intent: 对方接稳
    contacts: ['walker.hand -> basket.handle', 'receiver.hand -> basket.handle']
    result: 双方短暂共同持握
  - frames: '[105, 135)'
    intent: 交出篮子
    contacts: ['receiver.hand -> basket.handle']
    result: walker 松手；basket 切换控制时保持世界位置连续
  - frames: '[135, 180)'
    intent: 行人离开
    contacts: ['receiver.hand -> basket.handle', 'walker support feet -> ground']
    result: 同伴持篮留在场内；延续到下一镜
occlusion:
  - 递物时袖片不得盖住双方手与提手的关系
review_required:
  - 原速确认停步、递物与离开的意图
  - 逐帧确认接触重叠阶段和控制切换无跳变
  - 检查宽袖搭接、脚底支撑、篮子尺寸与下一镜状态
```

示例未绑定真实资产，不可直接称可渲染。执行时解析资产引用，填写真实锚点与层序，按后端支持转换为实际时间线；不能将示例中的文字约束直接当作已实现的 IK。

## 原速不可用时的记录示例

```yaml
scope: SH010
artifact_sha256: actual-output-hash-required
methods:
  still_frames: reviewed
  sampled_sequence: reviewed
  continuous_original_speed: unavailable
  audio: not-reviewed
conclusion: 采样中未见明显轮廓断裂；接触连续性、节奏与音画同步未验证
quality_claim: 不可声明达到参考片动态品质
```

## 风险任务走查

发布或升级本技能时可用 [行为评估案例](../evals/evals.json) 对指令进行前向测试。给执行者原始任务与必要素材，再对照判据，不把期待答案预先塞进任务。无真实资产／渲染和原速审阅时，只能记录为规划走查，不能记为作品验证通过。

## 交接动作复测

沿用原记录引用事件表、姿态和预览版本。用独立锚点逐帧检查闭区间，保留 visual_review: pending，直至正式机位检查。相机不变也需看前后片、袖口、持物手和道具的实际层序，标出第一次遮住交接的帧。改层序只复测相关遮挡与相邻切点；改锚点还要重查整段支撑。二维朝向按剪影与层序判断，不要求三维法线。
