# 通用脚本选择

先从[部件入口](part_types.md)选流程，再读对应专题。工具存在不意味着本次需要执行它；区分只读诊断、数值函数与会写场景/文件的操作。

| 目的 | 公共脚本 | 前提与边界 |
| --- | --- | --- |
| 类型/阶段检索 | [hs2tool.py](../scripts/hs2tool.py) | 只读 route/read/find；不加载任务内容，不执行建模。 |
| 知识库维护检查 | [check_knowledge.py](../scripts/check_knowledge.py) | 只读公共链接、小节与部件目录；不读取私人资产或重跑建模。 |
| 场景与姿态 | [analyze_fit_scene.py](../modules/fitting/scripts/analyze_fit_scene.py) | 只读；显式对象和评估状态，静止与 evaluated 不混用。 |
| 硬件保形和固定挂点 | [rigid_regions.py](../modules/fitting/scripts/rigid_regions.py) | 纯数值函数；可靠对应、明确挂点和允许缩放；不自动写形态键或权重。 |
| 柔性位移和法线 | [deformation_fields.py](../modules/fitting/scripts/deformation_fields.py) | 含场景写入函数；先声明有限范围、坐标、形态键和冻结区，不自动判断松量。 |
| 共边与边界位移 | [seam_deformation.py](../modules/fitting/scripts/seam_deformation.py) | 原拓扑证明同一表面/连接；不按距离焊内外层。 |
| 表面对接触 | [analyze_mesh_contact.py](../modules/fitting/scripts/analyze_mesh_contact.py) | 只读显式表面对；不自动识别语义层，不替代可见性判断。 |
| 局部细分 | [subdivide_fit_region.py](../modules/fitting/scripts/subdivide_fit_region.py) | 写入前排除错误分区和权重；保护边界、UV、形态键和角点属性。 |
| 有限表面修正 | [local_surface_fit.py](../modules/fitting/scripts/local_surface_fit.py) | 已确认供体、范围与修正限额；不可用全身最近面替代解剖供体。 |
| 细分蒙皮偏差 | [skinning_surface.py](../modules/rigging/scripts/skinning_surface.py) | 只读；同空间原三角、规范化权重和矩阵；距离不是穿模深度。 |
| 运行时层级与绑定误差 | [runtime_skinning.py](../modules/rigging/scripts/runtime_skinning.py) | 只读 NumPy；显式父索引、同空间矩阵、骨列对应与单位，不模拟物理，不判定无穿模。 |
| 主骨保护与辅助影响预算 | [influence_budget.py](../modules/rigging/scripts/influence_budget.py) | 纯数值候选；显式单一辅助家族和 Rest 坐标，主骨预算不足时报错，不自动裁主骨或写网格。 |
| 原链曲率与静态结构 | [chain_geometry.py](../modules/rigging/scripts/chain_geometry.py) | 只读；显式有序父链及真正原件；不拉直、不做动力调参。 |
| 高跟传权重 | [high_heel_weight_transfer.py](../modules/rigging/scripts/high_heel_weight_transfer.py) | 写新副本；必须先区分目标Pose和Rest，不能盲用于已贴Pose鞋袜。 |
| 范围保护 | [compare_blends.py](../modules/rigging/scripts/compare_blends.py) | 只读指定网格。材质槽和骨架对象按名称比较，参数与骨矩阵另验，详见[脚本界限](../modules/rigging/README.md)。 |
| 分组导出 | [export_fbx_groups.py](../modules/rigging/scripts/export_fbx_groups.py) | 写文件；显式对象、排除参考体；独立回读导出结果。 |
| 布纹物理尺度 | [cloth_uv_scale.py](../modules/packaging/scripts/cloth_uv_scale.py) | 只读估算；已选布料面及实际UV；不自动识别金属或添加布纹。 |
| 字形坐标形变与展开候选 | [effect_uv.py](../modules/packaging/scripts/effect_uv.py) | 纯数值；显式连续图块、姿态空间位置、锚点和朝向，不焊点或改原 UV；全有效区域检查翻转、退化及多层播放。 |
| 贴图目录与重复图盘点 | [texture_inventory.py](../modules/packaging/scripts/texture_inventory.py) | 只读显式目录；记录原生通道与像素重复，不凭文件名或通道统计推断用途。 |
| SB3Utility 模板交接 | [sb3u.py](../modules/packaging/scripts/sb3u.py) | 按[准备映射](../modules/packaging/docs/sb3.md#准备映射)用主入口 `inspect` 读取模板，用 `edit` 在有授权的副本上替换目标资源，重开核对骨骼、材质、组件与各穿脱状态。 |
| zipmod 组装 | [build_zipmod.py](../modules/packaging/scripts/build_zipmod.py) | 通过主入口 `pack` 调用。只交付明确选择的成品 Bundle 与列表，清单和资源的布局见[首次准备](../modules/packaging/docs/zipmod.md#首次准备)。 |
| ZIP 结构 | [check_zipmod.py](../modules/packaging/scripts/check_zipmod.py) | 只读；ZIP结构、实际Bundle和游戏加载是不同检查。 |
| 游戏 ZIP 读取器 | [TestGameZip.ps1](../modules/packaging/scripts/TestGameZip.ps1) | 显式指定压缩包、游戏 SharpZipLib 和新报告路径；逐条流式校验，不提取、不覆盖、不代替 Bundle 或游戏验证。 |
| 清理前工程依赖 | [audit_blend_dependencies.py](../modules/packaging/scripts/audit_blend_dependencies.py) | 独立重开只读；不强制保留用户已明确放弃的重建工作集。 |

## 从任务脚本提取公共方法

提取与作品无关的输入、输出和算法边界，语义分区由调用方提供。旧面号、骨名表、坐标轴常量、UV窗口、材质强度和绝对路径不能变成公共默认。数值函数用虚构几何验证刚性、接缝、范围保护和退化输入；场景写入用独立副本检查。

纯索引变动检查链接与查询命中；数值算法变动运行对应合成测试；导出/材质实现变动回读真实产物。任务历史编排脚本不能当作公共一键流程重复运行，尤其不能在认可版本上再次重设UV、权重或材质。完整接口仍在模块专题维护，本页只作选择目录。
