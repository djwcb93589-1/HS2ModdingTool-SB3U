# 打包验证

## ZIP 重封装与游戏读取

`hs2tool.py pack` 在新候选上检查本地文件头、ZIP64、CRC、manifest、分类列表、ID 归属与声明依赖。配置 `game_zip_reader` 时还调用本机游戏读取器逐条读取，核对同一文件的散列。之后从候选归档逐个取出 Bundle 交给独立 SB3U 进程检查，全部通过才交付新文件。归档重封装时写新头，不复制旧 ZIP64 长度。参见[归档诊断](../../../docs/troubleshooting/import.md#n12)。

已有包可用 `check_zipmod.py --input 文件.zipmod` 单查 ZIP 层。它不加载 Bundle。`hs2tool.py inspect --input 文件.zipmod` 读取归档和本包列表主模型、内置缩略图对应的容器，未重新执行制作任务的私有台账、外部依赖或完整清单核对。

## 成品检查

- 确认交付文件与打包报告的 SHA-256 一致，列表在预期分类、名称和 ID 下出现。逐条确认 MainAB/MainData、ThumbAB/ThumbTex 以及实际用到的主图、变色图和遮罩。外部依赖要另行确认安装及版本。
- `inspect --report 新文件.json` 列出 CAB、容器、类型、PathID、材质的 Shader 和贴图引用、纹理尺寸及格式、网格包围盒、顶点和子网格数、蒙皮 Renderer 的 Mesh、骨与材质引用。模板和成品分别读取，核查非目标实例、材质槽顺序、骨根和状态分支。未解析自定义组件行为。需要原始字节对照时，使用 [SB3U 资源比对](../scripts/CompareUnityBundleRawAssets.ps1)，显式指定 `-BaseBundle`、`-CandidateBundle`、`-Sb3Directory` 和新 `-ReportPath`，PathID 变化需单独核对内容。
- 实测时核对 Maker 列表和缩略图、穿戴、全穿与半脱、动作、材质变色、保存换卡、卸下和重复加载。饰品核对挂点，发型核对变色与动力。若未实测，交付说明写清离线结果和待测试项。
- 模板读取失败、贴图尺寸为零、CAB 冲突、缺根或变形超界时，先看[导入诊断](../../../docs/troubleshooting/import.md)对应小节。保留原模板与工作副本，排除加载错误后再评估外观。
