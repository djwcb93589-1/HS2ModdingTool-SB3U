# 按症状查找

这里只保留检索入口；经验正文归入专题，避免每轮加载整套知识。

| 症状/判断 | 查阅 |
| --- | --- |
| 贴合验收需要检查哪些部位、遮挡处与各连接 | [通用贴合要求](docs/validation.md#通用贴合要求) |
| 整理通用经验、踩坑与可复用脚本 | [贴合复盘与工具选择](docs/fitting_lessons.md) |
| 身体无穿插但腰带、裙甲互穿，硬片恢复后挂点脱开 | [分区与固定挂点配准](docs/rigid_and_flexible_regions.md)、[叠穿证据](docs/fitting_lessons.md#哪些证据不能互相替代) |
| 裙摆骨链看似变弯，不确定是否原有曲率 | [原链对照与只读工具](../rigging/docs/static_chain_alignment.md) |
| A pose 转 T pose 后腋下、袖根或肩甲变形 | [先统一姿态再贴合](docs/fitting_principles.md#先统一姿态再贴合) |
| 肘甲、护膝、指节与弯曲位置错位，不确定哪些原骨需对齐 | [关节结构与姿态](docs/fitting_principles.md#先统一姿态再贴合) |
| 无穿插却离体过远、手指偏长偏胖、鞋脚关系看不清 | [间隙与全方向检查](docs/validation.md#接触与可见性) |
| 零穿插却变肥、直线压弯、硬件/厚度/尖端消失 | [结构优先](docs/fitting_principles.md#结构优先) |
| 胸杯出现乳头、腹沟等原版没有的细节 | [衣壳与身体细节](docs/fitting_principles.md#衣壳与身体细节) |
| 替代皮肤浮在体外、腹部皮肤漏贴、腿端露缝 | [皮肤替代层](docs/fitting_principles.md#皮肤替代层) |
| 黑色杯口压薄、内壁翻出、杯边露肤 | [卷边与覆盖](docs/fitting_principles.md#卷边与覆盖) |
| 管道压扁、接管脱开、管内小件漂出 | [管道与端口](docs/fitting_principles.md#管道与端口) |
| 胸杯正面正常但俯视偏尖、间距不符，肩后仍空 | [胸肩多角度验收](docs/validation.md#通用贴合要求) |
| 拇指前端尖/扁/空、指间挤成一片 | [手与指端](docs/fitting_principles.md#手与指端) |
| 俯视前臂或腕部扭曲、掌根收窄 | [手腕连续过渡](docs/fitting_principles.md#手与指端) |
| 拆件分离、渐变断层、内衬翻出 | [共同变形与分层](docs/fitting_principles.md#共同变形与分层)、[接缝](docs/shoe_and_seam_fitting.md#接缝闭合与覆盖) |
| 飘带凹陷、细边折弯、网格恢复但骨链仍错位 | [自由结构与共同变形](docs/fitting_principles.md#共同变形与分层) |
| 脚部肥厚、足弓塌陷/鼓包、鞋底倾斜 | [高跟形状与脚部姿态](docs/shoe_and_seam_fitting.md#高跟形状与脚部姿态) |
| 端点在外而面中穿入、n-gon 对角线过长 | [局部 Simple](docs/local_surface_fit.md#2-局部-simple-细分) |
| 轮廓已认可但高光不平、UV 接缝明暗断层、Simple 后异常阴影 | [法线与几何诊断](docs/viewport_materials.md#法线与几何诊断) |
| 只有三种着色、都没贴图 | [引擎和视口](docs/viewport_materials.md#引擎和视口) |
| 看不到骨骼、怀疑权重丢失或绑定失效 | [骨骼与权重](docs/viewport_materials.md#骨骼不可见与权重核对) |
| has_data=False、未用打包图随保存消失 | [图像与材质](docs/viewport_materials.md#图像与材质) |
| 临时载入对象尺寸/位置大幅错误 | [坐标与旧版本对照](docs/mesh_fitting_tools.md#坐标与旧版本对照) |
| 细分后交叉计数上升、接缝数值相交但外观连续 | [接触与可见性](docs/validation.md#接触与可见性) |
| 重开后大量材质/形态键哈希不同、疑似运行时地址 | [稳定快照与重开](docs/validation.md#数据与独立重开) |
| 发缝变宽、遗漏耳廓/前额、发骨牵动衣服 | [头发与饰品](docs/hair_accessory_fitting.md) |
| 面罩偏高、口管不对嘴、下缘穿下巴、重复参考闪烁 | [面罩与口鼻定位](docs/hair_accessory_fitting.md#面罩与口鼻定位) |
| UV 不变但纹样拉伸、烘焙图块错乱 | [验证](docs/validation.md)、[烘焙](docs/material_baking.md) |

失败先记录原因和可靠候选；未验证猜测不作为通用知识。参数与历史结果留在工程 STATUS。
