# 贴合后的静态骨链检查

此项用于贴合交接中的静态位置与链形核对，不等于动力骨调试。用户只要求静态检查时，不追加摆动；需要调整骨架时保留源骨架，在工作副本中明确修改范围。

## 原形、对应和覆盖

1. 对照真正原始工程；中间工程中的“原模型”名称不足以证明它没有被改过。临时库对象的世界矩阵须先确认已经求值。
2. 由实际非零权重和父子关系确认相关链，包括必要末端。不要只按骨名编号排序，也不要把分支根到父挂点的偏移当作布片链的一段。
3. 分别比较源链与目标链的节点位置、端点弦线偏差、转角、段长比例、挂点间隙及末端覆盖。原本有曲率就保留设计意图，不能见到弯曲便拉直。
4. 非线性布面变换逐点应用于骨头尾，可能把源直线变为曲线；网格仍平顺、权重未变并不足以证明链形正确。确认原直链需要保形时，优先评估整链或明确直段的共同变换，再复核衣片覆盖；这不是自动拉直所有链的规则。
5. 原骨的显示尾端可能向上或不在布料末端，尤其是无子节点的终端骨。分别记录头节点序列、真实尾端和未来求解器的虚拟末端，不能混用。
6. 修改静置骨后检查当前评估网格、形态键及非目标分支；骨名、父级、权重、约束等按任务冻结。只读链形工具不负责这些完整验收。

## 只读工具

`scripts/chain_geometry.py` 无导入副作用，不保存工程，也不设置骨骼姿态。

- `polyline_metrics(points, absolute_tolerance=..., relative_tolerance=...)`：输入 N×3 节点，返回弦长、累计长度、逐段转角、弦线最大偏差和无量纲偏差。判直容差为绝对量与相对弦长量之和；共线但回折的序列不算直链，重合相邻点和闭合端点会报错。
- `compare_polylines(source, target, ...)`：要求节点一一对应；分别列出指标，仅当源链在容差内为直线且目标不再为直线时标记新增弯曲疑点。不同非等比缩放本身也会改变曲率，报告不自动判成错误。
- `audit_armature_chains(source_rig, target_rig, chains, ...)`：Blender 只读适配器。`chains` 为标签到有序骨名列表的映射，两套骨架必须存在同名骨并沿真实相邻父子顺序。默认读取 WORLD 空间 Rest 头节点；可显式选择 LOCAL，并独立启用终端尾部。它报告父链、连接标记和关节间隙，但不验证骨轴滚转、权重、网格覆盖或动画。

示例仅展示接口，容差、对象及链名应按实际任务填写，报告写入任务 `_rigging/`：

```python
from chain_geometry import audit_armature_chains

report = audit_armature_chains(
    source_rig, fitted_rig,
    {"panel": ["PanelRoot", "PanelMiddle", "PanelEnd"]},
    absolute_tolerance=reviewed_tolerance,
    space="WORLD", include_terminal_tail=False,
)
```

## 合成验证与下一阶段

`tests/test_chain_geometry.py` 验证非线性场导致的新增弯曲、原曲率保留判定、等比变换不变量、回折与非法输入。`modules/rigging/tests/blender_chain_geometry_smoke.py` 验证非单位对象矩阵、头／尾分开统计、父链顺序拒绝及调用前后骨架数据不变；运行时在 `--` 后提供一个新的私有输出目录。

实际动作和物理行为另按 [权重](weights.md) 与 [动力骨](dynamics.md) 检查，静态通过不替代它们。
