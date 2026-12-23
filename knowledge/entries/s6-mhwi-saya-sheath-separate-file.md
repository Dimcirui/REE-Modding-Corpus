---
id: s6-mhwi-saya-sheath-separate-file
title: 只有太刀有刀鞘（swo + saya）——唯一例外是双刀「吉薇艾儿」
stage: S6_export
problem_type: 操作步骤
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mod3, mrl3]
toolchain_era: era_agnostic
audience_level: L2
severity: 显示异常
necessity: 必须
confidence: 已验证
verified_by: 领域作者判断
status: current
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Basics-of-Exporting-Files-Into-the-.mod3-Format 第 6 步（原文：not the saya (that's the sheath)）"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-02 校对答复 A1.5：太刀由刀 swo 与刀鞘 saya 两部分组成（如 swo034.mod3 + saya034.mod3）；**其他武器通常没有刀鞘，唯一例外是双刀「吉薇艾儿」sou029 —— 两把刀各有自己的鞘（sou029/sou_r029 + saya029/saya_r029）**"}
edges:
  references: [s6-mod3-mesh-visible-condition-sheathed, s7-mhwi-weapon-folder-structure]
aliases: [saya, 刀鞘, 剑鞘, 鞘, 刀鞘没换, 鞘还是原来的, 太刀鞘, sheath, swo034, saya034, 吉薇艾儿, sou029, 盾没换, 另一只手没换]
---

## 结论：只有太刀有鞘（+ 一个特例）

**太刀**由两部分模型组成，`saya` 是日语「鞘」：

```
太刀编号 034：
  swo034.mod3     ← 刀
  saya034.mod3    ← 刀鞘
```

**其他武器通常没有刀鞘。** 唯一的例外：

```
双刀「吉薇艾儿」（sou029）—— 两把刀各有自己的鞘：
  sou029.mod3  +  sou_r029.mod3     ← 左手刀 / 右手刀
  saya029.mod3 +  saya_r029.mod3    ← 左鞘   / 右鞘   ← 共 4 个文件
```

> **一处更正**：本条目早先写「带鞘武器（太刀/大剑/片手剑等）」——
> **大剑与片手剑没有鞘**。只有太刀，加上双刀那一个特例。

## 最常见的症状

> **「我换了太刀 mod，刀身变了但背上的鞘还是原来的。」**

**这不是没生效，是你只换了两个文件中的一个。**

所以做**太刀** mod 时，**要么一并替换 saya，要么接受鞘保持原样**
（有时反而是想要的效果）。

## 与「按状态显隐」的区别

别把这两件事混起来：

| | 机制 | 用在哪 |
|---|---|---|
| **saya 独立文件** | 鞘本身是**另一个模型** | 鞘与武器分开建模、分开替换 |
| **组号 / Visible Condition** | 同一个文件内的网格**按状态显隐** | 例如变形武器的可动部件 |
| | → [[s6-mod3-mesh-visible-condition-sheathed]] | |

**排查顺序**：鞘不对 → **先确认 saya 文件换没换**，再去看组号。

## 「不止一个文件」不只是鞘的问题

按 `reference/mhwi-weapon-types.yaml`，**六种武器都是多模型组合**：

| 武器 | 组成 |
|---|---|
| 片手剑 | `one` + `sld`（剑 + 盾） |
| 长枪 | `lan` + `sld` |
| 铳枪 | `gun` + `sld` |
| 充能斧 | `caxe` + `sld`（两个模型组合成斧） |
| 双刀 | `sou` + `sou_r`（左右手） |
| **太刀** | **`swo` + `saya`（刀 + 鞘）** |

**「换了 mod 但盾 / 鞘 / 另一只手还是原来的」= 漏换文件，不是没生效。**

顺带：`sld`（盾）被**四种武器共用**，改它时要清楚改的是哪个武器种类下的那份。

## 做鞘的物理

太刀想让鞘也飘，得对 `saya` 单独做 ctc
→ [[s4-mhwi-weapon-ctc-naming]]（还要按拔刀/收刀两份）。

## 相关
[[s6-mod3-mesh-visible-condition-sheathed]] · [[s7-mhwi-nativepc-mirrors-chunk-layout]] ·
[[s7-mhwi-weapon-folder-structure]] · [[s4-mhwi-weapon-ctc-naming]]
