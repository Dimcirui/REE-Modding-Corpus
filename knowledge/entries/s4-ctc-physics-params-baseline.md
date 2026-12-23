---
id: s4-ctc-physics-params-baseline
title: CTC 物理参数的万能基线配方（头发/外套/裙子/披风）
stage: S4_physics
problem_type: 效率技巧
knowledge_kind: 参数
game: [MHWI]
engine: [MT_Framework]
format: [ctc]
toolchain_era: era_agnostic
audience_level: L3
severity: 显示异常
necessity: 可选
confidence: 经验
verified_by: 游戏内实测
status: current
verification_status: 只能实测
last_verified: 2024-08
source:
  - {type: 论坛帖, ref: "教程资料/旧物理教程1.html（从零开始做物理·其二）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/ctc/ctc_properties.py:663-685（TransForceCoef / SpringCoef 的常规区间与负值行为）· :652-661（Damping「Normally 0 or 0.1, shouldn't be set to too high」与本条基线 0.4 冲突）· :911-914（IsParent 由层级推导 ⇒ 旧预设的 FixedEnd=1 在现行流程里改不了也不必改。**`FixedEnd` 是 279 插件的名字**，`CTC-MHW-Editor/structures/Ctc.py:220` 结构里写作 `fixedEnd`、`:251` 显示名 \"Fixed End\"；同一字节在 010 模板与现行插件里都叫 `isParent`/`IsParent` —— 四套命名的对照见 `reference/ctc-params.yaml` 的 `legacy_naming_cross_reference`）⇒ 三个旧名全部对上现名，Elasticity=SpringCoef、Reduce Self Rate=TransForceCoef 两条落在源码区间内，冲突只落在 Dampening 一处"}
edges:
  analogous_to: [s4-chain-tuning-which-knob-first]
  references: [s4-ctc-chain-head-tail-node-roles, s4-ctc-reduce-self-rate-not-angle]
  # 不加 conflicts_with —— 冲突的另一方是**源码 tooltip**，不是另一个条目。
  #    已登记在 reference/ctc-params.yaml 的 conflicts.damping_recommended_range。
  #    （曾误指向 s4-ctc-chain-params，但那条并未断言阻尼取值 —— 那会是个凭空造出来的冲突。）
aliases: [Dampening, Elasticity, Reduce Self Rate, 物理参数怎么调, 万能参数,
  Damping, SpringCoef, TransForceCoef, 阻尼填多少, 阻尼 0.4, 弹性 0.05, 0.3,
  lod, Level of Detail, FixedEnd, 物理不生效距离]
---

## 结论

一组几乎万用的基线参数：

```
Dampening       = 0.4
Elasticity      = 0.05
Reduce Self Rate = 0.3
```

头发、外套、乃至裙子、披风用这组值，表现基本都不会太差。可在此基础上微调。

## 三个旧名已全部对上现名（2026-08-08 核源码）

| 旧名 | 现名（MHWME） | 基线值 | 源码给的常规区间 | 判定 |
|---|---|---|---|---|
| `Elasticity` | **`SpringCoef`**（Chain） | `0.05` | 「`Spring Scaling` 为 1 时通常填 **< 1、甚至 < 0.1**」（默认 0.01） | **落在区间内** |
| `Reduce Self Rate` | **`TransForceCoef`**（Chain） | `0.3` | 「`Global TransForce` 为 1 时通常填 **< 1**」 | **落在区间内** |
| `Dampening` | **`Damping`**（Chain） | `0.4` | 「Normally **0 or 0.1**, shouldn't be set to too high」 | **冲突** |

映射依据见 `reference/ctc-params.yaml` 的 `legacy_name_map`
（都靠**负值/取值区间等边界行为**判别，不靠正向描述）。

### 冲突精确地只落在 `Dampening` 这一个参数上

这个结果比"有个冲突"有用得多：**三个参数里两个与源码完全吻合，
只有阻尼差了一个量级。** 所以问题不是"这组基线整体不可信"。

> **本项目不裁决。** 已登记进 `reference/ctc-params.yaml` 的 `conflicts` 段
> （`damping_recommended_range`）—— 被问到"阻尼填多少"时**两个都要说**。

需要留意的是：本条目 `verified_by: 游戏内实测`（这组值是有人真在游戏里用过的），
而源码那句是**工具作者的通用建议**。两者不是同一种断言 ——
「我用 0.4 效果不错」和「一般人应该填 0~0.1」可以同时为真。

## 附带参数

- **Level of Detail (lod)**：有些预设写成正数（如 40），含义大致是超出该距离后物理不生效。
  一般不必追求这种程度的优化，**直接写 -1 始终生效**即可。

  > **现名未定**（2026-08-08 核过，没定下来）。MHWME 的 Chain 里默认值为 `-1` 的字段有两个：
  > `ColAttribute` 与 `WindLimit`。
  > `WindLimit` 的结构**形似**（源码：负值 ⇒ 取隐藏默认 50，正值 ⇒ 取该值）——
  > 「负数=用默认、正数=一个阈值」与旧 lod 的用法同型。
  > **但这只是形状相似，语义（距离 vs 风力）差得远，不足以定案。**
  > 记为待实测线索，**不要当结论答出去** —— F160 就是这样错的。

- **Node.FixedEnd = 1**：部分预设会这样改。
  **已核对：在 MHWME 里改不了也不需要改。** 该字段（`IsParent`）由
  「节点的父级是不是 chain」自动推导，导入时根本不读进界面
  → [[s4-ctc-chain-head-tail-node-roles]]。
  所以旧预设里「把 FixedEnd 设成 1」这一步，在现行流程里等价于
  **把那个节点直接挂在 chain 下面**。

## 时效说明（本条目的关键示范）

出处文档整体已过时——它描述的是 **Blender 2.79 + CTC-MHW-Editor** 时代的操作路径，
那条路径已被 [[s4-ctc-create-workflow-legacy-279]] 标记为 `superseded`。

但**参数结论跨版本有效**：`knowledge_kind: 参数` ⇒ `toolchain_era: era_agnostic`。
换了新插件后，这些数值照用，只是填参数的入口变了。

这就是「同一篇过时文档里，操作已死而参数仍活」——过时判定必须在**条目级**而非文档级进行。

### 查证落点：**只能实测**（核不出的原因）

源码把三个旧名**全部对上了现名**（见上），这一半已定案。
但「这组值好不好用」是**审美与手感判断**，源码在原理上无法回答 ——
它只能给出"常规区间"，而常规区间与"好用"不是同一件事。

唯一真正需要实测的是那处冲突：**阻尼到底填 0.4 还是 0.1。**
省事的测法：同一套头发导出两份，只改 `Damping`，
在同一段跑动动画下比对 —— 这条冲突值得测，因为它差了一个量级。

## 相关
[[s4-ctc-create-workflow-legacy-279]]
