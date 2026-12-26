# 评测入口

正式效果评测、版本对照与专业产物测试执行 [测试输出文档规范](../docs/test-output-standard.md)，从 [报告模板](templates/test-output.md) 开始。输入/输出核验与逐项四分类变化表为必填；测试结果与后续优化动作分开记录。

检索：`python tools/run_evals.py retrieval --split test --output .tmp/retrieval.json`。种子查询包含中英文、错误对象、明确不适用条件和域外问题；此集合用于回归，不宣称独立盲测。

任务契约在 Blender Skill evals/task-suite.json，包含手/轮/绑定的创建、修复、优化与回归。Agent 或操作者需先准备真实输入资产、记录哈希并在隔离工作区执行；不能只转述 prompt 作为运行。技术夹具只校准工具与错误检测，不等于这些任务已通过。

外部记录格式见 [运行记录 schema](schemas/task-run.schema.json)。metadata 包括 revision/model/environment/budget/rubric_version；records 每项有 task_id/repeat/status/severe_error/elapsed_seconds/context_tokens/human_interventions/checks。checks 按任务检查 ID 记录 status；passed 附 evidence 数组（path、sha256），visual 还需 reviewer；unknown/skipped 必须 reason。证据路径相对 evidence-root，禁止逃逸或过期哈希。结构校验不鉴定图片中的内容，审阅者仍承担判断责任。

验证：`python tools/run_evals.py tasks --suite skills/blender-python-modeling/evals/task-suite.json --records <run.json> --evidence-root <run-dir> --output <report.json>`。

比较：`python tools/compare_evals.py <base-report.json> <head-report.json> --output <comparison.json>`。环境/模型/预算/评分版本不同则拒绝比较；缺配对或未验证标记为证据不足。当前比较器仅给任务成功率的保守建议，成本变化单独列出，不能据此自动宣称成本目标达成。发布前仍需核对预先声明的收益目标与回归限制。

技术实机测试：`python tools/check.py --group blender --blender /path/to/blender`。隔离临时目录生成带正确/错误权重的最小夹具、偏心运动反例及可导出绑定；它们不是生产级手/车轮样例。新规范仍为 experimental，真实任务和视觉验收需独立执行。

独立验收：`python tests/test_reconstruction_acceptance.py` 覆盖自然语言检索、近域排除、未知事实、收益判定控制记录及正式提交快照的锁定安装；这些测试不调用模型。Blender group 还运行真实几何的偏心与缺失权重修复实验，生成诊断渲染。详见 [重构能力验证](../docs/verification-results.md)。

真实执行入口为 tools/agent_benchmark.py，独立 wheel-origin 胶囊及校准入口位于 evals/capsules 和 tools/calibrate_capsule.py。运行前必须有绑定当前胶囊/Blender 版本的校准报告，以及预先绑定的比较策略。命令、隔离要求和实际鉴权失败证据见 [P0 执行记录](../docs/p0-execution.md)。控制案例只校准评分器，不代表 Agent 已完成任务。

## 源码与运行产物

测试标准、报告模板、任务契约、可复用夹具、评分器和自动化测试代码随 Skill 提交。单次运行生成的模型、图片、日志、评分 JSON、报告及失败快照默认写入 `evals/runs/<run-id>/`，由 Git 忽略，保留在本地供核验。需要共享时单独交付产物包，不将其混入 Skill 源码提交；报告引用本地证据不能成为已提交入口文档中的失效链接。

## 独立动画会话回归

在有登录态、可用 bwrap、Codex CLI 和制作依赖的隔离测试机显式执行 `python tools/live_film.py film`。另以 board、review 测纯分镜和只审片。每次从工作树复制全部技能到新项目，提示不指定技能名，保留命令记录、候选命令序号及产物列表在忽略的 evals/runs 下，勿提交原始日志。隔离、登录、执行失败记 blocked。退出 1 表示缺证据或越界产物。退出 0 仍是 needs_review。检查命令的实际读取内容、顺序、脚本执行结果、独立重开和解码成片。搜索命令提及路径不算已使用，工具未记录读取不能推断未使用。未进行原速复看不得标记通过。
