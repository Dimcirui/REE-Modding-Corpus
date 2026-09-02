---
id: s5-mrl3-cmm-weapon-gameplay-indicators
title: 武器上的 CMM 承载 gameplay 指示——铳枪冷却、盾斧瓶数、操虫棍猎虫都靠它
stage: S5_material
problem_type: 兼容性
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mrl3, tex]
toolchain_era: era_agnostic
audience_level: L3
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Walkthrough-of-a-Weapon-Import（CMM 条：for weapons, show where a Gunlance should emit while on Wyvernfire cooldown, show the indicator for a Charge Blade's current phial charge, and where to emit light based on the Kinsect type on an Insect Glaive；这三种模型上 CMM 的 RGB 常兼作发光图，CMM 控制在 alpha 通道）"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-02 校对答复 A1.7：关于武器 CMM 承载 gameplay 指示（铳枪冷却 / 盾斧瓶数 / 操虫棍猎虫），「原本说的是对的」"}
edges:
  references: [s5-mrl3-cmm-channels, s5-mrl3-cmm-support-by-master-material]
aliases: [CMM 武器, 铳枪, 龙杭炮, 龙击炮冷却, 盾斧, 充能斧, 瓶数, 剑刃充能, 操虫棍, 猎虫, Kinsect, Gunlance, Charge Blade, Insect Glaive, 武器指示灯不亮, 充能显示没了]
---

## 三种武器的 CMM 带着游戏逻辑显示

| 武器 | CMM 在上面做什么 |
|---|---|
| **铳枪（Gunlance）** | 龙杭炮**冷却期间**哪里发光 |
| **盾斧 / 充能斧（Charge Blade）** | 模型上**当前瓶数**的指示 |
| **操虫棍（Insect Glaive）** | 按**猎虫类型**决定哪里发光 |

而且这三种模型上 CMM 的用法是**复用的**：

- **RGB 三通道**常兼作**发光图**；
- **CMM 本身的控制在 A 通道**。

## 替换这三类武器时的风险

**你换掉 CMM，就会一起换掉游戏的状态指示。**

症状表现为：

- 铳枪冷却时没有视觉提示 → 玩家不知道能不能再放龙杭炮；
- 盾斧看不出还剩几瓶 → **直接影响操作判断**；
- 操虫棍的猎虫类型指示消失。

这些**不是显示 bug，是把功能一起替换掉了**。
做这三类武器的 mod 时，CMM 要么保留原图，要么**把指示区域的分布照搬过去**。

## 与 PFB 携带 gameplay 数据是同一类陷阱

RE 侧有一个已知的同型问题：**PFB 不只是资产引用容器，还可能携带伤害等数值**
——套用别的武器的 PFB 会连带改变数值（见 `eval` 的 `q042`）。

**共同点**：一个看起来纯粹是"资产"的文件，实际上兼职承载 gameplay。

> **由此得到一条通用警觉**：
> 替换武器类资产时，要多问一句
> **「这个文件除了外观，还负责显示或决定什么游戏状态吗？」**
> 防具通常没有这个问题，**武器与 gameplay 耦合得多得多**。

## 与防具侧 CMM 的区别

防具上 CMM 是**染色遮罩**（哪些区域跟随装备染色）
→ [[s5-mrl3-cmm-channels]]。

**武器上它被挪用去当状态指示图。** 同一个贴图类型，两个用途——
所以「CMM 是干什么的」这个问题**必须先问是防具还是武器**。

## 已由作者确认

作者答复（A1.7）：**「原本说的是对的。」**

所以三个例子与「RGB 兼作发光图、CMM 控制在 A 通道」的说法都成立。

> 这是典型的「源码在结构上不可能拥有」的知识（纪律 0）：
> 「铳枪冷却时读 CMM 的哪个区域」是游戏逻辑，Blender 插件里不会有。
> **只能靠领域作者或实测** —— 这次是前者。

顺带：武器材质用的是 `Uber_Mt`，**它确实有 `tColorMaskMap` 槽**
→ [[s5-mrl3-weapon-uses-uber-mt]]，与本条自洽。

## 相关
[[s5-mrl3-cmm-channels]] · [[s5-mrl3-cmm-support-by-master-material]] ·
[[s7-mhwi-weapon-folder-structure]] · [[s2-mhwi-weapon-single-bone-weights]]
