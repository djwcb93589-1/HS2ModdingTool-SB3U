# HS2 标准参考

| 文件 | 用途 |
| --- | --- |
| [body.fbx](body.fbx) | 标准身体网格与骨架，用于贴合、位置和权重对照 |
| [head-reference.obj](head-reference.obj) | 头部定位，单位厘米；不带外部材质依赖 |
| [standard-bones.xlsx](standard-bones.xlsx) | 标准骨名查询与 Additional Bones 排除表 |

配置模板和执行器默认使用这些文件；`python scripts/hs2tool.py assets` 可直接检索。自定义参考写入私人配置，见[资产管理](../../docs/assets.md)。身体/头模只作参考，不随服装或饰品作为可见网格导出。

参考文件已清除导出环境信息、表格生成记录标识、内嵌图片和无用外部材质引用。FBX 的几何、骨架、权重和变换、OBJ 的几何与 UV、表格的单元格保持不变。骨名表保留通用 AI 辅助生成标记，名称仍须与实际骨架核对。

[manifest.json](manifest.json) 记录公开版本的 SHA-256。隐私检查只允许这三个确定路径，校验内容哈希并解析 FBX 字符串、OBJ 指令和 XLSX 内部 XML；新增或替换参考须重新审查元数据并更新清单，不能仅修改哈希后跳过审查。

这些参考不包含游戏安装文件或第三方工具。相关资源权利仍属于其权利人，本仓库不额外授予其再许可权；外部依赖见[来源说明](../../THIRD_PARTY.md)。
