# 当前开发交接

先读[协作约定](AGENTS.md)。界面变更先确认样张。以下记录需与目标分支的后续提交核对，测试以[测试指南](docs/TESTING.md)为准。

## 双世界城市 RPG 开发计划

交接分支 `docs/dual-world-rpg` 的[完整开发任务书](docs/DUAL_WORLD_RPG.md)可单独转交开发 AI。首版按文中 A 到 D 验收自由探索、双世界切换、NPC 自主生活和回家存读档。这次仅提交设计与交接说明，游戏入口和运行逻辑未变。开发时请从下方的正式入口接入并另行验收。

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

## 手机试玩排障：济宁回放变成空白底图和红线

2026-12-08 的对照案例，复现路线为「齐鑫花园 → 万达广场任城太白路店」。

- **源码版本对，不代表跑的是现行渲染流程。** 试玩制作方报告使用了 `b978751`，但那次新产物走的是旧 FireRed 俯视渲染，原始画面就只有米色底图、红线和起点标注。具体是调用了旧入口，还是其生成链路另有分支，未拿到完整命令和日志，不能断定。这个结果不是 Tinyworlds 的画质验收。
- **查到楼轮廓，不等于把它用进画面。** 据当次对照，在起点 400 米范围，OSM 没有建筑轮廓，Overture 查到 116 个，但这批轮廓未提供高度或楼层。这个数字是数据源对照，并不是已合并或已画出的楼数。地表和海拔也未在那次产物中证实。缺高时可以注明示意或未知，不应称为真实楼高。
- **GitHub 源码和手机试玩是两份交付。** 当时试玩编辑预览为 v38，公开链接仍是 v37，而且没有拿到同机位的 v38 手机实播截图。不能只凭计时器在走就认定公开版更新或排除播放器裁切。

**正常入口复跑：卡在地图下载。** 随后使用 Godot 启动器，以 2.0 公里半径下载两次，均未进入路线确认和渲染。据复跑报告，Overpass 主源返回 HTTP 502，响应说明查询队列已满；备用源虽返回 HTTP 200，正文却是数据库文件错误，不是可用地图数据。这次没有新的 Tinyworlds、Overture 入图或楼高验收结果。HTTP 200 也要检查响应内容；限次重试同一范围后仍失败，再评估额外数据源，不使用旧产物顶替。

下一次按顺序验收：

1. 在干净用户目录启动 `scenes/launcher.tscn`，走「下载地图 → 识别地点 → 确认路线 → 生成回放」，不用旧烘焙脚本、旧地图缓存或预制图替代。先按 [原版渲染依赖说明](runtime_tinyworlds/original/README.md) 装好运行组件。
2. 记录源码提交、实际入口、下载范围、渲染器调用与产物路径。对照同范围的 OSM、Overture 拉取量及去重后实际进入渲染的量，分开记标注楼高、楼层和缺失数；同时记录地表、海拔是否进入渲染。如果只生成了旧俯视图或说不清实际渲染器，先修调用链，不移植旧分支来顶替。
3. 对同路线、同机位、同时间点、同缩放，保留新生成的原图和手机实播截图。原图有问题就查数据和渲染；原图正常但实播不一致就查素材版本、缓存和裁切。发布后另用公开链接确认实际版本和画面。
