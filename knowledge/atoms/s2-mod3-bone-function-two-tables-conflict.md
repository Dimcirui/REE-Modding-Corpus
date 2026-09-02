---
id: s2-mod3-bone-function-two-tables-conflict
title: 两张旧社区骨骼表有 6 处已被修订——拿旧表来问时要先认出是哪一处
stage: S2_skeleton
problem_type: 兼容性
knowledge_kind: 概念
game: [MHWI]
engine: [MT_Framework]
format: [mod3]
toolchain_era: era_agnostic
audience_level: L4
severity: 显示异常
necessity: 可跳过·理解前置
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 领域作者判断, ref: "本项目作者（辅助工具作者；**不是 MHW Model Editor 的作者**，MHWME 作者是诸葛不太亮）修订表《身体ID及对应部位.xlsx》/「身体骨骼ID」"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/3d-Model-Bone-Function-Tables（Statyk 表 / Karbon 表）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/ctc/ctc_operators.py:1179（独立印证 150–199 为物理段）"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-02 校对答复 C3：**部分知道**，「暂且记为空白」"}
edges:
  references: [s2-mod3-bone-role-taxonomy, s4-mod3-physics-bone-id-range-150]
aliases: [骨骼功能表, bone function table, Statyk, Karbon, Bone_Breast, Bone_AttID, Bone_Hand_Tw, Bone_Neck_Tw, Slinger_Shaft, 旧骨骼表, 骨骼编号对不上, 编号含义变了]
---

## 用途

用户会拿着旧 wiki 的 Statyk 表或 Karbon 表来提问。
**这两张表有 6 处已被修订**，其中 3 处会导致实际操作错误。
权威版本是领域作者修订表 → `reference/mod3-bone-functions.yaml`。

## 会造成操作错误的 3 处

| 编号 | 旧表说 | 实际是 | 错了会怎样 |
|---|---|---|---|
| **150–153** | `Bone_Breast_L/R`（胸部骨骼） | **物理骨，150–199 整段可用** | 以为 150 是胸部专用，**不敢用在裙摆/头发上** |
| **30 / 47** | `Bone_Hand_Tw`（手部扭转骨） | **手部附件 = 武器挂点** | 当成形变骨去刷权重；实际动它会挪动武器位置 |
| **247–254** | 挂载点（`AttID` / `Hip Attachment`） | **IK 骨** | 当成挂载点去挂东西 |

其中 **150–199** 是修订表与插件源码**两个独立来源同时印证**的一处
（源码里 `set(range(150, 200))` 是 ctc 新建链的候选 ID 池）
→ [[s4-mod3-physics-bone-id-range-150]]。

## 只是叫法不同的 3 处

| 编号 | 旧表 | 修订表 | 说明 |
|---|---|---|---|
| 4 | Statyk `Bone_Head` / Karbon `Jaw` | 下巴/头（`Jaw`） | **同一根骨骼的两种叫法**，不是矛盾 |
| 84 / 85 | `Bone_Foot_Tw` / Foot Attachment | 脚部附件 | Karbon 对 |
| 101–104 | Shaft/Hook/Bow · Track/T/R/L | **101 下轨道 · 102 上轨道 · 103 右爪 · 104 左爪** | 两张旧表都只是猜名 |
| 40 / 57 | Hand_Meta / Knuckle Last 2 | 手外侧两指根 | 两种叫法都对但都不好懂：**无名指与小指的掌骨根** |

## 本项目此前的三处判断是错的

上一版这条原子基于「只有两张社区表、源码无法仲裁」，给出过**倾向性判断**。
修订表到手后，其中三处被证明判错了：

| 编号 | 此前记的 | 实际 | 错在哪 |
|---|---|---|---|
| 4 | 「直接矛盾，倾向 Statyk」 | 同一根骨骼的两种叫法 | **把命名差异当成了指向不同骨骼** |
| 30/47/84/85 | 「两说都成立，无法判定」 | 挂载点（Karbon 对） | 过早收手 —— 判据其实存在：`rig_alias` 列写着 `weapon` |
| 254 | 「倾向 Karbon」 | 两张表都错（是 IK 骨） | **在两个都错的选项之间比较谁更对**，问题本身就问错了 |

> **方法论教训**：在只有低权威来源时做倾向性判断，风险不是"可能猜错"，
> 而是**"可能连选项集本身都不完整"**。254 那处最典型——
> 两张表都认为它是挂载点，我把辩论限制在"哪种挂载点"上，
> 而正确答案在选项之外。
>
> 因此倾向性判断必须**始终附带「选项可能不全」的声明**，
> 而不只是标一句"这是推断"。
>
> 反方向的教训在 30/47：**我在有判据的情况下宣布了"判不了"。**
> 判据就在同一份表的 `rig_alias` 列里（写着 `weapon`）——我当时没往那看。
> 所以「判不了」也必须说清**缺什么才能判**，否则会被当成终局。

## 仍然未知的编号

**65 / 68** —— **修订表仍标「（未知）」**。
这比社区表标未知更有分量：连工具作者都不知道，说明是真实空白而非查不到资料。
位置夹在裙摆骨 64/66/67/69 之间，很可能也是裙摆相关。

`22–29` · `78–79` · `86–99` · `105–149` · `200–246` 同样三方皆无。

## 相关
[[s2-mod3-bone-role-taxonomy]] · [[s4-mod3-physics-bone-id-range-150]] ·
[[s2-mod3-face-bone-ids]] · [[s2-mod3-mhbone-naming-3digit]]
