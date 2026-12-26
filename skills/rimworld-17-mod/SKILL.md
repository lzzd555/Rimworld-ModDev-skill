---
name: rimworld-17-mod
description: 制作或修改明确面向 RimWorld 1.7 的 mod：Def、C#、剧情/界面、资源检索或上游整合，使用 1.7 配置与接口证据。
---

# RimWorld 1.7 制作

先恢复 [检查点](../rimworld-mod/references/project-state.md)，锁定用户目标 1.7 和工程身份。目标改变时返回相应分支，不套用示例配置。

1. 按 [本地查证](../rimworld-mod/references/local-lookup.md) 核对 1.7 实际构建/上游来源；已匹配的记录直接复用，画像只在比较历史证据时查看。
2. 执行 [公共制作过程](../rimworld-mod/references/production.md)：需求 → 用途/真实类型 → 上游/配置契约 → 具体计划与制作模式 → 功能小循环 → 验收。沿用已确认方案，真正未定玩法/资源才让玩家选择。
3. 查询只展开相关 1.7 接口/模板/用法；实际引用 Harmony 时核对该版本真实 DLL 的规则。原始 XML、运行时 Def、源码/DLL 各自记录证据。
4. 输出与引用绑定目标，实际游戏触发/生命周期未测则明确未验证。只改任务范围，修改接口后检查配置与消费者。

按任务选读[资源检索与联动](../rimworld-mod/references/resource-discovery.md)、[分支对话](../rimworld-mod/references/dialogue.md)、[界面原型](../rimworld-mod/references/ui-prototype.md)或[行为边界](../rimworld-mod/references/mechanics.md#行为边界与恢复)。

多个独立取证、功能或审查块主动按 [并行分工](../rimworld-mod/references/parallel-work.md) 交给可用且获授权的子 agent，主 agent 统一处理取舍与合并。共享参考缺失是安装问题，应完整安装统一插件 rimworld-moddev；不生成手写副本或再次调用通用路由。
