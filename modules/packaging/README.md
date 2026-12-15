# 用 SB3Utility 打包

用经过授权的同分类 HS2 模板替换蒙皮网格和贴图。模板承载现有 Prefab、骨架、材质接口和游戏组件。准备阶段先查其兼容性，再按目标限制设计绑定和导出。已有成品 Bundle 可以直接进入组包。

1. 阅读[制作流程](docs/workflow.md)，核对[分类、半脱、饰品和额外骨](docs/components.md)与[材质和通道](docs/materials.md)。
2. 用 [SB3U 替换脚本](scripts/Edit-Sb3Bundle.ps1) 和[配置示例](../../templates/sb3.example.json)更新模板副本。[替换方式与限制](docs/sb3.md)
3. 为新作品[登记 ID](docs/ids.md)，按[组包说明](docs/zipmod.md)准备 manifest、CSV 和明确的文件清单。
4. 用 `hs2tool.py pack` 组装和验证。交付前读[成品检查](docs/validation.md#成品检查)。

纹理盘点可用 `python modules/packaging/scripts/texture_inventory.py 输入目录 --output 新报告.json`，需 Pillow 和 NumPy。UV 尺度、循环特效和工程依赖检查见[按目的选工具](../../docs/tool_selection.md)。
