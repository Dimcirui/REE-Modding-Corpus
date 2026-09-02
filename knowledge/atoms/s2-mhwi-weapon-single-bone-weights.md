---
id: s2-mhwi-weapon-single-bone-weights
title: 武器权重绑 MhBone_001，另有 002 是刀柄伸缩骨——但变形/展开类武器例外不止两种
stage: S3_vertexgroup
problem_type: 操作步骤
knowledge_kind: 操作
game: [MHWI]
engine: [MT_Framework]
format: [mod3]
toolchain_era: era_agnostic
audience_level: L2
severity: 显示异常
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Walkthrough-of-a-Weapon-Import#importing-and-exporting-the-model（原文：Aside from Switch Axe and Charge Blade, weapon weighting is rather simple）—— **例外只列了两种，不全**"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-02 校对答复 A1.1：武器最常用的两根骨骼是 MhBone_001（武器本身）与 MhBone_002（武器刀柄伸缩骨）；变形/展开类武器另有特定动画骨骼"}
edges:
  references: [s4-mod3-physics-bone-id-range-150, s4-mhwi-weapon-ctc-naming]
aliases: [武器权重, 武器骨骼, 一根骨骼, 单骨骼, MhBone_001, MhBone_002, 刀柄伸缩骨, 展开动画, 弓弦, 斩击斧, 斩斧, 充能斧, Switch Axe, Charge Blade, 武器怎么刷权重, 权重梯度, Weight Gradient, 太刀权重, 权重全红, 权重检查, 权重绘制模式]
---

## 结论（作者确认，并补上了具体编号）

**不做复杂效果时**：整个模型绑到 **`MhBone_001`**（武器本身）一根骨骼上，权重给满。

武器最常用的两根骨骼是：

| 编号 | 是什么 |
|---|---|
| **`MhBone_001`** | **武器本身** —— 权重给满它即可 |
| **`MhBone_002`** | **武器刀柄伸缩骨** |

## 例外远不止斩斧与充能斧

旧 wiki 只列了斩击斧与充能斧，**不全**。有展开/变形动画的还有：

| 武器 | 哪部分有动画 |
|---|---|
| **弓** | 下半部分有展开动画；**弓弦另有拉开动画** |
| **重弩炮** | 前半部分有展开动画 |
| **铳枪** | 前半部分有展开动画 |
| **斩击斧**（斩斧） | 复杂变形动画 |
| **充能斧**（盾斧） | 复杂变形动画 |

这些部位用的是**特定的动画骨骼**。

> **怎么确定是哪些骨骼**（作者给的方法）：
> **观察解包模型 + 在游戏里观察运动**。
> 源码里不会有答案 —— 这是资产事实，按纪律 0 属于源码无法表达的范畴。

## 最快的刷法（旧文给的技巧）

进入权重绘制模式 → 左侧菜单选 **Weight Gradient（权重梯度）**
→ 从模型外侧向内拉一条渐变。

这会把**侧栏设定的最大权重值**（默认 1.0）刷满整个模型。
比逐点刷快得多，且武器只有一根骨骼，不存在刷错对象的问题。

## 刷完怎么自查：切到权重绘制模式，看是不是全红

旧文给的检查法很直接：**选中对象 → 权重绘制模式 → 确认整个模型是红色**。

红 = 权重 1.0。**有蓝/绿的地方就是没刷到**——
武器只有一根骨骼，任何非红都是漏刷，不存在"故意留低权重"的情况。

比逐点查快，也比等导出报错早。

## 对「武器能不能做物理」的意义（已闭合）

**武器默认没有多余骨骼可用**，所以做物理的第一步是**自己新建物理骨骼并绑权重**。

**关键差异**：武器的物理骨骼**编号可以从 `050` 开始**，
而不是防具那段 150–199（作者答复 A1.2）
→ [[s4-mod3-physics-bone-id-range-150]] · [[s4-mhwi-weapon-ctc-naming]]

之后的 ctc 命名与防具不同（且太刀要两份）→ [[s4-mhwi-weapon-ctc-naming]]。
**`q037`（太刀能不能做物理）已由此闭合。**

## 与防具的对照

| | 骨骼数 | 权重复杂度 |
|---|---|---|
| **防具** | 跟随玩家骨架（可达 255 根） | 需要认真处理过渡区、辅助骨 |
| **武器** | **1 根**（斩斧/充能斧除外） | 刷满即可 |

**实用含义**：武器移植的难点不在权重，在**比例对位与材质**。
权重这一步几分钟就能过。

## 各武器种类的目录与组成

14 种武器的目录缩写与组成（含哪些是多模型组合）见
`reference/mhwi-weapon-types.yaml`。**操虫棍的猎虫（mus）不在 wp 目录下，
它是另外的装备。**

## 相关
[[s4-mod3-physics-bone-id-range-150]] · [[s2-mod3-bone-count-limit-255]] ·
[[s7-mhwi-weapon-folder-structure]] · [[s6-mod3-mesh-visible-condition-sheathed]]
