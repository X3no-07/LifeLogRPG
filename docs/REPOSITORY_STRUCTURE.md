# 仓库结构与保留依据

从 [README](../README.md) 开始使用项目；从 [开发交接](../HANDOFF.md) 和 [接口说明](../INTERFACES.md) 接手实现。此页解释目录用途，文件有历史背景并不代表可以直接删除。

| 位置 | 当前用途 | 整理时的注意事项 |
| --- | --- | --- |
| `scenes/`、`scripts/` | Godot 启动器、路线确认、地图回放、人物、交通和存档 | `scenes/launcher.tscn` 是桌面入口；使用真实入口验证。 |
| `baker/` | 地图下载、地点索引、寻路、地图数据处理及 Python 测试 | 同时保留桌面工作进程和旧 CLI 共用模块，见 [baker 索引](../baker/README.md)。 |
| `runtime_tinyworlds/` | 地区渲染、上游画法、Node 依赖和适配 | 两份 `upstream` 各有引用，见[渲染器索引](../runtime_tinyworlds/README.md)。 |
| `assets/` | 角色、地形、交通和图标等项目素材 | 资源署名见各目录说明；使用中的素材不能只因看起来像示例而删除。 |
| `tools/` | 开发工具、地区示例和 Godot 检查脚本 | 示例集中在 `tools/examples/`；旧命令保留，见[工具索引](../tools/README.md)。 |
| `docs/` | 项目全貌、检查记录、分支历史、修复计划和地图说明 | 历史检查记录保留其基线日期，不把它当作最新真实运行结果。 |
| `archive/legacy-player/` | 已退役的旧俯视播放器及其固定示例、接口与交接 | 已隔离 Godot 导入和发布；内容及历史原因见[归档索引](../archive/README.md)。 |
| `exports/` | 本地导出目录，仓库仅保留占位文件 | 导出文件、地图数据和个人存档不提交。 |

## 看起来重复但仍有引用

- `runtime_tinyworlds/build_region.mjs` 和 `relief.mjs` 从 `runtime_tinyworlds/upstream/` 导入模块；原版场景还使用 `runtime_tinyworlds/original/upstream/`。两套文件承担不同调用，不能直接合并或删除。
- `baker/cli.py` 是旧的开发／烘焙入口，不是当前桌面入口；`baker/tests/test_zero_key.py` 仍测试其行为，`baker/` 中也有桌面入口共用的模块。更深入的迁移需单独识别调用方和回归。
- 地区演示脚本不属于无预置版默认数据；旧的 `tools/prepare_*.py` 和 `tools/install_jining_schools_pack.py` 仍是兼容命令，实际实现集中在 `tools/examples/`。

用户下载的地图、个人回放、生成缓存和本地密钥不属于这些已跟踪的历史示例；它们应留在各自用户目录或被忽略的本地路径中。
