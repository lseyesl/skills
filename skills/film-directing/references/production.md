# 完整动画制作与镜头交接

先定输出、媒介和既有资产。完整制作由导演维护一个镜头表，按当前阶段加载资料，不一次展开所有工具。短任务只处理请求范围。已有角色先验宿主，已有动作先核授权和用途。明确不生成、不联网或指定方案时以用户要求为准。二维分件和皮影走其专项，不能强塞三维量测。沿用项目已有技能锁、场景和正式[交付契约](../../ancient-tales-production/references/技能协作与交付契约.md)，不额外授予批准。

需要低成本试镜时，先在 board 内用[代理预演](previs.md)核对走位与可读性。锁定方案后把镜号、时间基准、机位、动作意图与待验帧交给正式制作。仅在正式资产阶段按需调用下表专业流程。代理工程和几何报告不能签署 host、motion 或 take。

| 阶段 | 必须留下的证据 | 不通过时 |
|---|---|---|
| board 导演 | 镜号、帧率、起止、情绪、左右、支撑面、目标位置、最终机位、接触和收势时窗 | 调整构图与时长，先确定观众要看清什么 |
| host [建模](../../blender-python-modeling/SKILL.md) | 已有或新建宿主、比例、静姿、手脚可达性、独立衣层、眼口和辅助通道、试姿 | 回到角色或站位，禁止暗换骨架 |
| motion [动作](../../continuous-action/SKILL.md#motion-source) | 实际动作源、映射、根位移归属、诊断与告警处置 | 重做源节拍或重定向，不用中性骨架签收 |
| take [回读](../../continuous-action/references/motion-delivery.md#fit) | 重开最终工程，按接触、运动和表演需要选择量测项目，检查最差帧 | 对照最差帧修正，重算被影响的下游层，重做量测 |
| review [动画复核](../../animation-principles/SKILL.md) | 实际解码文件、原速观察、关键帧号、重心、轮廓、视线、接触、衣饰回落、遗留问题 | 说明退回阶段与复测结果，导演回看片段和前后剪辑 |

## 三维角色镜头的最小记录

每镜每版独立目录。已有等效记录的正式项目沿用原记录，必须将角色镜头列入 review.character_shots 并提交绑定证据。其余三维角色成片使用下列检查。文件相对 ledger 所在目录。每步写入前检查上游摘要。返修保留原记录，在新版本按依赖复用未变证据。完整交付前无参数再检查，未通过或缺交接时只能报告预演或待复核。

```bash
H=skills/film-directing/scripts/shot_handoff.py
python "$H" shot/log.json --shot S1 --frames 1 96 --stage board --owner director --note '记录机位与节拍' --file artifact=board.md
python "$H" shot/log.json --stage host --owner model --note '记录试姿结果' --file artifact=host.blend
python "$H" shot/log.json --stage motion --owner animator --note '记录来源与告警' --file artifact=motion.json
python "$H" shot/log.json --stage take --owner animator --note '记录重开后的最差帧' --file artifact=take.md --file scene=final.blend --file plan=checks.json --file report=report.json
python "$H" shot/log.json --stage review --owner director --note '记录原速复看结论' --file artifact=review.json --file video=final.mp4
python "$H" shot/log.json
```

将示例备注替换成实际观察。plan、report 来自[实景量测](../../blender-python-modeling/references/shot-checks.md)。

按镜头需要在创建记录时选择附加要求，后续不能切换。两种专项都在 take 步骤追加 `--file fit=fit.json --file camera=camera.json`。

| 镜头 | 创建参数 | 附加证据 |
|---|---|---|
| 普通角色镜头 | 无 | 按实际动作安排控制、接触或衣层检查，保留基础 plan 和 report |
| 道具或角色需要画面净距 | --screen | [投影计划与结果](../../continuous-action/references/screen-motion.md)，不要求站定或锁双脚 |
| 站定挥手专项 | --wave | [挥手计划与结果](../../continuous-action/references/wave-fit.md)，全程双脚锁定 |

单独交源、审片或文字分镜不要求此记录。

review.json 包含 shot、frames、scene_sha256、video_sha256、status 和 normal_speed。实际原速观察完成且无阻断问题才填 PASS 与 true。timing、silhouette、contact、expression、follow 各填对象，例如 `{"frame":42,"observation":"回摆时指尖贴近脸，调整机位后可读"}`。不适用项写理由。脚本校验文件、顺序、样本及记录完整性，视觉结论由实际观察者负责。它无法证明人确实观看了视频，不能替代项目审批。
