---
id: s4-mod3-physics-bone-id-range-150
title: 自定义物理骨骼要用 150–199 这段编号，插件会直接列出哪些还没被占
stage: S4_physics
problem_type: 操作步骤
knowledge_kind: 参数
game: [MHWI]
engine: [MT_Framework]
format: [mod3, ctc]
toolchain_era: current
audience_level: L3
severity: 效果缺失
necessity: 必须
confidence: 已验证
verified_by: 工具作者
status: current
last_verified: 2026-08
source:
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/ctc/ctc_operators.py:1179（unusedBoneIDSet = set(range(150, 200)））· :1082-1087（newStartBoneID default=150 min=0 max=511）· :1233,1241（UI 标签「Count Of Unused IDs (150~200)」）· modules/ctc/file_ctc.py:262（BoneFunctionID 默认 150）"}
  - {type: 社区权威 wiki, ref: "MonsterHunterWorldModding/wiki/3d-Model-Bone-Function-Tables（Karbon 表：150-199 = Physics Bone 1-50）"}
  - {type: 领域作者判断, ref: "本项目作者修订表《身体ID及对应部位.xlsx》：150-199 标为「物理骨骼 / Physics Bone 1-50」（部位名列，非仅供参考的功能列）"}
edges:
  requires: [s2-mod3-mhbone-naming-3digit]
  exception_to: []
  references: [s2-mod3-bone-function-two-tables-conflict, s2-mod3-bone-role-taxonomy, s2-mod3-face-bone-ids]
aliases: [物理骨骼编号, 150, 199, 150~200, 物理骨骼ID, 新建物理骨骼用哪个编号, unused ID, 未使用的ID, Physics Bone, 裙摆骨骼编号, 头发骨骼编号, 披风骨骼]
---

## 结论：150–199，共 50 个槽

给裙摆 / 头发 / 披风 / 挂饰做自定义物理时，**新骨骼的 boneFunction 编号取 150–199**。
这一段就是给自定义物理用的编号段。

**不用自己数哪个被占了**：MHW Model Editor 新建 ctc 链时的对话框里
直接显示「**Count Of Unused IDs (150~200)**」和未使用编号列表——
它扫描骨架里所有 `MhBone_XXX` 骨骼，从 150–199 里剔掉已用的，剩下的就是可选项。
新建节点的默认编号也是 **150**。

## 一个必须纠正的误解

旧 wiki 的 Statyk 表把 **150–153 标成 `Bone_Breast_L/R`**（胸部骨骼）。
**那只是女性基础模型恰好这样用了前四个槽，不是这些编号的固有含义。**

按 Statyk 的理解会以为「150 就是胸部专用」，
于是**不敢把它用在裙摆或头发上**——而那正是这段编号的用途。

Karbon 表的说法（`150–199 = Physics Bone 1–50`）才是对的。
这一处是**三个独立来源同时印证**的：Karbon 表、插件源码、
以及领域作者修订表的**部位名列**（「物理骨骼 / Physics Bone 1-50」）。

> 注：修订表另有一个「功能」列也标着「物理骨」，但作者说明那一列
> 只是他自己的非正式归纳（→ [[s2-mod3-bone-role-taxonomy]]）。
> **本条不依赖那一列** —— 部位名列与源码各自独立成立。
旧表的完整已修订清单见 [[s2-mod3-bone-function-two-tables-conflict]]。

## 编号上限与这一段的关系

`newStartBoneID` 的取值范围是 `min=0, max=511`，
所以**技术上**你可以填 150–199 之外的数。但：

- **0–104** 是骨架主干与固定部位，占用会顶掉原有骨骼的功能；
- **247–254** 是 **IK 骨**（旧表误标为挂载点）；
- **105–149 / 200–246** 无任何记录 —— 别用；
- **256–511** 含义**取决于模型类型**，见下。

→ [[s2-mod3-bone-count-limit-255]]

## 一处更正：50 个槽**不是**硬上限

本原子早先写过「50 个槽不够就只能合并链条或减少节点」——**那是错的**。

**身体（body）部位的物理骨骼不受 150–199 限制**，编号可以放进 **256–511**，
数量上只受「总骨骼数 ≤ 255 根」约束。
源码侧其实早有线索：`newStartBoneID` 的范围就是 `min=0, max=511`
—— 150–199 只是**插件助手的扫描区间**，不是格式约束。

→ [[s4-mod3-body-physics-bones-beyond-199]]

**那 150–199 还有什么意义？** 它是官方模型使用的那一段，
也是插件唯一会帮你找空位的那一段。**先用满它，再往 256 排**是省事的做法。

## 相关
[[s4-mod3-body-physics-bones-beyond-199]] · [[s2-mod3-mhbone-naming-3digit]] · [[s2-mod3-bone-function-two-tables-conflict]] ·
[[s2-mod3-bone-count-limit-255]] · [[s4-ctc-params-mhwme-current]]
