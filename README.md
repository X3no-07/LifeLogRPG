# LifeLogRPG

**把走过的路，变成可以回放的像素世界。**

LifeLogRPG 用真实地图和你的日记，生成 Tinyworlds 风格的斜视像素街景。下载一个地区，写下今天去过的地方，确认路线，就能看着角色沿途重走一遍。

[观看历史在线演示](https://muse.ai/s/lifelogrpg-shi-wan-rxd6oxcxehuxnxp7/2MYxDDq29eTn5MM4SYuFaq3iCYIPiiw77LI3sdbytIU) · [开始体验](#快速体验) · [从源码运行](#从源码运行) · [项目文档](#项目文档)

![历史晴天样例：海大崂山校区像素街景](docs/media/early-sunny.gif)

<sub>画面来自历史 `weather-system` 分支，用于展示视觉风格；不代表当前主线已完成同样天气效果。在线演示为历史版本，链接可用性尚待复核。</sub>

<details>
<summary>查看雨天样例</summary>

![历史雨天样例：海大崂山校区像素街景](docs/media/early-rainy.gif)

</details>

## 你可以做什么

- **把日记变成路线**：输入去过的地点，先确认候选和路线，再生成像素回放。
- **体验不同交通方式**：支持步行、骑行、开车，以及依赖离线站序的公交和轨道交通；跨地区路段使用过场。
- **保留旅行细节**：在日记中记录停留和对白，切换全景或局部镜头，之后从本机历史重新播放。
- **下载自己想去的地方**：无预置版本不自带地图。首次搜索和下载需要联网；地图与运行组件准备好后可离线生成和回放，主要流程不需要 API Key。

> 公开地图的数据完整度因地区而异。地点、道路、公交站序和楼高缺失时，画面或路线可能不完整；没有可靠路线时会提示，示意楼高不代表实测。

## 快速体验

目前 GitHub Releases 还没有上传 Windows 下载包；如果你已有完整便携包，可以这样开始：

1. **解压并启动**：将便携包完整解压，双击 `LifeLogRPG.exe`。不要单独复制 EXE，它旁边的 `runtime/` 是运行所需组件。
2. **下载地图**：点击「下载地图」，搜索地点，选择地区和范围，再点击「下载并保存」。
3. **写下日记**：选择标有「已下载」的地图，输入路线。例如：`从第二食堂步行到中国海洋大学崂山校区图书馆。小周说：“前面就是图书馆。”`
4. **确认并回放**：点击「识别地点」，确认候选和路线，再点击「生成回放」。回放时可在全景和局部镜头间切换。

还没有便携包？可以先[观看历史演示](https://muse.ai/s/lifelogrpg-shi-wan-rxd6oxcxehuxnxp7/2MYxDDq29eTn5MM4SYuFaq3iCYIPiiw77LI3sdbytIU)，或者按下方说明从源码运行。查看 [Releases](https://github.com/X3no-07/LifeLogRPG/releases) 可确认是否有新发布的包。

## 当前进度

地图下载、地点确认、路线生成、本机回放与历史管理已有实现；地图覆盖和实际效果仍需在不同地区验证。公交及轨道交通依赖地图中的站序，不提供实时班次。

上一次济宁路线从正常启动器复跑时，地图下载被数据源阻断，还没有完成新的真实地图到 Tinyworlds 回放验收。摇杆、NPC 跟随与日记支线仍是后续目标。具体情况和计划见[开发交接](HANDOFF.md)与[后续修复计划](docs/ROADMAP.md)。

## 从源码运行

需要 **Godot 4.7、Python 3 和 Node.js 22.15+**。先在仓库根目录安装 Python 依赖，再安装原版渲染器的 Node 依赖：

```powershell
python -m pip install Pillow requests pytest shapely duckdb
cd runtime_tinyworlds/original
npm ci --omit=dev
cd ../..
```

还需要为当前系统准备官方签名的 DuckDB 空间扩展，详见 [Tinyworlds 原版运行说明](runtime_tinyworlds/original/README.md)；Overture 下载组件见 [Overture 运行说明](tools/OVERTURE_RUNTIME.md)。Windows 开发环境还需可用的 Python（或设置 `LIFELOG_PYTHON`），以及 `node/node.exe`。

准备好依赖后，在仓库根目录运行：

```powershell
godot --path .
```

运行自动检查：

```powershell
python -m pytest -q baker/tests/
godot --headless --path . --editor --import --quit
```

Godot 导出的单个 EXE 不包含完整运行目录。制作无预置 Windows 便携包及实际验收的方法见[开发交接](HANDOFF.md#从哪开始)和[测试与验收](docs/TESTING.md)。

## 它怎样工作

日记和已下载的地图先用于地点确认、路线计算，再交给 Tinyworlds 渲染像素街景，最后由 Godot 播放。项目使用 OpenStreetMap／Overpass 提供道路和地点，Overture 补充建筑；按数据可用情况使用 WorldCover 地表和 Terrain Tiles 高程。建筑、树木和地形的表现受源数据覆盖影响。

## 项目文档

| 文档 | 内容 |
| --- | --- |
| [项目全貌](docs/PROJECT_OVERVIEW.md) | 目标、主要流程和功能状态 |
| [开发交接](HANDOFF.md) · [现行接口](INTERFACES.md) | 入口、开发和 Windows 发布检查 |
| [仓库结构](docs/REPOSITORY_STRUCTURE.md) · [测试与验收](docs/TESTING.md) | 目录用途、历史内容和回归方法 |
| [仓库检查](docs/REPOSITORY_REVIEW.md) · [后续计划](docs/ROADMAP.md) | 已发现问题、验证边界和下一步 |
| [分支历史](docs/BRANCHES.md) · [地图与实验指南](docs/MAP_AND_EXPERIMENTS.md) | 保留的历史方案和地区示例 |

## 数据与致谢

地图数据 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)；建筑和海面补充来自 [Overture Maps](https://docs.overturemaps.org/)。地表可使用 [ESA WorldCover](https://zenodo.org/records/7254221)，高程可使用 [Mapzen / AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)。

像素渲染基于 [Tinyworlds](https://github.com/nihey/tinyworlds)，上游许可见[原版许可证](runtime_tinyworlds/original/upstream/LICENSE)。角色素材署名见[角色素材说明](assets/characters/CREDITS.md)。各数据和素材按其各自的许可使用。
