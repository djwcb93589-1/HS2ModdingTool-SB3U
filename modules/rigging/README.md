# 绑定

顺序读[绑定流程](docs/workflow.md)，按部件读取 [权重专题](docs/weights.md)、[骨名候选](docs/bone_attachment.md)、[动力骨](docs/dynamics.md)。接骨候选名称是公共游戏骨骼名称，实际大小写、父链与矩阵仍以当前参考为准。

用[部件入口](../../docs/part_types.md)选驱动与相关动作：`python scripts/hs2tool.py route "机械关节" --stage rigging`。普通袖面、硬甲和机械接口分别处理，表面是否金属不决定权重方案。

| 脚本 | 用途与限制 |
| --- | --- |
| `scripts/inspect_scene.py` | 对象、Bounds、材质、Modifier、组与骨架，`--evaluated` 才读评估 Bounds |
| `scripts/compare_blends.py` | 比较局部顶点与面索引、权重、材质槽名和骨架修改器目标名。`topology_same` 只看元素计数，面序另看 `geometry_same`。UV、法线、形态键、材质参数及骨骼矩阵须单独核对 |
| `scripts/skinning_surface.py` | 只读比较原三角与细分插值点的线性蒙皮表面偏差；NumPy 函数，不执行碰撞修复 |
| `scripts/runtime_skinning.py` | [运行时层级与绑定误差](docs/dynamics.md#矩阵与蒙皮只读工具)，保留完整仿射矩阵、量化实际加权位置差；不模拟物理或修复穿模 |
| `scripts/influence_budget.py` | [四骨预算](docs/weights.md#四骨预算与主骨连续性)候选；保护主骨，只合并显式同族辅助影响，须用实际姿势复测 |
| `scripts/chain_geometry.py` | [原链曲率、头节点与静态结构](docs/static_chain_alignment.md)，只读，不自动拉直或摆动 |
| `scripts/render_diagnostic.py` | 显式对象的五向 Workbench 诊断 |
| `scripts/high_heel_weight_transfer.py` | 标准身体复制、姿态 Rest、传权重与旋转报告；不适用于所有已摆 Pose 鞋袜 |
| `scripts/export_fbx_groups.py` | 按显式对象配置导出，默认拒绝覆盖 |
| `scripts/shrinkwrap_fit.py` | 受限试验；必须给顶点组或显式 whole-mesh，不是完整自动贴合 |

```powershell
python scripts/hs2tool.py plan --task ../tasks/example/task.json --stage rigging
python scripts/hs2tool.py run --task ../tasks/example/task.json --stage rigging
```

JSON 诊断报告和五向 PNG 使用新路径。高跟脚本的 `--overwrite` 只适用于输出 Blend，重新导出报告应另选 `--report-json`。报告包含任务路径、对象名和本机设置，随任务留在仓库外。

单独绑定时创建只含 rigging 阶段的任务，`source_blend` 指原件，`blend`/inputs 指实际输入，outputs 放 `_rigging/`。高跟脚本通过 args 显式传 `--input`、`--output`、`--armature`、`--body`、`--shoe`；路径用 `${task}`/`${work}` 展开。自定义 `--foot-bone` 顺序：Foot01 L、Foot02 L、Toes01 L、Foot01 R、Foot02 R、Toes01 R。出现左右不对称警告不得直接把平均值写入组件，对象名按当前任务填写。

## 交给 SB3Utility 的 FBX

复制 [export_groups.example.json](../../templates/export_groups.example.json) 到任务的 `_rigging/export_groups.json`。在已贴合、绑定、重开验收的副本上导出。模板的 `rigging` 阶段只执行分组导出，使用 `--stage rigging` 前先核实任务 JSON 的 `blend`、`inputs` 和 `outputs` 对应这份副本及其实际输出。

- `filename` 只写 FBX 文件名。一个组一份文件。`roots` 指向骨架、分组空物体或静态网格。`meshes` 必须列出该组所有成品网格的对象名，作为根的网格也要列出。参考身体、定位头和其他穿戴状态留在列表外。
- 在物体模式保存副本。若提示实际选择与配置不符，检查视图层、集合可见性和可选开关。工具会保留骨架与分组空物体。用户误把参考件列入 `meshes` 时，脚本无法判断其用途。
- 默认不覆盖，贴图路径按文件名导出。纹理另按打包任务交接。独立重开 FBX，核对参考件确已排除，检查骨架、矩阵、比例、子网格顺序、三角划分、UV 和法线。使用形态键时还须核对导出结果是否保留各键。最后按[打包流程](../packaging/docs/workflow.md)检查模板目标与实际写回的 Bundle。

首次检查静态链和 FBX 导出，参见[合成场景自检](../fitting/README.md#合成场景自检)。
