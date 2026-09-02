---
id: s4-ctc-physics-bone-must-be-in-bone-map
title: 物理骨骼必须在 mod3 的重映射表里，否则 ctc 引用不到它，物理就是不动
stage: S4_physics
problem_type: 报错排查
knowledge_kind: 排错
game: [MHWI]
engine: [MT_Framework]
format: [ctc, ccl, mod3]
toolchain_era: era_agnostic
audience_level: L4
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Notes-on-CTC-Physics-Jiggle-Files（UberGrainy：physics bones are referred to in the model's bone map. If you don't write those bones there, the physics bones don't seem to move）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/ctc/file_ctc.py:283-284（Node 用 ushort 的 BoneFunctionID 引用骨骼，并据此拼出 MhBone_XXX）· :328 与 modules/ctc/blender_ctc.py:71-75（misBoneSet：收集 ctc 引用了但骨架里不存在的骨骼，导入时列为 Mismatched Bones）· modules/ccl/file_ccl.py:124-126（ccl 侧同样机制）"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/mod3_parser.py:31-39（mod3 的 512 字节重映射表：boneFunction 是下标，值是骨骼索引，255 表示该项未使用）"}
  - {type: 领域作者判断, ref: "本项目作者 2026-08-02 校对答复 C6：关于「发型骨骼在 bone map 里的位置影响戴头盔表现」：**没人知道** —— 「听不懂这是在说什么，但是不管是装备还是头发，普遍情况下物理骨骼的范围都在 150~200」"}
edges:
  requires: [s2-mod3-bone-count-limit-255]
  references: [s4-mod3-physics-bone-id-range-150, s2-mod3-mhbone-naming-3digit]
aliases: [物理不动, 物理没反应, 骨骼引用不到, bone map, 重映射表, BoneFunctionID, Mismatched Bones, 物理设好了但不动, ctc 不生效, 新建物理骨骼没用]
---

## 引用链：ctc 不直接指骨骼，它指编号

```
ctc 的 Node
   └─ BoneFunctionID（ushort）
        └─ 查 mod3 的 512 字节重映射表
             └─ 得到骨骼索引 → 真正的骨骼
```

**中间这一跳是会断的。**
重映射表里那一项若是 `255`（未使用），编号就解析不到任何骨骼——
**ctc 里参数配得再好，那个节点也不会动。**

→ 重映射表的结构见 [[s2-mod3-bone-count-limit-255]]

## 症状

> **「物理都设好了，进游戏一动不动。」**

而且**不报错、不崩溃**——因为对游戏来说这只是一个解析不到的引用。

## 排查顺序

1. **骨骼真的在 mod3 的骨架里吗？**
   新建了物理骨骼却只导出了 ctc、没重新导出 mod3，是最常见的一种；
2. **骨骼名合法吗？** 必须 `MhBone_XXX` 严格三位补零
   → [[s2-mod3-mhbone-naming-3digit]]。名字不合规 = 插件那边根本不认；
3. **ctc 里的 `BoneFunctionID` 与骨骼编号一致吗？**
   编号取 150–199（身体部位可到 256–511）
   → [[s4-mod3-physics-bone-id-range-150]]。

## 现代工具链已经能替你检出这个问题

MHW Model Editor 导入 ctc / ccl 时会收集 **`misBoneSet`** ——
**文件里引用了、但骨架里不存在的骨骼**，并在控制台打印：

```
Mismatched Bones (N):
MhBone_1xx
...
```

**看到这个列表就说明引用断了。** ccl 侧有同样的机制
（对每个碰撞体的 `StartName` / `EndName` 各检一次）。

> 这是旧文那条经验的**现代检测手段**：
> 旧流程只能"发现物理不动，然后猜"，
> 现在导入时就会直接告诉你哪些骨骼对不上。
> **做完物理后先导入回来看一眼，比进游戏试快得多。**

## 一条未验证的旁支

旧文还提到：

> 「我比较确定，你把头发骨骼写进 bone map 的**位置**，
> 也会影响戴头盔时发型如何受影响。」

原文自带 "pretty sure"（凭记忆）。**作者的答复是「听不懂这是在说什么」**
—— 即这个说法在 CN 社区里**根本不流通**，也没有佐证。

**处置：确认为真空白（C6）。** Agent 遇到相关提问应直接说不知道，不要顺着这个方向猜。

作者顺带给了一条通行事实：

> **「不管是装备还是头发，普遍情况下物理骨骼的范围都在 150~200。」**

但**武器例外** —— 武器的物理骨编号可以从 `050` 起
→ [[s4-mhwi-weapon-ctc-naming]]。

## 相关
[[s2-mod3-bone-count-limit-255]] · [[s4-mod3-physics-bone-id-range-150]] ·
[[s2-mod3-mhbone-naming-3digit]] · [[s4-ctc-attr-flag-bit-decoding]]
