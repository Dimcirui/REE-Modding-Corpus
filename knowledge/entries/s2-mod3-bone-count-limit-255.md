---
id: s2-mod3-bone-count-limit-255
title: mod3 有两个不同的骨骼上限——骨骼总数 255，boneFunction 编号 511
stage: S2_skeleton
problem_type: 兼容性
knowledge_kind: 参数
game: [MHWI]
engine: [MT_Framework]
format: [mod3]
toolchain_era: era_agnostic
audience_level: L3
severity: 崩溃/黑屏
necessity: 必须
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/blender_mod3.py:306-307（MAX_BONE_FUNCTION = 511 / MAX_BONES_TOTAL = 255）· mod3_functions.py:472,499 · mod3_export_errors.py:171,179"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/mod3/file_mod3.py:209-224（boneParent / boneSymmetry 为 ubyte，默认 255）· :261（boneBufferSize = boneCount*128 + 512）· mod3_parser.py:31-39（remap 表 512 字节，255 为哨兵）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/Mod3-Structure-Notes#bone-remap-table"}
edges:
  references: [s2-mod3-bone-struct-fields]
aliases: [骨骼上限, 255, 511, MAX_BONES_TOTAL, MAX_BONE_FUNCTION, MhBone_, boneFunction, 骨骼太多, 重映射表, remap table, 骨骼数量超限]
---

## 两个上限，含义完全不同

| 上限 | 是什么 | 报错 |
|---|---|---|
| **255** | 骨架里**骨骼的总数** | "The amount of bones on the armature exceeds the maximum limit of 255." |
| **511** | 单根骨骼的 **boneFunction 编号**（`MhBone_XXX` 后缀那个数字） | "...the name suffix index exceeds the maximum limit of 511." |

**混淆这两个会问出「我才 300 个编号怎么就超了」这种问题。**
编号可以到 511，但骨骼**个数**只能到 255——完全可以有一根叫 `MhBone_480` 的骨骼，
只要骨架里总共不超过 255 根。

## 两个数字都不是随便定的

**255 的来源**：骨骼之间的引用字段都是 **ubyte**——
`boneParent`（父骨骼索引）、`boneSymmetry`（对称骨骼索引）、
以及顶点里的 `BoneIDs`（`UByte[4]` 或 `UByte[8]`）。
其中 **255 被用作「无」的哨兵值**（源码里 `boneParent = 255` 即无父级），
所以可用**骨骼索引**只有 0–254。

> **一处更正**：本条目此前写过「boneFunction 255 不可用，因为它是哨兵」——
> **那是错的**。哨兵 255 出现在重映射表的**值**（骨骼索引）里，
> 不是**键**（boneFunction）里。
> **boneFunction 255 作为编号本身完全合法。**
> 证据：面部骨骼实际占用 `300–418` → [[s2-mod3-face-bone-ids]]，
> 编号空间显然远超 255。
> 混淆点在于同一个数字 255 在两个空间里都出现，但只在其中一个是哨兵。

> **「到底是 255 还是 254」**——两个都对，说的是两件事：
> **骨骼数量上限 255 根**（源码 `MAX_BONES_TOTAL = 255`，报错原文也是 255）；
> **骨骼索引最大 254**（因为 255 被占作哨兵）。
> 255 根骨骼编号为 0…254，两者自洽。

**511 的来源**：重映射表在文件里是**固定 512 字节**
（源码：`boneBufferSize = boneCount * 128 + 512`，取出的 `remapBuffer` 长度 512）。
表的每一项是一个 ubyte 骨骼索引，`255` 表示该项未使用。
**boneFunction 就是这张表的下标**，512 项 → 下标 0–511。

> 这补上了此前只从报错字符串记下的「511」缺的那半截：
> 不是任意规定，而是**表有多大，编号就能到多大**。

## 排错用法

- 「骨骼数量超限」→ 你的骨架里有多余骨骼（常见于直接搬来一整套外来骨架，
  或 CATS 之类工具留下的辅助骨）。删到 255 以内；
- 「编号超限」→ 某根骨骼名字里的数字写大了，或命名不符合 `MhBone_XXX` 格式。

## 这个上限是物理骨骼数量的真正天花板

**物理骨骼不受 150–199 那 50 个槽的限制**（身体部位可用 256–511），
所以「我能加多少根物理骨」的答案由本条决定，而不是那 50 个槽
→ [[s4-mod3-body-physics-bones-beyond-199]]。

## 跨引擎提醒

**这两个数字是 MT Framework / mod3 侧的。** RE Engine 侧的骨骼上限另算，
不要把 255 套到 RE 侧的 mesh 上。

## 相关
[[s2-mod3-bone-struct-fields]] · [[s2-mod3-node-vs-bone-matrices]] · [[s6-mod3-hard-limits]] ·
[[s4-mod3-body-physics-bones-beyond-199]]
