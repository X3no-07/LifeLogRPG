# Life Log RPG

把日记里的真实路线变成可回放的 Tinyworlds 斜视像素地图。不用 API Key。

> Turn your real diary and real routes into a 30-second GBA-style pixel replay — with characters, dialogue, transfers, weather, and a face you can make your own. Watch it, pause it, replay it anytime.

▶ [在线试玩：打开就能看，不用下载](https://muse.ai/s/lifelogrpg-shi-wan-rxd6oxcxehuxnxp7/2MYxDDq29eTn5MM4SYuFaq3iCYIPiiw77LI3sdbytIU) — 4 条真实路线：济宁、故宫、杭州、海大崂山。

| 晴天 | 雨天 |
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

## 项目目录与旧版归档

- [开发与 Windows 发布检查](HANDOFF.md)
- [现行启动器、地图和回放接口](INTERFACES.md)
- [不参与打包的旧播放器与样例](archive/legacy-player/README.md)

### 日记事件、镜头和本机历史

日记在站点后写「停留 5 分钟，说：“走，去逛逛。”」即可在回放里停下来，显示引号内原话后再继续走。停留时间按总回放时长压缩，不凭空生成对白。
看地图时点击右上「镜头」或按 `C`，在当前段全景与局部跟随间切换，进度不变。公共交通过场不显示地图；后续地图段恢复所选镜头。
输入界面右上「历史存档」可重播已经生成的本机记录，不需要再次烘焙。

### 西湖原版像素美术

便携版中的 `runtime/data/westlake_tinyworlds/` 来自杭州西湖原始演示的同一 Tinyworlds 场景、原画法与配色。生成日记时仍重新计算真实路线，并按路线从原版场景裁图，不复用原演示的路线或视频。只有整条路线和回放画框都落在美术包覆盖内时使用；超出范围时请下载路线所在地区后重新生成。0 Key、停留、镜头、进度和本地历史不变。地图数据来源及许可见便携包中的说明。

开发环境将美术包放在 `data/westlake_tinyworlds/`。原画导出入口为 `tools/export_westlake_art.mjs`：将它放在带有已编译 JS 与西湖 `scene-grid` 的 Tinyworlds pipeline 根目录，运行 `TINY_CITY=tinyhztest TINY_VIEW=grid node export_westlake_art.mjs <输出目录> <原演示路线JSON>`。原有日记约定和离线地图包的位置不变。

### 为其它地区制作同款 Tinyworlds 美术包

应用可安装本地地区包，按真实路线自动裁取同一 Tinyworlds 渲染器的斜视像素地图。无需下载全国数据；每个包只覆盖一个可回放的局部范围。有下载包但没有预绘图的路线由 Tinyworlds 当场生成；长距离路线要拆段。已做杭州西湖、济宁任城与西安钟鼓楼小范围试验，不等同于全国离线路网或地址库已部署。

使用 Tinyworlds 上游提交 `0d48a72688875b9642dca48ea63405f0704e40de` 的 Node ≥22 pipeline。在 pipeline 的 `src/cities/` 加入 `tools/tinyworlds_regions/lifelog.ts`，在 `index.ts` 导入并把 `lifelog` 加入 `CITIES`。该适配器基于上游的 Philadelphia 配置，继承西湖演示的 0° 斜视、0.5 像素/投影米和同一画法。将 `export_region.mjs`、`local_parquet.mjs` 复制到 pipeline 根目录，分别命名为 `lifelog-region-export.mjs`、`lifelog-local-parquet.mjs`，安装上游依赖并运行 TypeScript 构建。然后运行：

```
python tools/tinyworlds_regions/make_region.py PATH_TO_PIPELINE MY_ROUTE.json data/tinyworlds_regions
```

路线 JSON 需要有已计算好的 `waypoints`（WGS84 `lon`、`lat`）。默认仅向 Overture 请求该区域；本地有 OSM 快照时，加 `--osm REGION.osm.gz` 可改用本地数据（Python 需 Shapely，DuckDB 需已安装 spatial 扩展）。已有路网不因此改变。应用需要为新地区添加路径查询时，把快照放进 `data/regions/<id>.osm.gz`，在 `data/regions.json` 的 `regions` 数组增加 `{"city":"西安","id":"xian-bell","title":"西安钟鼓楼 · 测试区","example":"从西安钟楼步行到西安鼓楼。"}`。便携版对应目录是 `runtime/data/`。路径查询、生成与回放均可离线进行；**首次在线下载地图原始数据**不等于回放联网，且不需要 API Key。

地图回放的人物用底图投影决定比例，并留一个最小的可读尺寸；全景通过脚下亮圈定位。局部镜头只放大地图和角色，不会单独拉大角色。旧存档也可直接体验，无需重新生成。

### 在启动器下载地区地图

点击日记页的「下载地图」，搜索公开地名，或手填 WGS84 经纬度及 0.6–2 公里半径。小范围优先用 OSM 地图接口，必要时使用 Overpass；不发送日记。请求结果保存在用户目录，重复选择相同范围复用缓存。之后在地区下拉选择新地图，确认路线后由本地 Tinyworlds 原始光栅器画图，没有 API Key 和图库预制要求。下载区外显示为无数据，不画成海。渲染器附在发行包内（Node.js + MIT 渲染模块），日常使用无需单独安装。

地图包含 OSM 能提供的路网、地名、建筑、入口、水系、地表、交通关系。地址未标注、楼高/类别缺失、公共交通关系不全时不会声称真实完整；同一目录保留现有内置地图，原有精细补充层不因下载被覆盖。新下载包必须同时取得当前小范围的 OSM 数据与 Overture 建筑层，不附 CNBH、室内平面或实时时刻表。对于跨很长距离需拆段的路线，不会偷偷下载全国。大量分发请改接适合规模的镜像服务，而不是批量访问公共 Overpass。

启动器默认使用黄昏玻璃界面，直接启动即可。开发时可用环境变量 `LIFELOG_BACKDROP` 预览其他天气（`sunny`、`rainy`、`cloudy`、`snowy` 等），或用 `classic` 恢复旧深色界面；不影响地区包和回放。

随包地区可在 `runtime/data/regions/<地区文件名>.osm.gz` 同级附放 `<地区文件名>.overture-buildings.json.gz`。渲染时先保留 OSM 楼，再叠加去重后的 Overture 轮廓；旧的济宁数据路径继续兼容。CNBH-10m 仅作为无可信楼高时的 2020 年估算，不当作实测，不改变路线或地名索引。

济宁两校区正式示例使用已有 1.08 公里公共道路样例、建筑补充数据和预绘 Tinyworlds 场景。OSM 的校园、住宅与商业地块、运动场类型用于地表，ESA WorldCover 2021 v200 分类用于绿地与树冠分布；树木、跑道内场及未标注的外观均为示意。CNBH-10m 为估算楼高。只对济宁示例启用这套调色、构图和固定字号标注。其他区域不受影响。
可用 `tools/prepare_jining_showcase.py <runtime/data> <WorldCover局部分类GeoJSON>` 重建预绘资源。GeoJSON 由同范围 WorldCover WGS84 裁片经 `gdal_polygonize.py` 生成，字段为 `land_class`。只有路线一致才复用预绘图；不同路线可继续按相同地区图层渲染，路网和地点索引不读取美术图层。

新版地区包默认用与济宁示例一致的街景画法：按 OSM 的绿地、校园和地块类型上色，保留细路线和固定字号的标注。下载同一区域时尝试读取 ESA WorldCover 2021 v200 的交叠分块（HTTP Range，下载上限 6 MiB；不是下载整块卫星 TIFF），只缓存小范围分类结果。没有卫星图层时保留 OSM 景物，不假造绿地；树木生成和缺失楼高的画法仍是示意。已经下载的地区可重选同一范围补地表，不会重下可用路网。西湖与济宁固定示例的预绘图不变。建筑补充只查询当前范围，仍不下载全国数据，也不下载 CNBH。

### 沿江水面与建筑缺口

小范围地图若只拿到河湖的一部分岸线，下载时按已有水面关系补取缺失边界，最多补三项。补齐数据只用于绘图，不改变道路、地点或下载框；失败时可在已有 ESA WorldCover 中用永久水体分类辅助。已经下载的地区可用相同范围再点一次下载补水面，然后重新生成回放。程序会拼接分段建筑轮廓并保留院子，但不会编造未标注的楼。

启动器下载时必查并补充 [Overture 正式数据](https://docs.overturemaps.org/getting-data/cloud-sources/)；如果源不可用，会明确提示，保留已有可用地图。启动器还会保存实际新增轮廓数。开发者需要手工复现指定发行版时，可使用旧的独立工具（需 DuckDB 的 httpfs 和 spatial，以及 Shapely）：

```powershell
python tools/overture_region_buildings.py <已下载的地区.osm.gz> --release 2026-11-18.0
```

图层和该地区文件放在同一目录，只补画，不改路网。无预置便携版仅附处理程序，不预装 Overture 地图数据。没有已标注高度或楼层就仍画示意。Windows 运行组件见 [Overture 打包说明](tools/OVERTURE_RUNTIME.md)。

### 崂山校区校内示例

运行 `python tools/prepare_laoshan_example.py --data data`，然后在启动器中选择「海大崂山校区 · 校内示例」并填入地区示例。路线是第二食堂到崂山校区图书馆，首次验证为 982 米。Windows 便携包使用同一脚本，`--data` 指向便携包下的 `runtime/data`，不会改动其他地图。
脚本只请求公开校园范围的 [OpenStreetMap](https://www.openstreetmap.org/copyright) 数据以及校园核心的 [ESA WorldCover 2021](https://zenodo.org/records/7254221) 地表分类，不要求 Key，不上传日记。下载完成后可离线生成；卫星图层不可用时使用 OSM 地表。开发时可传入 `--osm <校园原始 XML>` 和 `--no-satellite`。绿地中的单棵树、缺少标注的楼高及立面只是画法，不是实测位置或外观。

### 交通造型和对话人物

汽车和自行车随路线左右转向；自行车有两帧蹬踏动作，骑手沿用步行主角的 16×16 角色图集。公交、地铁、火车各有独立像素造型，但乘车仍以线路过场显示，不沿地图模拟公交或轨道。没找到可通行路线时不会切换成步行来假装成功。
日记可写「从第二食堂步行到中国海洋大学崂山校区图书馆。小周说：“前面就是图书馆。”」；也支持用 `【姓名】说：` 显式指定 NPC。NPC 和主角共用同一张 16×16 角色图集，按称呼稳定选用四套发型、衣服及小配饰之一；台词仍是日记原文，未命名或「我说」不会新增人物。这些造型不表示真实人物外貌。

四套 NPC 现已提供与主角共用的四向走路动画（每个方向三张不同姿势，按四帧循环、8 FPS）。回放里的对话 NPC 仍站着说话；走路帧并未接入跟随、进场或离场行为。可用 Godot 运行 `godot --path . --script res://tools/npc_walk_preview.gd` 检查全套走路帧。

济宁两校区便携数据包可运行 `python tools/prepare_jining_school_aliases.py <runtime/data/regions.json>` 写入学校全名。确认路线时，两个校名对应附近真实公共道路点，不代表校门或校园内通行。

### 无预置 Windows 版

导出 `Windows Clean`，便携包保留 `runtime/baker`、Python、Node、Tinyworlds 及配置，`runtime` 下放一个空文件 `no-presets`，不附任何 `runtime/data` 地图文件或路线存档。首次打开时不预填日记，也不提供下载位置的快捷示例。已有本机地图和历史存档不受影响。先通过「下载地图」搜索地名或手填 WGS84 经纬度，下载后可断网回放；小片区优先尝试 OSM 地图 API，失败时再用 Overpass，地表分类不可用仍可使用基础地图。

### 用地名下载地图、查看楼高来源

在启动器的「下载地图」对话框输入地名并显式搜索。候选来自 Photon / OSM（必要时才使用公共 Nominatim 单次查询），选择候选后根据地点范围计算下载坐标和半径。手填坐标仍保留；日记不会发送到这些服务。下载后，附近地点优先显示范围内有名称的山、岛和海湾等自然地名，再显示其他地点。确认路线仍是独立步骤。
下载地区的建筑优先按 OSM 标注高度、楼层数和已提供的补充高度绘制。若这些都没有，仅对有清楚用途标签的建筑按用途和面积画示意高度，回放会提示；不能把示意值当成实测。这两项都不需要预装城市地图或 API Key。

无预置版没有校区专用高度包。下载任意地区后，都按 OSM 建筑逐一读取标注高度、层数及有依据的 3D 建筑分部；其余按已有补充层或注明示意的方式绘制。回放页分别显示图层中的标注与缺失数量。标签数量是当前地图区域的数据覆盖情况，不等于实测栋数或镜头内楼数。
