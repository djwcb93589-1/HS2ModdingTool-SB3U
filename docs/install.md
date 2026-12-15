# 首次安装

适合在 Windows 上首次让 Agent 制作 HS2 Mod。以下命令在工具仓库根的 PowerShell 中执行。原始工程、SB3U 模板与具体作品放在仓库外。

## 1. 准备程序

| 程序 | 准备方法 |
| --- | --- |
| [Python](https://www.python.org/downloads/windows/) | 安装满足[环境要求](environment.md)的 Python。用 `python --version` 确认可用。若本机只提供 `py`，下文的 `python` 可换为 `py -3`。 |
| [Blender](https://download.blender.org/release/) | 安装或解压，找到能够打开原件的 `blender.exe`。用副本操作，不用旧程序覆盖新版本工程。 |
| [SB3Utility 发布页](https://github.com/enimaroah/SB3Utility/releases) | 从维护者处获取与[联调基线](environment.md)兼容的完整 x86 包，保留其插件目录与依赖。使用可信的本机安装。入口通过系统的 32 位 Windows PowerShell 调用 DLL，不需要常驻打开 GUI。 |
| [Git](https://git-scm.com/downloads/win) | 使用 Git 仓库和发布隐私检查时需要。在下载的普通 ZIP 目录中仍可使用制作工具。 |

归档、知识查询和任务执行无需单独安装 Python 包。选择独立纹理盘点或运行全部数值单测时，按需在虚拟环境安装 NumPy 和 Pillow。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install numpy pillow
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## 2. 建立私人配置

以下命令提示输入本机路径。输入时不用给路径加引号。SB3U 选含 `SB3Utility.dll` 的目录，保留其中的 `plugins/UnityBase.dll`、`plugins/UnityPlugin.dll` 和 `plugins/SB3UtilityFBX.dll` 等随附文件。

```powershell
$blender = Read-Host 'blender.exe 的完整路径'
$sb3 = Read-Host 'SB3Utility 程序目录'
python scripts/hs2tool.py init --blender "$blender" --sb3-directory "$sb3"
python scripts/hs2tool.py doctor --probe
```

`init` 只新建 `.local/config.json`。已有配置直接编辑该文件。`doctor --probe` 应输出 Blender 版本及 `sb3_probe`，其中 `bits` 为 32。新环境的 `id_registry`、`asset_catalog` 可以暂时缺失，`game_zip_reader` 可留空。使用过其他工具的制作者先在[本机配置](environment.md)中指向已有的私有台账与词表，避免重复占号。

## 3. 确认参考和命令可用

```powershell
python scripts/hs2tool.py assets --module rigging
python scripts/hs2tool.py route "鞋子" --stage fitting
python scripts/check_knowledge.py
```

默认应列出三个标准参考，`exists` 为真。知识检查应返回空的 `issues`。进一步验证 Blender 操作时可跑[合成场景自检](../modules/fitting/README.md#合成场景自检)。

## 4. 开始第一个任务

在已配置仓库内把[示例要求](../README.md#第一次使用)和文件位置交给 Agent。可让它执行以下初始化。输入文件名随你的任务更换。

```powershell
python scripts/hs2tool.py init-task --blend "../tasks/example/model.blend" --template "../tasks/example/template.unity3d"
python scripts/hs2tool.py inspect --input "../tasks/example/_packaging/input/template.unity3d"
python scripts/hs2tool.py plan --task "../tasks/example/task.json"
```

`init-task` 在原件旁建立[任务目录](workspace.md)、状态文件和可编辑配置，复制指定模板。仅做贴合绑定可省略 `--template`。已有任务从 `STATUS.md` 接续。装好程序不等于已取得同分类模板。[私人资产登记](assets.md)可复用已有授权模板。

Agent 负责按部件制作并保存副本，更新 `task.json` 的输入与输出，填写分组、SB3U 映射、[私有 ID](../modules/packaging/docs/ids.md)、实际列表和发布清单。示例是虚构上装，不能直接用来发布。按[阶段命令](workflows.md#执行和交接)执行，通过[打包检查](../modules/packaging/docs/validation.md)后在原件旁的 `deliverables/` 取交付文件。

## 常见问题

- 找不到 DLL 或架构错误时，核对 x86 包、完整子目录、程序依赖和 Windows PowerShell。`plugins` 内的 DLL 是 SB3U 的文件，无需安装 Unity 编辑器。
- 模板打不开或替换失败时，先用 SB3U 单独打开同一副本，检查[模板限制](../modules/packaging/docs/sb3.md#自动处理范围)。只读诊断通过后再尝试替换。
- 需要使用成品时，在自己的目标游戏环境准备与 zipmod 兼容的 Sideloader 和模板声明的运行依赖。安装游戏组件、写入游戏目录与游戏实测需另有授权。离线归档检查不保证游戏加载成功。
