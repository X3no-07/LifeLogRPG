# 地图处理与工作进程

桌面启动器使用 `python -m baker.launcher_worker <绝对请求路径>`，处理地区下载、地点确认、路线和回放生成；接口见[现行接口](../INTERFACES.md)。

| 部分 | 位置 |
| --- | --- |
| 地区下载、Overture 和海面 | `download_regions.py`、`overture_region.py`、`overture_ocean.py` |
| 地点、路线确认与交通 | `place_search.py`、`route_review.py`、`zero_key.py`、`multimodal.py`、`cross_region.py` |
| 高程、地表、树木和水域 | `elevation.py`、`worldcover.py`、`vegetation.py`、`water_repair.py` |
| Tinyworlds 输入和输出 | `original_streets.py`、`desktop_tinyworlds.py`、`iso_art.py` |
| 自动测试 | `tests/`；运行方法见[测试指南](../docs/TESTING.md) |

`cli.py`、`modes/` 和 `render/` 还包含旧开发／烘焙路径；它们不是当前桌面入口，但部分模块被其他代码或测试引用。修改或迁移前应核对实际调用方，不要直接删除。
