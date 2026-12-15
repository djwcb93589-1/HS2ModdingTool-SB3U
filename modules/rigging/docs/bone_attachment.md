# HS2/AI 身体接骨位置参考

这些位置用于把衣服或饰品的额外骨骼根接到 HS2/AI 标准骨架。此公开页仅保留标准骨名候选，不携带源参考图片。大小写按实际标准骨架核对；最终仍要同时检查原骨架层级、模型权重区域和姿态形变，不能照抄参考位置。

## 正面候选

- 手腕：`cf_J_Hand_s_L/R`。
- 前臂：`cf_J_ArmLow01_s_L/R`、`cf_J_ArmLow02_s_L/R`。
- 上臂与肩：`cf_J_ArmUp01_s_L/R`、`cf_J_ArmUp02_s_L/R`、`cf_J_Shoulder02_s_L/R`。
- 脖子：`cf_J_Neck_s`。
- 胸腹：`cf_J_Spine03_s`、`cf_J_Spine02_s`、`cf_J_Spine01_s`。
- 腰、裙和大腿根：`cf_J_Kosi01_s`、`cf_J_Kosi02_s`。
- 大腿与小腿：`cf_J_LegUpDam_s_L/R`、`cf_J_LegUp01_s_L/R`、`cf_J_LegUp02_s_L/R`、`cf_J_LegUp03_s_L/R`、`cf_J_LegKnee_low_s_L/R`、`cf_J_LegKnee_back_s_L/R`、`cf_J_LegLow01_s_L/R`、`cf_J_LegLow02_s_L/R`。
- 乳房由乳尖向外：`cf_J_Mune_Nip02_s_L/R`、`cf_J_Mune_Nip01_s_L/R`、`cf_J_Mune03_s_L/R`、`cf_J_Mune02_s_L/R`、`cf_J_Mune01_s_L/R`、`cf_J_Mune00_s_L/R`。

## 背面候选

- 背部到腰部：`cf_J_Spine03_s`、`cf_J_Spine02_s`、`cf_J_Spine01_s`、`cf_J_Kosi01_s`、`cf_J_Kosi02_s`。
- 臀部中心小范围：`cf_J_Siri_s_L/R`。
- 披风通常从 `cf_J_Spine03_s` 开始评估。
- 裙子或旗袍通常从 `cf_J_Spine01_s` 或 `cf_J_Kosi02_s` 开始评估。

## 使用规则

- 左右镜像骨骼通常以 `_L`/`_R` 区分；只替换末尾侧别，不改变中间名称。
- 在 Edit Mode 调整额外骨骼连接位置，使骨骼头尾与实际权重区域一致；不要只照抄图片坐标。
- 接骨前先找出源模型中真正有非零权重的骨骼及其必要祖先；无权重、也不是必需父链的骨骼不迁移。
- 接骨后检查父子层级、矩阵、权重归一化和多姿态形变，确认没有跳位、缩放或旋转漂移。
