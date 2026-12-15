# 标准参考与私人资产

公开的[三个标准参考](../resources/references/README.md)用于定位、贴合、骨架与额外骨核对。参考身体和头部网格从交付选择中排除。

## 按需查找

```powershell
python scripts/hs2tool.py assets --module fitting
python scripts/hs2tool.py assets "上装" --module packaging
```

工具只查[公开目录](../resources/catalog.json)和配置的私人目录文件。查询结果含本机路径，仅在本机使用。新用户可从[目录模板](../templates/assets.example.json)建立 `.local/assets/catalog.json`，按需登记授权模板、贴图或参考。路径相对目录文件，不能越出该目录。单次使用的模板可以直接放在任务的 `_packaging/input/`，不必登记。

## 使用与交付

模板须与游戏、分类、可见性和驱动需求相符。优先使用自己制作或明确允许改作和分发的模板。保留来源说明并核对成品所含依赖的许可。共享原件只读，复制后在任务内修改。仅从指定任务或登记资产取材，禁止搜索其他作品或整个硬盘。公开仓库不收个别用户的配置、登记记录、作品或程序副本。
