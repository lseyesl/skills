# Face Studio 版本检查与按需安装

Face Studio 的 [插件源码](../assets/addons/artisan_face_studio_addon.py)随技能分发。其 `bl_info.version` 是要求版本的唯一来源，`bl_info.blender` 给出支持的最低 Blender 版本。发布插件代码变更时同步提升版本。插件为已有 Face Studio 绑定的角色提供面板、滑杆及预设操作，绑定和驱动器由角色资产提供。

## 使用前检查

实际使用面板、插件操作器或其预设前，在使用该资产的 Blender 环境中运行 [安装脚本](../scripts/ensure_face_studio.py)。后台任务在其自身 Blender 进程内执行脚本。设置了自定义配置或脚本目录时，检查和后续工作必须使用同一套目录。

```bash
blender --background --python-exit-code 1 --python /path/to/blender-python-modeling/scripts/ensure_face_studio.py
```

需要只读核对时，在同一命令末尾添加 `-- --check`。输出 JSON 给出要求版本、磁盘版本、当前启用版本和安装路径。后台命令在插件未就绪时退出非零。

脚本在缺失时安装、版本较旧时升级、已安装正确版本但禁用时启用，完成后重新检查启用版本并保存偏好。已启用且版本一致时直接复用。检测到更高版本、多个安装位置或外部目录内需要升级的旧安装时，会报告具体状态或路径，供选择合适的 Blender 配置后重试。Linux 上可以用独立的 `BLENDER_USER_RESOURCES` 目录隔离任务配置。

如果是在已有的实时 Blender 会话中工作，用 [MCP 脚本加载方式](mcp-workflow.md#execute-persistent-scripts)在目标会话执行以下代码。该调用只管理 Face Studio，MCP 桥接插件仍遵守其独立安装流程。

```python
import runpy

helper = runpy.run_path("/path/to/blender-python-modeling/scripts/ensure_face_studio.py")
result = helper["ensure_face_studio"]()
print(result)
if result["status"] != "ready":
    raise RuntimeError(f"Face Studio is not ready: {result['status']}")
```

验收插件时查看实际启用版本，并在带 Face Studio 绑定的角色文件里通过 N → 脸部确认面板和所需控件可用。只验安装流程时用独立用户配置检查首次安装、正确版本复用、禁用后启用、旧版本升级及更高版本保留。

## 眼形细调

1.4.1 起，添加控件前会拒绝使用绝对形态键的网格，保留原有动画。可使用无形态键或相对形态键的兼容副本。左眼和右眼的复位只清除对应的偏移，双眼联动值独立保留。复位双眼联动不清除单侧偏移。复位全部眼形会清除三个面板的眼形细调；复位整个眼眉组还会清除当前步骤的其他眼眉参数。

Face Studio 1.4 在 **N → 脸部 → 局部修形 → 眼眉** 提供「添加通用眼形细调」。在对象模式选择已有 Face Studio 绑定，点击后会取样零位的可见眼裂和两颗眼球，按各自的实际宽高生成形态键。原眼睛定位、眼裂开合和眼球比例仍可使用。

| 控件 | 作用 |
| --- | --- |
| 上／下睑中央弧度 | 分别移动睑缘中央，固定眼角 |
| 上／下睑内侧、外侧弧度 | 分别改变靠鼻或靠耳的局部弧线 |
| 内／外眼角横向 | 分别调整两个眼角的横向位置 |
| 眼裂倾角 | 联动两端高度，改变眼裂斜度 |

每类均可对双眼操作，再切「左眼」或「右眼」叠加；同一眼的双眼值与单侧偏移合成到滑杆范围内。驱动修改睑缘及其缓冲区，并按眼球曲面补偿部分前后位移。两颗眼球仍使用原有控制。扩展时保留原预设姿态，导入上一个布局的预设时新参数默认归零。

适用条件为骨架局部 -Y 朝前、+Z 朝上，场景中唯一一个使用该骨架变形的脸部网格，其两颗独立眼球是名称以 `.L`、`.R` 结尾的网格子物体。升级前把其他表情形态键归零、确保脸部网格数据为单用户，并保留可见的中立眼裂。装入插件后，现有兼容模型需点击一次按钮来建立对应形态键；已经升级并保存的模型可直接使用。检查正面和双侧前斜的睑缘、眼球贴合与邻近皮肤过渡，然后再叠加既有五官和表情参数。
