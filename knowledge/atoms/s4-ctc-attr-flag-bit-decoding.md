---
id: s4-ctc-attr-flag-bit-decoding
title: ctc 链的两个 flag 字节逐位解出来了——旧文的 04 / 00 / FF / 07 / 17 全部得到解释
stage: S4_physics
problem_type: 参数配置
knowledge_kind: 参数
game: [MHWI]
engine: [MT_Framework]
format: [ctc]
toolchain_era: era_agnostic
audience_level: L4
severity: 崩溃/黑屏
necessity: 可跳过·理解前置
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/ctc/file_ctc.py:125-152（CollisionAttrFlag_bits 与 ChaAttrFlag_bits 的位定义顺序）· :158-162（默认 CollisionAttrFlag = 4、ChainAttrFlag = 39）· :186-190（Chain.read 中两个 flag 各占 1 字节，位于 NodeCount 之后）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Notes-on-CTC-Physics-Jiggle-Files（UberGrainy：第 5 字节 00 则即使有 CCL 也不碰撞、04 常见、FF 会在角色选择崩溃；第 6 字节 07 = weighty-ish、17 = floaty）"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-02 校对答复 C1：**部分知道** —— 建议直接看 MHWME 源码；若需要对照，旧插件在 https://github.com/AsteriskAmpersand/Mod3-MHW-Importer"}
edges:
  references: [s4-ctc-params-mhwme-current, s4-ctc-angle-mode-enum]
  root_cause_of: [s4-clsp-no-effect-symptom]
aliases: [CollisionAttrFlag, ChainAttrFlag, 碰撞开关, 04, 0x04, FF, 07, 17, 物理不碰撞, 加了CCL没用, 物理太飘, 物理太重, AngleFreeEnable, CollisionModelEnable, 角色选择崩溃, 物理卡在直上直下]
---

## 位定义已迁到参考表

`CollisionAttrFlag`（链结构第 5 字节，四位）与 `ChainAttrFlag`（第 6 字节，七位）
的逐位名字与含义 → `reference/ctc-params.yaml`（每个位一条可独立检索的条目，
带 `0x01`/`0x02`/`0x04`… 别名，所以用户拿一个十六进制值来问也能命中）。

**本原子留下的是那张表说不出来的东西：位之间的关系。**

## 第 5 字节 = `CollisionAttrFlag`（碰撞开关）

**旧文的三个观察全部得到解释**：

| 旧文观察 | 解释 |
|---|---|
| 「**04 常见**」 | `0x04` = bit2 = `CollisionModelEnable`，**而且它就是插件的默认值** |
| 「设 **00** 则即使有 CCL 文件也不碰撞」 | 全零 = **所有碰撞位都关**。CCL 定义了碰撞体，但这条链根本没开碰撞 |
| 「设 **FF** 会在角色选择和某些菜单崩溃」 | 只有低 4 位有定义，`0xFF` 把**未定义的高 4 位也置 1** ——高位行为未知，崩溃与此相符（**这一步是推断**，源码未说明高位） |

> **实用**：「我加了 CCL 但物理还是穿模」——
> 先看这条链的碰撞位开没开，而不是去调 CCL。
> → [[s4-clsp-no-effect-symptom]]（RE 侧同构症状）

## 「07 偏重 / 17 飘」的差别就是一位

旧文凭实验得出的两个魔数，按十六进制展开：

```
0x07 = 0b0000111 = AngleLimit + AngleLimitRestitution + EndRotConstraint
0x17 = 0b0010111 = 上面三个 + AngleFreeEnable
                              └──────────┬──────────┘
                                    唯一的差别
```

**差别正好是 bit4 `AngleFreeEnable`（角度自由）。**

- 关着 → 角度被限制住 → 摆动幅度小 → 旧文说的**「weighty-ish（偏重）」**；
- 开着 → 角度不受限 → 摆得开 → 旧文说的**「floaty（飘）」**。

**旧文的经验描述与位名逐字对应。**

> 插件默认值是 **39 = `0x27` = `0b0100111`** = `0x07` 再加 `StretchBothEnable`。
> 所以游戏的默认更接近"偏重"那一档。

## 对症一个具体症状

旧文还给了一条排错动作：

> **「如果你的物理直上直下地动，试着换成另一个。」**

即 **物理卡在奇怪方向 → 切换 `AngleFreeEnable`**。
角度限制配得不对时，链会被约束到一个退化方向上。

**别把这条套给「抽搐」**。旧文说的是 *stuck in weird directions*（卡住/方向怪），
不是高频抖动。两者成因不同 → 见 `q036`，仍是缺口。

## 为什么这两个字节值得单独记

**位序是把旧文/旧 010 模板与现在的勾选框对上的唯一途径**：
用户拿着一份写着 `04` 的旧笔记来问时，
只有知道 bit2 = `CollisionModelEnable`，才能告诉他「勾这一个就行」。

而**本原子的独有价值是位与位之间的关系** ——
`0x07` 与 `0x17` 只差 bit4 这件事，参考表里查不到：
表能告诉你每一位叫什么，**说不出「这两个魔数的差别恰好是一位」**。

## 作者给的查法（C1 / C2）

> **「建议直接看 MHWME 源码。如果不知道对照，可以看
> https://github.com/AsteriskAmpersand/Mod3-MHW-Importer ——这个是旧插件。」**

即：这些字段**不是完全没人知道**，而是**知识只存在于源码里、没有被文档化**。
两份实现互为对照 —— 旧插件（Asterisk 的 Mod3 Importer）与 MHWME
对同一字段的处理方式差异，本身就是线索。

已把旧插件仓库登记进 `reference/id-lookup-sources.yaml` 作为外部对照源。

## 相关
[[s4-ctc-params-mhwme-current]] · [[s4-ctc-angle-mode-enum]] ·
[[s4-ctc-physics-bone-must-be-in-bone-map]] · [[s4-clsp-no-effect-symptom]]
