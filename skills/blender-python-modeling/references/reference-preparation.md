# 参考路线与证据

普通看图试形或局部返修按[整体与局部分析](reference-image-analysis.md#visual-brief)直接对照原图，说明可见范围和推定部分。透视图匹配原镜头，不冒充正交控制图。需要跨视角确认隐藏结构、制作正式参考整模或使用自动验收时，采用下列路线。自动检查器的单图预览条件只适用于该检查器，普通试形不得据此宣称已通过正式校验。

先用[隐藏结构补全原则](reference-image-analysis.md#complete-hidden-structure)确定被遮部件应如何延续，以及哪一角度能揭示其结构。需要补图时，把这一关系写入生成提示，并在审图时复核。生成视图对隐藏面的描绘仍是推定。

除下述单图预览外，新建参考整模从粗模开始就需要经审查的不同方向参考。仅有单图且获准生成时调用多视图 Skill 补齐方向，不能补齐时标明未验证范围；已有合格多视图可以复用。任何阶段发现遮挡、连接不明或跨视图冲突，可按部位返回该 Skill 补图并复审，然后恢复受影响的建模步骤。

<a id="head-reference"></a>

## 精细面部的头部参考检查

按图片拟合时，对精细头模、角色近景、需要还原人物身份或返修五官时，在选定拟合点和开始细化前执行。与是否采用 GNM 无关。以白裙嫦娥这类需要辨认五官的角色为例，全身 A pose 负责比例，另检查头部是否足以定位眼角、鼻底、唇线和下颌。

1. **检查有效细节。** 在原始像素下看全图与脸部裁区，按目标镜头和容差判断能否区分需要的轮廓、遮挡与转折。记下清楚、不可辨及缺方向的部位。放大插值不增加原始证据，不能仅按全图分辨率决定。
2. **按缺口准备。** 先复用足够清晰的原图、裁区或已有已审特写。缺正面细节且获准补图时，实际调用 `concept-multiview-sheet` 的独立头部特写流程，以原图生成单独正面图。先核身份，按需补约 45° 前斜、标准侧面或更小的五官区域。已有清晰正面而缺深度时只补所缺方向。用户限定单图预览、禁止生成或工具不可用时说明限制，继续可验证范围，不给缺证据的部位判通过。
3. **分别交接。** 指明实际复用、生成、未取得的文件及理由。保留原图和裁区坐标，头部特写与整身图分开标定，用眼线、下颌和颈根等共享锚点配回主体。新增特写按本次局部范围单独记录来源、哈希和审阅，核对角色身份、表情、原有风格及跨视图一致性。未通过的候选不进入拟合。局部补图不能替代正式整模的必要方向，也不能混作同尺度整身视图。
4. **限制证据范围。** 生成补充的不可辨细节只是设计推定。原图与特写冲突时以原图可见证据为准，退回修图。按[五官白模验收](procedures/characters/facial-feature-fitting.md)复查同角度特写与整身效果。特写变更后重标受影响的点并重验，不能沿用旧成绩。

## 单图可见外形预览

只要求当前角度可见外形时，使用同一张已审查正交原图作为唯一来源和施工图。记录 `style_selection`、`existing_review`，在 `facts` 写明 `scope=whole_model`、`delivery=preview`、`projection=orthographic`、可见约束 `visible_constraints` 及推定范围 `inferred_regions`。只有隐藏结构和姿态调整均不影响目标时才把 `needs_hidden_shape` 与 `needs_pose_normalization` 设为 false。用 `require_preparation(path, task_id, mode="reference", allow_preview=True)` 检查；只授权预览（`preview_only`），对照原图复核轮廓、连接和识别特征。禁止据此认定背面、实测尺寸或正式还原通过。透视、关键遮挡、动作依赖隐藏关节或升级正式交付时，重新准备多视图并按目标验收。

## 选择路线

| 路线 | 使用条件 | 不允许的替代 |
|---|---|---|
| 生成的 | 透视/遮挡、隐藏结构或姿态影响本次构建，需要生成规范视图 | 只导入照片、凭经验写坐标、拿模型渲染倒充前置参考 |
| existing_reviewed | 已有适合本次范围、实际审查过的视图或校准资料 | 有几个图片文件就认定可用；参数配方代替视图证据 |
| single_view_sufficient | 已有模型局部编辑（facts.scope=local_edit）或下述整模预览，合适正交单视图足以约束当前范围，无待补隐藏体积/姿态 | 对复杂透视产品图一律说“单图足够” |
| no_reference | 真正无视觉源的原创任务 | 用户提供图片却选择 original 绕行 |
| user_waived | 会话已有明确用户豁免并记录实际指令 | Agent 自己决定省时间或替用户批准 |
| diagnostic_only | 为定位参考矛盾做明确诊断实验 | 把诊断模型、旧粗模或静态 fitter 当完整交付 |

concept-multiview-sheet 在安装依赖中是 optional，不代表选中生成路线后可以省略。已有合适来源无需重新生成；需要生成时必须读取并实际执行该 Skill，默认用内置图像工具提供原图作为参考。不可用时说明阻塞并继续独立工作，不偷偷切回经验建模或另一收费服务。

## 必须留下决策和证据

项目从 [路线模板](../assets/reference-preparation-template.json) 建立记录。source_images 是实际原图；construction_images 是实际导入的独立视图。记录投影、是否需要隐藏结构/姿态补全、用途和理由，不能按想走的路线反过来编造事实。

类人角色的辅助 T pose 正背图随项目参考单列，注明姿势、方向、哈希及可解释的区域。用它们追踪腋下、袖底和腰侧的连接；拟合主姿势轮廓时只向 construction_images 提交该姿势的控制图。若既定控制姿势本身就是 T pose，沿用已审正背控制图。

generated 路线还需要：

1. generation_record 文件引用：tool 为 builtin-image-generation，reference_images 为原图列表，prompt 为实际提示词文件，outputs 为输出列表。每项使用 path/sha256。记录来自实际调用，不是在模型做完后补计划。
2. source_fidelity_review 文件引用：实际原图/生成图哈希、审阅者、observed 关键约束、原/候选区域、finding 和证据；未过关键项不能构建。
3. 多视图一致性记录：按已有 multiview_review 校验姿态、投影、尺度和允许范围。源图忠实不意味着跨视图一致，反之也一样。
4. Blender 实际导入和标定。生成图片与 JSON 校验不能代替这一阶段。

相对路径按记录文件所在目录解析；模板不是通过证明。图片/提示词/审查变化后旧哈希不能继续通过。existing_reviewed 和 single_view_sufficient 使用 existing_review 引用，其 JSON 包含 status=passed、实际 finding 及带哈希的 construction_images；不能把自己写的“可信”当作照片被校准的证明。纯原创显式使用 no_reference 和两个空图片列表。

## 执行入口

[reference_preparation.py](../scripts/reference_preparation.py) 是标准库检查器。模板 REFERENCE_PREPARATION 必须指向决策文件；即使 BUILD_MODE=original 也需显式声明 no_reference。它在场景/几何构建前验证路线、文件和哈希，并参与下游签名。它不会看图，事实与忠实度仍需实际审阅。

fitter 新建 build / 无 source 的 optimize 必须传 --reference-preparation。已有 source 的局部优化/render 不强制重生成图。实验仍需显式 diagnostic_only 决策并传 --diagnostic-only，不能升级为正式建模通过。

    从reference_preparation 导入require_preparation
    decision = require_preparation
        项目 / "reference-preparation.json", task_id, 模式="参考",
        construction_images=[project/"references/front.png", project/"references/right.png])

源图检查通过仅证明声明和证据新鲜，还必须验证一致性、标定和视觉结果。不允许任意直接 bpy 脚本绕过后宣称完整执行 Skill。评测应独立检查路由、实际生成记录、源图审查和标定；缺失是前置失败，不能只扣少量过程分后继续算可用交付。
