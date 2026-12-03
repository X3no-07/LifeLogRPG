# 当前桌面运行接口

**唯一入口：** `scenes/launcher.tscn` → 地图 → 识别、确认路线 → 播放。旧原型数据格式只见 [历史归档](archive/legacy-player/INTERFACES.md)。

## 启动器与本机生成任务

- `scripts/launcher.gd` 在 `user://bakes/` 下新建任务目录，将 `request.json` 交给 `python -m baker.launcher_worker <绝对请求路径>`。可用该命令复现工作进程，玩家不需要敲命令。
- 请求的 `action` 区分下载、地点搜索、识别、路线生成等任务；正式生成使用已确认的 `stops`，而不是重猜地名。工作进程读完移除请求文件，以 `progress.json` 报进度、`result.json` 报结果或错误。
- `user://map-packs/` 是下载数据，`user://saved-places.json` 是本机常用地点，`user://bakes/` 是本机回放历史。都不属于 Git 跟踪的项目源文件；新版本不删除这些文件。

## 生成与回放

- 步行地图输出为 `iso.json` 和配套 `iso-ground.png`、`iso-front.png`；路线用投影坐标和时间，原始数据及地图包在本机。
- 多种出行方式可输出 `travel.json`；带地图的路段指向固定子目录下的 `iso.json`，有确认站序的公共交通路段使用过场。没有数据就报错，不冒充实际路线。
- 读取本机历史时，以 `scripts/replay_history.gd` 当前校验为准，不读取任意路径，也不承诺兼容归档原型的旧 JSON。
- 可执行契约见 [启动器测试](baker/tests/test_launcher_worker.py)、[交通测试](baker/tests/test_multimodal.py) 和 [历史记录测试](tools/tests/test_local_history.gd)。
