# 建模候选与快照回退（实验）

对已保存的独立模型做多方案试改、损坏风险高的返修或原生拓扑保护时使用。已有 [角色拟合](reference-fitting/workflow.md) 的有界搜索沿用其快照和评分。单次简单操作无需启动多分支。实时任务先遵循 [MCP 工作流](mcp-workflow.md)，在已授权的任务目录用 Blender 的 save_as_mainfile(copy=True, relative_remap=True) 保存到全新文件，确认当前路径未变，未经授权不离线运行。禁止重载或覆盖用户正在编辑的文件。

1. 冻结目标、原图、已审基线、允许变动、保护对象、机位和预算。使用可信、依赖齐备的任务副本。下例 plan.json 路径相对配置文件，镜头 direction 从目标指向相机，span 是正交宽度，按已校准尺度填写。固定帧、姿势、颜色和灯光条件，不允许候选脚本调整这些设置来改善评分。
2. 每个候选写独立 Python 文件，提供 edit(scene) 函数，在对象模式返回。只改当前场景中的目标，不保存、不切换文件、不写外部资源。脚本拥有本机 Python 权限，进程隔离不能撤销文件、缓存、外链或网络副作用。运行前审查脚本。
3. 宿主运行下方命令。基线另存一次，每个分支重新加载它，在独立 Blender 进程修改并另存，再由单独进程回读和渲染。输出目录必须全新。仅接收运行完整且有 results.json 的记录。失败分支保留日志和中间件，排除出选版，下一分支自动从基线继续。出现拒绝时整批退出非零，基线或冻结输入异常则整批停止，禁止使用不完整结果。
4. 查看 base 与各 needs_visual_review 分支的 view0-clay.png、view0-material.png 等，按 views 顺序与原图逐一比较。按[局部验收](local-feature-review.md)记录改善、退化和未知。满足目标且保护项通过才将该分支 scene.blend 的哈希及理由记入任务记录并作为下一轮输入。否则保留上次已审版。回退靠舍弃分支，原件始终保留。不得自动替换实时场景或跳过交付回读。

```json
{
  "source": "reviewed.blend",
  "protect": {"Head": "topology", "Body": "mesh"},
  "edits": {"A": "jaw.py", "B": "cheek.py"},
  "studio": {"center": [0,0,1.6], "scale": 0.3},
  "views": [
    {"target": [0,0,1.6], "direction": [0,-1,0], "span": 0.4},
    {"target": [0,0,1.6], "direction": [1,-1,0], "span": 0.4}
  ],
  "resolution": 512, "samples": 8
}
```

```bash
python3 skills/blender-python-modeling/scripts/model_trials.py plan.json trials-01 --blender /Applications/Blender.app/Contents/MacOS/Blender
```

topology 精确比较基础网格顶点数、边和面索引序列，允许调点，不能证明语义对应或修改器输出不变。mesh 另比较基础坐标、当前帧求值网格及世界矩阵，适合完全锁定的独立部件。没有整件锁时显式给空对象。局部保护、UV、形态键、权重、材质、其他帧和外链另验。新拓扑方案单独立项，不得放宽已有保护来通过本轮。透视匹配、非确定性模拟及特殊渲染设置另做专项复验。
