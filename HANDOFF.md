# 当前开发交接

## 从哪开始

- 玩家按 [快速体验](README.md#快速体验) 操作。唯一默认场景是 `scenes/launcher.tscn`；不要拿旧的样例 JSON 当作当前启动方式。
- 改启动和日记：`scripts/launcher.gd`、`scripts/launcher_ui.gd`、`baker/launcher_worker.py`。
- 改视觉：`baker/desktop_tinyworlds.py` 和 `runtime_tinyworlds/build_region.mjs` 管场景；`scripts/diary_replay.gd` 管播放；`scripts/player.gd` 和 `scripts/pixel_transport.gd` 管人物和交通素材。
- 临时地图、试玩录屏、构建产物和 API Key 放在本地，不进 Git；`saved_logs/` 是历史烘焙工具的本地输出路径，不是现行回放历史。
- 资源署名见 [角色素材](assets/characters/CREDITS.md)、[Tinyworlds 上游许可证](runtime_tinyworlds/upstream/LICENSE) 和各数据源的使用说明。旧原型只供查阅：[归档](archive/legacy-player/README.md)。

## Windows 无预置发布检查

1. 安装与项目匹配的 Godot 4.7 导出模板，用 `Windows Clean` 预设导出 `LifeLogRPG.exe`。单个 EXE **不是完整便携包**。
2. 在一个**新的临时目录**组装发布文件：EXE 同级放 `runtime/`，内含当前版本的 `baker/`、`runtime_tinyworlds/` 和 `config.json`，以及已验证的 Windows Python（`python/pythonw.exe`，含 Pillow、requests 等依赖）和 Node（`node/node.exe`）。不要复制开发机的具体地图、个人文件、配置或运行缓存。
3. 检查发布包没有 `data/`、`saved_logs/`、`archive/`、测试、虚拟环境和本地密钥。包内只包含通用程序、运行依赖、许可证和使用说明；不要在测试后用已有用户目录重新制包。
4. 用新用户目录或干净环境启动，确认没有预置地图。下载一个公开片区，确认路线，断网重新生成并播放；再确认本机下载和回放历史可继续使用。若仅在云端验证了 Godot 资源包，要另记 **Windows 实机未测**。
5. 跑 `python -m pytest baker/tests/`，再跑 Godot 编辑器导入检查。Windows EXE、ZIP 和录屏作为发布附件单独交付；不要提交到源码树。
