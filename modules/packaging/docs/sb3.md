# 用 SB3U 替换模板资源

适合已有匹配部件、骨架、材质、组件和穿脱结构的单个自包含 Bundle。可以只换贴图，只换蒙皮网格，或一起换。模板自行准备并取得使用与分发许可。首次请用小型副本验证坐标、尺寸和引用。

## 准备映射

把 [sb3.example.json](../../../templates/sb3.example.json) 复制到本次任务的 `_packaging/sb3.json`。所有相对路径按这个 JSON 的目录解析。使用 `python scripts/hs2tool.py inspect --input 文件路径` 读取模板或 FBX，在资源列表核实根 GameObject 和目标 Texture2D 的 PathID，在层级中核对目标 Renderer 所在对象名。用 FBX 报告核对导入后的网格名和骨名。ID 用带引号的十进制字符串，支持负数。示例 ID 和名称均为虚构。

| 字段 | 用法 |
| --- | --- |
| `template` | 只读的原始 .unity3d 模板，示例为 `input/template.unity3d`。 |
| `output` | 新路径 `stage/abdata/chara/example/top.unity3d`。用自己的独立目录和文件名，并让列表、打包清单与该路径一致。 |
| `prefab_path_id` | 公开 Prefab 根 GameObject 的 PathID，仅换网格需要。 |
| `fbx` | 一个已核对的 FBX。使用[分组导出](../../rigging/scripts/export_fbx_groups.py)，排除参考体。 |
| `meshes` | 每个导入网格一条映射。`source` 是 FBX 导入名，`renderer` 是模板中唯一的目标对象名。区分大小写，同名先消歧。 |
| `textures` | 每个目标一个 `path_id` 和对应的 `file`。多处引用同一 Texture2D 时会一起变化。需要分开时先拆好模板。 |

只改贴图可省略 `prefab_path_id`、`fbx` 和 `meshes`。只改网格可省略 `textures`。不同 Bundle 分开写任务文件。例子只修改一张贴图。

```json
{
  "template": "input/template.unity3d",
  "output": "stage/abdata/chara/example/top.unity3d",
  "textures": [{"path_id": "2001", "file": "input/main.png"}]
}
```

## 执行和重开

从仓库根执行，使用已配置的 SB3Utility 目录。脚本在 64 位 Windows 上自动切换到 32 位 Windows PowerShell。路径中的 `abdata` 层必须保留。

```powershell
python scripts/hs2tool.py edit --job ../tasks/example/_packaging/sb3.json
```

脚本只在 `sb3-work/<随机标识>/abdata/` 中编辑副本。每次生成新的 CAB 名，Bundle 内名称取自输出中 `abdata/` 后的相对路径。已有外部包引用旧 CAB 的模板需要先处理依赖。重开通过后才复制到 `stage/`，同名文件会拒绝覆盖。失败的工作副本留作排查。只把明确指定的成品交给 [zipmod 组装](zipmod.md)，保留工作区和模板在任务目录内。

## 自动处理范围

- 一个内嵌数据的 CAB，一次网格任务对应一个公开 Prefab。拒绝多文件 Bundle、目标流式资源、形态键、缺骨、共享 Mesh、静态 MeshRenderer 和不匹配的槽数。这些情况先在 SB3U 手工准备兼容模板，或手工另存成品再组包。不要丢弃所需的外部数据。
- 网格使用 FBX 顶点、法线和蒙皮权重。需要与模板相同的局部空间和骨架，FBX 使用的每根骨都要在原渲染器中。脚本按实际骨身份恢复模板逆绑定矩阵、骨名哈希、根骨和材质槽，并保留原有渲染设置。材质按子网格序号对应，槽数一致仍需核实顺序。
- 导出后先在 SB3U 对照模板检查真实尺寸、轴向、静止姿势和蒙皮。Blender 默认 FBX 单位换算可能造成百倍比例偏差，禁止凭固定倍数盲调。不同 Rest、附加骨或不同对象变换先回绑定阶段处理。
- 贴图保留名称和颜色空间，由 SB3U 编码。格式、尺寸、mip 数会随输入改变。检查透明、法线编码、UV 方向和遮罩通道，尤其要复核压缩后的显示。
- 重开核对组件类型与 PathID、公开资源名与引用、所换网格的顶点和索引缓冲、材质引用、骨骼和逆绑定矩阵、所换纹理的数据和尺寸。静态复查还需核实实际包中的穿脱、组件和依赖，动作与运行效果另做[成品验证](validation.md)。
