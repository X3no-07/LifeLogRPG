# 测试与验收

以下命令从仓库根目录运行。准备 Godot、Python、Node 及依赖的方法见 [README](../README.md) 和 [Tinyworlds 原版运行说明](../runtime_tinyworlds/original/README.md)。每项改动先选择受影响的测试，全部合并后再检查组合路径。

## 自动检查

```sh
python -m pytest -q baker/tests/
godot --headless --path . --editor --import --quit
```

Python 覆盖路线、地图数据、渲染适配等，其中不少测试使用模拟数据。目录整理涉及的示例工具可单独检查：

```sh
python -m pytest -q baker/tests/test_example_tool_entries.py
```

Godot 脚本在导入完成后可分别执行，例如：

```sh
godot --headless --path . --script res://tools/tests/test_diary_route_draft.gd
godot --headless --path . --script res://tools/tests/test_download_range.gd
godot --headless --path . --script res://tools/tests/test_generic_loading.gd
godot --headless --path . --script res://tools/tests/test_npc_walk.gd
```

历史保存及删除测试会创建和移动测试数据，必须使用**全新、隔离的应用数据目录**。Linux 示例：

```sh
lifelog_test_data="$(mktemp -d)"
XDG_DATA_HOME="$lifelog_test_data" godot --headless --path . --script res://tools/tests/test_local_history.gd -- --isolated-history-fixture --delete-history-fixture
XDG_DATA_HOME="$lifelog_test_data" godot --headless --path . --script res://tools/tests/test_local_history.gd -- --reopen-history-fixture 1
XDG_DATA_HOME="$(mktemp -d)" godot --headless --path . --script res://tools/tests/test_remove_history.gd -- --fixture-delete-history
```

Windows 应使用单独的测试用户或确认隔离了 Godot 应用数据的测试环境；不要对现有用户存档运行这些样例。`check_loading.gd` 需要实际渲染画面，不等同于无头测试。

原版渲染契约检查：

```sh
node --test runtime_tinyworlds/original/original_smoke.test.mjs
```

该测试需要先安装 Node 依赖；完整场景的两项检查还需要匹配当前平台的官方签名 spatial 扩展。缺少时应记录失败及原因，不把其余通过项当作完整渲染通过。

## 从真实入口验收

按改动选用例：地图下载与重开；同名地点、标点、范围和路线确认；骑行／开车接驳；可靠公交或轨道站序；跨区转场；建筑高度、岸线、植被和高程；镜头、人物与历史保存／删除。通用地图算法使用此前没处理过的地区；当次要求五个独立样例时分别记录证据。

需要交付 Windows 包时，再从干净用户环境打开 EXE，确认无预置地图、下载、离线回放和历史重开。截图、真实地图、模拟样例和 Windows 实机结果分别记录。当前已知限制见[仓库检查](REPOSITORY_REVIEW.md)与[开发交接](../HANDOFF.md)。
