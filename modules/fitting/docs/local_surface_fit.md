# 局部衣物贴合工具

本页维护共享场、细分和接触工具的接口/限制。结构与层次判断见 [结构与分层](fitting_principles.md)，工具不自动识别语义或包含模型专用参数。

全部几何工具使用 Blender 自带 Python、NumPy、mathutils。通过仓库根 `scripts/run_blender.ps1` 在副本上运行；JSON、NPZ、报告及输出工程集中在任务 `_fitting/`，输出必须是新文件名。通过执行器或启动器固定原始工程根，路径必须留在任务范围；不要把多个互不关联的工程当成同一任务。验收后的清理按用户授权。

## 1. 由原版对应关系恢复共同变形

`fit_mesh_field.py` 的 JSON 示例：

```json
{
  "object": "Clothing",
  "expected_basis_sha256": "当前输入的 Basis 哈希",
  "controls_npz": "field_controls.npz",
  "space": "WORLD",
  "radius": 0.02,
  "neighbors": 32,
  "max_distance": 0.06,
  "regularization": 0.01,
  "max_displacement": 0.01,
  "output_blend": "model_field_candidate.blend",
  "report": "field_check.json"
}
```

数字仅用于说明单位一致性，不是人体贴合预设。NPZ 包含：

| 数组 | 形状 | 含义 |
| --- | --- | --- |
| `source_controls` | K×3 | 原版控制点 |
| `target_controls` | K×3 | 与上面逐点对应的已贴合控制点 |
| `source_points` | N×3 | 待恢复衣片的原版位置，顺序与当前目标网格一致 |
| `weights` | N | 当前结果与恢复结果之间的渐变权重，范围 0–1；0 完全保护 |

所有数组必须在相同的 LOCAL 或 WORLD 坐标空间。WORLD 指修改器之前的 Basis 经对象矩阵变换后的坐标，并不反解 Armature 等修改器。只有修改器变形已正确烘焙或另有已验证反解时，才可直接使用评估表面上的控制点。

工具计算 `source_points + 局部仿射位移场`，再按权重与当前网格混合；超过控制覆盖范围的点保持当前位置。Basis 哈希和最大位移先检查，通过后才同步 raw Mesh 与全部相对形态键并另存。不同键的原有相对差值保留，绝对键等限制与 `apply_mesh_displacement.py` 相同。

控制点对应关系错误、把不同裙层混成一层、只用很小区域外推整件裙子，都可能产生错误结果。逐片用最近三角面重新投射也不是本工具的替代方案。先检查原版渐变接缝，再修正有限的面中接触。

原件已做 Simple 细分、旧重放缓存已清理时，可在确认 UV 未改且该拓扑岛的 UV 三角面对应唯一后，按原面内的 UV 重心坐标重建新增点的原表面位置。先以原有顶点、材质、UV 分缝及按组名对应的权重插值交叉核实；重叠 UV、退化 UV 面或不同衣层不能直接混用。它只恢复原表面对应，不允许据此覆盖当前权重或全部形态键；写回仍按已验证的局部位移同步。

项目脚本也可直接调用无副作用的函数：

```python
from local_surface_fit import transfer_field
delta = transfer_field(source_controls, target_controls, query_points,
                       radius=radius, weights=falloff,
                       max_distance=control_distance_limit)
```

这里返回的是 query_points 上的位移，不是绝对坐标。函数不读写文件、不修改 Blender 场景。

## 2. 局部 Simple 细分

`subdivide_fit_region.py` 配置：

```json
{
  "object": "Clothing",
  "expected_basis_sha256": "选择区域时的 Basis 哈希",
  "vertex_indices": [0, 1, 2, 3],
  "cuts": 1,
  "output_blend": "model_dense_candidate.blend",
  "report": "density_check.json"
}
```

先测量真实长边/曲率，再填写选择索引。工具清除旧选择，只细分所选区域的边和面；部分面选择产生的拓扑也须在候选中检查。Simple 不等于 Catmull-Clark，不要把它用于无差别增加面数。

长边检查包含 n-gon 隐式三角对角线；只细分已有边可能仍留下横跨曲面的长对角线，必要时先显式三角化目标面再细分。显式设置顶点选择模式并清空旧选择，保存操作索引供独立重放；新增顶点的 UV、权重、材质和全部键共同插值。编码自定义法线的额外问题见 [法线诊断](viewport_materials.md#法线与几何诊断)。

目前支持无形态键，或全部相对键与 raw Basis 坐标完全相同的网格。不同、绝对或带动画的键在修改前拒绝。需要这些功能时必须另建逐键插值流程，不能绕过检查把不同键压成一个 Basis。

工具在网格数据副本上执行，失败恢复原数据；成功后保留网格名、原顶点位置及键取值，并同步新 Basis。UV、权重和材质通过 Blender 的 Simple 插值保留。已在独立双衣片夹具中验证局部选择、UV 和权重线性插值、未选区域不变、原数据回滚和多键一致性；实际工程仍应独立重建同一选择，逐项验证。

可调用 `subdivide_region(obj, indices, cuts=1)`，辅助函数不保存工程。

## 3. 固定参考面上的局部接触修正

`local_surface_fit.relax_contacts` 接收明确选好的移动三角形与固定表面，在相交位置按重心权重分配小位移：

```python
from local_surface_fit import relax_contacts
delta, report = relax_contacts(
    points, moving_triangles, reference_points, reference_triangles,
    step=step_in_current_units, max_displacement=reviewed_limit,
    epsilon=contact_tolerance, iterations=60,
    side=1, direction=local_outward_direction,
    movable=allowed_vertices, seam_ids=shared_seam_groups)
```

- 所有点、容差及位移预算使用同一坐标空间。函数返回数组和报告，不修改输入或场景。写回可用 `mesh_fit_common.apply_displacement`，同时保留相对键差值。
- `side=1` 沿参考面法线，`-1` 反向。可选 direction 将法线翻向指定半球；这是由调用者确定的局部方向，不是自动内外判断。环绕身体的不同区域应分别处理。
- 固定参考面必须真的保持固定。用于同一网格的不同层时，只允许移动目标层的顶点，不能把固定层也包含在可动集合里。
- `movable` 保护顶点；显式 `seam_ids` 让拓扑断开的 UV 接缝共享位移。任一组成员被保护时整组冻结，避免破坏接缝保护。不要用过大的空间近邻容差把前后两层误当作同一组。共享位移不能消除已经存在的空间裂缝；须先按原版确认并修复分缝位置，见 [接缝工具](shoe_and_seam_fitting.md)。
- 只处理非共面的实际交叉。共享一个顶点不会掩盖其他位置的穿过；单纯触边/触点、共面重叠和容差内接触不分类。完全落在另一层内部、但没有相交边的开放衣片，仍须靠相对位置和真实材质检查。
- `converged=false`、残余接触或达到位移上限都不是成功。修好一对表面后重新检查其他层、身体与内衣，不要为归零无限增加步长或迭代。

## 回归与适用范围

按[合成场景自检](../README.md#合成场景自检)运行。只测本节时，把测试文件筛选条件改为 `blender_local_fit_smoke.py`。

覆盖控制场、保护区和覆盖距离、接触预算与 UV 分缝、共享顶点的真实穿过、局部细分/拒绝/回滚，以及 CLI 保存重开。测试产物使用 `toolcheck_local_` 前缀，只写入指定工程目录。既有的骨架、位移与身体接触工具仍用 `blender_mesh_tools_smoke.py` 验证。
