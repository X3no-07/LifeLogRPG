# 开发工具索引

这些是开发和验收工具，不是玩家日常入口。玩家使用[启动器](../README.md#快速体验)。

| 位置 | 用途 |
| --- | --- |
| [examples/](examples/README.md) | 准备济宁、崂山的地区示例；原 `tools/` 下的四条命令仍可用。 |
| `tests/` | Godot 测试脚本；历史删除和重开测试必须使用隔离数据目录，见[测试指南](../docs/TESTING.md)。 |
| `tinyworlds_regions/` | 制作可选地区美术包的工具，不是现行下载启动器的替代品。 |
| `overture_region_buildings.py` | 为已有地区复现额外的 Overture 建筑裁片；运行条件见 [OVERTURE_RUNTIME.md](OVERTURE_RUNTIME.md) 和[地图指南](../docs/MAP_AND_EXPERIMENTS.md)。 |
| `draw_pixel_transport.py`、`extract_loading_atlases.py`、`npc_walk_preview.gd` | 角色／交通素材的生成、提取和预览。 |
| `make_transit_index.py` | 用 OSM PBF 构建离线站序索引，需要额外的 `osmium`。 |
| `export_westlake_art.mjs` | 西湖上游场景导出辅助工具，使用方式见[地图指南](../docs/MAP_AND_EXPERIMENTS.md)。 |
