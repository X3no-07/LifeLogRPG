# 地区示例工具

这里是为既有地区制作或安装演示数据的开发工具，不是启动器下载地图的必经入口，也不是无预置版本预装的数据。各命令在仓库根目录执行：

| 工具 | 作用 | 说明 |
| --- | --- | --- |
| `prepare_laoshan_example.py` | 准备海大崂山校内步行示例 | 可传入已有 OSM 文件；否则会联网下载。 |
| `install_jining_schools_pack.py` | 从已有济宁地图和补充建筑数据安装两校区示例 | 需要准备符合脚本要求的原始数据。 |
| `prepare_jining_school_aliases.py` | 为已有两校区示例添加学校全名别名 | 修改指定的 `regions.json`。 |
| `prepare_jining_showcase.py` | 使用已有地区包和地表数据准备济宁美术示例 | 需要额外的数据和渲染依赖。 |

例如运行 `python tools/examples/prepare_laoshan_example.py --help` 查看参数。以前的 `tools/` 根目录命令仍是兼容入口，可以继续使用。示例脚本会写入传入的数据目录；测试时使用单独的临时目录。
