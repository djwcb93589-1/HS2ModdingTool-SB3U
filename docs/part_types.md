# 按部件与变更选择流程

先读任务 STATUS 和共用规则，再选择本次部件与阶段。一个对象可以同时包含软布、硬甲和机械接口；按功能区域选择流程，不按对象名整件套算法。

## 三个独立判断

| 判断 | 决定什么 | 不能代替什么 |
| --- | --- | --- |
| 结构：柔性、保形、铰接、悬垂 | 贴合变换、绑定分区、原形约束 | 表面是否金属 |
| 表面：布料、非金属硬壳、涂装金属、裸露关节、透明层 | 实际面片/UV对应的材质和光泽控制 | 骨骼归属与刚性 |
| 驱动：身体辅助骨、共同硬件驱动、额外骨链 | 权重过渡、关节动作、静态或动力验收 | 用户本次操作范围 |

白色甲片可能是非金属硬壳；金色纹样也可能印在软布上。连通分量、共用材质、最近表面都只是定位线索。详细分区规则由[结构专题](../modules/fitting/docs/rigid_and_flexible_regions.md#先判断结构再选择算法)维护，表面判定由[材质审计](../modules/packaging/docs/materials.md#源材质审计)维护。

## 部件入口

| 类型 / 检索键 | 贴合首读 | 绑定首读 | SB3Utility 打包首读 |
| --- | --- | --- | --- |
| 贴身布料与柔性衣壳 `cloth` | [衣壳与身体细节](../modules/fitting/docs/fitting_principles.md#衣壳与身体细节) | [普通服装与手套](../modules/rigging/docs/weights.md#普通服装与手套) | [源材质审计](../modules/packaging/docs/materials.md#源材质审计) |
| 硬甲与保形饰件 `rigid` | [先判断结构再选择算法](../modules/fitting/docs/rigid_and_flexible_regions.md#先判断结构再选择算法) | [硬甲的刚性驱动与安装方向](../modules/rigging/docs/weights.md#硬甲的刚性驱动与安装方向) | [源材质审计](../modules/packaging/docs/materials.md#源材质审计) |
| 机械关节与外壳 `joint` | [机械装配与左右屈曲轴](../modules/fitting/docs/rigid_and_flexible_regions.md#机械装配与左右屈曲轴) | [机械接口与贴身袖面](../modules/rigging/docs/weights.md#机械接口与贴身袖面) | [身体遮罩的分类入口](../modules/packaging/docs/components.md#身体遮罩的分类入口) |
| 手套与手指 `hand` | [手与指端](../modules/fitting/docs/fitting_principles.md#手与指端) | [局部刷权重与串指排查](../modules/rigging/docs/weights.md#局部刷权重与串指排查) | [源材质审计](../modules/packaging/docs/materials.md#源材质审计) |
| 高跟鞋与鞋袜 `shoe` | [高跟形状与脚部姿态](../modules/fitting/docs/shoe_and_seam_fitting.md#高跟形状与脚部姿态) | [高跟鞋与已贴合鞋袜](../modules/rigging/docs/weights.md#高跟鞋与已贴合鞋袜) | [高跟鞋数据](../modules/packaging/docs/components.md#高跟鞋数据) |
| 裙摆与自由骨链 `chain` | [裙片原曲线与骨链](../modules/fitting/docs/rigid_and_flexible_regions.md#裙片原曲线与骨链) | [保留额外骨骼的服装](../modules/rigging/docs/weights.md#保留额外骨骼的服装) | [additional-bones](../modules/packaging/docs/components.md#additional-bones) |
| 头发与独立饰品 `head` | [原版完整头型和局部修正](../modules/fitting/docs/hair_accessory_fitting.md#原版完整头型和局部修正) | [保留饰品骨骼](../modules/fitting/docs/hair_accessory_fitting.md#保留饰品骨骼) | [饰品挂点](../modules/packaging/docs/components.md#饰品挂点) |
| 接缝与多层装配 `layers` | [共同变形与分层](../modules/fitting/docs/fitting_principles.md#共同变形与分层) | [通用准备](../modules/rigging/docs/weights.md#通用准备) | [分类和半脱](../modules/packaging/docs/components.md#分类和半脱) |
| 材质与运行时控制 `surface` | — | — | [源材质审计](../modules/packaging/docs/materials.md#源材质审计) |
| 循环效果与粒子饰品 `effect` | — | — | [源关系与实现选择](../modules/packaging/docs/looping_effects.md#从源关系选择实现) |

每类的重点检查、应避免操作和工具路径由 [part_routes.json](part_routes.json) 维护；它是检索目录，详细规则只在对应专题维护。

## 最短查询路径

```powershell
python scripts/hs2tool.py route
python scripts/hs2tool.py route "袖子" --stage fitting
python scripts/hs2tool.py route "机械关节" --stage rigging
python scripts/hs2tool.py route "鞋子" --stage packaging
python scripts/hs2tool.py read "modules/rigging/docs/weights.md#机械接口与贴身袖面"
python scripts/hs2tool.py find "接缝" --module rigging
```

`route` 返回当前阶段的 `workflow`、部件常用入口、工具、检查与避坑项，不执行建模。`conditional` 中的 `when` 是进入相应专题的条件，不是要求全部阅读或运行。先选正确工作方式，已有有效证据按[复用规则](workflows.md#验证投入与停止条件)沿用。没有合适类型时先用 `find` 查经验，确有新要求再按[新增类型规则](documentation.md#新文档与新部件类型)建立入口；混合部件按区域组合。`read` 只打开指定小节及子节；没有 `#标题` 时仅显示导言。`find` 用于具体症状与低频例外，环境、私人资产与任务记录继续使用各自入口。

## 根据变更选择检查

| 本次改动 | 最小相关检查 | 无新证据时不重复 |
| --- | --- | --- |
| 材质分区、默认光泽 | 实际UV/材质实例、运行时接口、成品Bundle、范围外保护 | 重新贴合、传权重、全套动力调参 |
| 局部权重 | 同姿势身体和邻层、相关关节组合、四影响、接缝与半脱、实际Bundle | 全模型重刷或先整体膨胀 |
| 硬件定位、原形恢复 | 挂点、相邻件中轴线、刚性残差、软连接及相关动作 | 对所有衣层逐点吸附 |
| 局部拓扑或细分 | 新点来源、UV/形态键/法线、边界采样、蒙皮后表面与真实三角 | 用顶点计数不变作为唯一验收 |
| 裙摆静态骨链同步 | 原链曲率、头尾与轴向、父链、权重覆盖、静态重开 | 用户未要求的摆动模拟 |
| 分类、半脱或模板映射 | 实际组件、列表、资产引用及对应运行时行为 | 无关的几何修补 |

通过后记录版本、体型、姿态、接口与未覆盖范围；只在新变更、失败或新证据出现时扩大检查。静态、合成动作和游戏实测分开记录。交接、清理与授权仍见[工作流](workflows.md)和[任务目录](workspace.md)。
