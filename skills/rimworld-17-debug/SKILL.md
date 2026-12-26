---
name: rimworld-17-debug
description: 诊断并修复明确发生于 RimWorld 1.7 的 mod 加载、运行、UI、存档或性能问题，检查可选依赖和回归场景，按实际日志与功能触发回归。
---

# RimWorld 1.7 排错

恢复相关功能记录，确认目标 1.7、当前产物和实际错误会话。读 [版本契约](../rimworld-mod/references/version-data.md) 与 [1.7 画像](../rimworld-mod/data/profiles/1.7.json)，来源冲突保留未决，不误用其它修订版证据。

执行 [公共排错过程](../rimworld-debug/references/debug-workflow.md)。1.7 接口/绑定问题先查 [兼容方向](../rimworld-debug/references/migration-1.7.md)，命中后局部核对。

进菜单/地图后触发才失败或静默失效，读 [地图后诊断](../rimworld-debug/references/post-map-debug.md)，对相关首次/重复/生命周期验证；库增加消费者，日志无异常不证明通过。新增玩法或重大取舍才返回已确认制作计划的变更部分。

需要跨模组对照时先按[资源溯源](../rimworld-mod/references/resource-discovery.md)复查提供方。需要运行回归时按[隔离测试](../rimworld-debug/references/runtime-testing.md)区分编译、进程内断言和真实画面。

独立调查/修复块按 [并行分工](../rimworld-mod/references/parallel-work.md) 使用可用且获授权的子 agent，主 agent 统一合并和验收。共享参考缺失应完整安装统一插件 rimworld-moddev，不生成副本或回调通用路由。报告修复、证据、未验证与下一步，不擅自启动游戏、改游戏配置或发布。
