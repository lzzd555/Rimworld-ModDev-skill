---
name: rimworld-help
description: 引导首次接触 RimWorld mod 工具链的用户开始工作，或在用户询问技能选择、制作路径和下一步时读取当前状态并推荐可执行入口。
---

# RimWorld 工作引导

先读项目约定，理解用户想做什么以及是否已有工程/工作记录。先确认目标 1.6/1.7/双版本，再用普通语言说明当前阶段与一个推荐动作；只有真实存在不同目标时给两三个选择，不把全部入口、范围或工具一次倒给新用户。

- 用户只说想做 mod：询问最关键的玩法/修改目标，同时检查现有工程与环境，不先要求用户懂 Def、Harmony 或级别。
- 用户要首次配置、缺命令、连接不上工具：进入 rimworld-setup 的环境流程；该技能不可发现时读当前版本相邻的 [环境技能](../rimworld-setup/SKILL.md)。
- 目标已明确：进入 rimworld-mod 的用途/类型分析、契约与具体计划确认；沿用已有同意，不要求再选技能或重复点“开始”。模糊目标按 [制作循环](../rimworld-mod/references/workflow.md) 给玩法关键选项，真正未定数值/资源再按制作模式处理；六种范围由目标与证据判断。
- 有错误或不符合预期：按 rimworld-debug 定位。要准备发行包用 [发行准备](../rimworld-release/SKILL.md)；明确要上传或更新 Steam 创意工坊时用 [工坊发布](../rimworld-publish/SKILL.md)，先核对本地产物与发布计划。
- 明确 1.6/1.7 时优先相应 rimworld-16/17-mod 或 debug；版本未定/双版本走通用路由。给已有 1.6 工程增加 1.7 时用 [迁移入口](../rimworld-17-migrate/SKILL.md)，先区分基本可玩或改进实现。菜单/地图能进但功能触发后报错或失效，走 [地图后诊断](../rimworld-debug/references/post-map-debug.md)，不只判断能否启动。
- 已有工作记录：按 [续作入口](../rimworld-mod/references/project-state.md) 判断继续/添加/调整/停止，核对文件与证据，恢复模式、确认与下一动作；只读相关部分，不每次重查。避免覆盖独立 mod 或套用示例身份。
- 用户问需要提交什么：按当前目标给必要资源清单，读取 [资源分支](../rimworld-mod/references/assets.md)；区分已有素材、可起草文本、可复用和真正缺失，不让用户先猜尺寸、图形类或翻译键。只涉及补丁或数值时不要求整套美术资料。
- 用户要生成或编辑普通图形：进入独立的 [美术技能](../rimworld-art/SKILL.md)，由它处理来源、规格、制作和视觉证据。
- 查找已有物品或联动资源先做[资源溯源](../rimworld-mod/references/resource-discovery.md)。剧情对话和复杂窗口按[对话设计](../rimworld-mod/references/dialogue.md)及[交互原型](../rimworld-mod/references/ui-prototype.md)处理。要求实机回归时读[隔离测试](../rimworld-debug/references/runtime-testing.md)。
- 用户要批量统一风格：进入 [美术技能](../rimworld-art/SKILL.md) 的批量 GFX 路线，先锁定基准稿和消费者映射。
- 用户要 Apparel/穿戴图：进入 [美术技能](../rimworld-art/SKILL.md) 的 Apparel 对位路线，准备身体基准和交接证据。
- 用户要动画或图层敏感渲染：进入 [美术技能](../rimworld-art/SKILL.md) 的渲染空间路线，绑定修改仍交回 rimworld-mod。
- 用户要制作、编辑或替换音效：进入独立的 [声音技能](../rimworld-sound/SKILL.md)，先确定事件、材质、时长、循环与试听样稿。
- 用户要让音效配合动画、持续飞行、冲击材质或调整响度：仍进入 [声音技能](../rimworld-sound/SKILL.md)；播放触发与 SoundDef 绑定交回 rimworld-mod。

首次使用且目标工程实际提供脚本时，可运行 `powershell -NoProfile -File tools/preflight.ps1` 做只读检查，不依赖 Python、不安装软件。没有该脚本则进入 setup 核对相关能力，不运行缺失命令或强加目录。

明确用户当前授权后继续必要工作。解释一次关键术语和为什么需要某工具；无需反复确认常规查询、修改与验证。请求必要信息时，继续不依赖答案的工作。

交付给用户的是“当前能做什么、缺什么、下一步做什么”。无需创建完整需求文档来回答简单帮助问题。普通已明确的制作任务直接用制作技能。
