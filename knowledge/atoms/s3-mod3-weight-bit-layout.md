---
id: s3-mod3-weight-bit-layout
title: mod3 权重的确切位布局——归一化除数是 1023，旧文写的 511 / 127 是错的
stage: S3_vertexgroup
problem_type: 原理概念
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mod3]
toolchain_era: era_agnostic
audience_level: L5
severity: 显示异常
necessity: 可跳过·理解前置
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/mod3_parser.py:76-101（ReadWeightBuffer，全部 / 1023）· :320-352（WriteToWeightBuffer，归一到 1023）· blender_mod3.py:552（MIN_WEIGHT 注释：最小权重是 1/1023）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Mod3-Structure-Notes#weight-structure（原文：normalized by dividing by 2^9-1 / 2^7-1）"}
edges:
  references: [s3-mod3-weight-complement-mechanism]
  root_cause_of: [s3-mod3-weight-complement-mechanism]
aliases: [权重位布局, 3x10bit, 4x8bit, 1023, 511, 127, 2^9-1, 2^7-1, 权重归一化, 权重精度, ReadWeightBuffer, 权重除数]
---

## 位布局（源码逐位确认）

权重被打包进一个整数：**4wt 用 UInt32，8wt 用 UInt64**。

| 槽位 | 位置 | 位宽 | 归一化除数 |
|---|---|---|---|
| 0 | bit 0–9 | 10 | **1023** |
| 1 | bit 10–19 | 10 | **1023** |
| 2 | bit 20–29 | 10 | **1023** |
| 3–6（仅 8wt） | bit 32/40/48/56 | 各 8 | **1023** |
| 最后一个 | 不存储 | — | 由 `1 − 其余之和` 算出 |

即 4wt = 3 个显式 + 1 个补数；8wt = 7 个显式 + 1 个补数。
补数机制见 [[s3-mod3-weight-complement-mechanism]]。

## 旧文的除数是错的，而且错得有后果

旧 wiki 原文说：

> 3x10bit Weights ... normalized by dividing by **2^9-1**（=511）
> 4x8bit Weights ... normalized by dividing by **2^7-1**（=127）

源码里**两者都是 1023**：

```python
weightArray[:, 0] = (oriArray & 1023) / 1023          # 10 位
weightArray[:, 3] = (oriArray >> 32 & 255) / 1023     # 8 位，除数仍是 1023
```

两处偏差量级完全不同：

- 10 位那三个：除以 511 而非 1023 → 每个权重**放大约 2 倍**；
- 8 位那四个：除以 127 而非 1023 → 每个权重**放大约 8 倍**。

按错误除数算出来的显式权重之和会远超 1，于是**补数 = 1 − 和 变成很负的数**。
这正是「负权重」这个概念诞生的算术过程，也解释了为什么当年
**8wt 表现得比 4wt 更糟**（多出的四槽误差是 8 倍量级），
从而产出「把权重限制到 4」这条经验 → [[s4-jigglebone-weight-limit-4]]（已 `superseded`）。

> 严格说：本原子能证实的是**旧文的除数与源码不符**、以及**按旧除数必然算出负补数**。
> 「这就是当年那个字节级误读」与本项目作者的说法一致
> （见 [[s3-mod3-weight-complement-mechanism]] 的 `领域作者判断`），但我们没有当年的代码可对照。

## 后 4 槽的精度低得多

8 位字段配 1023 的除数，意味着**后四个槽的最大可表示权重只有 255/1023 ≈ 0.249**，
且步进是 1/1023 的整数倍但只能取 0–255。

**实用含义**：权重按降序填槽（源码 `sorted(..., reverse=True)`），
所以最大的三个权重进 10 位槽、第 4–7 大进 8 位槽。这是合理的，
但也意味着**一个顶点不可能有 4 个各占 0.25 的均等权重**——第 4 个装不进去。

> 待查证：`0.25 × 1023 = 255.75` 会 `round` 成 256，超出 8 位字段。
> 源码没有对此做 clamp（`mod3_parser.py:329-334` 只处理总和残差），
> 理论上会溢出到相邻槽位。这是从源码推出的**边界情形，未实测**。

## 最小权重与总和约束

- **最小有效权重 = 1/1023 ≈ 0.001**（源码 `MIN_WEIGHT = 0.001`，低于此的顶点组直接丢弃）；
- 导出时插件**强制归一**：先除以总和，乘 1023 取整，再把取整残差加到最大的那个权重上，
  保证**整数和恰好等于 1023**。所以 MHWME 导出的模型，补数槽算出来永远是 0。

这就是「MHWME 直接正确处理补数」的具体做法：**它不使用补数槽，而是让补数恒为 0。**

## 相关
[[s3-mod3-weight-complement-mechanism]] · [[s4-mod3-weight-8wt-current]] ·
[[s3-mod3-negative-weight-clamped-on-import]] · [[s6-mod3-hard-limits]]
