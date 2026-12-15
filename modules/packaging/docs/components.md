# 分类与组件

SB3U 工作流以同分类成品模板为起点。以下字段用于选择、核对和必要的任务级编辑。通用替换脚本保留原有层级、状态节点和组件，不自动生成它们。

## 分类和半脱

| 部位 | 列表类型 | 分类号 | CSV 文件名 | 半脱集合根 |
|---|---|---|---|---|
| 上装 | ftop | 240 | fo_top_00.csv | top0 / top00 |
| bra / 内上装 | fintop | 242 | fo_inner_t_00.csv | top0 / top00 |
| 下装 | fbottom | 241 | fo_bot_00.csv | bot0 / bot00 |
| 内裤 | finbottom | 243 | fo_inner_b_00.csv | bot0 / bot00 |
| 裤袜 | fpanst | 245 | fo_panst_00.csv | bot0 / bot00 |
| 手套 | fgloves | 244 | fo_gloves_00.csv | 按实际需求 |
| 袜子 | fsocks | 246 | fo_socks_00.csv | 按实际需求 |
| 鞋子 | fshoes | 247 | fo_shoes_00.csv | 按实际需求 |
| 头部饰品 | acchead | 351 | ao_head_00.csv | 不使用服装半脱 |

分类号决定列表类型，与每个条目在[私有台账](ids.md)领取的 ID 分开。其他分类选有授权、已验证的同类列表及模板，并逐列核实。

- 以用户分类要求为准，不凭名字把 bra 塞 top 或内裤塞 bot；不要重复添加冲突的部位组件。用户指定头发作为饰品时也走饰品配置。
- Prefab 沿用模板实际对外名称。换名后同步修改列表、额外骨表、相关资源键及校验条件。
- 改分类要有相应的部件组件、挂点和材质控制。只改 CSV 表头无法转换组件。
- 全穿与半脱分别引用对应的模型集合根。CSV 的 StateType 按同类有效模板填写，回读 CmpClothes 对象字段。
- 所有可见 Renderer（包含半脱）都填入组件。材质分组、RGB 开关与滑块接口见[贴图材质](materials.md#游戏变色与光泽质感)。
- CmpClothes.rendCheckVisible 填全部可见 Renderer；objTopDef/objTopHalf 分别引用 top0/top00，objBotDef/objBotHalf 引用 bot0/bot00。游戏读取集合及其子集，全穿与半脱不能混放在同一节点。
- bodymask-tex 默认 0，按当前需求启用，不继承旧 Mod 遮罩。
- 多分类同一 Prefab 用列表 alias 共用 ID、Prefab 和 Bundle，不复制模型。

半脱层级模板（以一个上装和一个下装为例，网格子对象名是示例）：

```text
example_top [CmpClothes]
├─ Armature
├─ top0               ← objTopDef
│  ├─ top1
│  └─ top2
└─ top00              ← objTopHalf
   └─ tophalf1

example_bot [CmpClothes]
├─ Armature
├─ bot0               ← objBotDef
│  └─ bot1
└─ bot00              ← objBotHalf
   └─ bothalf1
```

bra 用上装结构，内裤/裤袜用下装结构。集合根不能放进 Armature；同一状态有多少网格就放入多少子对象，组件的可见/材质 Renderer 列表也要覆盖它们。

用户要求半脱只移除某一衣层时，从当前认可版本复制保留部分；共享原骨架、材质及未变网格即可，不重做贴合、权重或复制动力骨链。逐项证明半脱只少了指定面或 Renderer，同时检查组件状态引用、可见与变色列表、Bundle 依赖。预览分别激活全穿、半脱及脱下状态；把所有子对象强制显示的检查不能验证半脱。

## 人物显隐与部件归属

建 Prefab 时先确定游戏把它装到哪个人物的哪个槽位。槽位控制整个部件，局部状态只控制本实例里对应的对象。模型按实际加载方式接线，同一束头发做成发饰和做成原生发型有不同的控制入口。

| 实际加载方式 | 制作时怎样接线 |
| --- | --- |
| 服装槽 | 整件穿脱可直接使用槽位根。需要独立全穿、半脱或选项时，将受控模型放到对应子节点。[服装状态节点](#人物隐藏与服装节点) |
| 饰品槽 | 由饰品槽控制整件显隐。移动目标和 Renderer 均取自本实例，移动整件时 `trfMove01` 可以指向饰品根。 |
| 原生发型 | 由发型槽控制整件显隐。`rendHair` 和 `rendAccessory` 分别引用本发型的头发和装饰 Renderer。 |
| 随身粒子、拖尾或运行时生成的模型 | 优先让显示对象随所属槽位建立和停用。确需移出层级或使用对象池时，由创建方按人物实例和槽位管理显示及回收，隐藏期间新生成的对象也继承当前状态。 |

`CmpBase.rendCheckVisible` 供游戏查询 Renderer 可见性。模板登记本部件的 Renderer，包括初始未激活的状态分支。蒙皮仍可使用运行时重绑的身体骨，网格的显示归属与骨骼引用分别处理。

**验收标准。** 新增或改动槽位、局部开关或运行时挂载时，从成品加载同一部件的两个独立实例。按目标工作室的更新顺序，在隐藏 A 前后分别改变它实际支持的状态。隐藏期间 A 的可见部分全部消失，B 保持原状。恢复 A 时只显示当前选中的部分，原已关闭的槽位或选项继续关闭。有粒子或延迟生成对象时，覆盖它们仍在播放或生成的时刻。相同接线复用代表测试，纯材质修改沿用已有显隐结果。静态引用、离线行为和工作室实测分别记录。

### 人物隐藏与服装节点

工作室先更新服装根的可见性，再更新穿脱子节点。`objTopDef/objTopHalf`、`objBotDef/objBotHalf` 各自指向可独立启用的分支，一对全穿和半脱分支互不包含。`objOpt01/02` 指向实际受选项控制的子对象，可以位于相应状态分支内。只有全穿模型时，有独立状态就保留全穿子节点，半脱引用留空。已有成品可直接改到正确的子对象，保留网格、权重、材质和原有穿脱行为。

## 身体遮罩的分类入口

CSV 存在遮罩字段，不代表目标分类的游戏加载流程会读取它。目标 HS2 原生上衣使用 OverBodyMaskAB / OverBodyMask，下装使用 OverBodyBMaskAB / OverBodyBMask；bra 的同名 OverBodyMask 字段不被 ChangeClothesInnerTAsync 读取。不要只凭打包器列头或直接给参考身体贴图的预览认定有效，见 [N22](../../../docs/troubleshooting/README.md)。

沿用其他分类时，先检查已约定的原生遮罩载体与实际加载路径。不要擅自占用用户要保留的上下装槽位。

## 建议命名

保留原有建议作为新 Mod 的参考，不强制覆盖源模型名或用户指定名称。列表分类、对象显示名、Prefab 名和源 Blend 名分别记录，不靠改名推测分类。

| 部件 | 建议 Prefab 名 |
|---|---|
| 上装 | `<mod>_top` |
| 内上装 / bra | `<mod>_bra` |
| 下装 | `<mod>_bot` |
| 裤袜 | `<mod>_kuwa` |
| 袜子 | `<mod>_sock` |
| 手套 | `<mod>_glove` |
| 鞋子 | `<mod>_shoe` |
| 多个饰品 | `<mod>_sp1`、`<mod>_sp2` |
| 多个头发部件 | `<mod>_tf1`、`<mod>_tf2` |

## 饰品挂点

- 可见节点的 Layer 与同类可用模板的 Chara 层对齐，避免误用 Default。
- trfMove01 指向最大可移动父级；只有明确存在第二移动目标才设置 trfMove02。
- 默认头部饰品用 acchead，其他分类按用户要求。
- CmpAccessory.rendNormal 填参与变色的单材质 Renderer，RGB 通道由 useColor01/02/03 控制；固定配色仅按用户要求关闭，不能把服装的 useColorN/useColorA 字段套到饰品。
- 偏移从当前参考与所选挂点实际变换计算，记录为挂点局部空间中的 游戏单位。模型和骨架一起放在偏移节点下，保留可移动根。
- 普通骨链/物理链的保留与参数分别见[权重](../../rigging/docs/weights.md#动力骨饰品)和[动力骨](../../rigging/docs/dynamics.md)。

### 身体蒙皮饰品的加载与归属

跨多个身体骨的饰品不能仅靠挂点跟随验证。核对实际加载顺序：实例化、设置父级、权重重绑、额外骨移交、登记穿戴槽、可见性与卸载。已有扩展可能在原生重绑前访问父级；此时异步载入若尚未挂父级，就可能在网格已生成而槽位尚未登记时中断。出现“画面有物体、列表没有、换卡仍在”时，先记录第一个异常及该网格的真实父级和槽位所有者，不先假定正常销毁回调漏删。

普通挂点饰品正常不能证明身体重绑分支正常；模拟删除已登记的饰品也无法复现载入未完成的路径。用户不希望新增兼容插件时，可在授权分类内改走服装槽，但应保留所需动力链，重新验证 CmpClothes、额外骨表、原生父级、变色、状态和随身体运动；旧卡不会自动跨分类迁移。只确认了前置条件与离线卸下时，真实换卡结果仍记为待验证。

## Additional Bones

- 扫描全部 CmpClothes Prefab，每个都生成一行，即使没有额外骨骼；第一项为 Prefab 名称。
- 按 SMR.bones 的有效骨链与必要祖先确定第一个非标准根，排除 *_end、top0/top00/bot0/bot00 等集合节点。参照[标准骨表](../../../resources/references/README.md)和本任务骨架。
- JSON 与 Prefab 同入主 Bundle，不能额外生成独立 additional-bones.unity3d。
- 修复旧独立包时，只删除路径明确专用或仅包含该 JSON 的包；不能因为主包也含 additional_bones.json 就删掉主包。
- 在 SB3U 核对同包的 TextAsset。额外骨变化时，按已有格式单独更新表格并重开验证，通用网格替换不会增删骨或更新表格。

### 表格格式

参考模板的 `additional_bones.json` 可能实际是无表头的 Tab 分隔文本。先回读原内容，匹配时用 UTF-8 无 BOM、CRLF，第一列为 Prefab 名，后面是额外根。无额外根时保留只有 Prefab 名的一行。下例列间为真实 Tab。

```text
example_top	ExtraSleeve_L	ExtraSleeve_R
example_bot	ExtraSkirtRoot
example_shoe
```

示例骨名须按有权重的实际链替换。核对成品中每个 Prefab 的行及首根，避免用文件扩展名推断序列化格式。

## 高跟鞋数据

在 manifest.xml 中为列表 ID 写入 Foot01、Foot02、Toes01 的 roll X，左右姿态取值和权重见[高跟鞋绑定](../../rigging/docs/weights.md#高跟鞋与已贴合鞋袜)。

- 用户编辑范围是 heel id 和三项 roll X，对应组件字段 heelId、foot01RollX、foot02RollX、toes01RollX；其他向量分量与结构按模板保持。
- root 固定 0,1,0；move=0,0,0，scale=1,1,1。
- Foot01/Foot02：minX=min(0,X)，maxX=max(35,X)，Y/Z 范围维持 0..360。
- Toes01 fixed=true，不自行增加模板没有的 min/max。
- 虚构范围示例：X=-2 时 minX=-2；X=42 时 maxX=42。示例不能代替当前 Blend 取值。
- 目标环境需能读取下面的鞋数据。检查游戏实际姿态。
- 对外 XML 角度保留两位小数，内部对称和误差验证使用未舍入值。
- 同一 manifest 可有多条鞋数据，各自对应实际列表 ID。

### 完整 XML 模板

以下是**最终 manifest.xml 中的完整高跟鞋数据块**，使用虚构示例姿态 -2 / 12 / -18，并按当前组件格式输出两位小数。100000001 只是虚构示例 ID，制作时替换为该鞋已登记的实际列表 ID；它不是新的分配起点。

```xml
<AI_HeelsData>
    <heel id="100000001">
        <root vec="0,1,0" />
        <foot01>
            <roll vec="-2.00,0,0" min="-2.00,0,0" max="35.00,360,360" />
            <move vec="0,0,0" />
            <scale vec="1,1,1" />
        </foot01>
        <foot02>
            <roll vec="12.00,0,0" min="0.00,0,0" max="35.00,360,360" />
            <move vec="0,0,0" />
            <scale vec="1,1,1" />
        </foot02>
        <toes01 fixed="true">
            <roll vec="-18.00,0,0" />
            <move vec="0,0,0" />
            <scale vec="1,1,1" />
        </toes01>
    </heel>
</AI_HeelsData>
```

多条鞋数据时逐条对照最终 CSV、脚部角度与范围。保留清单里已经确认的扩展项。

## 动力骨配置

沿用同类模板的根、排除项、碰撞体、参数与层级。新 FBX 须能在原蒙皮对应的骨表内解析。缺根、额外支链、材质槽不匹配时，先选择兼容度更高的模板，保留已验收的贴合和必要驱动。运动范围与动作检查见[动力骨](../../rigging/docs/dynamics.md)。

## 组件维护

替换前记录 GameObject、Renderer 和 Mesh 的 PathID 及关键字段，保存后比较组件引用、分件、骨、材质和可见性。格式无法识别时保留原字段，在已知兼容模板副本中验证。脚本不会推断自定义组件的语义。[成品检查](validation.md#成品检查)
