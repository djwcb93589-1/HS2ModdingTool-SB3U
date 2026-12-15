# HS2ModdingTool-SB3U

一套面向 **Honey Select 2（HS2）服装、饰品和发型** 的制作工具。把 Blender 工程、贴图和制作要求交给能在本机读写文件、运行命令的 AI Agent，由它按模型情况完成贴合、绑定、分组导出和打包。也可以单独运行其中一个阶段。

**无需安装 Unity 编辑器或项目 SDK。** Blender 负责模型处理，SB3Utility（SB3U）负责读取和修改游戏资源包，Python 负责组织任务、核对列表并生成 `.zipmod`。

[首次安装](docs/install.md) · [Agent 工作入口](AGENTS.md) · [按部件查方法](docs/part_types.md) · [SB3U 模板要求](modules/packaging/docs/sb3.md#自动处理范围) · [常见问题](docs/troubleshooting/README.md)

## 工具能做什么

| 制作阶段 | 可以处理的工作 | 这一阶段的结果 |
| --- | --- | --- |
| [贴合](modules/fitting/README.md) | 识别身体、衣层和硬质配件，调整姿态和局部轮廓，处理多层间距、接缝、局部细分与法线，检查穿插和纹样拉伸 | 贴合后的 Blender 副本、对照预览和检查记录 |
| [绑定](modules/rigging/README.md) | 按区域选择权重来源，处理身体骨、额外骨链和高跟鞋姿态，检查四骨影响、左右串权和动作变形，按指定对象导出 FBX | 绑定副本、分组 FBX 和骨架与权重检查结果 |
| [打包](modules/packaging/README.md) | 读取模板，在副本中替换蒙皮网格或贴图，核对分类、全穿和半脱、列表 ID 与资源引用，组装并回读 zipmod | 新的 `.zipmod`、归档报告和包内资源清单 |

### 同一件衣服可以分区处理

例如，一件带金属扣和飘带的外套，袖子需要跟着手臂弯曲，扣件要保形，飘带还要核对原有骨链。Agent 可以分别选择贴合与绑定方法，再检查整件衣服的接缝、材质和穿脱状态。

仓库提供贴身布料、硬甲、机械关节、手套、鞋袜、自由骨链、头发与饰品、多层装配、材质控制、循环效果等部件的[分类和阶段指引](docs/part_types.md)。可按部件查看适用工具、前提和检查重点。

### 已有工程可以从中间继续

| 你手里的素材 | 建议从哪里开始 |
| --- | --- |
| 原始模型和贴图 | 从贴合开始。先确认参考体、原始姿态、哪些部位要保形，再决定权重和导出分组。 |
| 已贴合的 Blender 工程 | 从绑定开始。保留已认可的几何、UV 和材质，检查骨骼和动作。 |
| 已绑定的 FBX 和兼容模板 | 用 `inspect` 分别读取 FBX 和模板，核对网格名、骨名、材质槽和尺寸，再替换。 |
| 只想给已有 Mod 换贴图 | 在 `sb3.json` 中只列出目标贴图和 PathID。多个部件共用同一张图时要一起复核。 |
| 已在 SB3U 中完成的 Bundle | 直接准备 manifest、分类 CSV 和打包清单，执行 `pack`。 |
| 需要排查的 zipmod | 用 `inspect` 查看包内资源，核对主模型与缩略图的引用。 |

## 第一次使用

### 1. 配好本机环境

按[首次安装指南](docs/install.md)准备 Windows、Python 3.10+、Blender 和兼容的 x86 版 SB3Utility。配置只写到本机的 `.local/config.json`。从仓库根目录运行以下命令，确认 Blender 版本与 SB3U 程序库可以读取。

```powershell
python scripts/hs2tool.py doctor --probe
python scripts/hs2tool.py assets --module rigging
```

仓库提供[标准身体 FBX、头部定位 OBJ 和标准骨名表](resources/references/README.md)。它们用于对照和定位，导出分组时排除参考网格。

### 2. 准备工程与打包模板

把原始 `.blend` 和用到的贴图放在工具仓库外的同一任务目录。需要打包时，另备一份有权使用和分发的同分类 HS2 模板 `.unity3d`，或使用已经编辑好的 Bundle。常用模板可登记到[本机资产目录](docs/assets.md)。

**模板决定了哪些功能可以直接沿用。** 例如要制作带半脱的女上装，应选择已有对应服装组件、全穿和半脱分支、适配骨架和材质槽的上装模板。只改列表分类无法补出这些结构。仓库不附带游戏文件或其他作者的成品模板。

### 3. 把任务交给 Agent

让 Agent 在本仓库中工作，给出实际工程路径、分类、模板位置、要改的部分和需要保留的内容。下面两段可以按需改写。

**从原始模型开始**

> 请先读 AGENTS.md，用我指定目录里的 model.blend 和 template.unity3d 做一件女上装。袖口金属扣保持原形，半脱只去掉外套，内搭保留。请完成贴合、绑定、材质和打包，保留原件，交付可编辑的 Blender 副本和 zipmod。把回读结果和待进游戏确认的项目写入 STATUS.md。

**继续上次的任务**

> 请从任务目录的 STATUS.md 和最近认可版本继续。只替换外套主贴图，保留版型、权重、半脱、变色设置和原有 ID。生成新版本 zipmod，检查全穿和半脱是否都引用了正确的贴图。

Agent 会依据[工作流程](docs/workflows.md)选择方法，按需要编写任务脚本、运行 Blender 并检查结果。**默认任务模板会分析场景、导出指定对象、替换模板资源和组包。** 实际改形、权重制作和动作验收需要 Agent 结合当前模型完成，不能凭执行计划运行成功就判定适配完成。

### 4. 查看结果和续作记录

任务根固定在原始 Blender 工程所在目录。Agent 在副本中制作，阶段文件与交付文件分开保存。

```text
example/
├─ model.blend        原始工程
├─ STATUS.md          要求、当前版本、反馈和验证记录
├─ task.json          可按当前模型调整的执行计划
├─ _fitting/          贴合候选、对照图与检查报告
├─ _rigging/          绑定副本、权重报告与分组 FBX
├─ _packaging/        模板副本、贴图、清单和 SB3U 工作文件
├─ _workflow/         每次执行的总报告和日志索引
└─ deliverables/      最终 zipmod 和约定交付的可编辑工程
```

续作时告诉 Agent 任务目录和新要求即可。它会读取 `STATUS.md`，从最近认可版本继续。目录约定和清理规则见[任务工作区](docs/workspace.md)。

## 常用命令

以下示例在工具仓库根目录的 PowerShell 中运行。将 `../tasks/example` 和文件名换成实际路径。只使用可信的工程、脚本与模板。

**查看部件规则和工具**

```powershell
python scripts/hs2tool.py route "袖子" --stage fitting
python scripts/hs2tool.py route "高跟鞋" --stage rigging
python scripts/hs2tool.py find "半脱"
python scripts/hs2tool.py read "modules/packaging/docs/components.md#分类和半脱"
```

**新建任务并预览计划**

```powershell
$task = '../tasks/example'
python scripts/hs2tool.py init-task --blend "$task/model.blend" --template "$task/template.unity3d"
python scripts/hs2tool.py plan --task "$task/task.json"
```

`init-task` 只用于新任务。仅做贴合或绑定时可省略 `--template`。生成的配置以虚构上装为例，需要按模型填写[导出对象](templates/export_groups.example.json)、[替换映射](templates/sb3.example.json)、[私有 ID 台账](modules/packaging/docs/ids.md)和[打包清单](templates/zipmod.example.json)。`plan` 只展示计划。

**检查模板、执行打包和回读**

```powershell
$work = Join-Path $task '_packaging'
python scripts/hs2tool.py inspect --input "$work/input/template.unity3d"
python scripts/hs2tool.py inspect --input "$task/_rigging/meshes/example_top.fbx"
python scripts/hs2tool.py edit --job "$work/sb3.json"
python scripts/hs2tool.py pack --job "$work/zipmod.json"
python scripts/hs2tool.py inspect --input "$task/deliverables/example_mod.zipmod" --report "$work/final.json"
```

以上假定已经准备好对应输入和配置。也可以通过[任务执行器](docs/workflows.md#执行和交接)分阶段运行。相同输出路径会拒绝覆盖，重新制作时请使用新版本路径。

## SB3U 的适用范围与验证

- **自动替换**支持自包含的单 CAB 模板、既有蒙皮 Renderer 和内嵌贴图。已有骨架要能容纳 FBX 使用的骨骼，材质槽顺序和子网格需要对应。静态网格、新增骨、共享网格、形态键或外置流式数据需要先在 SB3U 中准备兼容模板或完成相应编辑。详见[替换范围](modules/packaging/docs/sb3.md#自动处理范围)。
- **生成 zipmod** 时只收录清单指定的文件。主入口核对 ZIP 文件头、CRC、manifest、分类 CSV、ID 归属和依赖，再从候选包中用 SB3U 读取实际 Bundle，检查主模型和包内缩略图。配置游戏 ZIP 读取器后还会额外复读归档。详见[组包说明](modules/packaging/docs/zipmod.md)。
- **游戏内验收**需要在目标环境确认列表显示、体型与动作、全穿和半脱、材质变色、换卡和卸下。离线检查结果与游戏实测分别记录，详见[成品检查](modules/packaging/docs/validation.md#成品检查)。

## 隐私与分享

本机路径、私人模板、ID 台账和隐私词表保存在 `.local/`，具体作品留在外部任务目录。对外分享时仅发布审阅过的仓库文件。不要直接压缩包含 `.git/` 和 `.local/` 的整个工作目录。

```powershell
python scripts/check_knowledge.py
python scripts/check_public.py
```

知识检查核对文档链接和部件指引。隐私检查分别扫描工作树和 Git 暂存区，检查常见敏感信息、二进制文件及三个标准参考的哈希与内部元数据。发布前还需人工核对 Git 提交身份、示例内容和第三方资源授权。

[知识索引](docs/INDEX.md) · [通用脚本选择](docs/tool_selection.md) · [隐私规则](docs/privacy.md) · [来源与外部依赖](THIRD_PARTY.md)
