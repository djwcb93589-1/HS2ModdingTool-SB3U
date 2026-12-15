# 用 SB3U 的成品 Bundle 组装 zipmod

适用范围为捏人列表中的服装、饰品和发型。准备好在 SB3Utility 中另存并重开的 Bundle、同分类列表及授权发布的信息。每个成品至少包含根目录 `manifest.xml`、一个本包 `.unity3d` 和一张 Maker CSV。

## 首次准备

运行过 `init-task` 的新任务已具有这些文件，直接使用对应副本。只做打包且缺少配置时，可从仓库根目录执行下面的 PowerShell 命令。把 `../tasks/example` 换成仓库外的任务目录。已有任务沿用自己的清单和工作副本。

```powershell
$task = '../tasks/example'
$work = Join-Path $task '_packaging'
$stage = Join-Path $work 'stage'
$job = Join-Path $work 'zipmod.json'
if ((Test-Path -LiteralPath $stage) -or (Test-Path -LiteralPath $job)) { throw '请保留现有工作副本' }
New-Item -ItemType Directory -Path $work -Force | Out-Null
Copy-Item -LiteralPath templates/zipmod-stage -Destination $stage -Recurse
Copy-Item -LiteralPath templates/zipmod.example.json -Destination $job
New-Item -ItemType Directory -Path (Join-Path $stage 'abdata/chara/example') -Force | Out-Null
```

1. 编辑 [manifest 示例](../../../templates/zipmod-stage/manifest.xml) 的任务副本。填写自己的公开署名、名称、版本与 GUID，按[私有台账](ids.md)为该 GUID 登记条目 ID。示例 `example.outfit` 与 `123456` 为虚构值。已有作品保留核准的扩展节点及原 GUID。
2. 将 SB3U 产物放到 `stage/abdata/chara/example/top.unity3d`，或在 [zipmod.json](../../../templates/zipmod.example.json) 及列表中同步换成自己的路径。仓库不含此 Bundle。
3. 按[上装 CSV 示例](../../../templates/zipmod-stage/abdata/list/characustom/00/fo_top_00.csv)编辑任务副本。分类不同请使用自己已验证的同分类列表，核对[分类和半脱](components.md)。修改文件名后同步更新 `files`。
4. 按下节核对清单，再执行打包。重复制作时选择新的输出文件名。

## 清单和列表

`staging` 和 `output` 相对于任务的 `zipmod.json` 解析。每个 `files` 值同时是相对 `staging` 的文件名和 ZIP 内路径。逐个列出根清单、`abdata/` 下的 Bundle 和 PNG，以及 `abdata/list/characustom/` 下的 CSV。路径使用正斜杠，区分大小写。工具拒绝路径穿越、链接、同名条目和其他文件类型，不扫描整棵目录。

CSV 使用 UTF-8。前三行为分类号、分组值和列表标识，第四行以 `ID` 开头，之后每行一件。上装示例的 `240` 是分类号。不同 Prefab 分配不同的 ID。同一 Prefab 可在不同分类共享 ID。

| 列 | 上装示例 | 如何核对 |
| --- | --- | --- |
| MainAB | `chara/example/top.unity3d` | 从 `abdata/` 后开始，必须指向本包文件。 |
| MainData | `example_top` | 主 Bundle 对外提供的 Prefab 名。 |
| MainTex、ColorMaskTex | `example_main`、`example_mask` | 与实际公开贴图名逐项核对。保留不同分件使用的其他槽位。 |
| ThumbAB、ThumbTex | `chara/example/top.unity3d`、`example_thumb` | 指向缩略图 Bundle 和纹理名。若 ThumbAB 填目录，则在 `files` 列出 `abdata/目录/纹理名.png`。 |
| StateType、各遮罩列 | 随部件配置 | 对照模板中全穿、半脱的集合引用和遮罩。归档保留原始字节，不改组件。 |

多个部件可共用一个 Bundle。另有缩略图、材质或遮罩 Bundle 时逐个加入 `files`。若确实依赖外部副包，可在 `zipmod.json` 增加 `"external_bundles": ["chara/shared/mask.unity3d"]`，仅声明明确需要且未随包分发的依赖，并在游戏中核实它们。未引用的声明会报错。

## 打包与验证

```powershell
python scripts/hs2tool.py pack --job $job
python scripts/hs2tool.py inspect --input (Join-Path $task 'deliverables/example_mod.zipmod')
```

主入口在候选包上核对 ZIP 本地头、CRC、清单、列表的列数、台账归属和 Bundle 路径，再以 SB3U 回读包内 Bundle，检查主 Prefab 和包内缩略图的资源名。配置了游戏 ZIP 读取器时额外复读归档。全部成功后才生成指定输出。回读未覆盖所有组件、材质、分件显示和动作，仍需按[验收说明](validation.md)检查。

需要单独定位归档问题时，可用 `python modules/packaging/scripts/build_zipmod.py --job $job` 在新输出路径组装诊断包。它支持 `--registry` 和 `--game-zip-reader`，只做归档与列表检查，报告的 `bundle_readback` 会显示 `not performed`。`python modules/packaging/scripts/check_zipmod.py --input 文件.zipmod` 只检查已有归档及清单。诊断通过不代表可以加载游戏。
