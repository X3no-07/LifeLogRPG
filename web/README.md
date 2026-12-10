# 网页试玩适配（进行中）

这个分支尝试把现有 Godot 启动器和 Python/Node Tinyworlds 生成流程接到网页：浏览器界面调用同源服务，服务执行原 `baker.launcher_worker`，生成后的地图包和回放保存在浏览器的 `user://` 中。用户输入会发送到服务器临时处理，所以公开页面必须明确提示只使用公开地标。服务对会话分目录，限制文件名、上传大小、并发和任务时长，并在空闲后清理临时文件；仍需部署前安全审查及真实公网压力测试。

`web/public/` 是首页；其故宫画面来自主线真实生成的 `docs/media/forbidden-city.png`。`Web Trial` 导出预设排除私有地图、归档、文档与旧背景；对外只能发布明确选出的网页资源，不能发布仓库、存档或个人地图。Noto Sans SC 字体使用 [SIL OFL 1.1](../assets/fonts/OFL.txt)，通过 `web/prepare_font.py` 下载固定版本并校验 SHA-256。

## 本地准备

先按主 README 安装 Python/Node 和签名的 DuckDB 扩展，另安装 `web/requirements.txt`。准备 Web 导出模板后：

```sh
python web/prepare_font.py
godot --headless --path . --editor --import --quit
mkdir -p web/dist/play
godot --headless --path . --export-release 'Web Trial' web/dist/play/index.html
cp web/public/index.html web/public/styles.css web/dist/
cp docs/media/forbidden-city.png web/dist/forbidden-city.png
cp assets/fonts/OFL.txt web/dist/font-license.txt
LIFELOG_WEB_INSECURE_COOKIE=1 uvicorn web.server:app --host 127.0.0.1 --port 8000 --no-access-log
```

仅本机 HTTP 开发使用 `LIFELOG_WEB_INSECURE_COOKIE=1`；对外必须使用 HTTPS 和默认 Secure cookie。测试：`python -m pytest -q baker/tests/ web/tests/`、`node --test runtime_tinyworlds/original/original_smoke.test.mjs`。网站不得将本机或服务器目录作为静态根目录。

## 尚未验收

- 这里是开发原型：尚未在支持 WebGL 2 的真实浏览器完成完整点击流程、iPhone 横屏/键盘测试、HTTPS 反向代理测试或公网安全与限流验收。无障碍、跨地区、公交和历史归档也需逐项验收。
- 本机真实故宫地图下载、地点确认、Tinyworlds 生成和后端接口已测试；自动测试不能代替浏览器全流程。一次故宫生成测试进程树内存峰值约 452 MB，Render 免费实例只有 512 MB，较大区域可能失败；不能把免费方案当作已验证的容量。
- `render.yaml` 只是部署配置：连接 GitHub、将服务绑定 `main` 并部署后，才会随 `main` 提交重新构建。Docker 构建会先跑自动测试；本环境没有 Docker，镜像构建及自动部署尚未实测。部署需要先核对服务计费、数据源访问策略与实际资源上限。
- 地图和历史依赖浏览器允许 IndexedDB；清除浏览器数据会清除本地保存内容。Web 不提供桌面版的离线生成。
