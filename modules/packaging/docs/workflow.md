# 制作流程

1. **先选模板。** 从任务和 `assets --module packaging` 中按分类、组件和骨架选有权修改、分发的 HS2 模板。用 `inspect` 读取公开容器、各 PathID、蒙皮骨和材质，核对[分类与组件](components.md)。保留原件。记录不兼容处，优先避免在绑定完成后才发现缺骨、缺槽或没有半脱分支。
2. **交接 Blender 结果。** 按[绑定工作流](../../rigging/docs/workflow.md)把已贴合绑定的最新认可副本按组导出。用 `inspect` 读 FBX，在 SB3U 实际导入结果里核对各网格名称、子网格、材质与骨名。根据[材质专题](materials.md)准备编码匹配的纹理。仅改贴图可跳过 FBX。
3. **在副本替换。** Agent 按[映射约定](sb3.md)填写 `sb3.json`，用 `edit` 保存新 Bundle。贴图 PathID 对应引用它的所有实例。多件共享一份模板时，在同一次编辑中列全要更新的 Renderer。检查输出 CAB、全穿/半脱和左右分件，不要沿用示例里的固定键。
4. **组装与检查。** 对齐[台账](ids.md)、分类清单、主资源名、缩略图、表内贴图和遮罩，按[组包说明](zipmod.md)填写 `zipmod.json`。用 `pack` 生成新文件。检查同一个包中所有 Bundle，记录散列及[验证范围](validation.md#成品检查)。失败先查首个错误和输入版本，更换新输出名重试。

## 命令顺序

下面以已完成 `init-task` 和对应配置的任务为例，`$w` 是外部任务的打包目录。

```powershell
$w = '../tasks/example/_packaging'
python scripts/hs2tool.py inspect --input "$w/input/template.unity3d" --report "$w/template.json"
python scripts/hs2tool.py inspect --input "$w/../_rigging/meshes/example_top.fbx"
python scripts/hs2tool.py edit --job "$w/sb3.json"
python scripts/hs2tool.py pack --job "$w/zipmod.json"
python scripts/hs2tool.py inspect --input "$w/../deliverables/example_mod.zipmod" --report "$w/final.json"
```

也可通过[任务执行器](../../../docs/workflows.md#执行和交接)运行相应阶段。同一轮选一种入口，避免重复写入。任务已有合规 Bundle 时直接从第 4 步继续。
