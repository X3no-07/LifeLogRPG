# 对话（Dialogic 2）

播放器里 NPC 说话用的对话，基于 Dialogic 2 插件。

## 里面有什么

- `timelines/log001.dtl`：一条真实日记的 5 句对话（出门、路人、挤地铁、同事、老张），说话人加文字，一行一句。
- `characters/`：4 个人物文件（Me、路人、同事、老张），带显示名和名字颜色。

## 怎么用

Dialogic 2 插件本身不在这个仓库里（第三方依赖，11MB），用之前先装好：

1. 从 https://github.com/dialogic-godot/dialogic 下 2.0-alpha-20，放到 `addons/dialogic/`。
2. 在 Godot 里启用插件（Project Settings → Plugins）。
3. 用 `Dialogic.start("res://dialogs/timelines/log001.dtl")` 播这条时间线。

## 还没接好的地方

咱们日记里的对话是按时间 `t` 索引的，Dialogic 的时间线是按顺序一条条播的，接进播放器要做个小桥接（播到对应时间再推进）。这个分支只放了时间线和人物文件，桥接还没写。

## 效果

在崂山 Tinyworlds 地图上试过：底部深色圆角对话框，左上角名字小标签，文字逐字打出，右下角有 ▼ 提示，中文正常。例图在 `~/workspace/dialogic-demo/`。
