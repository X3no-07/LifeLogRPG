# LifeLogRPG 协作指引

1. 先读取 [Agent-Brain](https://github.com/X3no-07/Agent-Brain) 的入口及适用流程，再读取私有 Agent-Memory 的 [LifeLogRPG 项目档案](https://github.com/X3no-07/Agent-Memory/blob/main/projects/lifelogrpg/README.md)、相关记录和回归清单。访问不到时说明缺口，并依据当前仓库继续可完成的工作。用户当前要求和更高优先级指令优先。
2. 先确认当次目标、范围与验收；有实质歧义时提问。先寻找合适的现有工具、工作流和 Skill，核对适用性、可用性和许可；使用后如实报告。
3. 桌面正式入口是 `scenes/launcher.tscn`。从真实入口复现；每项改动独立提交，完成后立即检查目标行为、相关旧行为和边界，再做整体验收。通用地图逻辑用新地区样本，按当次要求确定数量。
4. 保留已有地图、历史存档和公开接口。整理历史内容前先核对实际引用；旧俯视播放器在 `archive/legacy-player/`，但 `baker/` 与两个 Tinyworlds 上游目录仍有被引用的文件，不能按目录名直接删除。详见[仓库结构](docs/REPOSITORY_STRUCTURE.md)。
5. 按[测试指南](docs/TESTING.md)选择验证。真实地图、合成样例、可视界面和 Windows 实机分开记录；不能把未运行的项目写成通过。发布、推送和录屏按用户当次授权与要求执行。
6. 项目任务完成、暂停或受阻时，按 Agent-Memory 协议更新私有仓库的项目接力记录；状态或分支历史变化时同步项目档案，读回确认。不要把私人记录、日记、地图缓存或密钥提交到公开内容。
