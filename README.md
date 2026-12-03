# Life Log RPG

把真实生活日志或经纬度路线，做成可回放的 GBA 像素风 RPG 场景：真实地图、真实路线、NPC 对话、换乘、天气、捏脸，回放随时控制。

## 当前进度

坐标烘焙、真实街景、NPC 对话、换乘、天气、捏脸和回放控制已有原型。楼和路都按真实地图画，回放能随时暂停、变速、跳转。

**美术阶段已开始。** 主角使用四向像素动画，实景回放在到站时展示地点及已知类别，并高亮可确认的建筑轮廓。王府井实景复跑命令、素材来源和后续制作见 [美术交接方案](HANDOFF.md)。

## 快速体验

安装 Godot 4.7.1，在仓库根目录回放随仓库提供的真实坐标样例。已有存档可直接离线播放。

```powershell
godot --path . --log=res://saved_logs/log_coords_route.json
```

还可以用 `log_p13.json` 回放「从天安门走到故宫」。旧存档只有 JSON 时，播放器会使用 TileMap 绘制。

## 烘焙一段新日志

Python 入口为 `python -m baker.cli`。烘焙需要 Pillow，联网地图与接口调用需要 requests，补充楼需要 duckdb（`pip install duckdb`，没有它也能跑，只是楼只用 OSM 的）。

```powershell
python -m pip install Pillow requests

# 真实坐标，按项目约定输入 GCJ-02；联网读取 OpenStreetMap
python -m baker.cli --coords "116.40,39.90;116.41,39.91;116.42,39.92" --target-duration 30 --name demo_coords

# 自然语言日记，先配置高德和 DeepSeek 的 Key
python -m baker.cli --text "我从国贸走到三里屯，路上碰到老张，一起去吃了火锅" --name demo_text

# 使用内置模拟数据
python -m baker.cli --mock --name demo_mock
```

坐标模式可通过 OpenStreetMap 的公开接口取得真实街景，并在本地用 A* 寻路。若地图服务取数失败，烘焙器会回退到合成地图。文本模式默认由 DeepSeek 提取地名，并通过高德获取坐标和路径。

生成结果保存在 `saved_logs/`。`<name>.json` 提供回放数据，`<name>_map.png` 提供底图。配置文件可通过 `bake.output_dir` 调整输出位置。

```powershell
godot --path . --log=res://saved_logs/demo_coords.json
```

实际 API Key 放入 `config.local.json`，也可以用环境变量 `LIFELOG_AMAP_KEY`、`LIFELOG_DEEPSEEK_KEY` 或 `LIFELOG_MINIMAX_KEY`。`python baker/check_api.py` 可以检查接口配置。

## 播放操作

| 操作 | 按键 |
|---|---|
| 暂停和继续 | 空格 |
| 加速或减速 | ↑ / ↓ |
| 从起点重播 | R |
| 跳转 | 点击进度条 |

## 目录与验证

- `baker/` 包含烘焙入口、地图和接口逻辑、像素地图渲染器及测试。
- `scripts/` 和 `scenes/` 包含 Godot 播放器。
- `assets/tiles/` 包含 TileMap、编辑预览和室内图标使用的素材。
- `saved_logs/` 随仓库附带默认回放、实景、换乘、天气和头像示例。新烘焙输出默认留在本机。
- [接口约定](INTERFACES.md) 记录 Baker 与 Godot 之间的数据契约。

```powershell
python -m pip install pytest
python -m pytest baker/tests/
godot --headless --path . --quit-after 60
```

## 0 Key 日记回放（试验功能）

不使用高德或模型 API：在 OpenStreetMap 的**已命名景点**中按日记顺序匹配地点，
再沿可步行的 OSM 路网做 A* 寻路。断路或地点不足会报错，不用直线代替。
现有中文日记启动器和不带 `--zero-key` 的命令行为不变。

```powershell
python -m pip install Pillow
python -m baker.cli --zero-key --city 杭州 --text "下午先去雷峰塔。沿西湖边走到柳浪闻莺歇了一会儿，最后逛了钱王祠。" --target-duration 30 --name hangzhou_zero_key
godot --path . --log=res://saved_logs/hangzhou_zero_key.json
```

首次运行用杭州西湖预设范围下载 OSM XML。其他地区要提供小范围
`--osm-bbox 西经度,南纬度,东经度,北纬度`，或使用已有 OSM XML：
`--osm-file your-area.osm`。用本地文件时不联网。不要把缓存提交到仓库。

输出是原有 Godot 播放器能读的 JSON 和像素底图 PNG；不包含 Tinyworlds 斜视实验、
公交规划、真实 GPS 轨迹或实地通行验证。路线接到景点附近的道路节点，不保证命中入口。
地图数据 © OpenStreetMap contributors（https://www.openstreetmap.org/copyright）。

## 零 Key 桌面路线版

当前桌面入口使用本地 OSM 数据。输入日记后先确认地点，并可修改每站到下一站的出行方式；缺省为步行。骑行和开车走各自的路网，开车超过 2 公里时展示沿路范围。公交、地铁、火车按离线数据中的有向站序匹配，换乘站须明确写出，不提供实时时刻表或自动换乘查询。

离线地图由发行包提供，开发时放在 `data/`，Windows 便携包中放在 `runtime/data/`。上海站序可用 `PYTHONPATH=. python tools/make_transit_index.py shanghai.pbf shanghai-transit.json` 从同一份 OSM 提取包生成（需 Python osmium）。地图数据 © OpenStreetMap contributors；济宁建筑另用 Overture Maps 和 CNBH-10m，发行包内附来源说明。Windows 导出请先安装对应版本的 Godot 导出模板。

### 日记事件、镜头和本机历史

日记在站点后写「停留 5 分钟，说：“走，去逛逛。”」即可在回放里停下来，显示引号内原话后再继续走。停留时间按总回放时长压缩，不凭空生成对白。
看地图时点击右上「镜头」或按 `C`，在当前段全景与局部跟随间切换，进度不变。公共交通过场不显示地图；后续地图段恢复所选镜头。
输入界面右上「历史存档」可重播已经生成的本机记录，不需要再次烘焙。

### 西湖原版像素美术

便携版中的 `runtime/data/westlake_tinyworlds/` 来自杭州西湖原始演示的同一 Tinyworlds 场景、原画法与配色。生成日记时仍重新计算真实路线，并按路线从原版场景裁图，不复用原演示的路线或视频。只有整条路线和回放画框都落在美术包覆盖内时使用；超出范围或未安装美术包，仍由通用画法绘制。0 Key、停留、镜头、进度和本地历史不变。地图数据来源及许可见便携包中的说明。

开发环境将美术包放在 `data/westlake_tinyworlds/`。原画导出入口为 `tools/export_westlake_art.mjs`：将它放在带有已编译 JS 与西湖 `scene-grid` 的 Tinyworlds pipeline 根目录，运行 `TINY_CITY=tinyhztest TINY_VIEW=grid node export_westlake_art.mjs <输出目录> <原演示路线JSON>`。原有日记约定和离线地图包的位置不变。

### 为其它地区制作同款 Tinyworlds 美术包

应用可安装本地地区包，按真实路线自动裁取同一 Tinyworlds 渲染器的斜视像素地图。无需下载全国数据；每个包只覆盖一个可回放的局部范围。没有匹配原画的路线会继续使用通用底图，长距离路线要拆段。已做杭州西湖、济宁任城与西安钟鼓楼小范围试验，不等同于全国离线路网或地址库已部署。

使用 Tinyworlds 上游提交 `0d48a72688875b9642dca48ea63405f0704e40de` 的 Node ≥22 pipeline。在 pipeline 的 `src/cities/` 加入 `tools/tinyworlds_regions/lifelog.ts`，在 `index.ts` 导入并把 `lifelog` 加入 `CITIES`。该适配器基于上游的 Philadelphia 配置，继承西湖演示的 0° 斜视、0.5 像素/投影米和同一画法。将 `export_region.mjs`、`local_parquet.mjs` 复制到 pipeline 根目录，分别命名为 `lifelog-region-export.mjs`、`lifelog-local-parquet.mjs`，安装上游依赖并运行 TypeScript 构建。然后运行：

```
python tools/tinyworlds_regions/make_region.py PATH_TO_PIPELINE MY_ROUTE.json data/tinyworlds_regions
```

路线 JSON 需要有已计算好的 `waypoints`（WGS84 `lon`、`lat`）。默认仅向 Overture 请求该区域；本地有 OSM 快照时，加 `--osm REGION.osm.gz` 可改用本地数据（Python 需 Shapely，DuckDB 需已安装 spatial 扩展）。已有路网不因此改变。应用需要为新地区添加路径查询时，把快照放进 `data/regions/<id>.osm.gz`，在 `data/regions.json` 的 `regions` 数组增加 `{"city":"西安","id":"xian-bell","title":"西安钟鼓楼 · 测试区","example":"从西安钟楼步行到西安鼓楼。"}`。便携版对应目录是 `runtime/data/`。路径查询、生成与回放均可离线进行；**首次在线下载地图原始数据**不等于回放联网，且不需要 API Key。

地图回放的人物用底图投影决定比例，并留一个最小的可读尺寸；全景通过脚下亮圈定位。局部镜头只放大地图和角色，不会单独拉大角色。旧存档也可直接体验，无需重新生成。

### 在启动器下载地区地图

点击日记页的「下载地图」，选择公开地点示例或输入 WGS84 经纬度及 0.6–2 公里半径。首次只向 Overpass 请求地图范围（主源不可用时再试一个备用实例），不发送日记；请求结果保存在用户目录，重复选择相同范围复用缓存。之后在地区下拉选择新地图，确认路线后由本地 Tinyworlds 原始光栅器画图，没有 API Key 和图库预制要求。下载区外显示为无数据，不画成海。渲染器附在发行包内（Node.js + MIT 渲染模块），日常使用无需单独安装。

地图包含 OSM 能提供的路网、地名、建筑、入口、水系、地表、交通关系。地址未标注、楼高/类别缺失、公共交通关系不全时不会声称真实完整；同一目录保留现有内置地图，原有精细补充层不因下载被覆盖。新下载包默认只用 OSM；不自动下载 Overture/CNBH，不附室内平面或实时时刻表。对于跨很长距离需拆段的路线，不会偷偷下载全国。大量分发请改接适合规模的镜像服务，而不是批量访问公共 Overpass。

启动器默认使用黄昏玻璃界面，直接启动即可。开发时可用环境变量 `LIFELOG_BACKDROP` 预览其他天气（`sunny`、`rainy`、`cloudy`、`snowy` 等），或用 `classic` 恢复旧深色界面；不影响地区包和回放。

随包地区可在 `runtime/data/regions/<地区文件名>.osm.gz` 同级附放 `<地区文件名>.overture-buildings.json.gz`。渲染时先保留 OSM 楼，再叠加去重后的 Overture 轮廓；旧的济宁数据路径继续兼容。CNBH-10m 仅作为无可信楼高时的 2020 年估算，不当作实测，不改变路线或地名索引。

济宁两校区正式示例使用已有 1.08 公里公共道路样例、建筑补充数据和预绘 Tinyworlds 场景。OSM 的校园、住宅与商业地块、运动场类型用于地表，ESA WorldCover 2021 v200 分类用于绿地与树冠分布；树木、跑道内场及未标注的外观均为示意。CNBH-10m 为估算楼高。只对济宁示例启用这套调色、构图和固定字号标注。其他区域不受影响。
可用 `tools/prepare_jining_showcase.py <runtime/data> <WorldCover局部分类GeoJSON>` 重建预绘资源。GeoJSON 由同范围 WorldCover WGS84 裁片经 `gdal_polygonize.py` 生成，字段为 `land_class`。只有路线一致才复用预绘图；不同路线可继续按相同地区图层渲染，路网和地点索引不读取美术图层。

新版地区包默认用与济宁示例一致的街景画法：按 OSM 的绿地、校园和地块类型上色，保留细路线和固定字号的标注。下载同一区域时尝试读取 ESA WorldCover 2021 v200 的交叠分块（HTTP Range，下载上限 6 MiB；不是下载整块卫星 TIFF），只缓存小范围分类结果。没有卫星图层时保留 OSM 景物，不假造绿地；树木生成和缺失楼高的画法仍是示意。已经下载的地区可重选同一范围补地表，不会重下可用路网。西湖与济宁固定示例的预绘图不变。Overture 补楼与 CNBH 楼高不作为全国自动下载。

### 崂山校区校内示例

运行 `python tools/prepare_laoshan_example.py --data data`，然后在启动器中选择「海大崂山校区 · 校内示例」并填入地区示例。路线是第二食堂到崂山校区图书馆，首次验证为 982 米。Windows 便携包使用同一脚本，`--data` 指向便携包下的 `runtime/data`，不会改动其他地图。
脚本只请求公开校园范围的 [OpenStreetMap](https://www.openstreetmap.org/copyright) 数据以及校园核心的 [ESA WorldCover 2021](https://zenodo.org/records/7254221) 地表分类，不要求 Key，不上传日记。下载完成后可离线生成；卫星图层不可用时使用 OSM 地表。开发时可传入 `--osm <校园原始 XML>` 和 `--no-satellite`。绿地中的单棵树、缺少标注的楼高及立面只是画法，不是实测位置或外观。

### 交通造型和对话人物

汽车和自行车随路线左右转向；自行车有两帧蹬踏动作，骑手沿用步行主角的 16×16 角色图集。公交、地铁、火车各有独立像素造型，但乘车仍以线路过场显示，不沿地图模拟公交或轨道。没找到可通行路线时不会切换成步行来假装成功。
日记可写「从第二食堂步行到中国海洋大学崂山校区图书馆。小周说：“前面就是图书馆。”」；也支持用 `【姓名】说：` 显式指定 NPC。NPC 和主角共用同一张 16×16 角色图集，按称呼稳定选用四套发型、衣服及小配饰之一；台词仍是日记原文，未命名或「我说」不会新增人物。这些造型不表示真实人物外貌。

四套 NPC 现已提供与主角共用的四向走路动画（每个方向三张不同姿势，按四帧循环、8 FPS）。回放里的对话 NPC 仍站着说话；走路帧并未接入跟随、进场或离场行为。可用 Godot 运行 `godot --path . --script res://tools/npc_walk_preview.gd` 检查全套走路帧。

济宁两校区便携数据包可运行 `python tools/prepare_jining_school_aliases.py <runtime/data/regions.json>` 写入学校全名。确认路线时，两个校名对应附近真实公共道路点，不代表校门或校园内通行。

### 无预置 Windows 版

导出 `Windows Clean`，便携包保留 `runtime/baker`、Python、Node、Tinyworlds 及配置，`runtime` 下放一个空文件 `no-presets`，不附任何 `runtime/data` 地图文件或路线存档。首次打开时不预填日记，也不提供下载位置的快捷示例。已有本机地图和历史存档不受影响。先通过「下载地图」手填 WGS84 经纬度，下载后可断网回放；小片区优先尝试 OSM 地图 API，失败时再用 Overpass，地表分类不可用仍可使用基础地图。

### 用地名下载地图、查看楼高来源

在启动器的「下载地图」对话框输入地名并显式搜索。候选来自 Photon / OSM（必要时才使用公共 Nominatim 单次查询），选择候选后根据地点范围计算下载坐标和半径。手填坐标仍保留；日记不会发送到这些服务。下载后，地点建议直接从该地区的本地地图读取；确认路线仍是独立步骤。
下载地区的建筑优先按 OSM 标注高度、楼层数和已提供的补充高度绘制。若这些都没有，仅对有清楚用途标签的建筑按用途和面积画示意高度，回放会提示；不能把示意值当成实测。这两项都不需要预装城市地图或 API Key。

无预置版没有校区专用高度包。下载任意地区后，都按 OSM 建筑逐一读取标注高度、层数及有依据的 3D 建筑分部；其余按已有补充层或注明示意的方式绘制。回放页分别显示图层中的标注与缺失数量。标签数量是当前地图区域的数据覆盖情况，不等于实测栋数或镜头内楼数。
