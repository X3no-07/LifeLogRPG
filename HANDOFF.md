# 当前开发交接

先读[协作约定](AGENTS.md)。界面变更先确认样张。以下记录需与目标分支的后续提交核对，测试以[测试指南](docs/TESTING.md)为准。

## 双世界探索（当前可玩）

分支 `feat/dual-world-rpg`。任务书见 [`docs/DUAL_WORLD_RPG.md`](docs/DUAL_WORLD_RPG.md)（来自 `docs/dual-world-rpg`）。**已可玩的内容**：下载或选中一张已下载地图 → 启动器点「创建世界 · 自由探索」→ 自动生成街区并进入；在家（书桌=旧日记回放、照片墙、门口）按 E 出门，WASD 自由行走，Tab 随时切换现实/奇幻，E 互动，F5/F9 存读档。

- 生成：`baker/world_district.py`（OSM 步行图、建筑/水面、剧情点位、奇幻层、NPC 班底、双世界栅格、瓦片网格）+ `baker/world_tiles.py`（`runtime_tinyworlds/build_region.mjs` 的 `framing:"explore"`：固定原点/比例，一次进程画完所有瓦片；原版渲染器缺 DuckDB 扩展时回退到上游渲染器）。
- 运行：`scripts/world/world_data.gd`（寻路含奇幻浮桥、投影、栅格碰撞）、`scripts/world/world_sim.gd`（唯一时钟、NPC 记忆/关系/性格、事件队列、三种傍晚、跨界、存读档、`explain()` 开发检查）、`scripts/world/world_explore.gd`（分块绘制、输入、互动、家、日记回放）。
- 入口：`scripts/launcher_ui.gd` 的 `_build_world_row`（两个按钮）→ `scripts/launcher.gd` 的 `_create_world`/`_continue_world` → 工作进程 `world_build`。
- 存档：`user://world-saves/<pack_id>.json`（临时文件写完再替换，带地图摘要校验，错误摘要不覆盖旧档）。世界资源在 `user://worlds/<pack_id>/`，与 `map-packs`、`bakes` 互不影响。

**已实测**（2026-12-21，Windows，Godot 4.7.2）：
- 合成地图「青水镇」经真实启动器入口走完整条链路：生成 121 条步道 / 65 栋楼 / 2 块瓦片，`WORLD_FLOW_OK`（含真实输入行走、书桌打开旧日记回放再返回、存读档、傍晚自解决）。
- `tools/tests/test_world_sim.gd`：三种傍晚、性格对照（热心→准时 / 冷淡→先做完旧活晚到）、旁人不道听途说、切换 20 次不复制、奇幻浮桥路线不同、灯兽灯芯只取一次、室内切换保房间、四种无干预推进（正常行走/留在奇幻/跳时/存读档重开）结果完全一致、确定性。
- **五个真实地区**（经本机代理走 OSM 官方 API，Overture/WorldCover/高程均就绪，`tools/tests/test_world_real.gd` 从启动器入口逐个创建世界并截图，`WORLD_REAL_OK`）：

  | 类型 | 地区 | 结果 |
  | --- | --- | --- |
  | 老城 | 青岛中山路 | 直接可玩；1761 节点 / 2129 边 / 1301 栋楼；奇幻走空中栈桥 |
  | 校园 | 海大西海岸新校 | 直接可玩；265 节点 / 50 栋楼；跨水浮桥 28m |
  | 新住宅区 | 西安曲江 | 直接可玩；1046 节点 / 749 栋楼；浮桥 62m（水面多边形曾致 GEOS 报错，已用 make_valid 修复） |
  | 滨水 | 青岛浮山湾 | 直接可玩；853 节点 / 211 栋楼；浮桥 54m |
  | 资料稀疏县镇 | 靖远县城 | 直接可玩；522 节点 / 404 栋楼；Overture 补 1961 栋 |

- `node --test runtime_tinyworlds/original/original_smoke.test.mjs`：7/7 通过（此前因 Windows `core.autocrlf` 改写上游文件换行导致 1 项哈希失败，已加 `.gitattributes` 固定 `-text`）。

**未验证 / 已知缺口**：
- 本机直连仍无法访问 Overpass/OSM；五个真实样本是经本机 Clash 代理（`127.0.0.1:7897`，`prefer_direct_osm` 走 OSM 官方 API）下载的。普通家庭网络、无代理时能否下载未验证；Overture 还需本机有 DuckDB `httpfs` 扩展（发布运行时组件，不入库，本次补装到 `duckdb/`，已在 .gitignore 排除）。
- 没有完整人手通关录像：行走、互动、切换、日记、存读档是自动化断言 + 实机截图。
- 奇幻世界的视觉是同一套瓦片 + 覆盖层（光鱼、路灯余光、浮桥/栈桥、灯兽），未单独重绘奇幻瓦片；高程/地形在探索瓦片中未启用（平面）。
- 角色不会被楼体遮挡（只叠 `front` 图层）。
- 切换落点只按「同坐标→最近可行走格→回家门口」三级，未细分「上桥一侧/来路」优先级。
- 网页版点「创建世界」会提示请用桌面版（不发请求）；上班/作息只覆盖第一个傍晚故事，更多职业、商店、家园布置、战斗与收集成长仍是后续目标。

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
