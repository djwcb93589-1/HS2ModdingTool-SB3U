# 环境配置

目标环境为 64 位 Windows。本版入口使用 Python 3.10 及以上的标准库。Blender 自带 bpy 和 NumPy。离线联调基线为 Blender 5.2.1 LTS、SB3Utility 20.6.2 的 x86 程序库与 32 位 Windows PowerShell。其他版本需重新验证。安装与测试见[首次安装](install.md)。

## 本机字段

从[示例](../config/local.example.json)创建 `.local/config.json`。配置中的路径相对工具仓库根解析，也可填写实际绝对路径。JSON 路径宜使用正斜杠。指定其他私有配置时将 `--config 文件.json` 放在子命令之前。命令行的 `--job`、`--task`、`--input` 按当前目录解析。任务内部相对路径分别以源工程目录或相应 job 文件目录为准。

| 字段 | 用途 |
| --- | --- |
| blender | Blender 可执行文件。贴合、绑定、分组导出时使用。 |
| sb3_directory | SB3Utility 完整解压目录。`edit`、`inspect` 和 `pack` 用其中的库。 |
| game_zip_reader | 可选，本机合法安装的目标游戏 SharpZipLib 程序集文件。配置后必须通过额外复读。 |
| asset_catalog | 可选，[私人资产目录](assets.md)。首次未建立默认文件时仍能检索公开参考。 |
| references.body、references.head、bone_list | 身体、头部定位网格与骨名表。可在本机覆盖供任务脚本使用，公开参考仍保留原记录。 |
| id_registry | [私有 ID 台账](../modules/packaging/docs/ids.md)，首次预留时创建。 |
| privacy_terms | 可选，私人敏感词文件。留空时自动查找 `.local/privacy-terms.json`。 |

执行器为子进程提供 `HS2MOD_SB3_DIRECTORY`、`HS2MOD_ID_REGISTRY`、`HS2MOD_GAME_ZIP_READER` 和 `HS2MOD_BONE_LIST`。直接运行时注意当前进程的同名变量可能优先于配置。多个仓库共用环境时可以私下登记同一台账和词表。
