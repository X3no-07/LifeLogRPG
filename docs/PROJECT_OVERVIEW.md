# LifeLogRPG 项目全貌

本页基于 2026-12-09 检查的 `main` 提交 [`466c96bd`](https://github.com/X3no-07/LifeLogRPG/commit/466c96bd137f39ad82db0e4ce6860dd9cf4dc719)。项目会继续变化；具体代码和最新验收记录优先。

## 目标与范围

将真实地图和日记转成 Tinyworlds 斜视像素街景，让路线可以本地生成、回放，并逐步加入交通和游戏交互。主要路径无需 API Key；无预置版本由用户自行下载地区。下载需要网络，地图和运行依赖准备好后可离线生成和播放。

公开地图的覆盖不是实地调查：地点、道路、公交站序、建筑轮廓和楼高可能缺失。没有可验证路线时应明确提示；缺少真实楼高时只能标注示意，不能冒充实测。

## 主要流程

1. Godot 从 `project.godot` 配置的 `scenes/launcher.tscn` 启动。地图下载、地点搜索、日记和路线确认在启动器完成。
2. `scripts/launcher.gd` 把请求交给 `baker/launcher_worker.py`。下载流程保存 OSM 路网、Overture 补充建筑及按条件可用的地表、海面和高程；缺少必须的建筑层时不注册新地图。
3. `baker/route_review.py`、`baker/place_search.py`、`baker/multimodal.py` 等负责本地地点确认与路径计算。跨区域由 `baker/cross_region.py` 组织各地区路段与过场。
4. `baker/iso_art.py`、`baker/desktop_tinyworlds.py` 和 `runtime_tinyworlds/original/` 将地区数据送入 Tinyworlds；地图段由 `scripts/diary_replay.gd` 播放，多段由 `scripts/travel_replay.gd` 调度。
5. 已下载地图、地点与回放分别保存在用户目录。回放历史可重新打开；代码位置和契约见[现行接口](../INTERFACES.md)。

## 功能状态

“代码或测试存在”只说明仓库中有相应实现，不等于新环境或真实地图已验收。

| 部分 | 主线现状 | 仍需核实 |
| --- | --- | --- |
| 地图下载与地点 | 有地区搜索、范围预览、地图下载、本地候选和标点流程 | 最新真实网络环境从下载到回放的闭环；上次济宁尝试被数据源阻断，见[开发交接](../HANDOFF.md) |
| 原版街景与地图数据 | 正式地图段要求 Tinyworlds；有 Overture 补楼、海面、地表和高程处理 | 核实同一区域下载、去重、输入渲染的数量和实际画面；缺失高度仍是示意 |
| 路线与交通 | 有步行、骑行、开车、多区域和离线公交／轨道线路的处理及测试 | 真实数据覆盖、交通前后步行接驳和多个新地区的可用性；不代表实时班次 |
| 角色与日记 | 有对白、停留、镜头、人物及 NPC 走路帧 | 当前对话 NPC 的走路帧尚未接入跟随、进出场；摇杆与日记支线属于后续目标，尚未作为完成项验收 |
| 保存与发布 | 地图和回放有独立保存与移除流程；有 `Windows Clean` 导出配置 | 干净 Windows 机器的实际便携包和真实下载／离线回放仍需验收 |

## 常用入口

| 想做什么 | 从哪里开始 |
| --- | --- |
| 玩家运行 | [首页快速体验](../README.md#快速体验) |
| 接手开发与发布 | [开发交接](../HANDOFF.md)、[现行接口](../INTERFACES.md) |
| 查本次结论 | [仓库检查](REPOSITORY_REVIEW.md)、[修复计划](ROADMAP.md) |
| 查旧方案 | [分支说明](BRANCHES.md)、[地图和实验指南](MAP_AND_EXPERIMENTS.md)、[旧播放器归档](../archive/legacy-player/README.md) |

开发时优先使用真实启动器入口，按改动分别回归，再做整体检查。通用地图规则需要加入此前未处理过的地区，避免为某个地点写特例。实际截图、模拟测试和真实 Windows 结果分别记录。
