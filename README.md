# Life Log RPG

把日记里的真实路线变成可回放的 Tinyworlds 斜视像素地图。不用 API Key。

> Turn your real diary and real routes into a 30-second GBA-style pixel replay — with characters, dialogue, and transfers. Watch it, pause it, replay it anytime.

▶ [历史在线试玩：打开即可观看](https://muse.ai/s/lifelogrpg-shi-wan-rxd6oxcxehuxnxp7/2MYxDDq29eTn5MM4SYuFaq3iCYIPiiw77LI3sdbytIU) — 展示济宁、故宫、杭州、海大崂山的路线；画面和源码版本可能不同，济宁路线待按当前入口重新验收，见[开发交接](HANDOFF.md#手机试玩排障济宁回放变成空白底图和红线)。

天气画面示例来自 `weather-system` 分支，不代表主线已完成同样效果的验收。

| 晴天示例 | 雨天示例 |
| ---- | ---- |
| ![晴天回放](https://raw.githubusercontent.com/X3no-07/LifeLogRPG/weather-system/assets/weather/sunny-tw3.gif) | ![雨天回放](https://raw.githubusercontent.com/X3no-07/LifeLogRPG/weather-system/assets/weather/rainy-tw3.gif) |

## 快速体验

1. 把 Windows 便携包完整解压到新文件夹，双击 `LifeLogRPG.exe`。不要只复制 EXE，旁边的 `runtime/` 提供绘图和地图组件。
2. 点击「下载地图」，搜索地点并选中正确的地区，再点「下载并保存」。首次搜索和下载需要联网；无预置版不会自带地图或日记。
3. 选中标有「已下载」的地图，输入日记，或者从「附近常用地点」设置起点、终点。
4. 点击「识别地点」，确认路线，再点「生成回放」。地图段用 Tinyworlds，右上角可切换全景和局部镜头。地图下载后可以离线生成与回放。

这就是唯一的桌面回放入口。原型时期的俯视播放器已不再作为场景或桌面入口提供。不会删除本机历史；旧画面也不会自动重画，要换画法请重新确认并生成路线。

新生成的地区回放默认使用 [Tinyworlds 原版街景](runtime_tinyworlds/original/README.md)。整体沿用原版的道路画法、街树密度、地面层次、屋顶、立面、阴影与调色，不挪用原项目的费城地标。地图、楼高和海拔仍来自本地地图包，补充数据不改变路网和路线确认。树木默认只用 OSM 标记的树、树带、林地或 ESA WorldCover 的树冠分类；不会仅凭道路类型种树。林地里每棵树的位置是示意。

沿海地区会另外裁切 [Overture 海面](https://docs.overturemaps.org/schema/reference/base/water/)到当前下载范围，本机地图和像素回放共用这份离线数据。下载时如果没取到海面，已有地图和路线仍可用，可按原范围重试。升级旧版时先重新下载原范围，再确认并重新生成回放。

点位和街景受公开地图覆盖限制。走路、骑行、开车分别用对应的路网；公交、地铁、火车按离线的有向站序匹配，不是实时规划。断路或地点不足时会提示，不能用直线冒充路线。地图数据 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)。

新下载的地区会尝试读取 [Mapzen / AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) 的公开高程，按约 30 米间距裁切成当地离线网格。数据来源与许可见 [Terrain Tiles attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)。地面、道路和回放脚点跟随此高程；陡坡采用更明显的光影和有上限的视觉垂直夸张；海拔数据与路程不变，小台阶与桥面高程并非实测，不用于判断坡度能否通行。缺数据或地势平坦时沿用平面画法。旧地区可按原范围重下，再生成回放；旧存档不变。

## 从源码启动

需要 Godot 4.7（使用匹配版本的导出模板）、Python 3 和 Node.js 22.15+。另按 [原版渲染依赖说明](runtime_tinyworlds/original/README.md) 安装 Node 依赖及签名的离线空间组件。从仓库根目录启动默认场景：

```powershell
python -m pip install Pillow requests pytest shapely duckdb
godot --path .
```

Windows 开发环境需要可用的 Python（或设置 `LIFELOG_PYTHON`）。Node 放在 `node/node.exe`，是 Tinyworlds 渲染所需的组件。Godot 导出本身不会复制外部 `runtime/`，所以导出的单个 EXE 不是完整便携包。预置数据属于单独的开发／完整包，见下文；日常测试推荐不预装任何地区的 `Windows Clean`。

```powershell
python -m pytest baker/tests/
godot --headless --path . --editor --import --quit
```

## 项目文档

- [项目全貌与功能状态](docs/PROJECT_OVERVIEW.md)：目标、数据流和当前能力。
- [仓库结构](docs/REPOSITORY_STRUCTURE.md)、[测试与验收](docs/TESTING.md)：目录用途、历史内容和实际测试入口。
- [仓库检查与验证结果](docs/REPOSITORY_REVIEW.md)：问题、证据和未验证项。
- [后续修复计划](docs/ROADMAP.md)：优先级与验收条件。
- [分支和历史方案](docs/BRANCHES.md)：与主线的关系及保留原因。
- [地图数据、示例与实验指南](docs/MAP_AND_EXPERIMENTS.md)：原有操作和历史说明。
- [开发交接与 Windows 发布检查](HANDOFF.md)、[现行接口](INTERFACES.md)、[旧播放器归档](archive/legacy-player/README.md)。

### 日记事件、镜头和本机历史

日记在站点后写「停留 5 分钟，说：“走，去逛逛。”」即可在回放里停下来，显示引号内原话后再继续走。停留时间按总回放时长压缩，不凭空生成对白。
看地图时点击右上「镜头」或按 `C`，在当前段全景与局部跟随间切换，进度不变。公共交通过场不显示地图；后续地图段恢复所选镜头。
输入界面右上「历史存档」可重播已经生成的本机记录，不需要再次烘焙。

