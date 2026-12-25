# 镜头复测与输出核验

已有导演母版、镜头记录、QA、素材清单和回执继续各自维护一份。独立任务、早期试片和旧契约不增加审批条件。下列检查按项目需要启用。没有工具时记录缺口并继续可用的复核；必测项缺失不能写通过。

## 任务、证据和复看

在现有任务条目中记录本轮镜号与版本、可改对象、冻结输入、要回答的可观察问题、产物位置和交回对象。目标不可达时退回动作设计，机位遮挡交给导演。并行制作使用各自副本，合并后再按实际输出复看。需要独立审查时，审查者只读成片与依据，逐项记录范围、方法、原话、复现时刻、严重度和建议。同一执行者换角色仍属于自检。技术通过不授予品味、观众或项目批准。

| 改动 | 至少重查 | 可复用条件 |
|---|---|---|
| 焦距、机位、裁切 | 边缘、视线、轮廓、遮挡、相邻切点 | 世界空间动作与量测不依赖相机 |
| 肢体比例、权重、衣物 | 极值、接触、穿插、轮廓和有关模拟 | 无关角色源资产未变 |
| 变速、剪辑、重放 | 帧映射、节拍、声画、字幕及新增采样 | 旧几何只对应原样本 |
| 碰撞体、风场、缓存 | 自可靠缓存点起重新模拟 | 其他模拟与其独立 |
| 配音或字幕 | 对应语言、口型、首尾同步、阅读时间 | 时间和画面均未变时保留纯画面证据 |

依赖不清时扩大重查范围。先回放变更区间和相邻接点，正式交付再完整观看最终编码文件。保存原版定位与新版复测，任何派生报告都不能自动更新 locked 或签署状态。

## 帧序列和实际编码结果

在本技能目录执行。输出为 JSON，0 表示本项技术通过，1 表示需要返修，2 表示无法执行或输入无效。

```bash
python scripts/output_review.py sequence renders f_ 1 240 4
python scripts/output_review.py decode final.mp4 24 240 --audio
```

首例检查 f_0001.png 至 f_0240.png。缺失和空文件需修复；区间外、补零不符和字节相同的连续帧先核对停顿意图。文件非空不保证能解码。后例用 FFprobe 读取流，并用 FFmpeg 实际解码，比对帧数和平均帧率。--audio 只在要求音轨时使用。黑场和冻结提示用于定位，不能判断表演或认定故障。变帧率另查各帧时间戳；回读色彩标签、流起点和时长，检查首尾音画漂移、透明度、重复显示变换。音轨存在不表示已听审。

## 可选的正式证据绑定

沿用 validate_contract.py。需要实际解码时在契约顶层设 require_decoded_output 为 true，需要音轨另设 require_audio 为 true。对已信任的本地媒体启用。旧契约默认仍做离线结构与哈希检查。

需要绑定镜头证据时，review.shot_evidence 使用既有 path、sha256 引用，批准回执同时绑定 shot_evidence_sha256。此引用指向项目从现有记录导出的汇总，不能让工具代签。先生成各镜报告，再生成汇总，最后按既有批准流程产生回执，避免循环哈希。

- 汇总含 schema_version 取 1、run_id、master_sha256、output_sha256、assets_sha256（素材清单文件指纹）和 shots。shots 严格按本次 review.timeline 排序。Gate 4 沿用 3–5 镜样片范围，Gate 5 按对应语言全片范围。
- 每行含 shot_id、required（本镜必测项名称的非空数组）、report（文件引用）、inputs（可选的直接依赖文件引用数组，如机位脚本、动作映射）。检查直接依赖的真实文件。换版后从源记录重新导出，不要复制旧结论再改指纹。
- report 引用的 JSON 包含 shot_id、frames、fps、run_id、output_sha256、checks。checks 使用检查名到结论的映射；visibility、readability 和 required 中每一项都要有明确 pass。未覆盖、缺测、返修、独立评审身份冲突不能当成已通过。原始技术报告另保留，不能用整体退出码填满各项。
- 缺项、旧版本和不同输出的回执均应拒绝。检查只核实绑定与声明，无法代看影片或确认审查者独立性。具体构造见 tests/test_contract.py 的 with_shots。

<a id="character-checks"></a>

## 三维角色逐镜复测

启用角色技术绑定时，在 review.character_shots 列出本次必测镜号，例如 ["S001"]，同时提供 review.shot_evidence。汇总中对应镜头行增加 character_checks 数组，每个元素含 scene、plan、report，三者分别引用已保存的镜头工程、[检查计划及其技术报告](../../blender-python-modeling/references/shot-checks.md)，均使用真实 path 和 sha256。可为多个角色分别提供计划。同一镜头的技术项目 id 必须唯一，使用角色前缀。旧契约和无关镜头可保持原结构。

```json
{
  "shot_id":"S001",
  "required":["girl-cuff","girl-straps","wardrobe","time_mapping"],
  "report":{"path":"review/S001.json","sha256":"<成片检查摘要>"},
  "inputs":[{"path":"edit/map.json","sha256":"<映射摘要>"}],
  "character_checks":[{
    "scene":{"path":"shots/S001.blend","sha256":"<场景摘要>"},
    "plan":{"path":"checks/S001-plan.json","sha256":"<计划摘要>"},
    "report":{"path":"checks/S001.json","sha256":"<技术报告摘要>"}
  }]
}
```

1. 计划的 character 记录 run_id、shot_id 和 model_sha256，对应已锁定的实际角色资产。把套装清单、外链分件、动作、缓存和剪辑映射加入 inputs。模型指纹只证明该文件在锁定清单中，仍需核对场景确实使用该角色和对应分件。
2. 验证器复核指纹、技术项目、状态与采样范围。每一技术 id 也须在 required 中，外层成片报告除 visibility、readability 还须按同名项复核并写 pass。源帧率不同必须复核 time_mapping。同帧率变速、倒放或重剪也要主动加入该项，检查插帧和剪接两侧。量测未覆盖的区域由动作和导演复看。
3. 新的制作批次、输出或镜头改动按上表确定复测范围，更新依赖和相应报告，重新生成汇总并沿用既有签署。不能手改摘要套用历史通过结果。
