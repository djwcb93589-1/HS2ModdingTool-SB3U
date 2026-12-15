# 网格贴合工具

这组工具使用 Blender 自带的 Python、NumPy 和 mathutils，不依赖外部插件。项目配置、位移数组、报告和输出工程集中在输入所在任务目录的 `_fitting/`。新输出必须使用尚不存在的文件名，避免覆盖原始文件或旧候选。

恢复原版连续搭接、局部 Simple 细分与按接触点修正见 [局部衣物贴合工具](local_surface_fit.md)。

## 运行

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File scripts/run_blender.ps1 `
  -BlendFile ../tasks/example/model.blend `
  -PythonScript modules/fitting/scripts/analyze_mesh_contact.py `
  -ScriptArgs '_fitting/contact_config.json'
```

启动器从私有配置读取 Blender，使用 factory startup、禁用文件自动执行、Python 异常非零退出，并将临时目录设为任务 `_fitting/runs/<run-id>/`；任务根固定为原始 Blend 的父目录。配置中的普通文件名相对 `_fitting/`；以 `_fitting/` 等模块目录开头的路径相对固定任务根。读取中间版本时另传 `-SourceBlendFile` 指向原始工程。依赖用户插件的任务需要单独准备经过检查的环境。

## 只读接触分析

`analyze_mesh_contact.py` 配置示例（对象名和区域坐标由当前工程测量）：

```json
{
  "report": "contact_check.json",
  "subdivisions": 6,
  "epsilon": 0.0000001,
  "pairs": [{
    "target": "Clothing",
    "reference": "ReferenceBody",
    "regions": {"waist": {"min": [-0.2, -0.2, 0.8], "max": [0.2, 0.2, 1.1]}}
  }]
}
```

- 读取当前视图层、当前帧的评估网格，包含启用的视口修改器；记录可见性、当前形态键和修改器状态。对象不在当前视图层或处于编辑/雕刻模式时拒绝运行。
- 每个三角形使用重心网格采样；细分数为 6 时，每面 28 个样本。报告最近距离、有向法线距离和分区分位数。边界样本重复、不同面积的面采样数相同，因此统计不是按面积加权。
- 两个方向分别用三角化后的边段向另一表面投射，报告至少命中一次的边数及首个命中位置。它能补充只检查顶点遗漏的交叉；计数不是所有交点数。
- `epsilon` 与区域坐标均为世界空间 Blender 单位，须按模型尺度选取。报告不自动换算为毫米。
- 有向距离依据最近面法线；开放曲面、反向面和尖角附近不能直接据其符号判断体内/体外。共面重叠、容差内接触和所有动画姿态不在保证范围内。不能用“零交叉”代替间隙与造型复核。

## 同步形态键位移

`apply_mesh_displacement.py` 接受经人工检查或独立算法生成的 `delta` 数组（NPZ，N×3 浮点）。零位移行保护不应改变的顶点。它本身不计算自动贴合、不应用修改器。

```json
{
  "object": "Clothing",
  "displacement_npz": "local_delta.npz",
  "expected_basis_sha256": "从接触报告 objects 中读取的 basis_sha256",
  "space": "LOCAL",
  "output_blend": "model_patch.blend",
  "report": "patch_check.json"
}
```

工具先核对当前 Basis 坐标哈希（包含顶点顺序），验证数组大小和有限值，再将同一局部位移加到原始顶点及全部已有相对形态键，保留键间的相对偏移、UV、拓扑和权重。共享网格数据、链接/覆盖数据和绝对形态键拒绝修改。不得把它理解为只保留 Basis 的重建工具。

`WORLD` 只通过对象世界矩阵的逆线性部分转换位移向量，作用位置仍在修改器之前；不会反解 Armature、Shrinkwrap 等变形。存在非中性姿态时，不能把评估表面上的世界位移直接当作最终变形。编辑网格与 Basis 原本不一致时，工具分别增加位移，不顺带修复未指定的原始坐标差异。

同一位移保留形态差值，不保证每个表情、姿态或裙片连接始终无碰撞。保存后仍需重新打开、检查非目标区域，并做真实材质和白模对照。

原始 `mesh.vertices`、Basis、其他键和 evaluated 表面要分别检查，不能假定写入键坐标会自动同步编辑网格。若任务要求它们保持一致，应在副本明确同步参考键与基础网格，并验证各键的位移与键间差值；独立半脱对象只继承本次明确要求的修正，不能因共享 UV 就顺带改变其用户造型。

## Rest Pose 兼容修正

`bake_pose_to_rest_with_shape_keys.py` 使用 `armature_apply(selected=False)` 全量应用，不再访问 Blender 5.2 移除的 `Bone.select`。简单 Armature 工作流对完全相同的键坐标复用评估结果；对象或键存在动画数据，或包含其他类型修改器时不启用该缓存。烘焙后同步原始顶点与参考键，避免编辑模式仍显示烘焙前几何。

仍须先检查完整蒙皮范围、相对形态键、驱动器、约束与拓扑；不要依靠脚本报告自动修复不兼容的旧 IK 或物理。脚本拒绝绝对/驱动形态键、共享/空网格、部分蒙皮列表及多个启用的 Armature；输出和报告必须使用新文件名。默认只允许已静音约束和 Armature 修改器。对非 Armature 修改器的显式放行不代表安全，应在独立副本验证是否发生重复变形。

## 坐标与旧版本对照

临时库载入的未链接对象，其父级和 matrix_world 可能尚未求值。比较旧版本坐标前，链接并更新依赖图，或使用独立确认相同的世界矩阵；不能将单位矩阵误当成旧对象真实变换。

骨架整体对齐看真实解剖关键点和非零权重，不靠 Armature.dimensions 或用于显示的 bone tail。MMD 可能由 D 骨和约束变形，须核对最终 Pose 与评估坐标；不机械复制旧 IK/物理。

Pose 烘焙前缓存全部受影响网格和各形态键的评估坐标，再应用完整 Rest 并写回。先写一个键再评估另一个可能污染基线；只烘焙 Basis 会让其他键跳回。通用脚本不覆盖的复杂约束、动画/绝对键或拓扑任务应在独立副本验证，不绕过拒绝条件。

## 回归验证

按[合成场景自检](../README.md#合成场景自检)运行。只测本节时，把测试文件筛选条件改为 `blender_mesh_tools_smoke.py`。

测试创建临时几何，覆盖“全部顶点在体外但面相交”、封闭参考内部样本、非单位世界矩阵、不同形态键与零位移保护、错误哈希/数组/共享数据拒绝，以及父子骨姿态烘焙后逐键重开验证。产物使用 `toolcheck_` 前缀写入指定工程目录，按项目清理授权统一处理。

本组源工具以 Blender 5.2.1 为目标；验证覆盖上述工具和测试场景。未覆盖的脚本及其他版本按任务需要检查，不把版本号当作兼容证明。
