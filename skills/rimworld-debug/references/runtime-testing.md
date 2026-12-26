# 游戏进程内回归测试

先定失败场景、目标构建和需要的证据，按风险选用测试。不要求每项逐级跑完。

| 级别 | 可验证 | 不能由此证明 |
| --- | --- | --- |
| T1 静态 | 文件、引用、编译、加载候选 | 游戏已加载、补丁已生效 |
| T2 离线 | 对话分支、状态转换、布局计算、模拟进程退出与清理 | 游戏内能触发 |
| T3 游戏进程 | 测试档中实际执行过的生成、工作、结算、读档与断言 | 正常玩家流程中被跳过的步骤、画面体验 |
| T4 画面与操作 | 真实点击、反馈、遮挡、布局、完整玩家路线 | 未覆盖的分支或加载组合 |

## 隔离运行

工具 [runtime_test.py](../scripts/runtime_test.py) 面向 **1.7 .NET 10**，按 macOS 1.7.5041 rev1065 的 `GenFilePaths`、`Root_Entry` 和 `SaveGameFilesUtility` 设计。其它平台或修订需先核实可执行文件、Mods 路径、`-savedatafolder` 和开发者模式自动读档行为。1.6 不使用该探针，先走 [地图后诊断](post-map-debug.md)，需要进程测试时单独核对对应 Managed、生命周期和隔离方式。

1. **构建**。使用本机 SDK 10 和对应游戏目录的 `Assembly-CSharp.dll`、`UnityStubs.dll`。以下命令从技能目录执行。仅 `build` 不部署、不启动，输出编译结果和哈希，临时产物随即清理。
2. **准备**。使用可信、经检查的本机模组和场景。指定一份可复现的测试存档和匹配的 ModsConfig，核对目标模组 DLL 的部署副本与构建哈希。先关闭其他游戏会话，确认有启动游戏、暂时放置测试模组的授权。自定义 C# 在游戏进程拥有本机权限，文件夹隔离不能限制第三方代码、Steam 或引擎日志。先保存必要的旧日志。
3. **运行**。仅显式 `run` 会创建独立数据目录，在副本中启用开发者模式、追加测试模组、把测试档复制为 `Saves/Autostart.rws`，并在指定游戏 Mods 内临时创建唯一探针目录。游戏启动后校验会话、数据目录、游戏版本与实际模组顺序。自动脚本中不点击切换模组配置或重启游戏。默认超时 180 秒。正常结束、超时或异常退出均清理本次临时目录。若系统强制终止工具，检查残留的 `ModDevProbe-*`，确认归属和游戏已退出再清理，不批量删除。
4. **复核**。保留独立、非发行的报告目录。每次生成唯一子目录，`result.json` 记录会话、哈希、版本、模组、断言、tick 和跳步说明，`process.log` 仅含该子进程标准输出和错误。对照本次 [实际日志](diagnosis.md) 查漏报。日志和存档可能含个人信息，不默认提交。退出码 0 表示本次构建或指定场景通过，1 表示运行验收失败，2 表示参数或准备错误。实际组合不符、空断言、缺少结束标记、异常退出或进程输出含 ERROR/FATAL 均不得判通过。

```bash
python3 scripts/runtime_test.py build --game-dir "$GAME_BIN"
python3 scripts/runtime_test.py run --game-dir "$GAME_BIN" --mods-dir "$GAME_MODS" \
  --mods-config "$FIXTURE/ModsConfig.xml" --save "$FIXTURE/Before.rws" \
  --reports "$REPORTS" --timeout 240
```

`GAME_BIN` 指向可执行文件和程序集所在目录，macOS 为 `RimWorld.app/Contents/MacOS`。独立报告根应位于游戏、模组、配置、存档树之外。默认 [Scenario.cs](../scripts/runtime-test/Scenario.cs) 只检查已进入游戏并存在玩家基地，专用场景自行覆盖其余断言。

## 扩展场景与复验

复制场景到工程外的测试区，给两条命令追加 `--scenario /path/Scenario.cs` 及按需重复的 `--reference /path/Mod.dll`。额外 DLL 仅用于编译，运行时必须由真实启用的模组提供。`run` 自定义场景还需 `--interventions "调试清敌，加速移动"`，无跳步写 `none`。可将下面的函数放入样例类，核对任务重复生成的风险。

```csharp
public static bool Step(Action<bool, string> check)
{
    var quests = Find.QuestManager.QuestsListForReading;
    check(quests.Count(q => q.root?.defName == "ExampleQuest") == 1, "Exactly one quest");
    return true;
}
```

[探针](../scripts/runtime-test/Probe.cs) 在进入游戏后先暂停。Step 在游戏线程调用，长事件期间等待。通过静态阶段字段确保动作只执行一次。检查前置条件后再触发入口。等待工作或状态变化时按需恢复游戏速度并返回 false，下一帧复查，禁止阻塞主线程。用 `check` 记录断言，失败即停止。至少执行一个场景断言，完成时返回 true，工具将退出本次测试进程。

- 分别检查目标对象生成、实际交互、结算一次和重复入口。切换派系、跳过冷却、直接移除状态等快捷动作需写进报告。直接移除状态只能证明恢复逻辑。
- 读档测试由场景调用目标版本存档入口保存为 `Checkpoint`，待保存完成后再返回成功。工具保留副本 `Checkpoint.rws`。第二次以它作为 `--save`，使用只验证持久化和重复触发的另一场景。失败运行留下的存档仅作诊断。测试档含探针信息，不回写正式存档。
- 可选依赖开启和关闭分别执行独立会话，使用同一测试基线或等价前置状态。只比较对应构建的报告，区分缺依赖、场景假设错误和模组回归。界面、渲染仍需 T4。

## 开发者预览

复用正式窗口、对话树和条件，调试入口只切换上下文。优先用选中的合格小人，临时肖像不落图、不登记到剧情状态。禁用奖励、招募、研究、任命和任务结算回调，避免顶掉真实剧情。正常关闭、Esc 和异常都释放临时对象，恢复临时修改。比较预览前后的任务、库存、人物和存档字段。独立测试探针及其源码、DLL、测试档和报告不进入发行包。
