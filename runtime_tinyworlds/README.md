# Tinyworlds 运行目录

`build_region.mjs` 和 `relief.mjs` 负责把地区数据及高程送入渲染流程。[original/](original/README.md) 中是原版场景适配、Node 依赖、离线空间扩展要求以及上游提交和许可。

这里有两份上游代码，不能因为名字相近直接去重：

- `upstream/` 被 `build_region.mjs` 和 `relief.mjs` 直接导入，用于投影、像素渲染和地形处理。
- `original/upstream/` 被 `original/scene.mjs` 和场景配置使用，带有原版文件清单及许可证。

两者如何进一步收敛应先验证数据契约、许可证、原版一致性、真实渲染和回归；本次整理保留现状。完整渲染测试与签名扩展要求见[测试指南](../docs/TESTING.md)。
