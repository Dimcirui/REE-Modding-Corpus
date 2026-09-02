---
id: s4-mod3-body-physics-bones-beyond-199
title: 身体部位的物理骨骼不受 50 根限制——编号可以放到 256–511，只受总骨骼数 255 的约束
stage: S4_physics
problem_type: 操作步骤
knowledge_kind: 参数
game: [MHWI]
engine: [MT_Framework]
format: [mod3, ctc]
toolchain_era: current
audience_level: L4
severity: 效果缺失
necessity: 可选
confidence: 已验证
verified_by: 插件源码
status: current
last_verified: 2026-08
source:
  - {type: 领域作者判断, ref: "本项目作者（辅助工具作者；**不是 MHW Model Editor 的作者**，MHWME 作者是诸葛不太亮）：身体 body 部位的物理骨骼不受 150~199 的限制，只要总骨骼数不超过上限，可以有任意多的物理骨骼，编号放在 256~511 内"}
  - {type: 插件源码, ref: "MHW_Model_Editor/modules/ctc/ctc_operators.py:1082-1087（newStartBoneID min=0 max=511 —— 插件本身不限制在 150-199）· blender_mod3.py:307（MAX_BONES_TOTAL = 255）"}
edges:
  exception_to:
    - target: s4-mod3-physics-bone-id-range-150
      dimension: asset_type          # 150–199 那段是通例，身体 body 部位是例外 —— 差异维度是**改的哪部分**
  requires: [s2-mod3-bone-count-limit-255]
aliases: [物理骨超过50根, 50 个槽不够, 物理骨骼数量上限, 256, 511, 256~511, 身体物理骨, body 物理骨, 裙摆节点太多, 物理骨骼编号用完了, 更多物理骨骼]
---

## 结论

**「物理骨骼只有 150–199 共 50 个槽」不是硬上限。**

对**身体（body）部位**，物理骨骼编号可以放进 **256–511**，
数量上只受一条约束：

> **整个骨架的骨骼总数 ≤ 255 根。**

所以「50 个槽不够用」在身体部位上**不是真问题**——
真正会先撞到的是总骨骼数 255（见 [[s2-mod3-bone-count-limit-255]]）。

## 150–199 到底是什么

它是**约定 + 插件助手的扫描范围**，不是格式约束：

| | 实际情况 |
|---|---|
| 插件新建 ctc 节点的 ID 输入框 | `min=0, max=511` —— **插件本身不限制** |
| 「未使用的 ID (150~200)」列表 | 只是**在这个区间里**帮你找空位 |
| 新建节点的默认值 | 150 |

也就是说插件把 150–199 当**建议区间**（因为那是官方模型用的那段），
但从没禁止你用别的编号。

→ [[s4-mod3-physics-bone-id-range-150]]

## 什么时候需要用到

裙摆 / 长发 / 披风这类节点多的部件，**一条链就可能吃掉十几个编号**。
一套装备里同时有多个可动部件时，50 个槽确实会不够——
这时把新增的物理骨骼编号排到 **256 起**即可。

**代价是你要自己管编号**：插件的「未使用 ID」助手只扫 150–199，
用 256+ 时它帮不上，得自己记住哪些占了。

## 别和面部骨骼混起来

`300–418` 在**面部模型（面部骨架）**里是面部骨骼
（119 根，→ [[s2-mod3-face-bone-ids]]）。

**但那是不同模型类型上的不同用法**：

- **身体 / 装备模型**：正常**不含** 256–511 的骨骼；
  出现的话就是被当作额外物理骨在用；
- **面部模型**：`300–418` 是面部绑定。

**同一段数字在两类模型里含义完全不同**——
就像 chain 与 tex 的版本号不能跨格式套用一样，
这里的编号语义也不能跨模型类型套用。

## 相关
[[s4-mod3-physics-bone-id-range-150]] · [[s2-mod3-bone-count-limit-255]] ·
[[s2-mod3-face-bone-ids]] · [[s2-mod3-mhbone-naming-3digit]]
